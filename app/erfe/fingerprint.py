import json
import re
from typing import Any
from sqlalchemy.orm import Session

from app.data.market_service import compute_indicators_at
from app.db.models import EventFingerprint, ExtractedEvent, NewsArticle

CATEGORIES = [
    "INFLATION",
    "INTEREST_RATE",
    "EMPLOYMENT",
    "GDP_GROWTH",
    "CENTRAL_BANK_SPEECH",
    "TRADE_BALANCE",
    "GEOPOLITICAL",
    "MANUFACTURING_PMI",
    "RETAIL_SALES",
    "FINANCIAL_STABILITY",
]

CURRENCIES = ["USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"]


def build_feature_vector(event: ExtractedEvent, regime_label: str) -> list[float]:
    """Construct a normalized numerical fingerprint vector for structured similarity."""
    vec: list[float] = [
        float(event.sentiment_score),
        max(-1.0, min(1.0, float(event.surprise_magnitude) / 3.0)),
        float(event.market_significance),
        float(event.geopolitical_relevance),
        1.0 if event.monetary_policy_implication == "HAWKISH" else 0.0,
        1.0 if event.monetary_policy_implication == "DOVISH" else 0.0,
        1.0 if "HIGH_VOL" in regime_label else 0.0,
        1.0 if "TRENDING" in regime_label else 0.0,
    ]
    for cat in CATEGORIES:
        vec.append(1.0 if event.event_category == cat else 0.0)
    for ccy in CURRENCIES:
        vec.append(1.0 if event.primary_currency == ccy else 0.0)
    return [round(v, 4) for v in vec]


def extract_keywords(text: str, limit: int = 8) -> list[str]:
    stop = {
        "the", "and", "for", "with", "that", "this", "from", "into", "amid",
        "after", "above", "below", "update", "market", "markets", "expectations",
    }
    words = re.findall(r"[a-z]{3,}", text.lower())
    seen: list[str] = []
    for w in words:
        if w not in stop and w not in seen:
            seen.append(w)
        if len(seen) >= limit:
            break
    return seen


def generate_event_fingerprint(
    db: Session,
    event: ExtractedEvent,
    pair_symbol: str = "EUR/USD",
    force_refresh: bool = False,
) -> EventFingerprint:
    """Step 2 of ERFE: Generate & persist structured + semantic Event Reaction Fingerprint."""
    existing_fp = db.query(EventFingerprint).filter(EventFingerprint.event_id == event.id).first()
    if existing_fp and not force_refresh:
        return existing_fp

    article: NewsArticle = event.article
    ind = compute_indicators_at(db, pair_symbol, article.published_at)
    regime_label = ind["regime"]["regime_label"]

    vec = build_feature_vector(event, regime_label)
    semantic_text = (
        f"{article.title}. {article.summary} "
        f"Category: {event.event_category}. Currency: {event.primary_currency}. "
        f"Indicator: {event.economic_indicator}. Policy: {event.monetary_policy_implication}."
    )
    keywords = extract_keywords(f"{article.title} {article.summary}")

    if existing_fp:
        fp = existing_fp
        fp.vector_json = json.dumps(vec)
        fp.semantic_text = semantic_text
        fp.keywords_json = json.dumps(keywords)
        fp.regime_tag = regime_label
    else:
        fp = EventFingerprint(
            event_id=event.id,
            vector_json=json.dumps(vec),
            semantic_text=semantic_text,
            keywords_json=json.dumps(keywords),
            regime_tag=regime_label,
        )
        db.add(fp)

    db.commit()
    db.refresh(fp)
    return fp


def fingerprint_to_dict(fp: EventFingerprint) -> dict[str, Any]:
    return {
        "event_id": fp.event_id,
        "vector": json.loads(fp.vector_json),
        "semantic_text": fp.semantic_text,
        "keywords": json.loads(fp.keywords_json),
        "regime_tag": fp.regime_tag,
        "created_at": fp.created_at.isoformat() if fp.created_at else None,
    }
