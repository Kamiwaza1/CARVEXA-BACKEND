from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Configuration, overridable with CARPRICE_* environment variables or a .env file."""

    model_config = SettingsConfigDict(env_prefix="CARPRICE_", env_file=".env", extra="ignore")

    app_name: str = "Car Price Estimator API"
    api_prefix: str = "/api/v1"

    model_path: Path = REPO_ROOT / "models" / "car_price_model_v2.joblib"
    # Indicative +/- band around the point estimate. On held-out listings ~70% of
    # predictions were within 10% of the asking price.
    price_range_pct: float = Field(default=0.10, gt=0, lt=1)

    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]

    # SQLAlchemy connection string. SQLite by default so the API runs with zero setup;
    # point this at Postgres in production (e.g. postgresql+psycopg://user:pass@host/db) —
    # the ORM code doesn't change, only this string and the driver installed.
    database_url: str = f"sqlite:///{REPO_ROOT / 'backend' / 'carprice.db'}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
