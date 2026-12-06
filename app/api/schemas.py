from pydantic import BaseModel, Field


class IngestNewsRequest(BaseModel):
    title: str = Field(..., min_length=5, max_length=500)
    summary: str = Field(default="", max_length=2000)
    source_name: str = Field(default="Manual Analyst Input")
    data_mode: str = Field(default="DEMO")


class PredictRequest(BaseModel):
    event_id: int
    pair_symbol: str = Field(default="EUR/USD")
    horizon: str = Field(default="1h")
    save_to_db: bool = True


class MultiHorizonPredictRequest(BaseModel):
    event_id: int
    pair_symbol: str = Field(default="EUR/USD")
    horizons: list[str] = Field(default=["5m", "15m", "1h", "4h", "24h"])


class ExplainerRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=600)
    event_id: int | None = None
    pair_symbol: str = Field(default="EUR/USD")


class WatchlistCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    pairs: list[str] = Field(default_factory=list)
    currencies: list[str] = Field(default_factory=list)


class SaveEventRequest(BaseModel):
    article_id: int
    notes: str = Field(default="")


class AlertRuleCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    pair_symbol: str = Field(default="ALL")
    currency: str = Field(default="ALL")
    min_impact: str = Field(default="HIGH")
    min_confidence: float = Field(default=0.60, ge=0.0, le=1.0)
