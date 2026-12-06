from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="analyst")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class NewsSource(Base):
    __tablename__ = "news_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)  # API, RSS, CENTRAL_BANK, HISTORICAL, DEMO
    base_url: Mapped[str] = mapped_column(String(255), default="")
    reliability_score: Mapped[float] = mapped_column(Float, default=0.85)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[str] = mapped_column(String(40), default="READY")


class NewsArticle(Base):
    __tablename__ = "news_articles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    cluster_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(String(500), default="")
    source_id: Mapped[int | None] = mapped_column(ForeignKey("news_sources.id"), nullable=True)
    source_name: Mapped[str] = mapped_column(String(100), default="ForexNews Historical")
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    data_mode: Mapped[str] = mapped_column(String(20), default="DEMO", index=True)  # LIVE, HISTORICAL, DEMO
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    extracted_event: Mapped["ExtractedEvent | None"] = relationship(
        back_populates="article", uselist=False, cascade="all, delete-orphan"
    )


class ExtractedEvent(Base):
    __tablename__ = "extracted_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("news_articles.id"), unique=True, nullable=False)
    event_category: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    country: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    primary_currency: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    affected_currencies_json: Mapped[str] = mapped_column(Text, default="[]")
    economic_indicator: Mapped[str] = mapped_column(String(100), default="General Macro")
    central_bank: Mapped[str] = mapped_column(String(80), default="None")
    geopolitical_relevance: Mapped[float] = mapped_column(Float, default=0.0)
    monetary_policy_implication: Mapped[str] = mapped_column(String(40), default="NEUTRAL")  # HAWKISH, DOVISH, NEUTRAL
    sentiment_label: Mapped[str] = mapped_column(String(20), default="NEUTRAL")  # POSITIVE, NEGATIVE, NEUTRAL
    sentiment_score: Mapped[float] = mapped_column(Float, default=0.0)  # [-1, 1]
    surprise_magnitude: Mapped[float] = mapped_column(Float, default=0.0)  # [-3, 3] z-score proxy
    impact_level: Mapped[str] = mapped_column(String(20), default="MEDIUM", index=True)  # HIGH, MEDIUM, LOW
    market_significance: Mapped[float] = mapped_column(Float, default=0.5)  # [0, 1]
    extracted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    article: Mapped["NewsArticle"] = relationship(back_populates="extracted_event")
    fingerprint: Mapped["EventFingerprint | None"] = relationship(
        back_populates="event", uselist=False, cascade="all, delete-orphan"
    )
    predictions: Mapped[list["Prediction"]] = relationship(back_populates="event")


class EventFingerprint(Base):
    __tablename__ = "event_fingerprints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("extracted_events.id"), unique=True, nullable=False)
    vector_json: Mapped[str] = mapped_column(Text, nullable=False)
    semantic_text: Mapped[str] = mapped_column(Text, nullable=False)
    keywords_json: Mapped[str] = mapped_column(Text, default="[]")
    regime_tag: Mapped[str] = mapped_column(String(60), default="UNKNOWN")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    event: Mapped["ExtractedEvent"] = relationship(back_populates="fingerprint")


class CurrencyPair(Base):
    __tablename__ = "currency_pairs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)  # e.g. EUR/USD
    base_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    quote_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    pip_size: Mapped[float] = mapped_column(Float, default=0.0001)
    spread_pips: Mapped[float] = mapped_column(Float, default=1.2)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class HistoricalPrice(Base):
    __tablename__ = "historical_prices"
    __table_args__ = (
        UniqueConstraint("pair_symbol", "timeframe", "timestamp", name="uq_price_pair_tf_ts"),
        Index("ix_price_lookup", "pair_symbol", "timeframe", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pair_symbol: Mapped[str] = mapped_column(String(16), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)  # 5m, 15m, 1h, 4h, 1d
    open: Mapped[float] = mapped_column(Float, nullable=False)
    high: Mapped[float] = mapped_column(Float, nullable=False)
    low: Mapped[float] = mapped_column(Float, nullable=False)
    close: Mapped[float] = mapped_column(Float, nullable=False)
    volume: Mapped[float] = mapped_column(Float, default=0.0)
    data_source: Mapped[str] = mapped_column(String(40), default="HISTORICAL_SYNTH")
    data_mode: Mapped[str] = mapped_column(String(20), default="HISTORICAL")


class MarketIndicator(Base):
    __tablename__ = "market_indicators"
    __table_args__ = (Index("ix_indicator_pair_ts", "pair_symbol", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pair_symbol: Mapped[str] = mapped_column(String(16), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    rsi_14: Mapped[float] = mapped_column(Float, default=50.0)
    atr_14: Mapped[float] = mapped_column(Float, default=0.001)
    volatility_pct: Mapped[float] = mapped_column(Float, default=0.0)
    momentum_1h: Mapped[float] = mapped_column(Float, default=0.0)
    momentum_4h: Mapped[float] = mapped_column(Float, default=0.0)
    momentum_24h: Mapped[float] = mapped_column(Float, default=0.0)
    sma_20: Mapped[float] = mapped_column(Float, default=0.0)
    sma_50: Mapped[float] = mapped_column(Float, default=0.0)
    adx_proxy: Mapped[float] = mapped_column(Float, default=20.0)


class MarketRegime(Base):
    __tablename__ = "market_regimes"
    __table_args__ = (Index("ix_regime_pair_ts", "pair_symbol", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pair_symbol: Mapped[str] = mapped_column(String(16), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    trend_regime: Mapped[str] = mapped_column(String(20), nullable=False)  # TRENDING, RANGING
    volatility_regime: Mapped[str] = mapped_column(String(20), nullable=False)  # HIGH_VOL, LOW_VOL
    risk_regime: Mapped[str] = mapped_column(String(20), nullable=False)  # RISK_ON, RISK_OFF, NEUTRAL
    regime_label: Mapped[str] = mapped_column(String(64), nullable=False)
    adx_value: Mapped[float] = mapped_column(Float, default=20.0)
    atr_ratio: Mapped[float] = mapped_column(Float, default=1.0)
    confidence: Mapped[float] = mapped_column(Float, default=0.75)


class HistoricalEventMatch(Base):
    __tablename__ = "historical_event_matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query_event_id: Mapped[int] = mapped_column(ForeignKey("extracted_events.id"), nullable=False, index=True)
    matched_event_id: Mapped[int] = mapped_column(ForeignKey("extracted_events.id"), nullable=False)
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)
    semantic_sim: Mapped[float] = mapped_column(Float, default=0.0)
    category_match: Mapped[bool] = mapped_column(Boolean, default=False)
    currency_match: Mapped[bool] = mapped_column(Boolean, default=False)
    regime_match: Mapped[bool] = mapped_column(Boolean, default=False)
    explanation: Mapped[str] = mapped_column(Text, default="")
    historical_reaction_1h: Mapped[float] = mapped_column(Float, default=0.0)
    historical_volatility: Mapped[float] = mapped_column(Float, default=0.0)
    reaction_timeframe: Mapped[str] = mapped_column(String(10), default="1h")
    supports_prediction: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version_tag: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    model_type: Mapped[str] = mapped_column(String(60), nullable=False)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    train_samples: Mapped[int] = mapped_column(Integer, default=0)
    val_samples: Mapped[int] = mapped_column(Integer, default=0)
    test_samples: Mapped[int] = mapped_column(Integer, default=0)
    feature_list_json: Mapped[str] = mapped_column(Text, default="[]")
    hyperparameters_json: Mapped[str] = mapped_column(Text, default="{}")
    artifact_path: Mapped[str] = mapped_column(String(255), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")


class ModelMetric(Base):
    __tablename__ = "model_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"), nullable=False, index=True)
    split_name: Mapped[str] = mapped_column(String(20), nullable=False)  # validation, test, live_audit
    horizon: Mapped[str] = mapped_column(String(10), nullable=False)  # 5m, 15m, 1h, 4h, 24h, ALL
    total_predictions: Mapped[int] = mapped_column(Integer, default=0)
    evaluated_predictions: Mapped[int] = mapped_column(Integer, default=0)
    directional_accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    decisive_win_rate: Mapped[float] = mapped_column(Float, default=0.0)
    coverage: Mapped[float] = mapped_column(Float, default=0.0)
    bullish_precision: Mapped[float] = mapped_column(Float, default=0.0)
    bearish_precision: Mapped[float] = mapped_column(Float, default=0.0)
    neutral_precision: Mapped[float] = mapped_column(Float, default=0.0)
    recall_macro: Mapped[float] = mapped_column(Float, default=0.0)
    f1_macro: Mapped[float] = mapped_column(Float, default=0.0)
    brier_score: Mapped[float] = mapped_column(Float, default=0.0)
    confusion_matrix_json: Mapped[str] = mapped_column(Text, default="{}")
    breakdown_json: Mapped[str] = mapped_column(Text, default="{}")
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (Index("ix_pred_pair_ts", "pair_symbol", "prediction_timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("extracted_events.id"), nullable=False, index=True)
    pair_symbol: Mapped[str] = mapped_column(String(16), nullable=False)
    horizon: Mapped[str] = mapped_column(String(10), nullable=False)  # 5m, 15m, 1h, 4h, 24h
    model_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id"), nullable=True)
    prediction_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    news_published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    bullish_prob: Mapped[float] = mapped_column(Float, nullable=False)
    bearish_prob: Mapped[float] = mapped_column(Float, nullable=False)
    neutral_prob: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_direction: Mapped[str] = mapped_column(String(32), nullable=False)  # BULLISH, BEARISH, NEUTRAL, ABSTAIN
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_tier: Mapped[str] = mapped_column(String(32), nullable=False)  # HIGH CONFIDENCE, MODERATE CONFIDENCE, NO RELIABLE PREDICTION
    expected_move_pips: Mapped[float] = mapped_column(Float, default=0.0)
    expected_volatility_pips: Mapped[float] = mapped_column(Float, default=0.0)
    features_json: Mapped[str] = mapped_column(Text, default="{}")
    supporting_evidence_json: Mapped[str] = mapped_column(Text, default="[]")
    contradictory_evidence_json: Mapped[str] = mapped_column(Text, default="[]")
    historical_evidence_json: Mapped[str] = mapped_column(Text, default="[]")
    explanation: Mapped[str] = mapped_column(Text, default="")
    is_abstained: Mapped[bool] = mapped_column(Boolean, default=False)
    data_mode: Mapped[str] = mapped_column(String(20), default="HISTORICAL")

    event: Mapped["ExtractedEvent"] = relationship(back_populates="predictions")
    outcome: Mapped["PredictionOutcome | None"] = relationship(
        back_populates="prediction", uselist=False, cascade="all, delete-orphan"
    )


class PredictionOutcome(Base):
    __tablename__ = "prediction_outcomes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prediction_id: Mapped[int] = mapped_column(ForeignKey("predictions.id"), unique=True, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    exit_price: Mapped[float] = mapped_column(Float, nullable=False)
    actual_return_pips: Mapped[float] = mapped_column(Float, nullable=False)
    actual_direction: Mapped[str] = mapped_column(String(20), nullable=False)  # BULLISH, BEARISH, NEUTRAL
    max_favorable_pips: Mapped[float] = mapped_column(Float, default=0.0)
    max_adverse_pips: Mapped[float] = mapped_column(Float, default=0.0)
    realized_volatility_pips: Mapped[float] = mapped_column(Float, default=0.0)
    outcome_status: Mapped[str] = mapped_column(String(20), nullable=False)  # CORRECT, INCORRECT, NEUTRAL, INCONCLUSIVE
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    net_return_after_spread_pips: Mapped[float] = mapped_column(Float, default=0.0)

    prediction: Mapped["Prediction"] = relationship(back_populates="outcome")


class Watchlist(Base):
    __tablename__ = "watchlists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    pairs_json: Mapped[str] = mapped_column(Text, default="[]")
    currencies_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SavedEvent(Base):
    __tablename__ = "saved_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("news_articles.id"), unique=True, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AlertRule(Base):
    __tablename__ = "alert_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    pair_symbol: Mapped[str] = mapped_column(String(16), default="ALL")
    currency: Mapped[str] = mapped_column(String(10), default="ALL")
    min_impact: Mapped[str] = mapped_column(String(20), default="HIGH")
    min_confidence: Mapped[float] = mapped_column(Float, default=0.60)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
