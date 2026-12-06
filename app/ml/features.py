from typing import Any
import numpy as np
from sqlalchemy.orm import Session

from app.data.market_service import compute_indicators_at
from app.db.models import ExtractedEvent
from app.erfe.similarity import find_similar_historical_events

FEATURE_NAMES: list[str] = [
    "sentiment_score",
    "surprise_magnitude",
    "market_significance",
    "geopolitical_relevance",
    "is_hawkish",
    "is_dovish",
    "pair_exposure_sign",
    "aligned_sentiment",
    "aligned_surprise",
    "rsi_14",
    "atr_14_pips",
    "volatility_pct",
    "momentum_1h",
    "momentum_4h",
    "momentum_24h",
    "sma_spread_pct",
    "adx_value",
    "atr_ratio",
    "is_trending",
    "is_high_vol",
    "priced_in_alignment",
    "hist_avg_move_pips",
    "hist_bull_ratio",
    "hist_bear_ratio",
    "hist_regime_match_ratio",
]


def get_pair_exposure_sign(primary_currency: str, pair_symbol: str, event_category: str) -> float:
    """Return +1 if primary_currency is base, -1 if quote (or USD vs XAU), 0 if indirect."""
    if "/" not in pair_symbol:
        return 0.0
    base, quote = pair_symbol.split("/")
    if event_category == "GEOPOLITICAL":
        if pair_symbol in ("USD/JPY", "EUR/JPY", "GBP/JPY"):
            return -1.0
        if pair_symbol == "XAU/USD":
            return 1.0
    if base == primary_currency:
        return 1.0
    if quote == primary_currency:
        return -1.0
    if primary_currency == "USD" and pair_symbol == "XAU/USD":
        return -1.0
    return 0.0


def build_ml_features(
    db: Session,
    event: ExtractedEvent,
    pair_symbol: str,
    horizon: str = "1h",
    include_similarity: bool = True,
) -> dict[str, Any]:
    """
    Build strictly leakage-free feature dictionary for (event, pair_symbol)
    using only market bars <= event.article.published_at and prior events.
    """
    pub_ts = event.article.published_at
    ind = compute_indicators_at(db, pair_symbol, pub_ts)
    regime = ind["regime"]

    exposure = get_pair_exposure_sign(event.primary_currency, pair_symbol, event.event_category)
    sent = float(event.sentiment_score)
    surp = float(event.surprise_magnitude)
    is_hawk = 1.0 if event.monetary_policy_implication == "HAWKISH" else 0.0
    is_dove = 1.0 if event.monetary_policy_implication == "DOVISH" else 0.0

    sma20 = ind["sma_20"] or 1.0
    sma50 = ind["sma_50"] or 1.0
    sma_spread_pct = ((sma20 - sma50) / sma50) * 100.0

    # Priced-in alignment: if market already rallied in expected direction over 24h
    expected_dir = exposure * (surp if abs(surp) > 0.1 else sent)
    priced_in_alignment = float(ind["momentum_24h"]) * (1.0 if expected_dir > 0 else (-1.0 if expected_dir < 0 else 0.0))

    hist_avg_move = 0.0
    hist_bull_ratio = 0.33
    hist_bear_ratio = 0.33
    hist_regime_ratio = 0.5
    sim_result: dict[str, Any] | None = None

    if include_similarity:
        sim_result = find_similar_historical_events(
            db, event, pair_symbol=pair_symbol, top_k=7, horizon=horizon, persist_matches=False
        )
        rs = sim_result["reaction_summary"]
        total_m = max(1, rs["total_matches"])
        hist_avg_move = float(rs["avg_move_pips"])
        hist_bull_ratio = rs["bullish_count"] / total_m
        hist_bear_ratio = rs["bearish_count"] / total_m
        hist_regime_ratio = rs["regime_match_count"] / total_m

    features = {
        "sentiment_score": round(sent, 4),
        "surprise_magnitude": round(surp, 4),
        "market_significance": round(float(event.market_significance), 4),
        "geopolitical_relevance": round(float(event.geopolitical_relevance), 4),
        "is_hawkish": is_hawk,
        "is_dovish": is_dove,
        "pair_exposure_sign": exposure,
        "aligned_sentiment": round(sent * exposure, 4),
        "aligned_surprise": round(surp * exposure, 4),
        "rsi_14": float(ind["rsi_14"]),
        "atr_14_pips": float(ind["atr_14_pips"]),
        "volatility_pct": float(ind["volatility_pct"]),
        "momentum_1h": float(ind["momentum_1h"]),
        "momentum_4h": float(ind["momentum_4h"]),
        "momentum_24h": float(ind["momentum_24h"]),
        "sma_spread_pct": round(sma_spread_pct, 4),
        "adx_value": float(regime["adx_value"]),
        "atr_ratio": float(regime["atr_ratio"]),
        "is_trending": 1.0 if regime["trend_regime"] == "TRENDING" else 0.0,
        "is_high_vol": 1.0 if regime["volatility_regime"] == "HIGH_VOL" else 0.0,
        "priced_in_alignment": round(priced_in_alignment, 4),
        "hist_avg_move_pips": round(hist_avg_move, 3),
        "hist_bull_ratio": round(hist_bull_ratio, 4),
        "hist_bear_ratio": round(hist_bear_ratio, 4),
        "hist_regime_match_ratio": round(hist_regime_ratio, 4),
    }

    vector = np.array([features[name] for name in FEATURE_NAMES], dtype=float)
    return {
        "features": features,
        "vector": vector,
        "indicators": ind,
        "regime": regime,
        "similarity": sim_result,
    }
