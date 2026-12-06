from pathlib import Path
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "ForexNews AI"
    APP_MODE: Literal["LIVE", "HISTORICAL", "DEMO"] = "DEMO"
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'forexnews_ai.db').as_posix()}"

    FINNHUB_API_KEY: str = ""
    ALPHA_VANTAGE_API_KEY: str = ""
    TWELVE_DATA_API_KEY: str = ""
    FOREXRATE_API_KEY: str = ""
    FMP_API_KEY: str = ""

    HOST: str = "127.0.0.1"
    PORT: int = 8000
    LOG_LEVEL: str = "INFO"

    ENABLE_TRANSFORMER_EMBEDDINGS: bool = False
    DEFAULT_SPREAD_PIPS: float = 1.2

    MODELS_DIR: Path = BASE_DIR / "models_saved"
    ARTIFACTS_DIR: Path = BASE_DIR / "artifacts"


settings = Settings()
settings.MODELS_DIR.mkdir(parents=True, exist_ok=True)
settings.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
