import time
from typing import Any
import numpy as np
import pandas as pd

_TD_CACHE: dict[str, tuple[float, pd.DataFrame]] = {}

TD_INTERVAL_MAP = {
    "1m": "1min",
    "5m": "5min",
    "15m": "15min",
    "30m": "30min",
    "1h": "1h",
    "2h": "2h",
    "4h": "4h",
    "1d": "1day",
    "1w": "1week",
    "1M": "1month",
}


def fetch_live_ohlcv_bars(pair_symbol: str, interval: str = "1h", outputsize: int = 80) -> pd.DataFrame | None:
    """Fetch real latest OHLCV candles from Twelve Data, with yfinance fallback (2-min cache)."""
    from app.config import settings

    td_interval = TD_INTERVAL_MAP.get(interval, interval)
    cache_key = f"{pair_symbol}:{td_interval}"
    now = time.time()
    if cache_key in _TD_CACHE:
        ts, cached_df = _TD_CACHE[cache_key]
        if now - ts < 120:
            return cached_df

    # 1. Try Twelve Data if key is configured (skip if weekend flat noise)
    if settings.TWELVE_DATA_API_KEY:
        try:
            import requests
            r = requests.get(
                "https://api.twelvedata.com/time_series",
                params={
                    "symbol": pair_symbol,
                    "interval": td_interval,
                    "outputsize": outputsize,
                    "apikey": settings.TWELVE_DATA_API_KEY,
                },
                timeout=5,
            )
            if r.ok:
                values = r.json().get("values")
                if values:
                    df = pd.DataFrame(values)
                    if "datetime" in df.columns:
                        df = df.sort_values("datetime").reset_index(drop=True)
                    else:
                        df = df.iloc[::-1].reset_index(drop=True)
                    for col in ("open", "high", "low", "close"):
                        df[col] = df[col].astype(float)
                    # Reject flat weekend noise (e.g. <0.05% total range across 60 bars)
                    total_range_pct = (df["high"].max() - df["low"].min()) / (df["close"].mean() or 1.0)
                    if total_range_pct >= 0.0008:
                        _TD_CACHE[cache_key] = (now, df)
                        return df
        except Exception:
            pass

    # 2. Fallback to yfinance for real OHLCV candles across all 10 pairs
    yf_map = {
        "EUR/USD": "EURUSD=X",
        "GBP/USD": "GBPUSD=X",
        "USD/JPY": "USDJPY=X",
        "USD/CHF": "USDCHF=X",
        "USD/CAD": "USDCAD=X",
        "AUD/USD": "AUDUSD=X",
        "NZD/USD": "NZDUSD=X",
        "EUR/JPY": "EURJPY=X",
        "GBP/JPY": "GBPJPY=X",
        "XAU/USD": "GC=F",
        "BTC/USD": "BTC-USD",
    }
    yf_interval_map = {
        "1m": ("1d", "1m"),
        "5m": ("5d", "5m"),
        "15m": ("5d", "15m"),
        "30m": ("1mo", "30m"),
        "1h": ("1mo", "1h"),
        "2h": ("1mo", "1h"),
        "4h": ("3mo", "1h"),
        "1d": ("6mo", "1d"),
        "1w": ("2y", "1wk"),
        "1M": ("5y", "1mo"),
    }
    tkr = yf_map.get(pair_symbol)
    if tkr:
        try:
            import yfinance as yf
            period, yf_int = yf_interval_map.get(interval, ("1mo", "1h"))
            hist = yf.Ticker(tkr).history(period=period, interval=yf_int)
            if hist is not None and not hist.empty:
                hist = hist.tail(outputsize).reset_index()
                dt_col = "Datetime" if "Datetime" in hist.columns else "Date"
                df = pd.DataFrame(
                    {
                        "datetime": hist[dt_col].astype(str),
                        "open": hist["Open"].astype(float),
                        "high": hist["High"].astype(float),
                        "low": hist["Low"].astype(float),
                        "close": hist["Close"].astype(float),
                    }
                )
                _TD_CACHE[cache_key] = (now, df)
                return df
        except Exception:
            pass

    return None


def analyze_smc_ict(df_bars: pd.DataFrame, pip_size: float = 0.0001) -> dict[str, Any]:
    """
    Algorithmic Smart Money Concepts (SMC) & ICT Price-Action Analyzer:
    - Support & Resistance (swing highs / swing lows)
    - Fair Value Gaps (FVG): 3-candle imbalances (Bullish: low[i] > high[i-2], Bearish: high[i] < low[i-2])
    - Order Blocks (OB): Last opposing candle prior to strong displacement (> 1.5x ATR)
    - Market Structure (BOS / MSS): Price vs recent swing high/low
    - Overall SMC/ICT Bias & Confluence Score [-1.0, +1.0]
    """
    if df_bars is None or len(df_bars) < 20:
        return {
            "available": False,
            "smc_bias": "NEUTRAL",
            "confluence_score": 0.0,
            "support_levels": [],
            "resistance_levels": [],
            "bullish_fvg_count": 0,
            "bearish_fvg_count": 0,
            "nearest_bullish_ob": None,
            "nearest_bearish_ob": None,
            "structure": "RANGING",
            "signals": ["Insufficient bars for SMC/ICT analysis"],
        }

    df = df_bars.tail(80).reset_index(drop=True)
    o = df["open"].astype(float).values
    h = df["high"].astype(float).values
    l = df["low"].astype(float).values
    c = df["close"].astype(float).values
    last_close = float(c[-1])

    # ATR(14) for displacement detection
    tr = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])))
    atr = float(np.mean(tr[-14:])) if len(tr) >= 14 else float(np.mean(tr))

    # 1. Swing Highs (Resistance) & Swing Lows (Support)
    resistances: list[float] = []
    supports: list[float] = []
    for i in range(2, len(df) - 2):
        if h[i] > h[i - 1] and h[i] > h[i - 2] and h[i] > h[i + 1] and h[i] > h[i + 2]:
            resistances.append(round(float(h[i]), 5))
        if l[i] < l[i - 1] and l[i] < l[i - 2] and l[i] < l[i + 1] and l[i] < l[i + 2]:
            supports.append(round(float(l[i]), 5))

    resistances = sorted(set(resistances))[-3:]
    supports = sorted(set(supports))[:3]

    # 2. Fair Value Gaps (FVG) in last 30 candles
    bull_fvgs: list[dict[str, float]] = []
    bear_fvgs: list[dict[str, float]] = []
    start_fvg = max(2, len(df) - 30)
    for i in range(start_fvg, len(df)):
        if l[i] > h[i - 2]:
            bull_fvgs.append({"low": round(float(h[i - 2]), 5), "high": round(float(l[i]), 5)})
        elif h[i] < l[i - 2]:
            bear_fvgs.append({"low": round(float(h[i]), 5), "high": round(float(l[i - 2]), 5)})

    # 3. Order Blocks (OB): opposing candle before strong displacement
    bull_ob: dict[str, float] | None = None
    bear_ob: dict[str, float] | None = None
    for i in range(max(1, len(df) - 25), len(df) - 1):
        body_next = abs(c[i + 1] - o[i + 1])
        if body_next >= 1.3 * atr:
            if c[i] < o[i] and c[i + 1] > o[i + 1]:
                bull_ob = {"low": round(float(l[i]), 5), "high": round(float(h[i]), 5)}
            elif c[i] > o[i] and c[i + 1] < o[i + 1]:
                bear_ob = {"low": round(float(l[i]), 5), "high": round(float(h[i]), 5)}

    # 4. Market Structure (BOS / MSS)
    recent_high = float(np.max(h[-20:-1]))
    recent_low = float(np.min(l[-20:-1]))
    if last_close > recent_high:
        structure = "BULLISH_BOS"
    elif last_close < recent_low:
        structure = "BEARISH_BOS"
    elif last_close > float(np.mean(c[-20:])):
        structure = "BULLISH_STRUCTURE"
    else:
        structure = "BEARISH_STRUCTURE"

    # 5. Confluence score [-1, +1]
    score = 0.0
    signals: list[str] = []

    if structure in ("BULLISH_BOS", "BULLISH_STRUCTURE"):
        score += 0.30
        signals.append(f"Market Structure: {structure}")
    else:
        score -= 0.30
        signals.append(f"Market Structure: {structure}")

    if len(bull_fvgs) > len(bear_fvgs):
        score += 0.25
        signals.append(f"Bullish FVG imbalance dominance ({len(bull_fvgs)} bull vs {len(bear_fvgs)} bear)")
    elif len(bear_fvgs) > len(bull_fvgs):
        score -= 0.25
        signals.append(f"Bearish FVG imbalance dominance ({len(bear_fvgs)} bear vs {len(bull_fvgs)} bull)")

    if bull_ob and last_close >= bull_ob["low"]:
        score += 0.20
        signals.append(f"Bullish Order Block support zone [{bull_ob['low']} - {bull_ob['high']}]")
    if bear_ob and last_close <= bear_ob["high"]:
        score -= 0.20
        signals.append(f"Bearish Order Block supply zone [{bear_ob['low']} - {bear_ob['high']}]")

    if supports and abs(last_close - supports[-1]) / pip_size < 25:
        score += 0.15
        signals.append(f"Near Support level {supports[-1]}")
    if resistances and abs(resistances[0] - last_close) / pip_size < 25:
        score -= 0.15
        signals.append(f"Near Resistance level {resistances[0]}")

    score = max(-1.0, min(1.0, score))
    bias = "BULLISH" if score >= 0.2 else ("BEARISH" if score <= -0.2 else "NEUTRAL")

    return {
        "available": True,
        "smc_bias": bias,
        "confluence_score": round(score, 3),
        "support_levels": supports,
        "resistance_levels": resistances,
        "bullish_fvg_count": len(bull_fvgs),
        "bearish_fvg_count": len(bear_fvgs),
        "nearest_bullish_ob": bull_ob,
        "nearest_bearish_ob": bear_ob,
        "structure": structure,
        "signals": signals,
    }


def compute_trade_setup(df_bars: pd.DataFrame, smc: dict[str, Any], pip_size: float = 0.0001) -> dict[str, Any]:
    """Compute educational SMC/ICT Entry, Stop Loss (SL), and Take Profit (TP) levels."""
    if df_bars is None or df_bars.empty or not smc.get("available"):
        return {"signal": "WAIT", "entry": None, "sl": None, "tp": None, "risk_reward": "N/A"}

    c = df_bars["close"].astype(float).values
    h = df_bars["high"].astype(float).values
    l = df_bars["low"].astype(float).values
    entry = float(c[-1])
    tr = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])))
    atr = float(np.mean(tr[-14:])) if len(tr) >= 14 else max(pip_size * 10, float(np.mean(h - l)))

    bias = smc["smc_bias"]
    conf_score = abs(float(smc.get("confluence_score", 0.0)))
    # High-selectivity filter: require strong multi-factor SMC/ICT confluence (>= 0.50)
    if bias == "BULLISH" and conf_score >= 0.50:
        sl_cand = smc["nearest_bullish_ob"]["low"] if smc.get("nearest_bullish_ob") else (entry - 1.5 * atr)
        sl = min(entry - 0.8 * atr, float(sl_cand) - 0.3 * atr)
        risk = max(pip_size * 5, entry - sl)
        tp = entry + 2.0 * risk
        return {
            "signal": "LONG",
            "entry": round(entry, 5),
            "sl": round(sl, 5),
            "tp": round(tp, 5),
            "risk_reward": "1:2.0",
        }
    if bias == "BEARISH" and conf_score >= 0.50:
        sl_cand = smc["nearest_bearish_ob"]["high"] if smc.get("nearest_bearish_ob") else (entry + 1.5 * atr)
        sl = max(entry + 0.8 * atr, float(sl_cand) + 0.3 * atr)
        risk = max(pip_size * 5, sl - entry)
        tp = entry - 2.0 * risk
        return {
            "signal": "SHORT",
            "entry": round(entry, 5),
            "sl": round(sl, 5),
            "tp": round(tp, 5),
            "risk_reward": "1:2.0",
        }
    return {"signal": "WAIT", "entry": round(entry, 5), "sl": None, "tp": None, "risk_reward": "N/A"}
