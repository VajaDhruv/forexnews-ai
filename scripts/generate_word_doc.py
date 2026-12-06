"""Generate a clean Microsoft Word (.docx) file for ForexNews AI PPT & Project Details using stdlib."""
from pathlib import Path
import zipfile
from xml.sax.saxutils import escape

OUT_PATH = Path(__file__).resolve().parent.parent / "docs" / "ForexNews_AI_PPT_and_Report.docx"

SECTIONS: list[tuple[str, list[str]]] = [
    ("FOREXNEWS AI — ALL-NEWS FOREX MARKET REACTION PREDICTION & INTELLIGENCE SYSTEM", [
        "B.Tech Information Technology — 8th Semester Major Project 2",
        "Complete PPT Content, Technical Summary & Professor Demo Guide",
    ]),
    ("Slide 1: Title Slide", [
        "Project Name: ForexNews AI",
        "Full Title: All-News Forex Market Reaction Prediction & Intelligence System",
        "Tagline: Transforming Macroeconomic & Geopolitical News into Explainable Multi-Horizon Market Forecasts",
    ]),
    ("Slide 2: Problem Statement", [
        "Existing Forex websites only show static news headlines and economic calendars.",
        "Generic sentiment dashboards confuse headline polarity with pair direction (e.g., hawkish US news is bearish for EUR/USD).",
        "Most signal tools ignore market regimes, priced-in momentum, and look-ahead bias, and never audit predictions against actual outcomes.",
    ]),
    ("Slide 3: Objectives", [
        "Build an institutional-grade, dark-themed 10-module financial intelligence platform.",
        "Design the Event Reaction Fingerprint Engine (ERFE) to match breaking news against strictly prior historical events.",
        "Combine Market Regime Detection + Hybrid ML Ensemble + Confidence-Based Abstention (NO RELIABLE PREDICTION).",
        "Provide 1-second live WebSocket streaming (IST), grounded AI Q&A, and a downloadable auto-updating Android APK.",
    ]),
    ("Slide 4: Existing Systems vs. ForexNews AI", [
        "ForexFactory / Investing.com: Good economic calendar, but NO AI fingerprinting, NO regime-aware forecasting, NO cross-currency graph.",
        "Generic Sentiment Bots: Fast text polarity, but NO quote-currency inversion, NO historical matching, NO abstention.",
        "ForexNews AI (Ours): ERFE 26-dim + TF-IDF fingerprinting, 5m/15m/1h/4h/24h historical matching, Causal vs. Correlation network, Confidence abstention, and Immutable Prediction Audit.",
    ]),
    ("Slide 5: Core Original Contribution — ERFE", [
        "Step 1 (News Understanding): Extracts category (INFLATION, INTEREST_RATE, EMPLOYMENT, etc.), primary currency, central bank, policy bias (HAWKISH/DOVISH), and surprise magnitude.",
        "Step 2 (Fingerprint Generation): Encodes each event into a 26-dimensional structured vector + semantic TF-IDF representation.",
        "Step 3 (Historical Matching): Searches strictly prior events (published_at < current_time) using composite similarity.",
        "Step 4 (Reaction Analysis): Measures actual historical pip movement, volatility, MFE, and MAE across 5m, 15m, 1h, 4h, 24h.",
    ]),
    ("Slide 6: Five Signature Innovations", [
        "1. News Reaction DNA: Side-by-side comparison of similar historical events and their actual market reactions.",
        "2. Cross-Currency Impact Network: Interactive graph for USD, EUR, GBP, JPY, CHF, CAD, AUD, NZD, XAU separating Direct Causal Exposure from Indirect Historical Correlation.",
        "3. Reaction Timeline AI: Separate probabilistic forecasts (BULLISH, BEARISH, NEUTRAL, ABSTAIN) across 5 horizons.",
        "4. Historical Reality Check (Audit Lab): Immutable predictions evaluated separately against actual market prices.",
        "5. Contradiction & Uncertainty Engine: Detects priced-in momentum, extreme RSI, split analogues, and regime mismatches.",
    ]),
    ("Slide 7: System Architecture & Tech Stack", [
        "Frontend: HTML5, CSS3 (Dark Institutional + Cyan), Modular ES6 JavaScript, Custom SVG/Canvas Charts, PWA.",
        "Backend: Python 3.12, FastAPI, WebSockets (/ws/live 1-second updates in IST), Uvicorn.",
        "Database: SQLAlchemy ORM with 17 normalized tables (SQLite WAL / PostgreSQL-ready).",
        "AI / ML: Scikit-learn, XGBoost, VADER + Financial Macro Lexicon, TF-IDF Cosine Similarity, Pandas, NumPy.",
        "Mobile: Native Android WebView APK (ForexNewsAI.apk) compiled with Android SDK 34/36 + QR Code download.",
    ]),
    ("Slide 8: Hybrid ML & Market Regime Detection", [
        "6 Models Compared: Sentiment_NLP_Baseline, ERFE_Historical_Similarity, Logistic_Regression, Random_Forest, XGBoost_Classifier, and Hybrid_ERFE_Ensemble.",
        "Market Regime Detection: Classifies TRENDING vs RANGING (ADX proxy + SMA20/50), HIGH_VOL vs LOW_VOL (ATR ratio), and RISK_ON vs RISK_OFF.",
    ]),
    ("Slide 9: Strict Chronological Backtesting (Zero Leakage)", [
        "Dataset: 320 macroeconomic/geopolitical events & 208,480 timestamped OHLCV bars across 10 pairs (EUR/USD through XAU/USD).",
        "Chronological Split: 60% Train (266 samples) / 20% Validation (89 samples) / 20% Untouched Test (89 samples).",
        "Leakage Prevention: All indicators, regimes, and ERFE matches use only data with timestamp <= event.published_at.",
    ]),
    ("Slide 10: Experimental Results (Untouched Test Set)", [
        "Baseline (Sentiment_NLP_Baseline, 1h): 65.17% directional accuracy, 0.5033 Brier score.",
        "Hybrid_ERFE_Ensemble + Confidence Filter (1h): 81.54% Directional Accuracy (65 evaluated / 89 total), 81.25% Decisive Win Rate, 73.03% Coverage, 0.2966 Brier Score.",
        "Horizon 4h: 71.21% Directional Accuracy, 74.16% Coverage, 0.4353 Brier Score.",
        "Automated Testing: 12/12 pytest tests passing.",
    ]),
    ("Slide 11: 10 Application Modules", [
        "1. AI Command Center (1s live IST ticker & Quick Ask AI)",
        "2. Global News Intelligence (search, filters, deduplication, clustering)",
        "3. Event Reaction DNA Lab (ERFE)",
        "4. Cross-Currency Impact Network",
        "5. AI Prediction Studio & Reaction Timeline AI",
        "6. Market Reaction Replay (pre/post-event chart, MFE/MAE)",
        "7. Prediction Audit Lab (metrics, confusion matrix, model comparison)",
        "8. AI News Explainer (grounded Q&A + off-topic guard)",
        "9. Watchlist & Alerts",
        "10. Data & Model Health",
    ]),
    ("Slide 12: Live Mobile & Android APK", [
        "Responsive mobile-first UI + bottom navigation bar.",
        "Downloadable ForexNewsAI.apk via Mobile QR button (/api/apk/qr).",
        "Auto-updates whenever the server is edited (no APK reinstall needed).",
    ]),
    ("Slide 13: Limitations & Ethical Disclaimer", [
        "Never promises guaranteed trading profits.",
        "Uses a reproducible historical/demo corpus when paid live news/tick APIs are not configured.",
        "Clearly labels DEMO, HISTORICAL, and LIVE data, and displays MARKET CLOSED on weekends.",
    ]),
    ("Slide 14: Future Scope & Conclusion", [
        "Future Scope: Licensed institutional tick feeds, transformer embeddings, and multi-asset bond/equity spillovers.",
        "Conclusion: ForexNews AI demonstrates how combining ERFE historical matching, regime-aware hybrid ML, and confidence abstention produces transparent, auditable Forex intelligence.",
    ]),
]


def _para(text: str, bold: bool = False, size_half_pt: int = 22) -> str:
    b_xml = "<w:b/>" if bold else ""
    return (
        f'<w:p><w:r><w:rPr>{b_xml}<w:sz w:val="{size_half_pt}"/></w:rPr>'
        f'<w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'
    )


def build_docx() -> None:
    body_parts: list[str] = []
    for idx, (heading, bullets) in enumerate(SECTIONS):
        body_parts.append(_para(heading, bold=True, size_half_pt=28 if idx == 0 else 26))
        for b in bullets:
            prefix = "• " if idx > 0 else ""
            body_parts.append(_para(f"{prefix}{b}", bold=False, size_half_pt=22))
        body_parts.append(_para("", bold=False, size_half_pt=16))

    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body>{"".join(body_parts)}<w:sectPr/></w:body></w:document>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        '</Relationships>'
    )

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc_xml)
    print(f"Created {OUT_PATH} ({OUT_PATH.stat().st_size} bytes)")


if __name__ == "__main__":
    build_docx()
