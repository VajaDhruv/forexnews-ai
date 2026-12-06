import json
import re
from typing import Any
from sqlalchemy import desc
from sqlalchemy.orm import Session

from datetime import timedelta, timezone
from app.data.live_stream import get_forex_market_status, live_tick_engine
from app.data.market_service import compute_currency_strength, compute_indicators_at
from app.db.models import ExtractedEvent, ModelMetric, ModelVersion, Prediction, PredictionOutcome
from app.erfe.cross_currency import build_cross_currency_network
from app.erfe.similarity import find_similar_historical_events

KNOWN_PAIRS = [
    "EUR/USD", "GBP/USD", "USD/JPY", "USD/CHF", "USD/CAD",
    "AUD/USD", "NZD/USD", "EUR/JPY", "GBP/JPY", "XAU/USD",
]

ON_TOPIC_KEYWORDS = {
    "forex", "fx", "currency", "currencies", "pair", "pairs", "eur", "usd", "gbp", "jpy",
    "chf", "cad", "aud", "nzd", "xau", "gold", "news", "headline", "event", "inflation",
    "cpi", "pce", "ppi", "gdp", "nfp", "payroll", "payrolls", "jobs", "unemployment",
    "rate", "rates", "fed", "fomc", "ecb", "boe", "boj", "snb", "rba", "rbnz", "boc",
    "central bank", "interest", "hawkish", "dovish", "bullish", "bearish", "neutral",
    "predict", "prediction", "predictions", "forecast", "accuracy", "accurate", "brier",
    "win rate", "coverage", "erfe", "fingerprint", "regime", "volatility", "rsi", "atr",
    "momentum", "trend", "market", "open", "closed", "close", "session", "sessions",
    "pip", "pips", "spread", "trade", "trading", "chart", "replay", "audit", "backtest",
    "model", "xgboost", "ensemble", "sentiment", "geopolitical", "tariff", "recession",
    "yield", "bond", "dollar", "euro", "yen", "pound", "franc", "strength", "g8",
    "similar", "history", "historical", "impact", "indirect", "cross", "network",
    "contradict", "buy", "sell", "abstain", "ist", "weekend", "reliable", "why",
    "explain", "summary", "happened", "price", "prices",
}


def _is_on_topic(q_lower: str) -> bool:
    return any(kw in q_lower for kw in ON_TOPIC_KEYWORDS)


def _detect_pair_in_question(q_lower: str, default_pair: str) -> str:
    for p in KNOWN_PAIRS:
        if p.lower() in q_lower or p.replace("/", "").lower() in q_lower:
            return p
    if "gold" in q_lower:
        return "XAU/USD"
    if "yen" in q_lower:
        return "USD/JPY"
    if "pound" in q_lower or "sterling" in q_lower:
        return "GBP/USD"
    if "euro" in q_lower:
        return "EUR/USD"
    return default_pair


def answer_explainer_question(
    db: Session,
    question: str,
    event_id: int | None = None,
    pair_symbol: str = "EUR/USD",
) -> dict[str, Any]:
    """
    Module 8: Conversational, Honest, Evidence-Grounded AI Assistant.
    Answers any ForexNews AI question using live market status, stored news,
    market indicators, ERFE historical matches, and verified model audit metrics.
    """
    q_lower = question.lower().strip()
    if any(k in q_lower for k in ["sherubhai", "sheru bhai", "sheru", "lion"]):
        return {
            "answer": "Sheru Bhai on duty!",
            "video_url": "/static/media/sheru.mp4",
            "sheru_mode": True,
            "citations": [],
        }

    if not _is_on_topic(q_lower):
        return {
            "answer": "Ye ForexNews AI hai bhai! Please ask questions related to Forex, macroeconomic news, currency pairs, market reactions, or predictions.",
            "image_url": "/static/images/off_topic.jpg",
            "audio_url": "/static/media/off_topic.mp3",
            "off_topic": True,
            "citations": [],
        }

    target_pair = _detect_pair_in_question(q_lower, pair_symbol)
    live_snap = live_tick_engine.step_1s()
    mkt = live_snap["market_status"]
    live_quote = next((q for q in live_snap["quotes"] if q["pair_symbol"] == target_pair), None)
    live_price_str = f"{live_quote['price']} ({live_quote['direction']})" if live_quote else "N/A"

    # 1. Instant Market Open / Closed / Live Price / Session questions (zero heavy DB work)
    if any(k in q_lower for k in ["open", "closed", "close", "session", "weekend", "hours", "live", "price", "rate", "now", "ist", "time"]):
        sessions_txt = ", ".join(mkt["active_sessions"]) if mkt["active_sessions"] else "None (Weekend Closure)"
        if mkt["is_open"]:
            ans = (
                f"**MARKET IS OPEN (LIVE)** — {mkt['ist_time']}. Active sessions: {sessions_txt}. "
                f"Live `{target_pair}` quote: **{live_price_str}** (Mode: {live_snap['app_mode']})."
            )
        else:
            ans = (
                f"**MARKET IS CLOSED** — {mkt['ist_time']}. {mkt['reason']}. "
                f"`{target_pair}` is frozen at its last closing price **{live_quote['price'] if live_quote else 'N/A'}** — no fake live ticks are generated."
            )
        return {
            "answer": ans,
            "citations": [
                f"Live Status: {mkt['status_label']} ({mkt['ist_time']})",
                f"{target_pair}: {live_price_str}",
            ],
        }

    ev: ExtractedEvent | None = None
    if event_id:
        ev = db.query(ExtractedEvent).filter(ExtractedEvent.id == event_id).first()
    if ev is None:
        ev = db.query(ExtractedEvent).order_by(ExtractedEvent.id.desc()).first()

    if ev is None:
        return {
            "answer": "No stored news events are currently available in the database to analyze.",
            "citations": [f"Market Status: {mkt['status_label']} ({mkt['reason']})"],
        }

    art = ev.article
    pred = (
        db.query(Prediction)
        .filter(Prediction.event_id == ev.id, Prediction.pair_symbol == target_pair)
        .order_by(Prediction.id.desc())
        .first()
    )

    IST = timezone(timedelta(hours=5, minutes=30))
    pub_ist = (art.published_at if art.published_at.tzinfo else art.published_at.replace(tzinfo=timezone.utc)).astimezone(IST)
    citations: list[str] = [
        f"Market Status: {mkt['status_label']} — {mkt['reason']}",
        f"Live {target_pair}: {live_price_str}",
        f"Event #{ev.id}: '{art.title}' ({pub_ist.strftime('%d %b %Y, %I:%M %p IST')})",
    ]

    # 1b. Conceptual Forex Q&A (pip, spread, hawkish/dovish, regime, RSI)
    if "what is a pip" in q_lower or "what is pip" in q_lower:
        return {
            "answer": "A **pip** (Percentage in Point) is the smallest standard price move in a Forex pair — `0.0001` for most pairs like `EUR/USD`, `0.01` for JPY pairs like `USD/JPY`, and `0.1` for Gold (`XAU/USD`).",
            "citations": citations,
        }
    if "hawkish" in q_lower and "dovish" in q_lower:
        return {
            "answer": "**Hawkish** means a central bank favors higher interest rates to fight inflation (usually **strengthens** its currency). **Dovish** means favoring lower rates/easing to support growth (usually **weakens** its currency).",
            "citations": citations,
        }
    if "what is spread" in q_lower:
        return {
            "answer": "The **spread** is the difference between a pair's ask (buy) and bid (sell) price, measured in pips. In our Prediction Audit Lab, we deduct `1.2` pips of spread so net return estimates remain realistic.",
            "citations": citations,
        }

    # 2. Model Accuracy / Performance / Audit questions
    if any(k in q_lower for k in ["accuracy", "accurate", "win rate", "brier", "reliable", "performance", "backtest"]):
        active_mv = db.query(ModelVersion).filter(ModelVersion.is_active == True).first()  # noqa: E712
        metric = (
            db.query(ModelMetric)
            .filter(ModelMetric.model_version_id == active_mv.id)
            .order_by(desc(ModelMetric.id))
            .first()
            if active_mv
            else None
        )
        if metric:
            ans = (
                f"Our active model ({active_mv.version_tag}) was evaluated on {metric.evaluated_predictions} non-abstained predictions "
                f"out of {metric.total_predictions} untouched chronological test samples ({metric.coverage:.1%} coverage). "
                f"Verified Directional Accuracy is **{metric.directional_accuracy:.1%}**, Decisive Win Rate is **{metric.decisive_win_rate:.1%}**, "
                f"and Brier Score is **{metric.brier_score:.4f}**. Note: these metrics are measured on historical data and never guarantee future trading profits."
            )
            citations.append(f"ModelMetric ({metric.horizon}): {metric.directional_accuracy:.1%} accuracy on {metric.evaluated_predictions} test samples")
        else:
            ans = "No evaluated model metrics are stored yet. Run the chronological backtest in Prediction Audit Lab to generate verified accuracy."
        return {"answer": ans, "citations": citations}

    # 3. ERFE / How it works / Fingerprint questions
    if any(k in q_lower for k in ["fingerprint", "erfe", "how does", "work", "explain system"]):
        ans = (
            "ForexNews AI uses the **Event Reaction Fingerprint Engine (ERFE)**: "
            "(1) It extracts the economic category, primary currency, policy bias, and surprise magnitude from a headline; "
            "(2) encodes it into a 26-feature vector + semantic representation; "
            "(3) searches strictly prior historical events to see how pairs actually reacted over 5m/15m/1h/4h/24h; and "
            "(4) combines those historical analogues with market regime detection in a Hybrid ML Ensemble. "
            "If evidence is contradictory or weak, it honestly outputs `NO RELIABLE PREDICTION`."
        )
        return {"answer": ans, "citations": citations}

    # 4. Currency Strength / Strongest / Weakest currency
    if any(k in q_lower for k in ["strongest", "weakest", "currency strength", "g8"]):
        cs = compute_currency_strength(db, art.published_at)
        top2 = ", ".join(f"{c['currency']} ({c['strength_index']})" for c in cs[:3])
        bot2 = ", ".join(f"{c['currency']} ({c['strength_index']})" for c in cs[-2:])
        ans = (
            f"Based on 24-hour cross-pair momentum, the strongest currencies are **{top2}**, "
            f"while the weakest are **{bot2}**."
        )
        citations.append("Computed from 24h G8 currency strength index")
        return {"answer": ans, "citations": citations}

    # 5. Indirect / Cross-Currency questions (compute on demand)
    if any(k in q_lower for k in ["indirect", "cross", "spillover", "other pair"]):
        net = build_cross_currency_network(db, ev)
        indirect = [p for p in net["pair_analyses"] if p["evidence_type"] == "INDIRECT_CORRELATION"][:4]
        direct = [p for p in net["pair_analyses"] if p["evidence_type"] == "CAUSAL_DIRECT"][:3]
        ans = (
            f"For '{art.title}', the primary currency is **{ev.primary_currency}** ({ev.monetary_policy_implication} bias). "
            f"Directly exposed pairs: {', '.join(p['pair_symbol'] for p in direct) or 'None'}. "
            f"Indirectly affected pairs via historical correlation & spillover: "
            + ", ".join(f"{p['pair_symbol']} (corr {p['historical_correlation']:+.2f})" for p in indirect)
            + "."
        )
        return {"answer": ans, "citations": citations}

    # 6. Historical / Similar Events questions (compute on demand)
    if any(k in q_lower for k in ["similar", "histor", "before", "past", "analogue"]):
        sim_res = find_similar_historical_events(db, ev, pair_symbol=target_pair, top_k=5, persist_matches=False)
        s = sim_res["reaction_summary"]
        ans = (
            f"{s['narrative']} "
            + (
                f"Top historical match: '{sim_res['matches'][0]['headline']}' ({sim_res['matches'][0]['similarity_score']:.0%} similarity, "
                f"actual 1h move: {sim_res['matches'][0]['actual_move_pips']:+.1f} pips)."
                if sim_res["matches"]
                else "No prior matches found."
            )
        )
        for m in sim_res["matches"][:3]:
            citations.append(f"Historical Match: {m['headline']} -> {m['actual_move_pips']:+.1f} pips")
        return {"answer": ans, "citations": citations}

    # 7. Contradictions / Why Bearish despite positive news
    if any(k in q_lower for k in ["bearish", "bullish", "contradict", "despite", "why", "direction", "buy", "sell"]):
        contra = json.loads(pred.contradictory_evidence_json) if pred else []
        supp = json.loads(pred.supporting_evidence_json) if pred else []
        base_c, quote_c = target_pair.split("/") if "/" in target_pair else ("", "")
        inversion_note = ""
        if ev.primary_currency == quote_c:
            inversion_note = (
                f"Because **{ev.primary_currency}** is the **quote currency** in `{target_pair}`, "
                f"strong/hawkish {ev.primary_currency} news actually pushes `{target_pair}` **DOWN (BEARISH)**! "
            )
        elif ev.primary_currency == base_c:
            inversion_note = (
                f"Because **{ev.primary_currency}** is the **base currency** in `{target_pair}`, "
                f"strong/hawkish {ev.primary_currency} news tends to push `{target_pair}` **UP (BULLISH)**. "
            )

        pred_summary = (
            f"Current model forecast for `{target_pair}` ({pred.horizon}): **{pred.predicted_direction}** "
            f"[{pred.confidence_tier}, confidence {pred.confidence_score:.0%}]. "
            if pred
            else ""
        )
        ans = (
            f"{inversion_note}{pred_summary}"
            + (f"Supporting evidence: {'; '.join(supp)}. " if supp else "")
            + (f"Contradictory/risk factors: {'; '.join(contra)}." if contra else "")
        )
        if not ans.strip():
            ans = f"For `{target_pair}`, {ev.primary_currency} news ({ev.monetary_policy_implication}) is currently priced at {live_price_str} ({mkt['status_label']})."
        return {"answer": ans, "citations": citations}

    # 8. General Fallback — Instant, Honest Live Overview (respects MARKET CLOSED)
    if not mkt["is_open"]:
        ans = (
            f"**MARKET IS CLOSED** ({mkt['ist_time']}). {mkt['reason']}. "
            f"Live predictions are paused while the market is closed; `{target_pair}` is frozen at its last closing price **{live_quote['price'] if live_quote else 'N/A'}**."
        )
        return {"answer": ans, "citations": citations}

    pred_line = (
        f"Latest forecast for `{target_pair}` ({pred.horizon}): **{pred.predicted_direction}** "
        f"[{pred.confidence_tier}, conf {pred.confidence_score:.0%}] "
        f"(Bull {pred.bullish_prob:.0%} / Bear {pred.bearish_prob:.0%} / Neut {pred.neutral_prob:.0%})."
        if pred
        else "No stored prediction yet for this pair; open AI Prediction Studio to generate one."
    )
    ans = (
        f"**Market:** {mkt['status_label']} | `{target_pair}`: **{live_price_str}**. "
        f"**Latest Event:** '{art.title}' ({ev.impact_level}-impact {ev.event_category}, {ev.primary_currency}, "
        f"{ev.monetary_policy_implication} bias, surprise {ev.surprise_magnitude:+.2f}). {pred_line}"
    )
    return {"answer": ans, "citations": citations}
