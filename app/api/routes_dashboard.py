import json
from datetime import datetime, timezone
from typing import Any
from fastapi import APIRouter, Depends
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.data.adapters import FinnhubAdapter, RSSNewsAdapter, get_all_adapter_statuses
from app.data.market_service import compute_currency_strength, compute_indicators_at
from app.db.database import get_db
from app.db.models import (
    CurrencyPair,
    ExtractedEvent,
    HistoricalPrice,
    ModelMetric,
    ModelVersion,
    NewsArticle,
    Prediction,
    PredictionOutcome,
)
from app.logging_config import get_recent_logs
from app.nlp.deduplicator import assign_cluster_and_duplicate_flag, compute_content_hash
from app.nlp.event_extractor import extract_event_intelligence

router = APIRouter(prefix="/api", tags=["Dashboard & Health"])


@router.get("/dashboard/overview")
def get_dashboard_overview(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Module 1: AI Command Center overview with genuine DB-computed metrics."""
    latest_price = db.query(HistoricalPrice).order_by(desc(HistoricalPrice.timestamp)).first()
    as_of = latest_price.timestamp if latest_price else datetime.now(timezone.utc)

    # Latest 12 news articles with extracted events
    articles = (
        db.query(NewsArticle)
        .options(joinedload(NewsArticle.extracted_event))
        .order_by(desc(NewsArticle.published_at))
        .limit(12)
        .all()
    )

    feed = []
    high_impact_alerts = []
    sentiments = []
    for a in articles:
        ev = a.extracted_event
        item = {
            "article_id": a.id,
            "event_id": ev.id if ev else None,
            "title": a.title,
            "summary": a.summary,
            "source_name": a.source_name,
            "published_at": a.published_at.isoformat(),
            "data_mode": a.data_mode,
            "is_duplicate": a.is_duplicate,
            "event_category": ev.event_category if ev else "GENERAL",
            "primary_currency": ev.primary_currency if ev else "USD",
            "impact_level": ev.impact_level if ev else "LOW",
            "sentiment_label": ev.sentiment_label if ev else "NEUTRAL",
            "sentiment_score": ev.sentiment_score if ev else 0.0,
            "monetary_policy_implication": ev.monetary_policy_implication if ev else "NEUTRAL",
        }
        feed.append(item)
        if ev:
            sentiments.append(ev.sentiment_score)
            if ev.impact_level == "HIGH":
                high_impact_alerts.append(item)

    # Market Volatility across major pairs (prefer real live/closing price from live_tick_engine)
    from app.data.live_stream import live_tick_engine
    live_snap = live_tick_engine.step_1s()
    live_map = {q["pair_symbol"]: q["price"] for q in live_snap.get("quotes", [])}

    major_pairs = ["EUR/USD", "GBP/USD", "USD/JPY", "XAU/USD"]
    volatility_cards = []
    for sym in major_pairs:
        ind = compute_indicators_at(db, sym, as_of)
        volatility_cards.append(
            {
                "pair_symbol": sym,
                "last_price": live_map.get(sym, ind["last_price"]),
                "atr_14_pips": ind["atr_14_pips"],
                "volatility_pct": ind["volatility_pct"],
                "momentum_24h": ind["momentum_24h"],
                "regime": ind["regime"]["regime_label"],
            }
        )

    # Currency Strength
    currency_strength = compute_currency_strength(db, as_of)

    # Recent Predictions
    recent_preds = (
        db.query(Prediction)
        .options(joinedload(Prediction.event).joinedload(ExtractedEvent.article), joinedload(Prediction.outcome))
        .order_by(desc(Prediction.id))
        .limit(10)
        .all()
    )
    pred_list = []
    for p in recent_preds:
        pred_list.append(
            {
                "id": p.id,
                "event_id": p.event_id,
                "headline": p.event.article.title if p.event and p.event.article else "",
                "pair_symbol": p.pair_symbol,
                "horizon": p.horizon,
                "predicted_direction": p.predicted_direction,
                "confidence_score": p.confidence_score,
                "confidence_tier": p.confidence_tier,
                "bullish_prob": p.bullish_prob,
                "bearish_prob": p.bearish_prob,
                "neutral_prob": p.neutral_prob,
                "outcome_status": p.outcome.outcome_status if p.outcome else "PENDING",
                "actual_return_pips": p.outcome.actual_return_pips if p.outcome else None,
                "data_mode": p.data_mode,
            }
        )

    # Verified AI Accuracy from actual PredictionOutcome & ModelMetric
    total_predictions = db.query(Prediction).count()
    evaluated_outcomes = (
        db.query(PredictionOutcome)
        .filter(PredictionOutcome.outcome_status.in_(["CORRECT", "INCORRECT", "NEUTRAL"]))
        .all()
    )
    eval_count = len(evaluated_outcomes)
    correct_count = sum(1 for o in evaluated_outcomes if o.is_correct is True)
    verified_accuracy = round(correct_count / eval_count, 4) if eval_count > 0 else None

    active_mv = db.query(ModelVersion).filter(ModelVersion.is_active == True).first()  # noqa: E712
    latest_metric = (
        db.query(ModelMetric)
        .filter(ModelMetric.model_version_id == active_mv.id)
        .order_by(desc(ModelMetric.id))
        .first()
        if active_mv
        else None
    )

    avg_sent = round(sum(sentiments) / len(sentiments), 3) if sentiments else 0.0

    return {
        "system_status": "OPERATIONAL",
        "app_mode": settings.APP_MODE,
        "last_sync_at": as_of.isoformat(),
        "kpis": {
            "ai_accuracy": verified_accuracy,
            "evaluated_predictions": eval_count,
            "total_predictions": total_predictions,
            "coverage": round(eval_count / total_predictions, 4) if total_predictions else 0.0,
            "avg_news_sentiment": avg_sent,
            "active_model_version": active_mv.version_tag if active_mv else "Untrained",
            "test_brier_score": latest_metric.brier_score if latest_metric else None,
        },
        "market_feed": feed,
        "high_impact_alerts": high_impact_alerts[:5],
        "volatility_cards": volatility_cards,
        "currency_strength": currency_strength,
        "recent_predictions": pred_list,
    }


@router.get("/health/system")
def get_system_health(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Module 10: Data and Model Health."""
    article_count = db.query(NewsArticle).count()
    price_count = db.query(HistoricalPrice).count()
    pair_count = db.query(CurrencyPair).count()
    latest_art = db.query(NewsArticle).order_by(desc(NewsArticle.published_at)).first()
    latest_price = db.query(HistoricalPrice).order_by(desc(HistoricalPrice.timestamp)).first()
    active_mv = db.query(ModelVersion).filter(ModelVersion.is_active == True).first()  # noqa: E712

    return {
        "app_mode": settings.APP_MODE,
        "database": {
            "status": "CONNECTED",
            "engine": "SQLite (WAL)" if settings.DATABASE_URL.startswith("sqlite") else "PostgreSQL",
            "articles": article_count,
            "price_bars": price_count,
            "currency_pairs": pair_count,
        },
        "data_freshness": {
            "latest_news_at": latest_art.published_at.isoformat() if latest_art else None,
            "latest_price_at": latest_price.timestamp.isoformat() if latest_price else None,
        },
        "adapters": get_all_adapter_statuses(),
        "model": {
            "status": "READY" if active_mv else "NOT_TRAINED",
            "version_tag": active_mv.version_tag if active_mv else None,
            "model_type": active_mv.model_type if active_mv else None,
            "trained_at": active_mv.trained_at.isoformat() if active_mv else None,
            "train_samples": active_mv.train_samples if active_mv else 0,
            "val_samples": active_mv.val_samples if active_mv else 0,
            "test_samples": active_mv.test_samples if active_mv else 0,
        },
        "recent_logs": get_recent_logs(limit=30),
    }


@router.post("/health/sync-live")
def trigger_live_sync(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Attempt live news ingestion from configured adapters without crashing if offline."""
    items = FinnhubAdapter().fetch_forex_news(limit=10) + RSSNewsAdapter().fetch_rss_news(limit_per_feed=5)
    inserted = 0
    recent = [(a.id, a.title, a.cluster_id) for a in db.query(NewsArticle).order_by(desc(NewsArticle.id)).limit(40).all()]
    for item in items:
        c_hash = compute_content_hash(item["title"], item["published_at"])
        if db.query(NewsArticle).filter(NewsArticle.content_hash == c_hash).first():
            continue
        cluster_id, is_dup = assign_cluster_and_duplicate_flag(item["title"], recent)
        art = NewsArticle(
            external_id=item.get("external_id"),
            content_hash=c_hash,
            cluster_id=cluster_id,
            title=item["title"],
            summary=item.get("summary", ""),
            url=item.get("url", ""),
            source_name=item.get("source_name", "Live Feed"),
            published_at=item["published_at"],
            data_mode="LIVE",
            is_duplicate=is_dup,
            is_demo=False,
        )
        db.add(art)
        db.flush()
        intel = extract_event_intelligence(art.title, art.summary)
        db.add(
            ExtractedEvent(
                article_id=art.id,
                event_category=intel["event_category"],
                country=intel["country"],
                primary_currency=intel["primary_currency"],
                affected_currencies_json=json.dumps(intel["affected_currencies"]),
                economic_indicator=intel["economic_indicator"],
                central_bank=intel["central_bank"],
                geopolitical_relevance=intel["geopolitical_relevance"],
                monetary_policy_implication=intel["monetary_policy_implication"],
                sentiment_label=intel["sentiment_label"],
                sentiment_score=intel["sentiment_score"],
                surprise_magnitude=intel["surprise_magnitude"],
                impact_level=intel["impact_level"],
                market_significance=intel["market_significance"],
            )
        )
        inserted += 1
    db.commit()
    return {"synced": inserted, "fetched": len(items), "app_mode": settings.APP_MODE}
