import json
from datetime import datetime, timezone
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.api.schemas import ExplainerRequest, IngestNewsRequest
from app.data.upcoming_news import get_upcoming_economic_events
from app.db.database import get_db
from app.db.models import ExtractedEvent, NewsArticle
from app.nlp.deduplicator import assign_cluster_and_duplicate_flag, compute_content_hash
from app.nlp.event_extractor import extract_event_intelligence
from app.nlp.explainer import answer_explainer_question

router = APIRouter(prefix="/api", tags=["Global News Intelligence & Explainer"])


@router.get("/news/upcoming")
def list_upcoming_news() -> dict[str, Any]:
    """Return upcoming high/medium-impact economic releases in IST."""
    items = get_upcoming_economic_events()
    return {"count": len(items), "items": items}


@router.get("/news")
def list_news(
    q: str | None = Query(default=None),
    currency: str | None = Query(default=None),
    country: str | None = Query(default=None),
    category: str | None = Query(default=None),
    impact: str | None = Query(default=None),
    include_duplicates: bool = Query(default=False),
    limit: int = Query(default=40, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Module 2: Global News Intelligence with real search and multi-dimensional filters."""
    query = (
        db.query(NewsArticle)
        .join(ExtractedEvent, NewsArticle.id == ExtractedEvent.article_id)
        .options(joinedload(NewsArticle.extracted_event))
    )
    if not include_duplicates:
        query = query.filter(NewsArticle.is_duplicate == False)  # noqa: E712
    if q:
        like_q = f"%{q.strip()}%"
        query = query.filter((NewsArticle.title.ilike(like_q)) | (NewsArticle.summary.ilike(like_q)))
    if currency and currency != "ALL":
        query = query.filter(ExtractedEvent.primary_currency == currency)
    if country and country != "ALL":
        query = query.filter(ExtractedEvent.country == country)
    if category and category != "ALL":
        query = query.filter(ExtractedEvent.event_category == category)
    if impact and impact != "ALL":
        query = query.filter(ExtractedEvent.impact_level == impact)

    rows = query.order_by(desc(NewsArticle.published_at)).limit(limit).all()
    items = []
    for a in rows:
        ev = a.extracted_event
        items.append(
            {
                "article_id": a.id,
                "event_id": ev.id,
                "cluster_id": a.cluster_id,
                "title": a.title,
                "summary": a.summary,
                "source_name": a.source_name,
                "published_at": a.published_at.isoformat(),
                "data_mode": a.data_mode,
                "is_duplicate": a.is_duplicate,
                "is_demo": a.is_demo,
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
                "market_significance": ev.market_significance,
            }
        )
    return {"count": len(items), "items": items}


@router.get("/news/{article_id}")
def get_news_detail(article_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    a = (
        db.query(NewsArticle)
        .options(joinedload(NewsArticle.extracted_event))
        .filter(NewsArticle.id == article_id)
        .first()
    )
    if not a or not a.extracted_event:
        raise HTTPException(status_code=404, detail="Article not found")
    ev = a.extracted_event
    return {
        "article_id": a.id,
        "event_id": ev.id,
        "cluster_id": a.cluster_id,
        "title": a.title,
        "summary": a.summary,
        "body": a.body,
        "source_name": a.source_name,
        "published_at": a.published_at.isoformat(),
        "data_mode": a.data_mode,
        "is_demo": a.is_demo,
        "extraction": {
            "event_category": ev.event_category,
            "country": ev.country,
            "primary_currency": ev.primary_currency,
            "affected_currencies": json.loads(ev.affected_currencies_json),
            "economic_indicator": ev.economic_indicator,
            "central_bank": ev.central_bank,
            "geopolitical_relevance": ev.geopolitical_relevance,
            "monetary_policy_implication": ev.monetary_policy_implication,
            "sentiment_label": ev.sentiment_label,
            "sentiment_score": ev.sentiment_score,
            "surprise_magnitude": ev.surprise_magnitude,
            "impact_level": ev.impact_level,
            "market_significance": ev.market_significance,
        },
    }


@router.post("/news/ingest")
def ingest_news_headline(payload: IngestNewsRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Ingest a new financial headline, deduplicate, cluster, and extract event intelligence."""
    now = datetime.now(timezone.utc)
    c_hash = compute_content_hash(payload.title, now)
    existing = db.query(NewsArticle).filter(NewsArticle.content_hash == c_hash).first()
    if existing and existing.extracted_event:
        return {"status": "DUPLICATE_EXISTING", "article_id": existing.id, "event_id": existing.extracted_event.id}

    recent = [(a.id, a.title, a.cluster_id) for a in db.query(NewsArticle).order_by(desc(NewsArticle.id)).limit(40).all()]
    cluster_id, is_dup = assign_cluster_and_duplicate_flag(payload.title, recent)

    art = NewsArticle(
        content_hash=c_hash,
        cluster_id=cluster_id,
        title=payload.title.strip(),
        summary=payload.summary.strip() or payload.title.strip(),
        body=payload.summary.strip() or payload.title.strip(),
        source_name=payload.source_name,
        published_at=now,
        data_mode=payload.data_mode,
        is_duplicate=is_dup,
        is_demo=payload.data_mode == "DEMO",
    )
    db.add(art)
    db.flush()

    intel = extract_event_intelligence(art.title, art.summary)
    ev = ExtractedEvent(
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
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return {"status": "CREATED", "article_id": art.id, "event_id": ev.id, "extraction": intel}


@router.post("/explainer/ask")
def ask_ai_explainer(payload: ExplainerRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Module 8: AI News Explainer grounded strictly in stored evidence."""
    return answer_explainer_question(db, payload.question, event_id=payload.event_id, pair_symbol=payload.pair_symbol)
