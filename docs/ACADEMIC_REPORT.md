# FOREXNEWS AI: ALL-NEWS FOREX MARKET REACTION PREDICTION & INTELLIGENCE SYSTEM
**B.Tech Information Technology — 8th Semester Major Project 2 Report**

---

## 1. Project Abstract
Foreign exchange (Forex) markets react rapidly and non-linearly to macroeconomic releases, central bank policy communications, and geopolitical shocks. Conventional Forex news portals and naive sentiment-analysis dashboards fail to account for historical market reactions, prevailing volatility/trend regimes, priced-in expectations, and cross-currency spillovers. **ForexNews AI** addresses this gap by introducing an integrated **Event Reaction Fingerprint Engine (ERFE)** paired with a **Hybrid Machine Learning Prediction Engine**, **Market Regime Detection**, a **Contradiction & Uncertainty Engine**, and an **Immutable Prediction Audit Lab**. Evaluated on a strictly chronological Train/Validation/Untouched-Test split with zero look-ahead bias, the system produces calibrated multi-horizon probabilistic forecasts (`5m`, `15m`, `1h`, `4h`, `24h`) and abstains (`NO RELIABLE PREDICTION`) when evidence is contradictory or insufficient.

## 2. Problem Statement
1. Retail and academic Forex tools treat financial headlines as isolated positive/negative text, ignoring **quote-currency inversion** (e.g., hawkish US news is bearish for `EUR/USD`) and **market regime context**.
2. Existing tools rarely link a breaking headline to **comparable historical events** and their **actual timestamped post-event price trajectories**.
3. Many signal dashboards report unverified or in-sample accuracy without accounting for **look-ahead bias**, **transaction spreads**, or **prediction coverage**.

## 3. Objectives
- Design a modular, Windows-friendly financial intelligence platform preserving an institutional dark-cyan Command Center aesthetic.
- Implement the **Event Reaction Fingerprint Engine (ERFE)** to encode news events into structured feature vectors + semantic representations and match strictly prior historical analogues.
- Build a **Cross-Currency Impact Network** covering 8 major currencies (`USD, EUR, GBP, JPY, CHF, CAD, AUD, NZD`) and 10 pairs (`EUR/USD` through `XAU/USD`), separating direct causal exposure from historical return correlation.
- Develop a **Hybrid ML Prediction Engine** comparing 6 models (`Sentiment Baseline`, `Historical Similarity`, `Logistic Regression`, `Random Forest`, `XGBoost`, and `Hybrid ERFE Ensemble`) with **Confidence-Based Filtering**.
- Enforce **strict chronological backtesting** and **immutable prediction accountability**.

## 4. Existing System & Limitations
| System / Category | Strengths | Limitations |
|---|---|---|
| **ForexFactory / Investing.com** | Reliable economic calendar & actual/consensus numbers | No AI reaction fingerprinting, no regime-aware probabilistic forecasting, no cross-currency spillover graph |
| **Generic FinBERT / VADER Dashboards** | Fast headline polarity scoring | Confuses text sentiment with pair direction, ignores priced-in momentum, no historical analogue retrieval |
| **Basic BUY/SELL Signal Bots** | Simple directional alerts | Overfit to in-sample data, force predictions on noisy events, lack explainability and auditability |

## 5. Proposed System & Original Contribution
ForexNews AI integrates five interconnected innovations into a single intelligence pipeline:
1. **News Reaction DNA (ERFE)**: Encodes each event into a 26-dimensional structured vector + TF-IDF semantic representation and retrieves top-$k$ strictly prior historical matches with actual pip reactions.
2. **Cross-Currency Impact Network**: Combines fundamental currency exposure with 120-hour rolling return correlations.
3. **Reaction Timeline AI**: Independent probabilistic forecasts across `5m`, `15m`, `1h`, `4h`, and `24h`.
4. **Historical Reality Check**: Immutable `Prediction` records evaluated separately into `PredictionOutcome` records (`CORRECT`, `INCORRECT`, `NEUTRAL`, `INCONCLUSIVE`).
5. **Contradiction & Uncertainty Engine**: Detects priced-in momentum, extreme RSI, split historical analogues, and regime mismatches, abstaining when confidence falls below validation-tuned thresholds.

## 6. Research Gap & Literature Review
Prior financial NLP literature (e.g., Loughran & McDonald, 2011; Araci, 2019 *FinBERT*) demonstrates that domain-specific financial lexicons and contextual embeddings outperform general-purpose sentiment tools. However, textual polarity alone exhibits weak out-of-sample predictive power for FX returns due to market efficiency, priced-in expectations, and regime shifts (Hamilton, 1989). Recent quantitative research emphasizes combining **event-study methodology** (MacKinlay, 1997) with **ensemble tree/linear models** and **selective abstention** (reject-option classification) to improve reliability without sacrificing statistical validity.

## 7. System Architecture & Diagrams
*(Complete Mermaid diagrams for System Architecture, Level-1 DFD, Use-Case, ER Diagram, Class Diagram, and Sequence Diagram are provided in `docs/ARCHITECTURE_AND_API.md`.)*

## 8. Mathematical Methodology
- **Event Fingerprint Vector**: $\mathbf{v}_i \in \mathbb{R}^{26}$ combining sentiment $s \in [-1, 1]$, normalized surprise $z \in [-1, 1]$, significance, geopolitical score, policy flags, regime flags, and one-hot category/currency encodings.
- **Composite Historical Similarity**:
  $$S(q, h) = 0.38 \cdot \cos(\text{TFIDF}_q, \text{TFIDF}_h) + 0.30 \cdot \cos(\mathbf{v}_q, \mathbf{v}_h) + 0.14 \cdot \mathbb{I}[\text{cat}_q = \text{cat}_h] + 0.12 \cdot \mathbb{I}[\text{ccy}_q = \text{ccy}_h] + 0.06 \cdot \mathbb{I}[\text{reg}_q = \text{reg}_h]$$
- **Hybrid Ensemble Probability**:
  $$P_{\text{hybrid}}(y \mid \mathbf{x}) = 0.25 P_{\text{LR}} + 0.30 P_{\text{RF}} + 0.30 P_{\text{XGB}} + 0.15 P_{\text{ERFE-Sim}}$$
- **Multi-Class Brier Score**:
  $$\text{BS} = \frac{1}{N} \sum_{i=1}^{N} \sum_{k=1}^{3} (p_{i,k} - y_{i,k})^2$$

## 9. Experimental Methodology & Leakage Prevention
- **Chronological Split**: 60% Training, 20% Validation (for confidence threshold tuning and model selection), 20% Untouched Test.
- **Zero Look-Ahead Bias**: All indicators (`RSI-14`, `ATR-14`, `SMA-20/50`, `ADX proxy`), market regimes, and ERFE historical matches are computed strictly using data with `timestamp <= event.published_at`.
- **Spread Accounting**: Net pip return deducts `DEFAULT_SPREAD_PIPS = 1.2` pips per decisive prediction.

## 10. Limitations & Future Scope
- **Limitations**: Curated historical/demo corpus is used when paid live news/tick APIs are not configured; 5m/15m live data requires paid intraday API tiers.
- **Future Scope**: Integration of licensed institutional tick feeds, fine-tuned transformer embeddings (`ENABLE_TRANSFORMER_EMBEDDINGS=true`), and multi-asset bond yield / equity index spillovers.

## 11. References
1. Loughran, T., & McDonald, B. (2011). When is a liability not a liability? Textual analysis, dictionaries, and 10-Ks. *The Journal of Finance*, 66(1), 35-65.
2. Araci, D. (2019). FinBERT: Financial sentiment analysis with pre-trained language models. *arXiv preprint arXiv:1908.10063*.
3. MacKinlay, A. C. (1997). Event studies in economics and finance. *Journal of Economic Literature*, 35(1), 13-39.
4. Hamilton, J. D. (1989). A new approach to the economic analysis of nonstationary time series and the business cycle. *Econometrica*, 57(2), 357-384.
5. Chen, T., & Guestrin, C. (2016). XGBoost: A scalable tree boosting system. *Proceedings of KDD*.
