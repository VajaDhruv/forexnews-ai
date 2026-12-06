# ForexNews AI — Architecture, Diagrams & API Reference

## 1. System Architecture
```mermaid
flowchart LR
    A[News & Market Adapters] --> B[Deduplication & NLP Extractor]
    B --> C[Event Reaction Fingerprint Engine]
    D[Historical & Live FX Prices] --> E[Market Regime & Indicator Engine]
    C --> F[Hybrid ML Ensemble]
    E --> F
    F --> G[Confidence & Contradiction Filter]
    G --> H[Immutable Prediction Ledger]
    H --> I[Outcome Evaluator & Audit Lab]
    C --> J[FastAPI REST Layer]
    F --> J
    I --> J
    J --> K[Institutional Dark Command Center UI]
```

## 2. Data Flow Diagram (Level 1)
```mermaid
flowchart TD
    User((Analyst / Professor)) -->|Headline / Query| UI[10-Module Web UI]
    UI -->|REST JSON| API[FastAPI Backend]
    API --> NLP[Event Extractor & Deduplicator]
    NLP --> DB[(SQLite / PostgreSQL)]
    DB --> ERFE[ERFE Similarity Engine]
    DB --> REG[Market Regime Detector]
    ERFE --> ML[Hybrid ML Ensemble]
    REG --> ML
    ML --> CONF[Confidence Filter]
    CONF -->|Prediction| DB
    CONF -->|Response| UI
```

## 3. Use-Case Diagram
```mermaid
flowchart LR
    Analyst((Financial Analyst))
    Prof((Project Evaluator))
    Analyst --> UC1[View AI Command Center]
    Analyst --> UC2[Search & Filter Global News]
    Analyst --> UC3[Generate Event Reaction Fingerprint]
    Analyst --> UC4[Analyze Cross-Currency Network]
    Analyst --> UC5[Generate Multi-Horizon Prediction]
    Analyst --> UC6[Replay Market Price Reaction]
    Analyst --> UC7[Audit Prediction Accuracy]
    Analyst --> UC8[Ask Grounded AI Explainer]
    Prof --> UC9[Run Professor Demo Mode]
```

## 4. Entity-Relationship (ER) Diagram
```mermaid
erDiagram
    NEWS_ARTICLES ||--|| EXTRACTED_EVENTS : produces
    EXTRACTED_EVENTS ||--|| EVENT_FINGERPRINTS : encodes
    EXTRACTED_EVENTS ||--o{ HISTORICAL_EVENT_MATCHES : matches
    EXTRACTED_EVENTS ||--o{ PREDICTIONS : generates
    PREDICTIONS ||--o| PREDICTION_OUTCOMES : evaluated_by
    MODEL_VERSIONS ||--o{ PREDICTIONS : creates
    MODEL_VERSIONS ||--o{ MODEL_METRICS : measured_by
    CURRENCY_PAIRS ||--o{ HISTORICAL_PRICES : tracks
```

## 5. Class Diagram (Core ML & ERFE)
```mermaid
classDiagram
    class EventExtractor {
        +extract_event_intelligence(title, summary)
    }
    class EventFingerprintEngine {
        +build_feature_vector(event, regime)
        +generate_event_fingerprint(db, event)
        +find_similar_historical_events(db, event)
    }
    class HybridEnsembleModel {
        +LogisticModelWrapper logreg
        +RandomForestWrapper rf
        +XGBoostWrapper xgb
        +HistoricalSimilarityModel sim
        +fit(X, y)
        +predict_proba_with_agreement(X)
    }
    class ConfidenceFilter {
        +evaluate_confidence_and_contradictions()
    }
    EventExtractor --> EventFingerprintEngine
    EventFingerprintEngine --> HybridEnsembleModel
    HybridEnsembleModel --> ConfidenceFilter
```

## 6. Sequence Diagram (Prediction & Validation)
```mermaid
sequenceDiagram
    participant U as User
    participant API as FastAPI
    participant ERFE as ERFE Engine
    participant ML as Hybrid Ensemble
    participant DB as Database

    U->>API: POST /api/predictions/generate
    API->>ERFE: Extract fingerprint & top-7 prior matches
    ERFE-->>API: Similarity summary + regime
    API->>ML: Predict probabilities & confidence tier
    ML-->>API: Bull/Bear/Neut + Supporting/Contradictory evidence
    API->>DB: Save immutable Prediction
    API->>DB: Evaluate PredictionOutcome (when horizon bars exist)
    API-->>U: Return explainable forecast
```

## 7. Key REST API Endpoints
| Endpoint | Method | Module |
|---|---|---|
| `/api/dashboard/overview` | GET | 1. AI Command Center |
| `/api/news` | GET | 2. Global News Intelligence |
| `/api/news/{article_id}` | GET | 2. News Detail & Extraction |
| `/api/news/ingest` | POST | 2. Ingest Custom Headline |
| `/api/erfe/fingerprint/{event_id}` | POST | 3. Event Reaction DNA Lab |
| `/api/network/cross-currency` | GET | 4. Cross-Currency Impact Network |
| `/api/predictions/generate` | POST | 5. AI Prediction Studio |
| `/api/predictions/multi-horizon` | POST | 5. Reaction Timeline AI |
| `/api/replay/{event_id}` | GET | 6. Market Reaction Replay |
| `/api/audit/predictions` | GET | 7. Prediction Audit Lab |
| `/api/models/run-experiments` | POST | 7. Chronological Backtest |
| `/api/explainer/ask` | POST | 8. AI News Explainer |
| `/api/watchlist` | GET / POST | 9. Watchlist & Alerts |
| `/api/alerts` | POST / DELETE | 9. Alert Rules |
| `/api/health/system` | GET | 10. Data & Model Health |
| `/api/demo/professor-scenario` | GET | Professor Demo Mode |
