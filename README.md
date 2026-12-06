# ForexNews AI
### All-News Forex Market Reaction Prediction & Intelligence System

**B.Tech IT 8th Semester — Major Project 2**

ForexNews AI is an institutional-style financial news intelligence and market reaction prediction platform. Unlike ordinary Forex news portals or naive sentiment dashboards, it transforms macroeconomic and geopolitical headlines into structured **Event Reaction Fingerprints**, retrieves similar historical events with their actual timestamped market reactions, maps **Cross-Currency Impact Networks**, detects **Market Regimes**, and generates **explainable multi-horizon probabilistic predictions** with **strict out-of-sample accountability**.

---

## Core Innovations
1. **Event Reaction Fingerprint Engine (ERFE)**: Extracts structured macro features + semantic TF-IDF fingerprints and matches strictly prior historical analogues.
2. **News Reaction DNA**: Side-by-side historical event comparison across `5m`, `15m`, `1h`, `4h`, and `24h` reaction horizons.
3. **Cross-Currency Impact Network**: Interactive currency relationship graph (`USD, EUR, GBP, JPY, CHF, CAD, AUD, NZD, XAU`) distinguishing direct causal exposure from historical return correlation.
4. **Reaction Timeline AI**: Multi-horizon probabilistic forecasts (`BULLISH`, `BEARISH`, `NEUTRAL`, or `ABSTAIN`).
5. **Contradiction & Uncertainty Engine**: Detects priced-in momentum, extreme RSI, split historical analogues, and regime mismatches, abstaining with `NO RELIABLE PREDICTION` when evidence is insufficient.
6. **Historical Reality Check (Prediction Audit Lab)**: Saves immutable predictions before outcomes are known and evaluates them separately against actual market prices and spread costs.

---

## Quick Start (Windows)
1. Double-click `start_forexnews.bat`, **or** open PowerShell/CMD in `F:\ForexNews AI` and run:
   ```bat
   python run.py
   ```
2. Open your browser at `http://127.0.0.1:8000` (launches automatically).
3. Click **Professor Demo Mode** in the top-right corner for a guided 7-step demonstration.

---

## Project Structure
- `app/main.py` — FastAPI application & SPA server
- `app/db/models.py` — 17 normalized SQLAlchemy tables
- `app/nlp/` — Event extractor, deduplicator, grounded AI News Explainer
- `app/erfe/` — Event Fingerprint, Historical Similarity, Cross-Currency Network
- `app/ml/` — Regime Detection, 6 ML/Hybrid models, Confidence Filter, Chronological Backtester
- `app/static/` — Dark institutional Command Center UI (10 modules)
- `tests/` — Automated `pytest` suite
- `docs/` — Academic Report, Architecture & Mermaid Diagrams, PPT & Viva Guide
