import json
import pickle
from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session

from app.config import settings
from app.data.market_service import get_bars_until, get_event_reaction_window, get_pip_size
from app.db.models import ExtractedEvent, ModelVersion, Prediction, PredictionOutcome
from app.ml.confidence import evaluate_confidence_and_contradictions
from app.ml.features import build_ml_features
from app.ml.models import HybridEnsembleModel
from app.ml.smc_ict import analyze_smc_ict, fetch_live_ohlcv_bars


def _load_active_model(horizon: str = "1h") -> tuple[HybridEnsembleModel | None, tuple[float, float]]:
    path = settings.MODELS_DIR / f"hybrid_erfe_{horizon}.pkl"
    if not path.exists():
        path = settings.MODELS_DIR / "hybrid_erfe_1h.pkl"
    if not path.exists():
        return None, (0.56, 0.44)
    with open(path, "rb") as f:
        payload = pickle.load(f)
    return payload["model"], payload.get("thresholds", (0.56, 0.44))


def generate_and_save_prediction(
    db: Session,
    event: ExtractedEvent,
    pair_symbol: str = "EUR/USD",
    horizon: str = "1h",
    save_to_db: bool = True,
) -> dict[str, Any]:
    """
    Generate an explainable probabilistic prediction using the active Hybrid ERFE Ensemble.
    Saves an immutable Prediction record before/without peeking at future outcomes.
    """
    feat_bundle = build_ml_features(db, event, pair_symbol, horizon=horizon, include_similarity=True)
    features = feat_bundle["features"]
    vec = feat_bundle["vector"].reshape(1, -1)
    sim_summary = feat_bundle["similarity"]["reaction_summary"] if feat_bundle["similarity"] else None

    model, thresholds = _load_active_model(horizon)
    if model is not None:
        probs_arr, agr_arr = model.predict_proba_with_agreement(vec)
        probs = {
            "BEARISH": round(float(probs_arr[0, 0]), 4),
            "NEUTRAL": round(float(probs_arr[0, 1]), 4),
            "BULLISH": round(float(probs_arr[0, 2]), 4),
        }
        agreement = float(agr_arr[0])
    else:
        # Fallback if model not yet trained
        score = 0.5 * features["aligned_sentiment"] + 0.5 * (features["aligned_surprise"] / 2.0)
        b = max(0.15, min(0.75, 0.34 + 0.25 * score))
        r = max(0.15, min(0.75, 0.34 - 0.25 * score))
        n = max(0.15, 1.0 - b - r)
        s = b + r + n
        probs = {"BEARISH": round(r / s, 4), "NEUTRAL": round(n / s, 4), "BULLISH": round(b / s, 4)}
        agreement = 0.65

    conf = evaluate_confidence_and_contradictions(
        probs=probs,
        features=features,
        model_agreement=agreement,
        similarity_summary=sim_summary,
        high_threshold=thresholds[0],
        moderate_threshold=thresholds[1],
    )

    # SMC / ICT Institutional Confluence Check (prefer live Twelve Data candles for current/demo events)
    bars_df = fetch_live_ohlcv_bars(pair_symbol, interval="1h", outputsize=80)
    if bars_df is None or bars_df.empty:
        bars_df = get_bars_until(db, pair_symbol, event.article.published_at, timeframe="1h", limit=80)
    smc_info = analyze_smc_ict(bars_df, pip_size=get_pip_size(pair_symbol))
    if smc_info["available"]:
        if smc_info["smc_bias"] == conf["predicted_direction"]:
            conf["supporting_evidence"].append(
                f"SMC/ICT confluence aligns ({smc_info['structure']}, {smc_info['bullish_fvg_count']} bull / {smc_info['bearish_fvg_count']} bear FVGs)"
            )
        elif smc_info["smc_bias"] != "NEUTRAL" and conf["predicted_direction"] in ("BULLISH", "BEARISH"):
            conf["contradictory_evidence"].append(
                f"SMC/ICT structure ({smc_info['smc_bias']} — {smc_info['structure']}) opposes macro forecast"
            )

    expected_move = round(max(6.0, abs(features.get("hist_avg_move_pips", 12.0))), 1)
    expected_vol = round(max(10.0, features.get("atr_14_pips", 15.0) * 1.25), 1)
    regime_label = feat_bundle["regime"]["regime_label"]

    explanation = (
        f"{conf['confidence_tier']}: {conf['predicted_direction']} outlook on {pair_symbol} ({horizon}). "
        f"Regime={regime_label}. "
        + (sim_summary["narrative"] if sim_summary else "")
    )

    active_mv = db.query(ModelVersion).filter(ModelVersion.is_active == True).first()  # noqa: E712

    pred_id: int | None = None
    if save_to_db:
        pred = Prediction(
            event_id=event.id,
            pair_symbol=pair_symbol,
            horizon=horizon,
            model_version_id=active_mv.id if active_mv else None,
            prediction_timestamp=datetime.now(timezone.utc),
            news_published_at=event.article.published_at,
            bullish_prob=probs["BULLISH"],
            bearish_prob=probs["BEARISH"],
            neutral_prob=probs["NEUTRAL"],
            predicted_direction=conf["predicted_direction"],
            confidence_score=conf["confidence_score"],
            confidence_tier=conf["confidence_tier"],
            expected_move_pips=expected_move,
            expected_volatility_pips=expected_vol,
            features_json=json.dumps(features),
            supporting_evidence_json=json.dumps(conf["supporting_evidence"]),
            contradictory_evidence_json=json.dumps(conf["contradictory_evidence"]),
            historical_evidence_json=json.dumps(sim_summary or {}),
            explanation=explanation,
            is_abstained=conf["is_abstained"],
            data_mode=event.article.data_mode,
        )
        db.add(pred)
        db.commit()
        db.refresh(pred)
        pred_id = pred.id

        # If historical/demo outcome is already in the database, evaluate it separately
        evaluate_prediction_outcome(db, pred)

    return {
        "prediction_id": pred_id,
        "event_id": event.id,
        "pair_symbol": pair_symbol,
        "horizon": horizon,
        "bullish_prob": probs["BULLISH"],
        "bearish_prob": probs["BEARISH"],
        "neutral_prob": probs["NEUTRAL"],
        "predicted_direction": conf["predicted_direction"],
        "confidence_score": conf["confidence_score"],
        "confidence_tier": conf["confidence_tier"],
        "is_abstained": conf["is_abstained"],
        "expected_move_pips": expected_move,
        "expected_volatility_pips": expected_vol,
        "regime": feat_bundle["regime"],
        "smc_ict": smc_info,
        "supporting_evidence": conf["supporting_evidence"],
        "contradictory_evidence": conf["contradictory_evidence"],
        "historical_comparison": sim_summary,
        "explanation": explanation,
    }


def evaluate_prediction_outcome(db: Session, pred: Prediction) -> PredictionOutcome | None:
    """Evaluate a saved prediction against actual stored post-event market prices."""
    if pred.outcome is not None:
        return pred.outcome

    reaction = get_event_reaction_window(db, pred.pair_symbol, pred.news_published_at)
    h_info = reaction["horizons"].get(pred.horizon)
    if not h_info:
        return None

    actual_dir = h_info["direction"]
    if pred.is_abstained:
        status = "INCONCLUSIVE"
        is_corr = None
        net_ret = 0.0
    elif pred.predicted_direction == actual_dir:
        status = "CORRECT"
        is_corr = True
        net_ret = abs(h_info["move_pips"]) - settings.DEFAULT_SPREAD_PIPS
    elif actual_dir == "NEUTRAL":
        status = "NEUTRAL"
        is_corr = False
        net_ret = -settings.DEFAULT_SPREAD_PIPS
    else:
        status = "INCORRECT"
        is_corr = False
        net_ret = -abs(h_info["move_pips"]) - settings.DEFAULT_SPREAD_PIPS

    outcome = PredictionOutcome(
        prediction_id=pred.id,
        entry_price=h_info["entry_price"],
        exit_price=h_info["exit_price"],
        actual_return_pips=h_info["move_pips"],
        actual_direction=actual_dir,
        max_favorable_pips=h_info["mfe_pips"],
        max_adverse_pips=h_info["mae_pips"],
        realized_volatility_pips=h_info["volatility_pips"],
        outcome_status=status,
        is_correct=is_corr,
        net_return_after_spread_pips=round(net_ret, 2),
    )
    db.add(outcome)
    db.commit()
    db.refresh(outcome)
    return outcome
