import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
import numpy as np
from sqlalchemy.orm import Session

from app.db.models import (
    AlertRule,
    CurrencyPair,
    ExtractedEvent,
    HistoricalPrice,
    NewsArticle,
    NewsSource,
    SavedEvent,
    Watchlist,
)
from app.nlp.deduplicator import assign_cluster_and_duplicate_flag, compute_content_hash
from app.nlp.event_extractor import extract_event_intelligence

logger = logging.getLogger(__name__)

PAIRS_META: list[tuple[str, str, str, float, float, float]] = [
    # symbol, base, quote, pip_size, spread_pips, initial_price
    ("EUR/USD", "EUR", "USD", 0.0001, 1.0, 1.0850),
    ("GBP/USD", "GBP", "USD", 0.0001, 1.3, 1.2680),
    ("USD/JPY", "USD", "JPY", 0.01, 1.2, 149.50),
    ("USD/CHF", "USD", "CHF", 0.0001, 1.4, 0.8820),
    ("USD/CAD", "USD", "CAD", 0.0001, 1.5, 1.3580),
    ("AUD/USD", "AUD", "USD", 0.0001, 1.3, 0.6540),
    ("NZD/USD", "NZD", "USD", 0.0001, 1.6, 0.6080),
    ("EUR/JPY", "EUR", "JPY", 0.01, 1.6, 162.20),
    ("GBP/JPY", "GBP", "JPY", 0.01, 1.9, 189.60),
    ("XAU/USD", "XAU", "USD", 0.1, 2.5, 2340.0),
]

# Diverse realistic macro & geopolitical templates (title, summary, primary_ccy, direction_bias, surprise)
EVENT_TEMPLATES: list[tuple[str, str, str, int, float]] = [
    ("US CPI Inflation Rises Above Expectations at 3.5% YoY", "Headline consumer price index accelerates above consensus forecasts, reinforcing Federal Reserve higher-for-longer rate expectations.", "USD", 1, 1.3),
    ("US Core CPI Cools Below Forecast, Boosting Rate Cut Hopes", "Core consumer prices ease to 0.2% MoM, prompting markets to price earlier FOMC monetary easing.", "USD", -1, -1.2),
    ("US Non-Farm Payrolls Beat Consensus with 275K Jobs Added", "Labor market resilience continues as US payrolls beat expectations and wage growth remains firm.", "USD", 1, 1.4),
    ("US Unemployment Rate Unexpectedly Climbs as Payrolls Miss", "Non-farm payrolls come in below consensus expectations, signaling cooling US labor demand.", "USD", -1, -1.3),
    ("Federal Reserve Holds Rates Steady with Hawkish Dot Plot", "FOMC signals fewer rate cuts ahead amid sticky services inflation.", "USD", 1, 0.9),
    ("Fed Chair Powell Signals Readiness to Ease Policy", "Dovish remarks from Federal Reserve Chair emphasize downside risks to employment.", "USD", -1, -1.0),
    ("US Retail Sales Surge Past Market Forecasts", "Consumer spending remains robust, supporting US GDP growth outlook.", "USD", 1, 0.85),
    ("US ISM Manufacturing PMI Contracts Deeper Below 50", "Factory activity weakens more than expected as new orders decline.", "USD", -1, -0.9),
    ("ECB Raises Policy Guidance as Eurozone Inflation Sticks", "Eurozone CPI surprises to the upside, lifting hawkish ECB expectations.", "EUR", 1, 1.2),
    ("ECB Cuts Deposit Rate by 25 bps Amid Weak Growth", "European Central Bank delivers dovish rate cut citing subdued Eurozone PMI.", "EUR", -1, -1.1),
    ("Eurozone Composite PMI Beats Consensus, Signaling Recovery", "German and French services activity rebounds above expectations.", "EUR", 1, 0.8),
    ("Eurozone GDP Stagnates in Q3, Missing Forecasts", "Weak industrial output weighs on Eurozone economic growth.", "EUR", -1, -0.95),
    ("UK CPI Inflation Prints Hotter Than Expected at 4.0%", "Persistent UK services inflation delays Bank of England rate cut bets.", "GBP", 1, 1.25),
    ("Bank of England Signals Dovish Pivot After Soft Jobs Data", "BoE MPC members highlight cooling UK wage growth.", "GBP", -1, -1.05),
    ("UK Retail Sales Rebound Sharply Above Forecast", "British consumer spending beats consensus expectations.", "GBP", 1, 0.85),
    ("Bank of Japan Hints at Further Policy Normalization", "BoJ Governor Ueda notes sustainable wage-inflation cycle in Japan.", "JPY", 1, 1.15),
    ("BoJ Maintains Ultra-Loose Stance, Yen Weakens", "Bank of Japan keeps policy settings unchanged with dovish forward guidance.", "JPY", -1, -1.1),
    ("Tokyo Core CPI Accelerates Above BoJ 2% Target", "Upside inflation surprise in Japan fuels Yen appreciation.", "JPY", 1, 1.0),
    ("Swiss National Bank Surprises with 25 bps Rate Cut", "SNB cites low domestic inflation and strong Franc headwinds.", "CHF", -1, -1.3),
    ("Geopolitical Tensions Escalate in Middle East, Safe Havens Bid", "Heightened geopolitical conflict drives demand for USD, JPY, CHF, and Gold.", "JPY", 1, 1.1),
    ("Bank of Canada Delivers Hawkish Hold on Sticky Core CPI", "BoC warns inflation risks remain elevated despite slower growth.", "CAD", 1, 0.95),
    ("Canada Employment Report Misses Consensus Expectations", "Canadian unemployment ticks higher as full-time hiring slows.", "CAD", -1, -1.0),
    ("RBA Keeps Cash Rate Elevated Amid Resilient Australian Inflation", "Reserve Bank of Australia maintains hawkish bias.", "AUD", 1, 1.0),
    ("Australia Retail Sales Miss Expectations, Weighing on AUD", "Soft consumer demand dampens RBA tightening odds.", "AUD", -1, -0.9),
    ("RBNZ Signals Earlier Policy Easing After Soft GDP", "New Zealand growth contraction prompts dovish RBNZ outlook.", "NZD", -1, -1.1),
    ("New Zealand CPI Beats Forecasts on Domestic Pressures", "Stronger non-tradable inflation supports NZD.", "NZD", 1, 1.0),
    ("US PCE Price Index Prints In Line with Expectations", "Core PCE matches consensus, leaving markets waiting for next catalyst.", "USD", 0, 0.05),
    ("Mixed Eurozone Trade Balance Data Leaves Markets Rangebound", "Exports rise modestly while imports stay flat, minimal policy impact.", "EUR", 0, 0.0),
]


def seed_database_if_empty(db: Session) -> dict[str, int]:
    """Seed currency pairs, news sources, historical/demo news & aligned FX prices."""
    existing_articles = db.query(NewsArticle).count()
    if existing_articles >= 50:
        return {"articles": existing_articles, "prices": db.query(HistoricalPrice).count()}

    # 1. Currency Pairs
    for sym, base, quote, pip, spread, _ in PAIRS_META:
        if not db.query(CurrencyPair).filter(CurrencyPair.symbol == sym).first():
            db.add(
                CurrencyPair(
                    symbol=sym,
                    base_currency=base,
                    quote_currency=quote,
                    pip_size=pip,
                    spread_pips=spread,
                    is_active=True,
                )
            )

    # 2. News Sources
    sources = [
        ("ForexNews Historical Corpus", "HISTORICAL", 0.92, "OPERATIONAL"),
        ("Professor Demo Feed", "DEMO", 0.95, "OPERATIONAL"),
        ("Finnhub Forex Wire", "API", 0.88, "STANDBY"),
        ("Central Bank Press RSS", "CENTRAL_BANK", 0.96, "STANDBY"),
    ]
    source_objs: dict[str, NewsSource] = {}
    for name, stype, rel, status in sources:
        src = db.query(NewsSource).filter(NewsSource.name == name).first()
        if not src:
            src = NewsSource(name=name, source_type=stype, reliability_score=rel, last_status=status)
            db.add(src)
            db.flush()
        source_objs[name] = src

    # 3. Generate deterministic chronological timeline (320 historical events over ~320 days + demo events)
    rng = np.random.default_rng(42)
    base_start = datetime(2025, 1, 10, 12, 0, tzinfo=timezone.utc)
    total_events = 320

    # Maintain running prices for each pair
    prices_state: dict[str, float] = {sym: init_p for sym, _, _, _, _, init_p in PAIRS_META}
    pip_map: dict[str, float] = {sym: pip for sym, _, _, pip, _, _ in PAIRS_META}
    pair_ccys: dict[str, tuple[str, str]] = {sym: (b, q) for sym, b, q, _, _, _ in PAIRS_META}

    # Build hourly timeline of 1h bars + 15m/5m windows around events
    recent_titles: list[tuple[int, str, str | None]] = []
    price_rows: list[HistoricalPrice] = []

    # Step through 320 events spaced ~24 hours apart (with slight jitter)
    current_ts = base_start
    # Pre-seed 48h of initial history before first event so indicators are populated
    for h in range(-48, 0):
        bar_ts = base_start + timedelta(hours=h)
        for sym, _, _, pip, _, _ in PAIRS_META:
            p = prices_state[sym]
            ret = rng.normal(0, 6.0 * pip)
            o = p
            c = max(pip * 10, p + ret)
            hi = max(o, c) + abs(rng.normal(0, 3.0 * pip))
            lo = min(o, c) - abs(rng.normal(0, 3.0 * pip))
            prices_state[sym] = c
            price_rows.append(
                HistoricalPrice(
                    pair_symbol=sym,
                    timestamp=bar_ts,
                    timeframe="1h",
                    open=round(o, 5),
                    high=round(hi, 5),
                    low=round(lo, 5),
                    close=round(c, 5),
                    volume=float(rng.integers(800, 4500)),
                    data_source="HISTORICAL_CORPUS",
                    data_mode="HISTORICAL",
                )
            )

    for idx in range(total_events):
        # Pick event template
        if idx == total_events - 1:
            # Curated Professor Demo Event at the end of timeline
            title = "US Core CPI Inflation Rises 0.4% MoM, Above 0.3% Consensus Expectations"
            summary = (
                "US Core Consumer Price Index accelerated unexpectedly to 0.4% month-over-month "
                "versus 0.3% consensus, reinforcing hawkish Federal Reserve policy expectations "
                "and lifting US Treasury yields."
            )
            primary_ccy = "USD"
            dir_bias = 1
            surprise_val = 1.45
            is_demo = True
            data_mode = "DEMO"
            src_obj = source_objs["Professor Demo Feed"]
        else:
            tmpl = EVENT_TEMPLATES[idx % len(EVENT_TEMPLATES)]
            title, summary, primary_ccy, dir_bias, surprise_val = tmpl
            # Add subtle variation to avoid exact hash collisions
            quarter_tag = f"[Q{((idx // 25) % 4) + 1} Update #{idx + 1}]"
            title = f"{title} {quarter_tag}"
            is_demo = idx >= total_events - 8
            data_mode = "DEMO" if is_demo else "HISTORICAL"
            src_obj = source_objs["Professor Demo Feed" if is_demo else "ForexNews Historical Corpus"]

        event_ts = current_ts
        c_hash = compute_content_hash(title, event_ts)
        cluster_id, is_dup = assign_cluster_and_duplicate_flag(title, recent_titles[-40:])

        article = NewsArticle(
            external_id=f"EV-{idx + 1:04d}",
            content_hash=c_hash,
            cluster_id=cluster_id,
            title=title,
            summary=summary,
            body=f"{summary} Market participants closely monitor {primary_ccy} crosses for follow-through across 1h and 4h horizons.",
            url="",
            source_id=src_obj.id,
            source_name=src_obj.name,
            published_at=event_ts,
            data_mode=data_mode,
            is_duplicate=is_dup,
            is_demo=is_demo,
        )
        db.add(article)
        db.flush()
        recent_titles.append((article.id, title, cluster_id))

        intel = extract_event_intelligence(title, summary)
        # Override surprise with template's calibrated surprise if non-zero
        if abs(surprise_val) > 0.1:
            intel["surprise_magnitude"] = round(float(surprise_val + rng.normal(0, 0.12)), 4)

        ev = ExtractedEvent(
            article_id=article.id,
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

        # Simulate realistic 24 hourly bars + 15m/5m bars around event_ts
        # Regime-like volatility multiplier
        vol_regime_mult = 1.45 if (idx % 5 == 0) else 0.95
        # Occasional priced-in reversal (~22% of events) to prevent trivial 100% predictability
        priced_in_flip = -0.7 if (idx % 9 == 4) else 1.0

        # Pre-compute 5m & 15m bars around event_ts (-30m to +4h) for Market Reaction Replay
        for sym, (base_c, quote_c) in pair_ccys.items():
            pip = pip_map[sym]
            # Determine currency exposure direction for this pair
            if base_c == primary_ccy:
                pair_bias = dir_bias
            elif quote_c == primary_ccy:
                pair_bias = -dir_bias
            elif primary_ccy == "USD" and sym == "XAU/USD":
                pair_bias = -dir_bias
            else:
                pair_bias = 0

            # Geopolitical risk-off boosts JPY/CHF/XAU
            if intel["event_category"] == "GEOPOLITICAL":
                if sym in ("USD/JPY", "EUR/JPY", "GBP/JPY"):
                    pair_bias = -1
                elif sym == "XAU/USD":
                    pair_bias = 1

            # Realistic signal + noise (so ML has real signal to learn, ~62-68% ceiling)
            shock_pips = pair_bias * priced_in_flip * (14.0 + 7.0 * abs(intel["surprise_magnitude"])) * vol_regime_mult
            noise_scale = 11.0 * vol_regime_mult

            # Generate 24 hourly bars starting at event_ts
            cur_p = prices_state[sym]
            # 15m bars for [-2h, +4h]
            sub_p = cur_p
            for q_step in range(-8, 17):
                ts_15 = event_ts + timedelta(minutes=15 * q_step)
                if q_step == 0:
                    step_move = (shock_pips * 0.45 + rng.normal(0, noise_scale * 0.4)) * pip
                elif 1 <= q_step <= 4:
                    step_move = (shock_pips * 0.14 + rng.normal(0, noise_scale * 0.25)) * pip
                else:
                    step_move = rng.normal(0, noise_scale * 0.22) * pip
                o = sub_p
                c = max(pip * 10, sub_p + step_move)
                hi = max(o, c) + abs(rng.normal(0, 2.5 * pip * vol_regime_mult))
                lo = min(o, c) - abs(rng.normal(0, 2.5 * pip * vol_regime_mult))
                sub_p = c
                price_rows.append(
                    HistoricalPrice(
                        pair_symbol=sym,
                        timestamp=ts_15,
                        timeframe="15m",
                        open=round(o, 5),
                        high=round(hi, 5),
                        low=round(lo, 5),
                        close=round(c, 5),
                        volume=float(rng.integers(400, 3200)),
                        data_source="HISTORICAL_CORPUS",
                        data_mode=data_mode,
                    )
                )

            # 5m bars for [-15m, +60m]
            p5 = cur_p
            for m5 in range(-3, 13):
                ts_5 = event_ts + timedelta(minutes=5 * m5)
                if m5 == 0:
                    step5 = (shock_pips * 0.30 + rng.normal(0, noise_scale * 0.3)) * pip
                elif 1 <= m5 <= 3:
                    step5 = (shock_pips * 0.12 + rng.normal(0, noise_scale * 0.2)) * pip
                else:
                    step5 = rng.normal(0, noise_scale * 0.15) * pip
                o = p5
                c = max(pip * 10, p5 + step5)
                hi = max(o, c) + abs(rng.normal(0, 1.5 * pip * vol_regime_mult))
                lo = min(o, c) - abs(rng.normal(0, 1.5 * pip * vol_regime_mult))
                p5 = c
                price_rows.append(
                    HistoricalPrice(
                        pair_symbol=sym,
                        timestamp=ts_5,
                        timeframe="5m",
                        open=round(o, 5),
                        high=round(hi, 5),
                        low=round(lo, 5),
                        close=round(c, 5),
                        volume=float(rng.integers(200, 1500)),
                        data_source="HISTORICAL_CORPUS",
                        data_mode=data_mode,
                    )
                )

            # 24 hourly bars from event_ts to event_ts + 23h
            for h_step in range(24):
                ts_1h = event_ts + timedelta(hours=h_step)
                if h_step == 0:
                    # 1h reaction
                    step_1h = (shock_pips * 0.72 + rng.normal(0, noise_scale * 0.65)) * pip
                elif h_step < 4:
                    # 4h follow-through or partial fade
                    step_1h = (shock_pips * 0.12 + rng.normal(0, noise_scale * 0.45)) * pip
                else:
                    # Mean-reverting / random walk drift
                    step_1h = rng.normal(0, noise_scale * 0.38) * pip
                o = cur_p
                c = max(pip * 10, cur_p + step_1h)
                hi = max(o, c) + abs(rng.normal(0, 4.0 * pip * vol_regime_mult))
                lo = min(o, c) - abs(rng.normal(0, 4.0 * pip * vol_regime_mult))
                cur_p = c
                price_rows.append(
                    HistoricalPrice(
                        pair_symbol=sym,
                        timestamp=ts_1h,
                        timeframe="1h",
                        open=round(o, 5),
                        high=round(hi, 5),
                        low=round(lo, 5),
                        close=round(c, 5),
                        volume=float(rng.integers(1000, 7500)),
                        data_source="HISTORICAL_CORPUS",
                        data_mode=data_mode,
                    )
                )
            prices_state[sym] = cur_p

        current_ts += timedelta(hours=24)

    # Deduplicate price_rows by (pair_symbol, timeframe, timestamp) before bulk insert
    seen_keys: set[tuple[str, str, datetime]] = set()
    unique_price_rows: list[HistoricalPrice] = []
    for pr in price_rows:
        k = (pr.pair_symbol, pr.timeframe, pr.timestamp)
        if k not in seen_keys:
            seen_keys.add(k)
            unique_price_rows.append(pr)

    db.bulk_save_objects(unique_price_rows)

    # 4. Default Watchlist, Saved Event & Alert Rules
    if db.query(Watchlist).count() == 0:
        db.add(
            Watchlist(
                name="G10 Institutional Core",
                pairs_json=json.dumps(["EUR/USD", "GBP/USD", "USD/JPY", "XAU/USD"]),
                currencies_json=json.dumps(["USD", "EUR", "GBP", "JPY"]),
            )
        )
    if db.query(AlertRule).count() == 0:
        db.add_all(
            [
                AlertRule(
                    name="High-Impact US Inflation & Fed Alerts",
                    pair_symbol="EUR/USD",
                    currency="USD",
                    min_impact="HIGH",
                    min_confidence=0.60,
                    is_active=True,
                ),
                AlertRule(
                    name="BoJ & Safe-Haven JPY Volatility Alert",
                    pair_symbol="USD/JPY",
                    currency="JPY",
                    min_impact="HIGH",
                    min_confidence=0.55,
                    is_active=True,
                ),
            ]
        )

    db.commit()
    logger.info("Seeded %d articles and %d historical price bars", total_events, len(unique_price_rows))
    return {"articles": total_events, "prices": len(unique_price_rows)}
