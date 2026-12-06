import json
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.db.database import get_db
from app.db.models import ExtractedEvent
from app.erfe.cross_currency import build_cross_currency_network
from app.erfe.fingerprint import fingerprint_to_dict, generate_event_fingerprint
from app.erfe.similarity import find_similar_historical_events

router = APIRouter(prefix="/api", tags=["ERFE & Cross-Currency Network"])


@router.post("/erfe/fingerprint/{event_id}")
def generate_erfe_fingerprint_and_matches(
    event_id: int,
    pair_symbol: str = Query(default="EUR/USD"),
    horizon: str = Query(default="1h"),
    top_k: int = Query(default=7, ge=1, le=15),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Module 3: Event Reaction DNA Lab — Generate Event Fingerprint & Historical Matches."""
    ev = (
        db.query(ExtractedEvent)
        .options(joinedload(ExtractedEvent.article), joinedload(ExtractedEvent.fingerprint))
        .filter(ExtractedEvent.id == event_id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found")

    fp = generate_event_fingerprint(db, ev, pair_symbol=pair_symbol, force_refresh=True)
    sim = find_similar_historical_events(db, ev, pair_symbol=pair_symbol, top_k=top_k, horizon=horizon, persist_matches=True)

    return {
        "event": {
            "event_id": ev.id,
            "article_id": ev.article_id,
            "headline": ev.article.title,
            "summary": ev.article.summary,
            "published_at": ev.article.published_at.isoformat(),
            "event_category": ev.event_category,
            "country": ev.country,
            "primary_currency": ev.primary_currency,
            "affected_currencies": json.loads(ev.affected_currencies_json),
            "economic_indicator": ev.economic_indicator,
            "central_bank": ev.central_bank,
            "monetary_policy_implication": ev.monetary_policy_implication,
            "sentiment_label": ev.sentiment_label,
            "sentiment_score": ev.sentiment_score,
            "surprise_magnitude": ev.surprise_magnitude,
            "impact_level": ev.impact_level,
            "data_mode": ev.article.data_mode,
        },
        "fingerprint": fingerprint_to_dict(fp),
        "historical_analysis": sim,
    }


@router.get("/network/cross-currency")
def get_cross_currency_network(
    event_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Module 4: Cross-Currency Impact Network."""
    ev = None
    if event_id:
        ev = (
            db.query(ExtractedEvent)
            .options(joinedload(ExtractedEvent.article))
            .filter(ExtractedEvent.id == event_id)
            .first()
        )
    else:
        ev = (
            db.query(ExtractedEvent)
            .options(joinedload(ExtractedEvent.article))
            .order_by(ExtractedEvent.id.desc())
            .first()
        )
    return build_cross_currency_network(db, ev)
