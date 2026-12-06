import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
import numpy as np
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.config import settings
from app.data.market_service import get_pip_size
from app.db.database import SessionLocal
from app.db.models import CurrencyPair, HistoricalPrice

logger = logging.getLogger(__name__)


IST = timezone(timedelta(hours=5, minutes=30))


def get_forex_market_status(now_utc: datetime | None = None) -> dict[str, Any]:
    """
    Determine real global Forex spot market hours (Sunday 22:00 UTC / Mon 03:30 IST
    to Friday 22:00 UTC / Sat 03:30 IST) and active trading sessions, formatted in IST.
    """
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    else:
        now = now.astimezone(timezone.utc)

    now_ist = now.astimezone(IST)
    wd = now.weekday()  # Mon=0 .. Fri=4, Sat=5, Sun=6
    hour = now.hour + now.minute / 60.0

    is_open = True
    if wd == 4 and hour >= 22.0:
        is_open = False
    elif wd == 5:
        is_open = False
    elif wd == 6 and hour < 22.0:
        is_open = False

    # Compute next open / close countdown
    if not is_open:
        days_until_sun = (6 - wd) % 7
        next_open = (now + timedelta(days=days_until_sun)).replace(hour=22, minute=0, second=0, microsecond=0)
        if next_open <= now:
            next_open += timedelta(days=7)
        diff = next_open - now
        hrs, rem = divmod(int(diff.total_seconds()), 3600)
        mins = rem // 60
        reason = f"Weekend Closure (Opens Mon 03:30 AM IST — in {hrs}h {mins}m)"
    else:
        reason = "Global Interbank FX Market Open (IST)"

    active_sessions: list[str] = []
    if is_open:
        if hour >= 22.0 or hour < 7.0:
            active_sessions.append("Sydney")
        if 0.0 <= hour < 9.0:
            active_sessions.append("Tokyo")
        if 8.0 <= hour < 17.0:
            active_sessions.append("London")
        if 13.0 <= hour < 22.0:
            active_sessions.append("New York")

    return {
        "is_open": is_open,
        "status_label": "OPEN" if is_open else "MARKET CLOSED",
        "reason": reason,
        "active_sessions": active_sessions,
        "utc_time": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "ist_time": now_ist.strftime("%d %b %Y, %I:%M:%S %p IST"),
    }


class LiveTickEngine:
    """Maintains latest quotes and generates 1-second live updates when market is open."""

    def __init__(self) -> None:
        self.quotes: dict[str, dict[str, Any]] = {}
        self.rng = np.random.default_rng()
        self.initialized = False
        self._last_real_fetch: float = 0.0

    def initialize_from_db(self, db: Session) -> None:
        pairs = db.query(CurrencyPair).filter(CurrencyPair.is_active == True).all()  # noqa: E712
        for p in pairs:
            last_bar = (
                db.query(HistoricalPrice)
                .filter(HistoricalPrice.pair_symbol == p.symbol)
                .order_by(desc(HistoricalPrice.timestamp))
                .first()
            )
            price = float(last_bar.close) if last_bar else 1.0
            self.quotes[p.symbol] = {
                "pair_symbol": p.symbol,
                "price": round(price, 5),
                "prev_price": round(price, 5),
                "change_pips": 0.0,
                "direction": "FLAT",
                "spread_pips": p.spread_pips,
                "data_mode": settings.APP_MODE,
            }
        self.initialized = True
        import threading
        threading.Thread(target=self._refresh_real_prices_bg, daemon=True).start()
        if settings.FINNHUB_API_KEY:
            threading.Thread(target=self._start_finnhub_ws_thread, daemon=True).start()

    def _start_finnhub_ws_thread(self) -> None:
        """Run Finnhub real-time WebSocket listener in a dedicated background thread."""
        import json
        import time
        import websocket

        symbol_map = {
            "OANDA:EUR_USD": "EUR/USD",
            "OANDA:GBP_USD": "GBP/USD",
            "OANDA:USD_JPY": "USD/JPY",
            "OANDA:USD_CHF": "USD/CHF",
            "OANDA:USD_CAD": "USD/CAD",
            "OANDA:AUD_USD": "AUD/USD",
            "OANDA:NZD_USD": "NZD/USD",
            "OANDA:EUR_JPY": "EUR/JPY",
            "OANDA:GBP_JPY": "GBP/JPY",
            "OANDA:XAU_USD": "XAU/USD",
        }
        ws_url = f"wss://ws.finnhub.io?token={settings.FINNHUB_API_KEY}"

        while True:
            try:
                ws = websocket.create_connection(ws_url, timeout=10)
                for fh_sym in symbol_map:
                    ws.send(json.dumps({"type": "subscribe", "symbol": fh_sym}))
                logger.info("Connected to Finnhub real-time FX WebSocket")
                while True:
                    raw = ws.recv()
                    if not raw:
                        break
                    msg = json.loads(raw)
                    if msg.get("type") == "trade":
                        for tick in msg.get("data", []):
                            pair = symbol_map.get(tick.get("s"))
                            price = tick.get("p")
                            if pair and price and pair in self.quotes:
                                new_p = round(float(price), 5)
                                prev = self.quotes[pair]["price"]
                                pip = get_pip_size(pair)
                                self.quotes[pair]["prev_price"] = prev
                                self.quotes[pair]["price"] = new_p
                                self.quotes[pair]["change_pips"] = round((new_p - prev) / pip, 2)
                                self.quotes[pair]["direction"] = "UP" if new_p > prev else ("DOWN" if new_p < prev else "FLAT")
                                self.quotes[pair]["data_mode"] = "FINNHUB_WS"
            except Exception as exc:
                logger.warning("Finnhub WS reconnecting in 10s: %s", exc)
                time.sleep(10)

    def _refresh_real_prices_bg(self) -> None:
        real_quotes = self._fetch_real_fx_prices()
        for sym, price in real_quotes.items():
            if sym in self.quotes and price > 0:
                self.quotes[sym]["prev_price"] = self.quotes[sym]["price"]
                self.quotes[sym]["price"] = round(price, 5)
                self.quotes[sym]["data_mode"] = "LIVE_MARKET"

    def _fetch_real_fx_prices(self) -> dict[str, float]:
        """Fetch real latest FX/Gold prices from Twelve Data, ForexRateAPI, and public fallbacks."""
        import requests

        out: dict[str, float] = {}

        # 1. Twelve Data batch price endpoint (1 request for all 10 pairs including XAU/USD)
        if settings.TWELVE_DATA_API_KEY:
            try:
                syms = "EUR/USD,GBP/USD,USD/JPY,USD/CHF,USD/CAD,AUD/USD,NZD/USD,EUR/JPY,GBP/JPY,XAU/USD"
                r_td = requests.get(
                    "https://api.twelvedata.com/price",
                    params={"symbol": syms, "apikey": settings.TWELVE_DATA_API_KEY},
                    timeout=5,
                )
                if r_td.ok:
                    data_td = r_td.json()
                    for sym in syms.split(","):
                        item = data_td.get(sym, {})
                        if isinstance(item, dict) and item.get("price"):
                            out[sym] = float(item["price"])
            except Exception as exc:
                logger.warning("Twelve Data fetch failed: %s", exc)

        # 2. ForexRateAPI (1 request for any missing pairs)
        if len(out) < 10 and settings.FOREXRATE_API_KEY:
            try:
                r_fr = requests.get(
                    "https://api.forexrateapi.com/v1/latest",
                    params={
                        "api_key": settings.FOREXRATE_API_KEY,
                        "base": "USD",
                        "currencies": "EUR,GBP,JPY,CHF,CAD,AUD,NZD,XAU",
                    },
                    timeout=5,
                )
                if r_fr.ok:
                    rates = r_fr.json().get("rates", {})
                    if "EUR/USD" not in out and rates.get("EUR"):
                        out["EUR/USD"] = 1.0 / float(rates["EUR"])
                    if "GBP/USD" not in out and rates.get("GBP"):
                        out["GBP/USD"] = 1.0 / float(rates["GBP"])
                    if "USD/JPY" not in out and rates.get("JPY"):
                        out["USD/JPY"] = float(rates["JPY"])
                    if "USD/CHF" not in out and rates.get("CHF"):
                        out["USD/CHF"] = float(rates["CHF"])
                    if "USD/CAD" not in out and rates.get("CAD"):
                        out["USD/CAD"] = float(rates["CAD"])
                    if "AUD/USD" not in out and rates.get("AUD"):
                        out["AUD/USD"] = 1.0 / float(rates["AUD"])
                    if "NZD/USD" not in out and rates.get("NZD"):
                        out["NZD/USD"] = 1.0 / float(rates["NZD"])
                    if "EUR/JPY" not in out and rates.get("EUR") and rates.get("JPY"):
                        out["EUR/JPY"] = float(rates["JPY"]) / float(rates["EUR"])
                    if "GBP/JPY" not in out and rates.get("GBP") and rates.get("JPY"):
                        out["GBP/JPY"] = float(rates["JPY"]) / float(rates["GBP"])
                    if "XAU/USD" not in out and rates.get("XAU"):
                        out["XAU/USD"] = 1.0 / float(rates["XAU"])
            except Exception as exc:
                logger.warning("ForexRateAPI fetch failed: %s", exc)

        # 3. Public fallback via open.er-api.com + gold-api.com
        if len(out) < 10:
            try:
                r = requests.get("https://open.er-api.com/v6/latest/USD", timeout=4)
                if r.ok:
                    rates = r.json().get("rates", {})
                    if "EUR/USD" not in out and rates.get("EUR"):
                        out["EUR/USD"] = 1.0 / float(rates["EUR"])
                    if "GBP/USD" not in out and rates.get("GBP"):
                        out["GBP/USD"] = 1.0 / float(rates["GBP"])
                    if "USD/JPY" not in out and rates.get("JPY"):
                        out["USD/JPY"] = float(rates["JPY"])
                    if "USD/CHF" not in out and rates.get("CHF"):
                        out["USD/CHF"] = float(rates["CHF"])
                    if "USD/CAD" not in out and rates.get("CAD"):
                        out["USD/CAD"] = float(rates["CAD"])
                    if "AUD/USD" not in out and rates.get("AUD"):
                        out["AUD/USD"] = 1.0 / float(rates["AUD"])
                    if "NZD/USD" not in out and rates.get("NZD"):
                        out["NZD/USD"] = 1.0 / float(rates["NZD"])
                    if "EUR/JPY" not in out and rates.get("EUR") and rates.get("JPY"):
                        out["EUR/JPY"] = float(rates["JPY"]) / float(rates["EUR"])
                    if "GBP/JPY" not in out and rates.get("GBP") and rates.get("JPY"):
                        out["GBP/JPY"] = float(rates["JPY"]) / float(rates["GBP"])
            except Exception as exc:
                logger.warning("open.er-api.com fetch failed: %s", exc)

        if "XAU/USD" not in out:
            try:
                rg = requests.get("https://api.gold-api.com/price/XAU", timeout=4)
                if rg.ok:
                    gp = rg.json().get("price")
                    if gp and float(gp) > 500:
                        out["XAU/USD"] = float(gp)
            except Exception as exc:
                logger.warning("gold-api.com fetch failed: %s", exc)

        logger.info("Fetched real market prices for %d/10 pairs", len(out))
        return out

    def step_1s(self) -> dict[str, Any]:
        if not self.initialized:
            db = SessionLocal()
            try:
                self.initialize_from_db(db)
            finally:
                db.close()

        mkt = get_forex_market_status()
        import time
        import threading
        if mkt["is_open"] and (time.time() - self._last_real_fetch > 15.0):
            self._last_real_fetch = time.time()
            threading.Thread(target=self._refresh_real_prices_bg, daemon=True).start()

        if mkt["is_open"]:
            for sym, q in self.quotes.items():
                pip = get_pip_size(sym)
                prev = q["price"]
                delta_pips = float(self.rng.normal(0.0, 0.45))
                new_p = max(pip * 10, prev + delta_pips * pip)
                q["prev_price"] = prev
                q["price"] = round(new_p, 5)
                q["change_pips"] = round((new_p - prev) / pip, 2)
                q["direction"] = "UP" if new_p > prev else ("DOWN" if new_p < prev else "FLAT")
                q["data_mode"] = settings.APP_MODE
        else:
            # Market is closed: freeze prices and explicitly mark FLAT / CLOSED
            for q in self.quotes.values():
                q["prev_price"] = q["price"]
                q["change_pips"] = 0.0
                q["direction"] = "CLOSED"

        return {
            "market_status": mkt,
            "quotes": list(self.quotes.values()),
            "app_mode": settings.APP_MODE,
        }


live_tick_engine = LiveTickEngine()
