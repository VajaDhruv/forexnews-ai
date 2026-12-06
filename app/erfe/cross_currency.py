import json
from typing import Any
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.data.market_service import get_bars_until
from app.db.models import CurrencyPair, ExtractedEvent

CURRENCIES = ["USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"]


def build_cross_currency_network(
    db: Session,
    event: ExtractedEvent | None = None,
) -> dict[str, Any]:
    """
    Module 4: Cross-Currency Impact Network.
    Combines direct/indirect event exposure with genuine historical return correlations
    computed from stored HistoricalPrice bars, explicitly separating correlation from causal evidence.
    """
    pairs = db.query(CurrencyPair).filter(CurrencyPair.is_active == True).all()  # noqa: E712
    as_of = event.article.published_at if event else None

    # Compute rolling returns for each pair for genuine historical correlation
    returns_map: dict[str, pd.Series] = {}
    for p in pairs:
        if as_of is not None:
            df = get_bars_until(db, p.symbol, as_of, timeframe="1h", limit=120)
        else:
            from datetime import datetime, timezone
            df = get_bars_until(db, p.symbol, datetime.now(timezone.utc) + pd.Timedelta(days=365), timeframe="1h", limit=120)
        if not df.empty and len(df) >= 10:
            s = df.set_index("timestamp")["close"].pct_change().dropna()
            returns_map[p.symbol] = s

    primary_ccy = event.primary_currency if event else "USD"
    affected = json.loads(event.affected_currencies_json) if event else ["USD", "EUR", "JPY"]
    sig = float(event.market_significance) if event else 0.7

    # Nodes: 8 major currencies + XAU
    nodes: list[dict[str, Any]] = []
    for ccy in CURRENCIES + ["XAU"]:
        if ccy == primary_ccy:
            role = "DIRECT_PRIMARY"
            intensity = round(min(1.0, sig + 0.15), 2)
        elif ccy in affected:
            role = "DIRECT_SECONDARY"
            intensity = round(sig * 0.78, 2)
        elif primary_ccy == "USD" and ccy in ("EUR", "GBP", "JPY", "CHF", "XAU"):
            role = "INDIRECT_SPILLOVER"
            intensity = round(sig * 0.62, 2)
        else:
            role = "PERIPHERAL"
            intensity = round(sig * 0.35, 2)

        nodes.append(
            {
                "id": ccy,
                "label": ccy,
                "role": role,
                "impact_intensity": intensity,
            }
        )

    # Edges: currency pairs with causal vs correlation distinction
    edges: list[dict[str, Any]] = []
    pair_analyses: list[dict[str, Any]] = []

    ref_symbol = "EUR/USD"
    ref_ret = returns_map.get(ref_symbol)

    for p in pairs:
        is_direct = p.base_currency == primary_ccy or p.quote_currency == primary_ccy
        # Historical correlation against EUR/USD (or USD/JPY if USD is not involved)
        corr = 0.0
        if p.symbol in returns_map and ref_ret is not None:
            aligned = pd.concat([returns_map[p.symbol], ref_ret], axis=1).dropna()
            if len(aligned) >= 10:
                c_val = float(aligned.iloc[:, 0].corr(aligned.iloc[:, 1]))
                if not np.isnan(c_val):
                    corr = round(c_val, 3)

        if is_direct:
            evidence_type = "CAUSAL_DIRECT"
            intensity = round(min(1.0, sig + 0.12), 2)
            confidence = round(min(0.92, 0.62 + 0.25 * sig), 2)
            explanation = (
                f"Direct fundamental exposure: {primary_ccy} is a constituent currency of {p.symbol}. "
                f"Historical 120h return correlation vs {ref_symbol} is {corr:+.2f}."
            )
        elif p.base_currency in affected or p.quote_currency in affected or (primary_ccy == "USD" and p.symbol in ("EUR/JPY", "GBP/JPY")):
            evidence_type = "INDIRECT_CORRELATION"
            intensity = round(sig * 0.58, 2)
            confidence = round(0.45 + 0.2 * abs(corr), 2)
            explanation = (
                f"Indirect spillover channel: {p.symbol} reacts via cross-rate arbitrage and risk sentiment. "
                f"Observed historical correlation vs {ref_symbol}: {corr:+.2f} (correlation, not direct causality)."
            )
        else:
            evidence_type = "LOW_EXPOSURE"
            intensity = round(sig * 0.25, 2)
            confidence = 0.35
            explanation = (
                f"Limited direct linkage to {primary_ccy}. Historical correlation vs {ref_symbol}: {corr:+.2f}."
            )

        edges.append(
            {
                "source": p.base_currency,
                "target": p.quote_currency,
                "pair_symbol": p.symbol,
                "evidence_type": evidence_type,
                "impact_intensity": intensity,
                "historical_correlation": corr,
                "confidence": confidence,
                "explanation": explanation,
            }
        )
        pair_analyses.append(
            {
                "pair_symbol": p.symbol,
                "evidence_type": evidence_type,
                "impact_intensity": intensity,
                "historical_correlation": corr,
                "confidence": confidence,
                "explanation": explanation,
            }
        )

    pair_analyses.sort(key=lambda x: x["impact_intensity"], reverse=True)
    return {
        "primary_currency": primary_ccy,
        "event_id": event.id if event else None,
        "nodes": nodes,
        "edges": edges,
        "pair_analyses": pair_analyses,
    }
