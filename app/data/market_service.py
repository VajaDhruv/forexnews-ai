from datetime import datetime, timedelta, timezone
from typing import Any
import numpy as np
import pandas as pd
from sqlalchemy import asc, desc
from sqlalchemy.orm import Session

from app.db.models import CurrencyPair, HistoricalPrice
from app.ml.regime import detect_market_regime

HORIZON_MINUTES: dict[str, int] = {
    "5m": 5,
    "15m": 15,
    "1h": 60,
    "4h": 240,
    "24h": 1440,
}

PIP_SIZE_MAP: dict[str, float] = {
    "EUR/USD": 0.0001,
    "GBP/USD": 0.0001,
    "USD/JPY": 0.01,
    "USD/CHF": 0.0001,
    "USD/CAD": 0.0001,
    "AUD/USD": 0.0001,
    "NZD/USD": 0.0001,
    "EUR/JPY": 0.01,
    "GBP/JPY": 0.01,
    "XAU/USD": 0.1,
}


def get_pip_size(pair_symbol: str) -> float:
    return PIP_SIZE_MAP.get(pair_symbol, 0.0001)


def get_bars_until(
    db: Session,
    pair_symbol: str,
    end_ts: datetime,
    timeframe: str = "1h",
    limit: int = 120,
) -> pd.DataFrame:
    """Fetch historical bars strictly <= end_ts (leakage-free)."""
    rows = (
        db.query(HistoricalPrice)
        .filter(
            HistoricalPrice.pair_symbol == pair_symbol,
            HistoricalPrice.timeframe == timeframe,
            HistoricalPrice.timestamp <= end_ts,
        )
        .order_by(desc(HistoricalPrice.timestamp))
        .limit(limit)
        .all()
    )
    if not rows:
        return pd.DataFrame()
    rows.reverse()
    return pd.DataFrame(
        [
            {
                "timestamp": r.timestamp,
                "open": r.open,
                "high": r.high,
                "low": r.low,
                "close": r.close,
                "volume": r.volume,
                "data_mode": r.data_mode,
            }
            for r in rows
        ]
    )


def compute_indicators_at(
    db: Session,
    pair_symbol: str,
    as_of: datetime,
) -> dict[str, Any]:
    """Compute technical & volatility features strictly from bars <= as_of."""
    df = get_bars_until(db, pair_symbol, as_of, timeframe="1h", limit=100)
    if df.empty or len(df) < 5:
        return {
            "last_price": 1.0,
            "rsi_14": 50.0,
            "atr_14_pips": 12.0,
            "volatility_pct": 0.15,
            "momentum_1h": 0.0,
            "momentum_4h": 0.0,
            "momentum_24h": 0.0,
            "sma_20": 1.0,
            "sma_50": 1.0,
            "regime": detect_market_regime(df),
        }

    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    pip = get_pip_size(pair_symbol)
    last_price = float(close.iloc[-1])

    # RSI(14)
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14, min_periods=3).mean()
    loss = (-delta.clip(upper=0)).rolling(14, min_periods=3).mean()
    rs = gain / loss.replace(0, 1e-8)
    rsi = float((100.0 - (100.0 / (1.0 + rs))).iloc[-1])
    if np.isnan(rsi):
        rsi = 50.0

    # ATR(14)
    prev_c = close.shift(1).fillna(close.iloc[0])
    tr = pd.concat([(high - low).abs(), (high - prev_c).abs(), (low - prev_c).abs()], axis=1).max(axis=1)
    atr = float(tr.rolling(14, min_periods=3).mean().iloc[-1])
    atr_pips = atr / pip

    # Volatility % (annualized-style or 24h realized std)
    rets = close.pct_change().dropna()
    vol_pct = float(rets.tail(24).std() * np.sqrt(24) * 100.0) if len(rets) >= 3 else 0.25

    def mom(bars_back: int) -> float:
        if len(close) <= bars_back:
            return 0.0
        prev = float(close.iloc[-1 - bars_back])
        return ((last_price - prev) / prev) * 100.0 if prev else 0.0

    sma_20 = float(close.tail(20).mean())
    sma_50 = float(close.tail(min(50, len(close))).mean())

    regime = detect_market_regime(df)

    return {
        "last_price": round(last_price, 5),
        "rsi_14": round(rsi, 2),
        "atr_14_pips": round(atr_pips, 2),
        "volatility_pct": round(vol_pct, 3),
        "momentum_1h": round(mom(1), 4),
        "momentum_4h": round(mom(4), 4),
        "momentum_24h": round(mom(24), 4),
        "sma_20": round(sma_20, 5),
        "sma_50": round(sma_50, 5),
        "regime": regime,
    }


def compute_currency_strength(db: Session, as_of: datetime | None = None) -> list[dict[str, Any]]:
    """Compute relative currency strength across 8 major currencies from recent 24h returns."""
    if as_of is None:
        latest = db.query(HistoricalPrice).order_by(desc(HistoricalPrice.timestamp)).first()
        as_of = latest.timestamp if latest else datetime.now(timezone.utc)

    pairs = db.query(CurrencyPair).filter(CurrencyPair.is_active == True).all()  # noqa: E712
    scores: dict[str, list[float]] = {c: [] for c in ["USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"]}

    for p in pairs:
        if p.base_currency not in scores and p.quote_currency not in scores:
            continue
        ind = compute_indicators_at(db, p.symbol, as_of)
        m24 = ind["momentum_24h"]
        if p.base_currency in scores:
            scores[p.base_currency].append(m24)
        if p.quote_currency in scores:
            scores[p.quote_currency].append(-m24)

    result = []
    for ccy, vals in scores.items():
        avg = float(np.mean(vals)) if vals else 0.0
        # Normalize to 0-100 scale centered at 50
        strength_idx = max(5.0, min(95.0, 50.0 + avg * 25.0))
        result.append(
            {
                "currency": ccy,
                "strength_index": round(strength_idx, 1),
                "change_24h_pct": round(avg, 3),
            }
        )
    result.sort(key=lambda x: x["strength_index"], reverse=True)
    return result


def get_event_reaction_window(
    db: Session,
    pair_symbol: str,
    event_ts: datetime,
) -> dict[str, Any]:
    """
    Extract actual timestamped pre-event and post-event price reaction for Market Reaction Replay
    and Historical Reaction Analysis (5m, 15m, 1h, 4h, 24h).
    Only includes intervals supported by actual stored market data.
    """
    pip = get_pip_size(pair_symbol)
    pre_start = event_ts - timedelta(hours=6)
    post_end = event_ts + timedelta(hours=24)

    # Prefer 15m bars for replay curve if available, else 1h bars
    bars_15m = (
        db.query(HistoricalPrice)
        .filter(
            HistoricalPrice.pair_symbol == pair_symbol,
            HistoricalPrice.timeframe == "15m",
            HistoricalPrice.timestamp >= pre_start,
            HistoricalPrice.timestamp <= post_end,
        )
        .order_by(asc(HistoricalPrice.timestamp))
        .all()
    )
    bars_1h = (
        db.query(HistoricalPrice)
        .filter(
            HistoricalPrice.pair_symbol == pair_symbol,
            HistoricalPrice.timeframe == "1h",
            HistoricalPrice.timestamp >= pre_start,
            HistoricalPrice.timestamp <= post_end,
        )
        .order_by(asc(HistoricalPrice.timestamp))
        .all()
    )
    bars_5m = (
        db.query(HistoricalPrice)
        .filter(
            HistoricalPrice.pair_symbol == pair_symbol,
            HistoricalPrice.timeframe == "5m",
            HistoricalPrice.timestamp >= event_ts - timedelta(minutes=30),
            HistoricalPrice.timestamp <= event_ts + timedelta(hours=2),
        )
        .order_by(asc(HistoricalPrice.timestamp))
        .all()
    )

    series_bars = bars_15m if len(bars_15m) >= 8 else bars_1h
    if not series_bars:
        return {"available": False, "pair_symbol": pair_symbol, "horizons": {}, "series": []}

    # Find entry bar closest to event_ts (<= event_ts if possible)
    def _ensure_utc(dt: datetime) -> datetime:
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    ev_utc = _ensure_utc(event_ts)
    pre_bars = [b for b in series_bars if _ensure_utc(b.timestamp) <= ev_utc]
    entry_bar = pre_bars[-1] if pre_bars else series_bars[0]
    entry_price = float(entry_bar.close)

    # Compute horizon reactions strictly from available bars
    horizons: dict[str, dict[str, Any] | None] = {}
    for h_label, mins in HORIZON_MINUTES.items():
        target_ts = ev_utc + timedelta(minutes=mins)
        pool = bars_5m if h_label == "5m" and bars_5m else (bars_15m if h_label in ("15m", "1h") and bars_15m else bars_1h)
        if not pool:
            pool = series_bars

        candidates = [b for b in pool if _ensure_utc(b.timestamp) >= target_ts - timedelta(minutes=max(5, mins // 4)) and _ensure_utc(b.timestamp) <= target_ts + timedelta(minutes=max(15, mins // 2))]
        if not candidates:
            horizons[h_label] = None
            continue
        exit_bar = min(candidates, key=lambda b: abs((_ensure_utc(b.timestamp) - target_ts).total_seconds()))
        exit_price = float(exit_bar.close)
        move_pips = (exit_price - entry_price) / pip

        window_bars = [b for b in pool if ev_utc <= _ensure_utc(b.timestamp) <= _ensure_utc(exit_bar.timestamp)]
        if window_bars:
            max_h = max(float(b.high) for b in window_bars)
            min_l = min(float(b.low) for b in window_bars)
            vol_pips = (max_h - min_l) / pip
            mfe = max(0.0, (max_h - entry_price) / pip) if move_pips >= 0 else max(0.0, (entry_price - min_l) / pip)
            mae = max(0.0, (entry_price - min_l) / pip) if move_pips >= 0 else max(0.0, (max_h - entry_price) / pip)
        else:
            vol_pips = abs(move_pips)
            mfe = max(0.0, move_pips)
            mae = 0.0

        direction = "BULLISH" if move_pips > 2.5 else ("BEARISH" if move_pips < -2.5 else "NEUTRAL")
        horizons[h_label] = {
            "entry_price": round(entry_price, 5),
            "exit_price": round(exit_price, 5),
            "move_pips": round(move_pips, 2),
            "direction": direction,
            "volatility_pips": round(vol_pips, 2),
            "mfe_pips": round(mfe, 2),
            "mae_pips": round(mae, 2),
        }

    # Pre-event vs post-event volatility
    post_bars = [b for b in series_bars if _ensure_utc(b.timestamp) > ev_utc]
    pre_vol = float(np.std([b.close for b in pre_bars[-12:]]) / pip) if len(pre_bars) >= 3 else 0.0
    post_vol = float(np.std([b.close for b in post_bars[:12]]) / pip) if len(post_bars) >= 3 else 0.0

    series = [
        {
            "timestamp": _ensure_utc(b.timestamp).isoformat(),
            "open": round(b.open, 5),
            "high": round(b.high, 5),
            "low": round(b.low, 5),
            "close": round(b.close, 5),
            "pips_from_event": round((b.close - entry_price) / pip, 2),
            "is_post_event": _ensure_utc(b.timestamp) >= ev_utc,
        }
        for b in series_bars
    ]

    return {
        "available": True,
        "pair_symbol": pair_symbol,
        "event_timestamp": ev_utc.isoformat(),
        "entry_price": round(entry_price, 5),
        "pre_event_volatility_pips": round(pre_vol, 2),
        "post_event_volatility_pips": round(post_vol, 2),
        "horizons": horizons,
        "series": series,
    }
