import json
from typing import Any
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session, joinedload

from app.data.market_service import compute_indicators_at, get_event_reaction_window
from app.db.models import ExtractedEvent, HistoricalEventMatch, NewsArticle
from app.erfe.fingerprint import generate_event_fingerprint


def _cosine(a: list[float], b: list[float]) -> float:
    va = np.array(a, dtype=float)
    vb = np.array(b, dtype=float)
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    if denom == 0:
        return 0.0
    return float(np.dot(va, vb) / denom)


def find_similar_historical_events(
    db: Session,
    query_event: ExtractedEvent,
    pair_symbol: str = "EUR/USD",
    top_k: int = 7,
    horizon: str = "1h",
    persist_matches: bool = True,
) -> dict[str, Any]:
    """
    Steps 3 & 4 of ERFE:
    Search strictly PRIOR historical events (published_at < query_event.article.published_at)
    using semantic TF-IDF similarity, structured fingerprint similarity, category/currency/regime matching.
    """
    query_article = query_event.article
    query_fp = generate_event_fingerprint(db, query_event, pair_symbol=pair_symbol)
    query_vec = json.loads(query_fp.vector_json)
    query_regime = query_fp.regime_tag

    # Strictly prior events to prevent any look-ahead leakage
    candidates = (
        db.query(ExtractedEvent)
        .join(NewsArticle, ExtractedEvent.article_id == NewsArticle.id)
        .options(joinedload(ExtractedEvent.article), joinedload(ExtractedEvent.fingerprint))
        .filter(
            NewsArticle.published_at < query_article.published_at,
            ExtractedEvent.id != query_event.id,
        )
        .order_by(NewsArticle.published_at.desc())
        .limit(80)
        .all()
    )

    if not candidates:
        return {
            "query_event_id": query_event.id,
            "pair_symbol": pair_symbol,
            "horizon": horizon,
            "matches": [],
            "reaction_summary": {
                "total_matches": 0,
                "bullish_count": 0,
                "bearish_count": 0,
                "neutral_count": 0,
                "avg_move_pips": 0.0,
                "avg_volatility_pips": 0.0,
                "regime_match_count": 0,
                "narrative": "INSUFFICIENT HISTORICAL DATA — No prior comparable events found.",
            },
        }

    # Ensure fingerprints exist for candidates & compute TF-IDF semantic similarity
    texts = [query_fp.semantic_text]
    cand_vecs: list[list[float]] = []
    cand_regimes: list[str] = []

    for c in candidates:
        fp = c.fingerprint
        if fp is None:
            fp = generate_event_fingerprint(db, c, pair_symbol=pair_symbol)
        texts.append(fp.semantic_text)
        cand_vecs.append(json.loads(fp.vector_json))
        cand_regimes.append(fp.regime_tag)

    vectorizer = TfidfVectorizer(stop_words="english", max_features=600)
    tfidf_matrix = vectorizer.fit_transform(texts)
    sem_sims = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:])[0]

    scored: list[tuple[float, dict[str, Any]]] = []
    for idx, c in enumerate(candidates):
        sem_sim = float(sem_sims[idx])
        vec_sim = max(0.0, _cosine(query_vec, cand_vecs[idx]))
        cat_match = c.event_category == query_event.event_category
        ccy_match = c.primary_currency == query_event.primary_currency
        regime_match = cand_regimes[idx].split("_")[0] == query_regime.split("_")[0]

        composite = (
            0.38 * sem_sim
            + 0.30 * vec_sim
            + 0.14 * (1.0 if cat_match else 0.0)
            + 0.12 * (1.0 if ccy_match else 0.0)
            + 0.06 * (1.0 if regime_match else 0.0)
        )
        scored.append(
            (
                composite,
                {
                    "event": c,
                    "sem_sim": sem_sim,
                    "vec_sim": vec_sim,
                    "cat_match": cat_match,
                    "ccy_match": ccy_match,
                    "regime_match": regime_match,
                    "regime_tag": cand_regimes[idx],
                },
            )
        )

    scored.sort(key=lambda x: x[0], reverse=True)
    top_items = scored[:top_k]

    # Expected direction of query event for support/contradiction tagging
    query_expected_sign = 1 if query_event.sentiment_score >= 0 else -1
    if pair_symbol.endswith(f"/{query_event.primary_currency}"):
        query_expected_sign *= -1

    matches_out: list[dict[str, Any]] = []
    bull_cnt = bear_cnt = neut_cnt = regime_matches = 0
    moves: list[float] = []
    vols: list[float] = []

    if persist_matches:
        db.query(HistoricalEventMatch).filter(HistoricalEventMatch.query_event_id == query_event.id).delete()

    for sim_score, info in top_items:
        ev: ExtractedEvent = info["event"]
        art = ev.article
        reaction = get_event_reaction_window(db, pair_symbol, art.published_at)
        h_data = reaction["horizons"].get(horizon) or reaction["horizons"].get("1h")

        move_pips = h_data["move_pips"] if h_data else 0.0
        vol_pips = h_data["volatility_pips"] if h_data else 0.0
        direction = h_data["direction"] if h_data else "NEUTRAL"

        if direction == "BULLISH":
            bull_cnt += 1
        elif direction == "BEARISH":
            bear_cnt += 1
        else:
            neut_cnt += 1

        if info["regime_match"]:
            regime_matches += 1

        moves.append(move_pips)
        vols.append(vol_pips)

        supports = (move_pips >= 0 and query_expected_sign >= 0) or (move_pips < 0 and query_expected_sign < 0)
        reasons = []
        if info["cat_match"]:
            reasons.append(f"same category ({ev.event_category})")
        if info["ccy_match"]:
            reasons.append(f"same primary currency ({ev.primary_currency})")
        if info["regime_match"]:
            reasons.append(f"matching trend regime")
        reasons.append(f"semantic similarity {info['sem_sim']:.0%}")
        explanation = "Matched via " + ", ".join(reasons) + f". Observed {horizon} reaction: {move_pips:+.1f} pips ({direction})."

        if persist_matches:
            db.add(
                HistoricalEventMatch(
                    query_event_id=query_event.id,
                    matched_event_id=ev.id,
                    similarity_score=round(sim_score, 4),
                    semantic_sim=round(info["sem_sim"], 4),
                    category_match=info["cat_match"],
                    currency_match=info["ccy_match"],
                    regime_match=info["regime_match"],
                    explanation=explanation,
                    historical_reaction_1h=move_pips,
                    historical_volatility=vol_pips,
                    reaction_timeframe=horizon,
                    supports_prediction=supports,
                )
            )

        matches_out.append(
            {
                "matched_event_id": ev.id,
                "article_id": art.id,
                "headline": art.title,
                "published_at": art.published_at.isoformat(),
                "event_category": ev.event_category,
                "primary_currency": ev.primary_currency,
                "affected_currencies": json.loads(ev.affected_currencies_json),
                "similarity_score": round(sim_score, 4),
                "semantic_similarity": round(info["sem_sim"], 4),
                "regime_tag": info["regime_tag"],
                "regime_match": info["regime_match"],
                "explanation": explanation,
                "pair_symbol": pair_symbol,
                "actual_move_pips": move_pips,
                "actual_direction": direction,
                "historical_volatility_pips": vol_pips,
                "reaction_timeframe": horizon,
                "horizons": reaction["horizons"],
                "supports_prediction": supports,
            }
        )

    if persist_matches:
        db.commit()

    avg_move = float(np.mean(moves)) if moves else 0.0
    avg_vol = float(np.mean(vols)) if vols else 0.0
    dominant = "BULLISH" if bull_cnt > bear_cnt else ("BEARISH" if bear_cnt > bull_cnt else "MIXED")
    dom_count = max(bull_cnt, bear_cnt)

    regime_note = (
        f"Current regime ({query_regime}) matches {regime_matches} of {len(matches_out)} historical analogues."
        if regime_matches < len(matches_out)
        else f"All {len(matches_out)} historical analogues occurred in a compatible regime."
    )
    narrative = (
        f"This event resembles {len(matches_out)} prior {query_event.event_category} announcements. "
        f"{dom_count} produced {dominant} {pair_symbol} reactions over {horizon} "
        f"(avg {avg_move:+.1f} pips, avg range {avg_vol:.1f} pips). {regime_note}"
    )

    return {
        "query_event_id": query_event.id,
        "pair_symbol": pair_symbol,
        "horizon": horizon,
        "query_regime": query_regime,
        "matches": matches_out,
        "reaction_summary": {
            "total_matches": len(matches_out),
            "bullish_count": bull_cnt,
            "bearish_count": bear_cnt,
            "neutral_count": neut_cnt,
            "avg_move_pips": round(avg_move, 2),
            "avg_volatility_pips": round(avg_vol, 2),
            "regime_match_count": regime_matches,
            "narrative": narrative,
        },
    }
