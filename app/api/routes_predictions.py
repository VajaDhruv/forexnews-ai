import json
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.api.schemas import MultiHorizonPredictRequest, PredictRequest
from app.data.market_service import get_bars_until, get_event_reaction_window, get_pip_size
from app.db.database import get_db
from app.db.models import (
    ExtractedEvent,
    ModelMetric,
    ModelVersion,
    Prediction,
    PredictionOutcome,
)
from app.ml.backtest import compute_classification_metrics, run_model_experiments_and_backtest
from app.ml.pipeline import generate_and_save_prediction
from app.ml.smc_ict import analyze_smc_ict, compute_trade_setup, fetch_live_ohlcv_bars
import numpy as np

router = APIRouter(prefix="/api", tags=["Predictions, Replay & Audit Lab"])


@router.get("/smc/{pair_symbol:path}")
def get_smc_ict_analysis(pair_symbol: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return real-time SMC/ICT levels (Support, Resistance, FVG, Order Blocks, BOS) for any pair."""
    from datetime import datetime, timezone
    bars = fetch_live_ohlcv_bars(pair_symbol, interval="1h", outputsize=80)
    if bars is None or bars.empty:
        bars = get_bars_until(db, pair_symbol, datetime.now(timezone.utc), timeframe="1h", limit=80)
    return {"pair_symbol": pair_symbol, **analyze_smc_ict(bars, pip_size=get_pip_size(pair_symbol))}


@router.get("/chart/candles/{pair_symbol:path}")
def get_live_candlestick_chart(
    pair_symbol: str,
    interval: str = Query(default="1h"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return OHLC candles (1m..1M), SMC/ICT levels, Long/Short SL/Target setup, and verified model win rate."""
    from datetime import datetime, timezone
    from app.data.live_stream import get_forex_market_status, live_tick_engine

    mkt = get_forex_market_status()
    bars = fetch_live_ohlcv_bars(pair_symbol, interval=interval, outputsize=60)
    source = "LIVE_MARKET_CANDLES"
    if bars is None or bars.empty:
        bars = get_bars_until(db, pair_symbol, datetime.now(timezone.utc), timeframe="1h", limit=60)
        source = "ANCHORED_TO_LIVE_PRICE"
        # Anchor fallback candles to current live/closing price so chart never shows stale 2313
        snap = live_tick_engine.step_1s()
        live_q = next((q for q in snap.get("quotes", []) if q["pair_symbol"] == pair_symbol), None)
        if live_q and bars is not None and not bars.empty:
            last_c = float(bars["close"].iloc[-1])
            if last_c > 0:
                ratio = float(live_q["price"]) / last_c
                for col in ("open", "high", "low", "close"):
                    bars[col] = bars[col].astype(float) * ratio

    pip = get_pip_size(pair_symbol)
    smc = analyze_smc_ict(bars, pip_size=pip)
    setup = compute_trade_setup(bars, smc, pip_size=pip)

    active_mv = db.query(ModelVersion).filter(ModelVersion.is_active == True).first()  # noqa: E712
    latest_m = (
        db.query(ModelMetric)
        .filter(ModelMetric.model_version_id == active_mv.id)
        .order_by(desc(ModelMetric.id))
        .first()
        if active_mv
        else None
    )

    candles = []
    if bars is not None and not bars.empty:
        for _, row in bars.tail(60).iterrows():
            candles.append(
                {
                    "time": str(row.get("datetime", row.get("timestamp", ""))),
                    "open": round(float(row["open"]), 5),
                    "high": round(float(row["high"]), 5),
                    "low": round(float(row["low"]), 5),
                    "close": round(float(row["close"]), 5),
                }
            )

    return {
        "pair_symbol": pair_symbol,
        "interval": interval,
        "source": source,
        "market_status": mkt,
        "candles": candles,
        "smc_ict": smc,
        "trade_setup": setup,
        "verified_win_rate": latest_m.decisive_win_rate if latest_m else None,
        "verified_accuracy": latest_m.directional_accuracy if latest_m else None,
    }


@router.post("/predictions/generate")
def generate_prediction(payload: PredictRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Module 5: AI Prediction Studio — Single pair & horizon prediction."""
    ev = (
        db.query(ExtractedEvent)
        .options(joinedload(ExtractedEvent.article))
        .filter(ExtractedEvent.id == payload.event_id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found")
    return generate_and_save_prediction(
        db, ev, pair_symbol=payload.pair_symbol, horizon=payload.horizon, save_to_db=payload.save_to_db
    )


@router.post("/predictions/multi-horizon")
def generate_multi_horizon_predictions(
    payload: MultiHorizonPredictRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Reaction Timeline AI: Generate separate probabilistic forecasts across 5m, 15m, 1h, 4h, 24h."""
    ev = (
        db.query(ExtractedEvent)
        .options(joinedload(ExtractedEvent.article))
        .filter(ExtractedEvent.id == payload.event_id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found")

    timeline = []
    for h in payload.horizons:
        res = generate_and_save_prediction(db, ev, pair_symbol=payload.pair_symbol, horizon=h, save_to_db=False)
        timeline.append(res)
    return {"event_id": ev.id, "pair_symbol": payload.pair_symbol, "timeline": timeline}


@router.get("/replay/{event_id}")
def get_market_reaction_replay(
    event_id: int,
    pair_symbol: str = Query(default="EUR/USD"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Module 6: Market Reaction Replay — Pre/post-event price reaction from actual stored bars."""
    ev = (
        db.query(ExtractedEvent)
        .options(joinedload(ExtractedEvent.article))
        .filter(ExtractedEvent.id == event_id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found")

    window = get_event_reaction_window(db, pair_symbol, ev.article.published_at)
    return {
        "event_id": ev.id,
        "headline": ev.article.title,
        "event_category": ev.event_category,
        "primary_currency": ev.primary_currency,
        "data_mode": ev.article.data_mode,
        "replay": window,
    }


@router.get("/audit/predictions")
def get_prediction_audit(
    pair_symbol: str | None = Query(default=None),
    horizon: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Module 7: Prediction Audit Lab — Complete accountability & performance metrics."""
    q = (
        db.query(Prediction)
        .options(joinedload(Prediction.event).joinedload(ExtractedEvent.article), joinedload(Prediction.outcome))
    )
    if pair_symbol and pair_symbol != "ALL":
        q = q.filter(Prediction.pair_symbol == pair_symbol)
    if horizon and horizon != "ALL":
        q = q.filter(Prediction.horizon == horizon)

    preds = q.order_by(desc(Prediction.id)).limit(limit).all()

    records = []
    cls_map = {"BEARISH": 0, "NEUTRAL": 1, "BULLISH": 2}
    y_true_list = []
    probs_list = []
    abstain_list = []

    correct_cnt = incorrect_cnt = neutral_cnt = inconclusive_cnt = 0

    for p in preds:
        out = p.outcome
        out_status = out.outcome_status if out else "PENDING"
        if status and status != "ALL" and out_status != status:
            continue

        if out_status == "CORRECT":
            correct_cnt += 1
        elif out_status == "INCORRECT":
            incorrect_cnt += 1
        elif out_status == "NEUTRAL":
            neutral_cnt += 1
        else:
            inconclusive_cnt += 1

        if out and out.actual_direction in cls_map:
            y_true_list.append(cls_map[out.actual_direction])
            probs_list.append([p.bearish_prob, p.neutral_prob, p.bullish_prob])
            abstain_list.append(bool(p.is_abstained))

        records.append(
            {
                "id": p.id,
                "event_id": p.event_id,
                "headline": p.event.article.title if p.event and p.event.article else "",
                "event_category": p.event.event_category if p.event else "",
                "pair_symbol": p.pair_symbol,
                "horizon": p.horizon,
                "predicted_direction": p.predicted_direction,
                "confidence_score": p.confidence_score,
                "confidence_tier": p.confidence_tier,
                "bullish_prob": p.bullish_prob,
                "bearish_prob": p.bearish_prob,
                "neutral_prob": p.neutral_prob,
                "is_abstained": p.is_abstained,
                "outcome_status": out_status,
                "actual_direction": out.actual_direction if out else None,
                "actual_return_pips": out.actual_return_pips if out else None,
                "net_return_after_spread_pips": out.net_return_after_spread_pips if out else None,
                "prediction_timestamp": p.prediction_timestamp.isoformat(),
                "data_mode": p.data_mode,
            }
        )

    if len(y_true_list) >= 5:
        metrics = compute_classification_metrics(
            np.array(y_true_list),
            np.array(probs_list),
            abstain_mask=np.array(abstain_list),
        )
        metrics["status"] = "OK"
    else:
        metrics = {
            "status": "INSUFFICIENT VALIDATION DATA",
            "total_predictions": len(records),
            "evaluated_predictions": len(y_true_list),
        }

    # Fetch stored model comparison & breakdowns from active ModelMetric
    active_mv = db.query(ModelVersion).filter(ModelVersion.is_active == True).first()  # noqa: E712
    stored_metric = (
        db.query(ModelMetric)
        .filter(ModelMetric.model_version_id == active_mv.id)
        .order_by(desc(ModelMetric.id))
        .first()
        if active_mv
        else None
    )
    extra = json.loads(stored_metric.breakdown_json) if stored_metric and stored_metric.breakdown_json else {}

    return {
        "counts": {
            "total": len(records),
            "correct": correct_cnt,
            "incorrect": incorrect_cnt,
            "neutral": neutral_cnt,
            "inconclusive_or_pending": inconclusive_cnt,
        },
        "live_audit_metrics": metrics,
        "model_version": active_mv.version_tag if active_mv else None,
        "model_comparison": extra.get("model_comparison", []),
        "breakdown": extra.get("breakdown", {}),
        "records": records,
    }


@router.post("/models/run-experiments")
def trigger_model_experiments(
    horizon: str = Query(default="1h"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run full chronological Train/Validation/Untouched-Test experiments across all 6 models."""
    return run_model_experiments_and_backtest(db, horizon=horizon, seed_audit_predictions=False)
