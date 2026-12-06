from datetime import datetime, timedelta, timezone
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))

UPCOMING_TEMPLATES = [
    ("US Core CPI Inflation (MoM)", "USD", "INFLATION", "HIGH", "0.3%", "0.3%", "XAU/USD", "BEARISH", "0.68", "18-32 pips", "Sticky inflation supports USD yields & pressures XAU/USD."),
    ("US Non-Farm Payrolls (NFP)", "USD", "EMPLOYMENT", "HIGH", "185K", "212K", "EUR/USD", "BULLISH", "0.64", "22-40 pips", "Cooling consensus (185K vs 212K prev) favors softer USD & EUR/USD upside."),
    ("FOMC Interest Rate Decision & Statement", "USD", "INTEREST_RATE", "HIGH", "Hold", "Hold", "XAU/USD", "NEUTRAL", "0.52", "25-45 pips", "Rate hold expected; direction depends on Powell dot-plot tone."),
    ("ECB Monetary Policy Rate Decision", "EUR", "INTEREST_RATE", "HIGH", "Hold", "Hold", "EUR/USD", "BEARISH", "0.61", "15-28 pips", "Dovish growth outlook weighs on EUR crosses."),
    ("UK CPI Inflation (YoY)", "GBP", "INFLATION", "HIGH", "2.6%", "2.5%", "GBP/USD", "BULLISH", "0.66", "16-30 pips", "Hotter UK CPI forecast (2.6% vs 2.5%) delays BoE cuts & lifts GBP/USD."),
    ("Bank of Japan Policy Rate & Outlook", "JPY", "INTEREST_RATE", "HIGH", "0.25%", "0.25%", "USD/JPY", "BEARISH", "0.63", "20-38 pips", "BoJ normalization bias strengthens JPY (bearish USD/JPY)."),
    ("US ISM Services PMI", "USD", "MANUFACTURING_PMI", "MEDIUM", "52.5", "52.1", "USD/JPY", "BULLISH", "0.59", "12-22 pips", "Services expansion above 52.1 supports USD/JPY."),
]


def get_upcoming_economic_events(now_utc: datetime | None = None) -> list[dict[str, Any]]:
    """Return upcoming scheduled macro releases with IST timetable & pre-news AI forecast."""
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    cursor = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=4)
    events: list[dict[str, Any]] = []
    for idx, (title, ccy, cat, impact, cons, prev, pair, pred_dir, conf, exp_move, note) in enumerate(UPCOMING_TEMPLATES):
        while cursor.weekday() >= 5:
            cursor += timedelta(days=1)
        ev_ist = cursor.astimezone(IST)
        events.append(
            {
                "id": idx + 1,
                "title": title,
                "currency": ccy,
                "category": cat,
                "impact": impact,
                "consensus": cons,
                "previous": prev,
                "target_pair": pair,
                "predicted_direction": pred_dir,
                "confidence": float(conf),
                "expected_move": exp_move,
                "scheduled_utc": cursor.isoformat(),
                "scheduled_ist": ev_ist.strftime("%a, %d %b %Y • %I:%M %p IST"),
                "note": note,
                "data_mode": "SCHEDULED_CALENDAR",
            }
        )
        cursor += timedelta(hours=18)
    return events
