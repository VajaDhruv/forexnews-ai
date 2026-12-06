# PPT Presentation Structure, Viva Q&A & Demo Script

## Part A: Recommended 14-Slide PPT Structure
1. **Title Slide**: ForexNews AI — All-News Forex Market Reaction Prediction & Intelligence System (B.Tech IT Major Project 2).
2. **Problem Statement**: Why naive sentiment and static Forex calendars fail to predict real FX reactions.
3. **Objectives & Scope**: Explainable multi-horizon forecasting, historical analogue matching, and strict accountability.
4. **Existing Systems & Research Gap**: Comparison with ForexFactory, Investing.com, and generic sentiment bots.
5. **Proposed System & Original Contribution**: The **Event Reaction Fingerprint Engine (ERFE)** + 5 Signature Innovations.
6. **System Architecture**: Modular FastAPI + SQLAlchemy + Hybrid ML + Institutional UI.
7. **ERFE Workflow**: Step 1 (NLP Extraction) -> Step 2 (26-dim Vector + TF-IDF) -> Step 3 (Prior Historical Matching) -> Step 4 (Reaction Analysis).
8. **Hybrid ML & Market Regime Detection**: LogReg, RF, XGBoost, NLP Sentiment, Historical Similarity, Hybrid Ensemble + Trend/Vol/Risk Regimes.
9. **Contradiction & Confidence Filter**: Why abstaining (`NO RELIABLE PREDICTION`) improves reliability.
10. **Strict Chronological Backtesting**: Preventing look-ahead bias, data leakage, and spread ignorance.
11. **Experimental Results**: Model comparison table, confusion matrix, Brier score, and coverage trade-off.
12. **Live Application Walkthrough**: Screenshots/demo of all 10 modules.
13. **Limitations & Ethical Disclaimers**: No guaranteed profits; dependence on macro surprise quality and liquidity regimes.
14. **Future Scope & Conclusion**: Real-time tick feeds, transformer fine-tuning, and multi-asset macro spillovers.

---

## Part B: 5–7 Minute Professor Demonstration Script
1. **Start (0:00–0:45)**: Open `http://127.0.0.1:8000` -> click **Professor Demo Mode**. Explain the dark institutional Command Center, verified accuracy KPI, G8 currency strength, and volatility cards.
2. **News Intelligence (0:45–1:30)**: Step 2 -> show the prepared US Core CPI headline (`+0.4% MoM vs 0.3% expected`), NLP extraction (`INFLATION`, `USD`, `HAWKISH`, `+1.45` surprise).
3. **ERFE DNA Lab (1:30–3:00)**: Step 3 -> click **GENERATE EVENT FINGERPRINT**. Show the 26-dim feature vector, regime tag, and top-7 strictly prior historical matches with similarity scores and actual pip reactions.
4. **Cross-Currency Network (3:00–3:45)**: Step 4 -> show the interactive SVG graph distinguishing **Direct Causal Exposure** (solid cyan) from **Indirect Historical Correlation** (dashed amber).
5. **Prediction Studio (3:45–4:45)**: Step 5 -> generate multi-horizon predictions (`5m, 15m, 1h, 4h, 24h`), highlight Bullish/Bearish/Neutral probabilities, Confidence Tier, and Supporting vs Contradictory evidence.
6. **Market Reaction Replay (4:45–5:30)**: Step 6 -> show the pre/post-event price reaction chart, MFE, MAE, and pre- vs post-event volatility shift.
7. **Prediction Audit Lab (5:30–6:30)**: Step 7 -> show the immutable out-of-sample ledger, directional accuracy, decisive win rate, prediction coverage, Brier score, and 6-model comparison table.

---

## Part C: Top Viva Questions & Model Answers
1. **Q: How is ForexNews AI different from a standard Forex news website?**
   - *A:* Standard sites only display headlines and calendar numbers. ForexNews AI converts each event into a mathematical Event Reaction Fingerprint, retrieves strictly prior historical analogues, detects the current market regime, models cross-currency spillovers, and audits every prediction against actual market outcomes.
2. **Q: How do you prevent data leakage / look-ahead bias in backtesting?**
   - *A:* Every feature, technical indicator, market regime, and historical similarity search is strictly filtered to `timestamp <= event.published_at`. We use a chronological 60/20/20 Train/Validation/Test split, tune confidence thresholds only on Validation, and evaluate once on the untouched Test split.
3. **Q: Why does your model sometimes output `NO RELIABLE PREDICTION`?**
   - *A:* Our Contradiction & Uncertainty Engine abstains when model agreement is low, historical analogues are split, the move appears priced in (high pre-event 24h momentum / extreme RSI), or there is no direct currency exposure. Abstaining avoids forcing low-quality guesses.
4. **Q: What is the difference between directional accuracy and decisive win rate?**
   - *A:* Directional accuracy measures correctness across all three classes (`BULLISH`, `BEARISH`, `NEUTRAL`) where the model did not abstain, whereas decisive win rate measures accuracy specifically on directional (`BULLISH` or `BEARISH`) calls.
5. **Q: How do you distinguish correlation from causality in the Cross-Currency Network?**
   - *A:* Pairs containing the event's primary currency have direct fundamental/causal exposure, whereas pairs without the primary currency are linked via 120-hour historical return correlation and explicitly labeled `INDIRECT_CORRELATION`.
