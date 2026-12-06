import logging
from datetime import datetime, timezone
from typing import Any
import feedparser
import requests

from app.config import settings

logger = logging.getLogger(__name__)


class DataAdapterStatus:
    def __init__(self, name: str, configured: bool, status: str, detail: str = "") -> None:
        self.name = name
        self.configured = configured
        self.status = status
        self.detail = detail

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "configured": self.configured,
            "status": self.status,
            "detail": self.detail,
        }


class FinnhubAdapter:
    name = "Finnhub News API"

    def is_configured(self) -> bool:
        return bool(settings.FINNHUB_API_KEY)

    def fetch_forex_news(self, limit: int = 15) -> list[dict[str, Any]]:
        if not self.is_configured():
            return []
        try:
            resp = requests.get(
                "https://finnhub.io/api/v1/news",
                params={"category": "forex", "token": settings.FINNHUB_API_KEY},
                timeout=8,
            )
            resp.raise_for_status()
            items = resp.json()[:limit]
            out = []
            for item in items:
                ts = datetime.fromtimestamp(item.get("datetime", 0), tz=timezone.utc)
                out.append(
                    {
                        "external_id": str(item.get("id", "")),
                        "title": item.get("headline", "").strip(),
                        "summary": item.get("summary", "").strip(),
                        "url": item.get("url", ""),
                        "source_name": item.get("source", "Finnhub"),
                        "published_at": ts,
                        "data_mode": "LIVE",
                    }
                )
            return [x for x in out if x["title"]]
        except Exception as exc:
            logger.warning("Finnhub fetch failed: %s", exc)
            return []


class RSSNewsAdapter:
    name = "Public Central Bank & FX RSS"
    FEEDS = [
        ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml"),
        ("ECB Press", "https://www.ecb.europa.eu/rss/press.html"),
    ]

    def fetch_rss_news(self, limit_per_feed: int = 5) -> list[dict[str, Any]]:
        if settings.APP_MODE != "LIVE":
            return []
        results: list[dict[str, Any]] = []
        for source_name, url in self.FEEDS:
            try:
                parsed = feedparser.parse(url)
                for entry in parsed.entries[:limit_per_feed]:
                    pub = datetime.now(timezone.utc)
                    if getattr(entry, "published_parsed", None):
                        pub = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                    results.append(
                        {
                            "external_id": getattr(entry, "id", getattr(entry, "link", "")),
                            "title": getattr(entry, "title", "").strip(),
                            "summary": getattr(entry, "summary", "")[:600].strip(),
                            "url": getattr(entry, "link", ""),
                            "source_name": source_name,
                            "published_at": pub,
                            "data_mode": "LIVE",
                        }
                    )
            except Exception as exc:
                logger.warning("RSS feed %s failed: %s", source_name, exc)
        return [x for x in results if x["title"]]


class AlphaVantageAdapter:
    name = "Alpha Vantage FX API"

    def is_configured(self) -> bool:
        return bool(settings.ALPHA_VANTAGE_API_KEY)


class TwelveDataAdapter:
    name = "Twelve Data FX API"

    def is_configured(self) -> bool:
        return bool(settings.TWELVE_DATA_API_KEY)


class YahooFinanceAdapter:
    name = "Yahoo Finance Historical FX"
    TICKER_MAP = {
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
    }

    def fetch_recent_1h(self, pair_symbol: str, period: str = "5d") -> list[dict[str, Any]]:
        if settings.APP_MODE != "LIVE":
            return []
        ticker = self.TICKER_MAP.get(pair_symbol)
        if not ticker:
            return []
        try:
            import yfinance as yf

            df = yf.download(ticker, period=period, interval="1h", progress=False, auto_adjust=False)
            if df is None or df.empty:
                return []
            bars = []
            for idx, row in df.iterrows():
                ts = idx.to_pydatetime()
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                bars.append(
                    {
                        "pair_symbol": pair_symbol,
                        "timestamp": ts.astimezone(timezone.utc),
                        "timeframe": "1h",
                        "open": float(row["Open"].iloc[0] if hasattr(row["Open"], "iloc") else row["Open"]),
                        "high": float(row["High"].iloc[0] if hasattr(row["High"], "iloc") else row["High"]),
                        "low": float(row["Low"].iloc[0] if hasattr(row["Low"], "iloc") else row["Low"]),
                        "close": float(row["Close"].iloc[0] if hasattr(row["Close"], "iloc") else row["Close"]),
                        "volume": float(row.get("Volume", 0.0).iloc[0] if hasattr(row.get("Volume", 0.0), "iloc") else row.get("Volume", 0.0)),
                        "data_source": "YahooFinance",
                        "data_mode": "LIVE",
                    }
                )
            return bars
        except Exception as exc:
            logger.warning("Yahoo Finance fetch failed for %s: %s", pair_symbol, exc)
            return []


def get_all_adapter_statuses() -> list[dict[str, Any]]:
    finnhub = FinnhubAdapter()
    av = AlphaVantageAdapter()
    td = TwelveDataAdapter()
    return [
        DataAdapterStatus(
            finnhub.name,
            finnhub.is_configured(),
            "CONNECTED" if finnhub.is_configured() and settings.APP_MODE == "LIVE" else ("STANDBY (DEMO/HISTORICAL)" if not finnhub.is_configured() else "CONFIGURED"),
            "Provide FINNHUB_API_KEY in .env for live news streaming" if not finnhub.is_configured() else "API key detected",
        ).to_dict(),
        DataAdapterStatus(
            av.name,
            av.is_configured(),
            "CONFIGURED" if av.is_configured() else "STANDBY (NO KEY)",
            "Optional live FX rates adapter",
        ).to_dict(),
        DataAdapterStatus(
            td.name,
            td.is_configured(),
            "CONFIGURED" if td.is_configured() else "STANDBY (NO KEY)",
            "Optional intraday FX adapter",
        ).to_dict(),
        DataAdapterStatus(
            "Public Central Bank RSS (Fed/ECB)",
            True,
            "ACTIVE" if settings.APP_MODE == "LIVE" else "STANDBY (DEMO MODE)",
            "Zero-key official central bank feeds",
        ).to_dict(),
        DataAdapterStatus(
            "Local Historical & Demo FX Store",
            True,
            "OPERATIONAL",
            f"Active mode: {settings.APP_MODE}",
        ).to_dict(),
    ]
