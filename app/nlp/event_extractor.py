import re
from typing import Any
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

_analyzer = SentimentIntensityAnalyzer()

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "INFLATION": ["cpi", "inflation", "pce", "ppi", "consumer price", "core inflation", "price index", "disinflation"],
    "INTEREST_RATE": ["rate hike", "rate cut", "interest rate", "basis points", "bps", "policy rate", "fed funds", "refinancing rate", "terminal rate"],
    "EMPLOYMENT": ["non-farm", "nonfarm", "nfp", "unemployment", "jobless", "payrolls", "employment", "jobs report", "wage growth", "labor market"],
    "GDP_GROWTH": ["gdp", "gross domestic product", "economic growth", "recession", "expansion", "contraction"],
    "CENTRAL_BANK_SPEECH": ["powell", "lagarde", "bailey", "ueda", "hawkish", "dovish", "fomc minutes", "ecb minutes", "central bank", "governor"],
    "TRADE_BALANCE": ["trade balance", "exports", "imports", "tariff", "trade deficit", "current account"],
    "GEOPOLITICAL": ["war", "conflict", "sanctions", "election", "geopolitical", "tension", "ceasefire", "military", "oil shock", "crisis"],
    "MANUFACTURING_PMI": ["pmi", "manufacturing", "ism", "industrial production", "factory orders"],
    "RETAIL_SALES": ["retail sales", "consumer spending", "consumer confidence"],
    "FINANCIAL_STABILITY": ["banking", "liquidity", "credit", "default", "yield curve", "treasury yield", "bond selloff"],
}

COUNTRY_CURRENCY_MAP: list[tuple[list[str], str, str, str]] = [
    (["us ", "u.s.", "united states", "america", "fed ", "federal reserve", "fomc", "powell", "dollar", "usd", "non-farm", "nfp", "treasury"], "United States", "USD", "Federal Reserve"),
    (["eurozone", "euro area", "ecb", "lagarde", "germany", "france", "euro", "eur "], "Eurozone", "EUR", "ECB"),
    (["uk ", "u.k.", "britain", "british", "boe", "bank of england", "bailey", "sterling", "pound", "gbp"], "United Kingdom", "GBP", "Bank of England"),
    (["japan", "japanese", "boj", "bank of japan", "ueda", "yen", "jpy", "tokyo"], "Japan", "JPY", "Bank of Japan"),
    (["switzerland", "swiss", "snb", "franc", "chf"], "Switzerland", "CHF", "SNB"),
    (["canada", "canadian", "boc", "bank of canada", "loonie", "cad"], "Canada", "CAD", "Bank of Canada"),
    (["australia", "australian", "rba", "aussie", "aud"], "Australia", "AUD", "RBA"),
    (["new zealand", "rbnz", "kiwi", "nzd"], "New Zealand", "NZD", "RBNZ"),
]

HAWKISH_WORDS = {
    "above expectations", "beats consensus", "stronger than expected", "hotter", "hawkish",
    "rate hike", "tightening", "surge", "accelerates", "resilient", "beat", "higher than forecast",
    "unexpectedly rises", "upside surprise", "inflationary",
}

DOVISH_WORDS = {
    "below expectations", "misses consensus", "weaker than expected", "cooler", "dovish",
    "rate cut", "easing", "slump", "slows", "contraction", "miss", "lower than forecast",
    "unexpectedly falls", "downside surprise", "disinflation", "recession",
}

INDICATOR_PATTERNS: list[tuple[str, str]] = [
    ("cpi", "Consumer Price Index (CPI)"),
    ("pce", "PCE Price Index"),
    ("ppi", "Producer Price Index (PPI)"),
    ("non-farm", "Non-Farm Payrolls (NFP)"),
    ("nonfarm", "Non-Farm Payrolls (NFP)"),
    ("nfp", "Non-Farm Payrolls (NFP)"),
    ("unemployment", "Unemployment Rate"),
    ("gdp", "Gross Domestic Product (GDP)"),
    ("pmi", "Purchasing Managers Index (PMI)"),
    ("ism", "ISM Manufacturing/Services"),
    ("retail sales", "Retail Sales"),
    ("interest rate", "Central Bank Policy Rate"),
    ("rate hike", "Policy Rate Decision"),
    ("rate cut", "Policy Rate Decision"),
    ("trade balance", "Trade Balance"),
]


def extract_event_intelligence(title: str, summary: str = "") -> dict[str, Any]:
    """Step 1 of ERFE: Extract structured macroeconomic & FX intelligence from news text."""
    text = f"{title}. {summary}".strip()
    lower = f" {text.lower()} "

    # 1. Event Category
    best_cat = "CENTRAL_BANK_SPEECH"
    best_hits = 0
    for cat, kws in CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in kws if kw in lower)
        if hits > best_hits:
            best_hits = hits
            best_cat = cat

    # 2. Country, Primary Currency, Central Bank
    country = "United States"
    primary_ccy = "USD"
    central_bank = "None"
    affected_ccys: list[str] = []

    for kws, ctry, ccy, cb in COUNTRY_CURRENCY_MAP:
        if any(kw in lower for kw in kws):
            if not affected_ccys:
                country = ctry
                primary_ccy = ccy
                central_bank = cb
            if ccy not in affected_ccys:
                affected_ccys.append(ccy)

    if not affected_ccys:
        affected_ccys = ["USD", "EUR"]
    elif primary_ccy != "USD" and "USD" not in affected_ccys:
        affected_ccys.append("USD")
    elif primary_ccy == "USD" and len(affected_ccys) == 1:
        affected_ccys.extend(["EUR", "JPY"])

    if best_cat not in ("INTEREST_RATE", "CENTRAL_BANK_SPEECH", "INFLATION") and "bank" not in lower:
        central_bank = "None"

    # 3. Economic Indicator
    indicator = "Macroeconomic Release"
    for pat, label in INDICATOR_PATTERNS:
        if pat in lower:
            indicator = label
            break

    # 4. Sentiment & Monetary Policy Implication
    vader_scores = _analyzer.polarity_scores(text)
    vader_compound = float(vader_scores["compound"])

    hawk_hits = sum(1 for w in HAWKISH_WORDS if w in lower)
    dove_hits = sum(1 for w in DOVISH_WORDS if w in lower)

    # Combine VADER with domain-specific macro cues
    domain_bias = (hawk_hits - dove_hits) * 0.35
    sentiment_score = max(-1.0, min(1.0, 0.45 * vader_compound + domain_bias))

    if sentiment_score >= 0.15:
        sentiment_label = "POSITIVE"
    elif sentiment_score <= -0.15:
        sentiment_label = "NEGATIVE"
    else:
        sentiment_label = "NEUTRAL"

    if hawk_hits > dove_hits or (best_cat in ("INFLATION", "INTEREST_RATE", "EMPLOYMENT") and sentiment_score > 0.2):
        monetary_implication = "HAWKISH"
    elif dove_hits > hawk_hits or (best_cat in ("INFLATION", "INTEREST_RATE", "EMPLOYMENT") and sentiment_score < -0.2):
        monetary_implication = "DOVISH"
    else:
        monetary_implication = "NEUTRAL"

    # 5. Surprise Magnitude [-3.0, 3.0]
    surprise = 0.0
    if any(k in lower for k in ["sharply", "surges", "plunges", "much stronger", "much weaker", "shock"]):
        surprise = 1.8 if sentiment_score >= 0 else -1.8
    elif any(k in lower for k in ["above expectations", "above consensus", "beats consensus", "beats expectations", "rises above", "stronger than expected", "hotter"]):
        surprise = 1.25
    elif any(k in lower for k in ["below expectations", "below consensus", "misses consensus", "misses expectations", "falls below", "weaker than expected", "cooler"]):
        surprise = -1.25
    elif any(k in lower for k in ["in line", "matches expectations", "as expected", "unchanged"]):
        surprise = 0.05

    # Numeric delta boost if "X% vs Y%" pattern exists
    pct_matches = re.findall(r"(\d+\.\d+)\s*%?\s*(?:vs\.?|versus|above|below|forecast|expected)\s*(\d+\.\d+)", lower)
    if pct_matches:
        try:
            actual_v, exp_v = float(pct_matches[0][0]), float(pct_matches[0][1])
            diff = actual_v - exp_v
            if abs(diff) > 0:
                surprise = max(-3.0, min(3.0, diff * 5.0))
        except ValueError:
            pass

    # 6. Geopolitical Relevance & Impact Level
    geo_kws = ["war", "conflict", "sanctions", "tariff", "election", "geopolitical", "crisis", "oil", "military"]
    geo_hits = sum(1 for k in geo_kws if k in lower)
    geopolitical_relevance = min(1.0, geo_hits * 0.35)

    high_impact_cats = {"INFLATION", "INTEREST_RATE", "EMPLOYMENT", "GDP_GROWTH", "GEOPOLITICAL"}
    if best_cat in high_impact_cats and (abs(surprise) >= 0.8 or hawk_hits + dove_hits > 0):
        impact_level = "HIGH"
        significance = min(1.0, 0.72 + 0.1 * min(2.5, abs(surprise)))
    elif best_cat in high_impact_cats or abs(sentiment_score) >= 0.3:
        impact_level = "MEDIUM"
        significance = 0.55
    else:
        impact_level = "LOW"
        significance = 0.32

    return {
        "event_category": best_cat,
        "country": country,
        "primary_currency": primary_ccy,
        "affected_currencies": affected_ccys,
        "economic_indicator": indicator,
        "central_bank": central_bank,
        "geopolitical_relevance": round(geopolitical_relevance, 3),
        "monetary_policy_implication": monetary_implication,
        "sentiment_label": sentiment_label,
        "sentiment_score": round(sentiment_score, 4),
        "surprise_magnitude": round(surprise, 4),
        "impact_level": impact_level,
        "market_significance": round(significance, 4),
    }
