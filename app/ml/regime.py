from typing import Any
import numpy as np
import pandas as pd


def detect_market_regime(
    df_bars: pd.DataFrame,
    jpy_momentum: float = 0.0,
    aud_momentum: float = 0.0,
) -> dict[str, Any]:
    """
    Detect Market Regime strictly using historical bars up to the evaluation timestamp:
    - Trend Regime: TRENDING vs RANGING (SMA20/SMA50 separation + directional efficiency)
    - Volatility Regime: HIGH_VOL vs LOW_VOL (current ATR vs rolling median ATR)
    - Risk Regime: RISK_ON vs RISK_OFF vs NEUTRAL (safe-haven JPY vs risk-sensitive AUD)
    """
    if df_bars is None or len(df_bars) < 25:
        return {
            "trend_regime": "RANGING",
            "volatility_regime": "LOW_VOL",
            "risk_regime": "NEUTRAL",
            "regime_label": "RANGING_LOW_VOL_NEUTRAL",
            "adx_value": 18.0,
            "atr_ratio": 1.0,
            "confidence": 0.45,
        }

    close = df_bars["close"].astype(float)
    high = df_bars["high"].astype(float)
    low = df_bars["low"].astype(float)

    # True Range & ATR(14)
    prev_close = close.shift(1).fillna(close.iloc[0])
    tr = pd.concat(
        [
            (high - low).abs(),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    atr_series = tr.rolling(14, min_periods=5).mean().bfill()
    current_atr = float(atr_series.iloc[-1])
    median_atr = float(atr_series.tail(60).median()) or current_atr or 1e-6
    atr_ratio = current_atr / median_atr

    volatility_regime = "HIGH_VOL" if atr_ratio >= 1.18 else "LOW_VOL"

    # Trend strength via SMA20/SMA50 separation & Kaufman Efficiency Ratio (KER)
    sma20 = float(close.tail(20).mean())
    sma50 = float(close.tail(min(50, len(close))).mean())
    net_change = abs(float(close.iloc[-1] - close.iloc[-min(20, len(close))]))
    sum_abs_changes = float(close.diff().abs().tail(20).sum()) or 1e-8
    efficiency_ratio = net_change / sum_abs_changes
    sma_sep_pct = abs(sma20 - sma50) / (sma50 or 1.0) * 100.0

    adx_proxy = min(60.0, 12.0 + efficiency_ratio * 45.0 + sma_sep_pct * 8.0)
    trend_regime = "TRENDING" if adx_proxy >= 24.0 else "RANGING"

    # Risk-On / Risk-Off proxy
    risk_spread = aud_momentum - jpy_momentum
    if risk_spread > 0.15:
        risk_regime = "RISK_ON"
    elif risk_spread < -0.15:
        risk_regime = "RISK_OFF"
    else:
        risk_regime = "NEUTRAL"

    regime_label = f"{trend_regime}_{volatility_regime}_{risk_regime}"
    conf = min(0.95, 0.55 + 0.15 * abs(atr_ratio - 1.0) + 0.25 * efficiency_ratio)

    return {
        "trend_regime": trend_regime,
        "volatility_regime": volatility_regime,
        "risk_regime": risk_regime,
        "regime_label": regime_label,
        "adx_value": round(float(adx_proxy), 2),
        "atr_ratio": round(float(atr_ratio), 3),
        "confidence": round(float(conf), 3),
    }
