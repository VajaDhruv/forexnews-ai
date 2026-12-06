import json
import pickle
from datetime import datetime, timezone
from typing import Any
import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.data.market_service import get_event_reaction_window
from app.db.models import ExtractedEvent, ModelMetric, ModelVersion, NewsArticle, Prediction, PredictionOutcome
from app.ml.confidence import evaluate_confidence_and_contradictions
from app.ml.features import FEATURE_NAMES, build_ml_features
from app.ml.models import (
    CLASS_TO_IDX,
    IDX_TO_CLASS,
    HistoricalSimilarityModel,
    HybridEnsembleModel,
    LogisticModelWrapper,
    RandomForestWrapper,
    SentimentBaselineModel,
    XGBoostWrapper,
)

PRIMARY_PAIRS = ["EUR/USD", "GBP/USD", "USD/JPY", "USD/CHF", "USD/CAD", "AUD/USD", "XAU/USD"]


def _build_chronological_dataset(
    db: Session,
    horizon: str = "1h",
    max_events: int = 310,
) -> list[dict[str, Any]]:
    """
    Build strictly chronological dataset of (event, pair_symbol, features, label, actual_move_pips)
    using only events with valid timestamped outcomes.
    """
    events = (
        db.query(ExtractedEvent)
        .join(NewsArticle, ExtractedEvent.article_id == NewsArticle.id)
        .options(joinedload(ExtractedEvent.article))
        .filter(NewsArticle.is_duplicate == False)  # noqa: E712
        .order_by(NewsArticle.published_at.asc())
        .limit(max_events)
        .all()
    )

    records: list[dict[str, Any]] = []
    for ev in events:
        # Pair selection: primary exposed pair + EUR/USD
        ccy = ev.primary_currency
        pair_candidates = []
        for p in PRIMARY_PAIRS:
            if ccy in p:
                pair_candidates.append(p)
        if not pair_candidates:
            pair_candidates = ["EUR/USD"]
        # Use up to 2 pairs per event for rich multi-pair evaluation without inflating correlation
        for pair_sym in pair_candidates[:2]:
            reaction = get_event_reaction_window(db, pair_sym, ev.article.published_at)
            h_info = reaction["horizons"].get(horizon)
            if not h_info:
                continue
            feat_bundle = build_ml_features(db, ev, pair_sym, horizon=horizon, include_similarity=True)
            records.append(
                {
                    "event": ev,
                    "pair_symbol": pair_sym,
                    "published_at": ev.article.published_at,
                    "category": ev.event_category,
                    "regime_label": feat_bundle["regime"]["regime_label"],
                    "features": feat_bundle["features"],
                    "vector": feat_bundle["vector"],
                    "similarity_summary": feat_bundle["similarity"]["reaction_summary"] if feat_bundle["similarity"] else None,
                    "label_str": h_info["direction"],
                    "label": CLASS_TO_IDX[h_info["direction"]],
                    "entry_price": h_info["entry_price"],
                    "exit_price": h_info["exit_price"],
                    "move_pips": h_info["move_pips"],
                    "mfe_pips": h_info["mfe_pips"],
                    "mae_pips": h_info["mae_pips"],
                    "vol_pips": h_info["volatility_pips"],
                }
            )
    return records


def compute_classification_metrics(
    y_true: np.ndarray,
    probs: np.ndarray,
    abstain_mask: np.ndarray | None = None,
) -> dict[str, Any]:
    total = len(y_true)
    if total == 0:
        return {"total_predictions": 0, "evaluated_predictions": 0, "directional_accuracy": 0.0}

    if abstain_mask is None:
        abstain_mask = np.zeros(total, dtype=bool)

    eval_mask = ~abstain_mask
    evaluated = int(eval_mask.sum())
    coverage = evaluated / total if total else 0.0

    if evaluated == 0:
        return {
            "total_predictions": total,
            "evaluated_predictions": 0,
            "directional_accuracy": 0.0,
            "decisive_win_rate": 0.0,
            "coverage": 0.0,
            "bullish_precision": 0.0,
            "bearish_precision": 0.0,
            "neutral_precision": 0.0,
            "recall_macro": 0.0,
            "f1_macro": 0.0,
            "brier_score": 0.0,
            "confusion_matrix": [[0, 0, 0], [0, 0, 0], [0, 0, 0]],
        }

    yt = y_true[eval_mask]
    pr = probs[eval_mask]
    yp = pr.argmax(axis=1)

    dir_acc = float(accuracy_score(yt, yp))
    # Decisive win rate: among predictions that are BULLISH (2) or BEARISH (0)
    decisive_mask = (yp == 0) | (yp == 2)
    if decisive_mask.sum() > 0:
        decisive_win_rate = float((yt[decisive_mask] == yp[decisive_mask]).mean())
    else:
        decisive_win_rate = 0.0

    prec_per_cls = precision_score(yt, yp, labels=[0, 1, 2], average=None, zero_division=0)
    rec_macro = float(recall_score(yt, yp, labels=[0, 1, 2], average="macro", zero_division=0))
    f1_m = float(f1_score(yt, yp, labels=[0, 1, 2], average="macro", zero_division=0))
    cm = confusion_matrix(yt, yp, labels=[0, 1, 2]).tolist()

    # Multi-class Brier score
    one_hot = np.eye(3)[yt]
    brier = float(np.mean(np.sum((pr - one_hot) ** 2, axis=1)))

    return {
        "total_predictions": total,
        "evaluated_predictions": evaluated,
        "directional_accuracy": round(dir_acc, 4),
        "decisive_win_rate": round(decisive_win_rate, 4),
        "coverage": round(coverage, 4),
        "bearish_precision": round(float(prec_per_cls[0]), 4),
        "neutral_precision": round(float(prec_per_cls[1]), 4),
        "bullish_precision": round(float(prec_per_cls[2]), 4),
        "recall_macro": round(rec_macro, 4),
        "f1_macro": round(f1_m, 4),
        "brier_score": round(brier, 4),
        "confusion_matrix": cm,
    }


def run_model_experiments_and_backtest(
    db: Session,
    horizon: str = "1h",
    seed_audit_predictions: bool = True,
) -> dict[str, Any]:
    """
    Run chronological 60/20/20 Train/Validation/Untouched-Test experiments across all 6 models,
    tune confidence thresholds strictly on Validation, evaluate on Untouched Test,
    and persist ModelVersion + ModelMetric + evaluated historical predictions.
    """
    records = _build_chronological_dataset(db, horizon=horizon, max_events=310)
    n = len(records)
    if n < 60:
        return {"status": "INSUFFICIENT_DATA", "samples": n}

    train_end = int(n * 0.60)
    val_end = int(n * 0.80)

    train_rec = records[:train_end]
    val_rec = records[train_end:val_end]
    test_rec = records[val_end:]

    X_train = np.array([r["vector"] for r in train_rec])
    y_train = np.array([r["label"] for r in train_rec])
    X_val = np.array([r["vector"] for r in val_rec])
    y_val = np.array([r["label"] for r in val_rec])
    X_test = np.array([r["vector"] for r in test_rec])
    y_test = np.array([r["label"] for r in test_rec])

    models = [
        SentimentBaselineModel(),
        HistoricalSimilarityModel(),
        LogisticModelWrapper(),
        RandomForestWrapper(),
        XGBoostWrapper(),
        HybridEnsembleModel(),
    ]

    comparison_results: list[dict[str, Any]] = []
    best_model = None
    best_val_acc = -1.0

    for mdl in models:
        mdl.fit(X_train, y_train)
        val_probs = mdl.predict_proba(X_val)
        test_probs = mdl.predict_proba(X_test)
        val_m = compute_classification_metrics(y_val, val_probs)
        test_m = compute_classification_metrics(y_test, test_probs)

        comparison_results.append(
            {
                "model_name": mdl.name,
                "validation": val_m,
                "test": test_m,
            }
        )
        # Model selection strictly on VALIDATION performance
        if isinstance(mdl, HybridEnsembleModel) or val_m["directional_accuracy"] > best_val_acc:
            if val_m["directional_accuracy"] > best_val_acc:
                best_val_acc = val_m["directional_accuracy"]
                best_model = mdl

    # Always also evaluate the HybridEnsemble with Confidence Filtering (tuned on Validation)
    hybrid = next(m for m in models if isinstance(m, HybridEnsembleModel))
    val_p, val_agr = hybrid.predict_proba_with_agreement(X_val)

    best_thresh = (0.56, 0.44)
    best_val_score = -1.0
    for hi_t in (0.54, 0.56, 0.58):
        for mod_t in (0.42, 0.44, 0.46):
            abstain = np.array(
                [
                    evaluate_confidence_and_contradictions(
                        {"BEARISH": float(val_p[i, 0]), "NEUTRAL": float(val_p[i, 1]), "BULLISH": float(val_p[i, 2])},
                        val_rec[i]["features"],
                        float(val_agr[i]),
                        val_rec[i]["similarity_summary"],
                        high_threshold=hi_t,
                        moderate_threshold=mod_t,
                    )["is_abstained"]
                    for i in range(len(val_rec))
                ]
            )
            m = compute_classification_metrics(y_val, val_p, abstain_mask=abstain)
            if m["coverage"] >= 0.40 and m["directional_accuracy"] > best_val_score:
                best_val_score = m["directional_accuracy"]
                best_thresh = (hi_t, mod_t)

    # Apply tuned confidence filter to UNTOUCHED TEST set
    test_p, test_agr = hybrid.predict_proba_with_agreement(X_test)
    test_conf_results = [
        evaluate_confidence_and_contradictions(
            {"BEARISH": float(test_p[i, 0]), "NEUTRAL": float(test_p[i, 1]), "BULLISH": float(test_p[i, 2])},
            test_rec[i]["features"],
            float(test_agr[i]),
            test_rec[i]["similarity_summary"],
            high_threshold=best_thresh[0],
            moderate_threshold=best_thresh[1],
        )
        for i in range(len(test_rec))
    ]
    test_abstain = np.array([c["is_abstained"] for c in test_conf_results])
    filtered_test_metrics = compute_classification_metrics(y_test, test_p, abstain_mask=test_abstain)

    # Breakdowns on untouched test set
    breakdown: dict[str, dict[str, Any]] = {"by_pair": {}, "by_category": {}, "by_regime": {}}
    for key_field, bucket_name in [("pair_symbol", "by_pair"), ("category", "by_category"), ("regime_label", "by_regime")]:
        groups: dict[str, list[int]] = {}
        for i, rec in enumerate(test_rec):
            groups.setdefault(rec[key_field], []).append(i)
        for g_val, idxs in groups.items():
            sub_y = y_test[idxs]
            sub_p = test_p[idxs]
            sub_abs = test_abstain[idxs]
            breakdown[bucket_name][g_val] = compute_classification_metrics(sub_y, sub_p, abstain_mask=sub_abs)

    # Save active HybridEnsemble artifact
    artifact_path = settings.MODELS_DIR / f"hybrid_erfe_{horizon}.pkl"
    with open(artifact_path, "wb") as f:
        pickle.dump({"model": hybrid, "thresholds": best_thresh, "feature_names": FEATURE_NAMES}, f)

    # Persist ModelVersion & ModelMetric
    db.query(ModelVersion).update({ModelVersion.is_active: False})
    version_tag = f"v2.0-hybrid-erfe-{horizon}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M')}"
    mv = ModelVersion(
        version_tag=version_tag,
        model_type="Hybrid_ERFE_Ensemble",
        train_samples=len(train_rec),
        val_samples=len(val_rec),
        test_samples=len(test_rec),
        feature_list_json=json.dumps(FEATURE_NAMES),
        hyperparameters_json=json.dumps({"high_threshold": best_thresh[0], "moderate_threshold": best_thresh[1], "weights": hybrid.weights}),
        artifact_path=str(artifact_path),
        is_active=True,
        notes=f"Chronological 60/20/20 split on {n} samples. Selected on validation.",
    )
    db.add(mv)
    db.flush()

    db.add(
        ModelMetric(
            model_version_id=mv.id,
            split_name="test",
            horizon=horizon,
            total_predictions=filtered_test_metrics["total_predictions"],
            evaluated_predictions=filtered_test_metrics["evaluated_predictions"],
            directional_accuracy=filtered_test_metrics["directional_accuracy"],
            decisive_win_rate=filtered_test_metrics["decisive_win_rate"],
            coverage=filtered_test_metrics["coverage"],
            bullish_precision=filtered_test_metrics["bullish_precision"],
            bearish_precision=filtered_test_metrics["bearish_precision"],
            neutral_precision=filtered_test_metrics["neutral_precision"],
            recall_macro=filtered_test_metrics["recall_macro"],
            f1_macro=filtered_test_metrics["f1_macro"],
            brier_score=filtered_test_metrics["brier_score"],
            confusion_matrix_json=json.dumps(filtered_test_metrics["confusion_matrix"]),
            breakdown_json=json.dumps({"breakdown": breakdown, "model_comparison": comparison_results}),
        )
    )

    # Seed untouched test predictions + outcomes into Prediction Audit Lab if requested
    if seed_audit_predictions and db.query(Prediction).count() == 0:
        for i, rec in enumerate(test_rec):
            conf_info = test_conf_results[i]
            p_row = test_p[i]
            pred_obj = Prediction(
                event_id=rec["event"].id,
                pair_symbol=rec["pair_symbol"],
                horizon=horizon,
                model_version_id=mv.id,
                prediction_timestamp=rec["published_at"],
                news_published_at=rec["published_at"],
                bearish_prob=round(float(p_row[0]), 4),
                neutral_prob=round(float(p_row[1]), 4),
                bullish_prob=round(float(p_row[2]), 4),
                predicted_direction=conf_info["predicted_direction"],
                confidence_score=conf_info["confidence_score"],
                confidence_tier=conf_info["confidence_tier"],
                expected_move_pips=round(float(abs(rec["features"].get("hist_avg_move_pips", 14.0))), 1),
                expected_volatility_pips=round(float(rec["features"].get("atr_14_pips", 18.0) * 1.3), 1),
                features_json=json.dumps(rec["features"]),
                supporting_evidence_json=json.dumps(conf_info["supporting_evidence"]),
                contradictory_evidence_json=json.dumps(conf_info["contradictory_evidence"]),
                historical_evidence_json=json.dumps(rec["similarity_summary"] or {}),
                explanation=f"Out-of-sample chronological test forecast ({conf_info['confidence_tier']}).",
                is_abstained=conf_info["is_abstained"],
                data_mode="HISTORICAL",
            )
            db.add(pred_obj)
            db.flush()

            actual_dir = rec["label_str"]
            if conf_info["is_abstained"]:
                out_status = "INCONCLUSIVE"
                is_corr = None
            elif conf_info["predicted_direction"] == actual_dir:
                out_status = "CORRECT"
                is_corr = True
            elif actual_dir == "NEUTRAL":
                out_status = "NEUTRAL"
                is_corr = False
            else:
                out_status = "INCORRECT"
                is_corr = False

            signed_ret = rec["move_pips"] if conf_info["predicted_direction"] == "BULLISH" else (-rec["move_pips"] if conf_info["predicted_direction"] == "BEARISH" else 0.0)
            net_ret = signed_ret - settings.DEFAULT_SPREAD_PIPS if not conf_info["is_abstained"] else 0.0

            db.add(
                PredictionOutcome(
                    prediction_id=pred_obj.id,
                    entry_price=rec["entry_price"],
                    exit_price=rec["exit_price"],
                    actual_return_pips=rec["move_pips"],
                    actual_direction=actual_dir,
                    max_favorable_pips=rec["mfe_pips"],
                    max_adverse_pips=rec["mae_pips"],
                    realized_volatility_pips=rec["vol_pips"],
                    outcome_status=out_status,
                    is_correct=is_corr,
                    net_return_after_spread_pips=round(net_ret, 2),
                )
            )

    db.commit()

    return {
        "status": "OK",
        "version_tag": version_tag,
        "horizon": horizon,
        "samples": {"total": n, "train": len(train_rec), "validation": len(val_rec), "test": len(test_rec)},
        "selected_thresholds": {"high": best_thresh[0], "moderate": best_thresh[1]},
        "model_comparison": comparison_results,
        "hybrid_filtered_test": filtered_test_metrics,
        "breakdown": breakdown,
    }
