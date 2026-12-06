import json
from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.api.schemas import AlertRuleCreateRequest, SaveEventRequest, WatchlistCreateRequest
from app.db.database import get_db
from app.db.models import AlertRule, ExtractedEvent, NewsArticle, SavedEvent, Watchlist

router = APIRouter(prefix="/api", tags=["Watchlist, Alerts & Professor Demo"])


@router.get("/watchlist")
def get_watchlist_data(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Module 9: Watchlists, Saved Events & Alert Rules."""
    watchlists = [
        {
            "id": w.id,
            "name": w.name,
            "pairs": json.loads(w.pairs_json),
            "currencies": json.loads(w.currencies_json),
            "created_at": w.created_at.isoformat(),
        }
        for w in db.query(Watchlist).order_by(desc(Watchlist.id)).all()
    ]
    saved = []
    for s in db.query(SavedEvent).order_by(desc(SavedEvent.id)).all():
        art = db.query(NewsArticle).filter(NewsArticle.id == s.article_id).first()
        saved.append(
            {
                "id": s.id,
                "article_id": s.article_id,
                "title": art.title if art else "",
                "notes": s.notes,
                "saved_at": s.saved_at.isoformat(),
            }
        )
    alerts = [
        {
            "id": a.id,
            "name": a.name,
            "pair_symbol": a.pair_symbol,
            "currency": a.currency,
            "min_impact": a.min_impact,
            "min_confidence": a.min_confidence,
            "is_active": a.is_active,
            "created_at": a.created_at.isoformat(),
        }
        for a in db.query(AlertRule).order_by(desc(AlertRule.id)).all()
    ]
    return {"watchlists": watchlists, "saved_events": saved, "alerts": alerts}


@router.post("/watchlist")
def create_watchlist(payload: WatchlistCreateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    w = Watchlist(
        name=payload.name,
        pairs_json=json.dumps(payload.pairs),
        currencies_json=json.dumps(payload.currencies),
    )
    db.add(w)
    db.commit()
    db.refresh(w)
    return {"id": w.id, "name": w.name}


@router.post("/watchlist/save-event")
def save_event(payload: SaveEventRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    existing = db.query(SavedEvent).filter(SavedEvent.article_id == payload.article_id).first()
    if existing:
        existing.notes = payload.notes
        db.commit()
        return {"id": existing.id, "status": "UPDATED"}
    s = SavedEvent(article_id=payload.article_id, notes=payload.notes)
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"id": s.id, "status": "SAVED"}


@router.post("/alerts")
def create_alert_rule(payload: AlertRuleCreateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    rule = AlertRule(
        name=payload.name,
        pair_symbol=payload.pair_symbol,
        currency=payload.currency,
        min_impact=payload.min_impact,
        min_confidence=payload.min_confidence,
        is_active=True,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return {"id": rule.id, "name": rule.name}


@router.delete("/alerts/{alert_id}")
def delete_alert_rule(alert_id: int, db: Session = Depends(get_db)) -> dict[str, str]:
    rule = db.query(AlertRule).filter(AlertRule.id == alert_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    db.delete(rule)
    db.commit()
    return {"status": "DELETED"}


@router.get("/demo/professor-scenario")
def get_professor_demo_scenario(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return the prepared Professor Demo Mode headline & guided 13-step walkthrough."""
    demo_art = (
        db.query(NewsArticle)
        .options(joinedload(NewsArticle.extracted_event))
        .filter(NewsArticle.is_demo == True)  # noqa: E712
        .order_by(desc(NewsArticle.published_at))
        .first()
    )
    if not demo_art or not demo_art.extracted_event:
        demo_art = (
            db.query(NewsArticle)
            .options(joinedload(NewsArticle.extracted_event))
            .order_by(desc(NewsArticle.published_at))
            .first()
        )
    if not demo_art or not demo_art.extracted_event:
        raise HTTPException(status_code=404, detail="No demo event available")

    return {
        "article_id": demo_art.id,
        "event_id": demo_art.extracted_event.id,
        "headline": demo_art.title,
        "pair_symbol": "EUR/USD",
        "data_mode": demo_art.data_mode,
        "steps": [
            {"step": 1, "module": "command-center", "title": "AI Command Center Overview", "note": "Review live/demo market overview, currency strength, volatility, and verified AI accuracy."},
            {"step": 2, "module": "news-intelligence", "title": "Select Prepared Financial Headline", "note": f"Inspect '{demo_art.title}' and its NLP event extraction."},
            {"step": 3, "module": "erfe-lab", "title": "Generate Event Reaction Fingerprint", "note": "Compute the structured feature vector & semantic fingerprint and match 7 prior historical events."},
            {"step": 4, "module": "cross-currency", "title": "Explore Cross-Currency Impact Network", "note": "Distinguish direct USD causal exposure from indirect correlation spillovers."},
            {"step": 5, "module": "prediction-studio", "title": "Generate Multi-Horizon Predictions", "note": "View 5m/15m/1h/4h/24h probabilities, confidence tier, and contradictory evidence."},
            {"step": 6, "module": "reaction-replay", "title": "Inspect Market Reaction Replay", "note": "Observe pre-event vs post-event price movement, MFE/MAE, and volatility shift."},
            {"step": 7, "module": "audit-lab", "title": "Verify Historical Accountability", "note": "Inspect out-of-sample directional accuracy, decisive win rate, coverage, and model comparison."},
        ],
    }
