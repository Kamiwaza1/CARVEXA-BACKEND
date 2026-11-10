from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Configuration, overridable with CARPRICE_* environment variables or a .env file."""

    model_config = SettingsConfigDict(env_prefix="CARPRICE_", env_file=".env", extra="ignore")

    app_name: str = "Car Price Estimator API"
    api_prefix: str = "/api/v1"

    model_path: Path = REPO_ROOT / "models" / "car_price_model_gb_shared.joblib"
    # Indicative +/- band around the point estimate. On held-out listings ~70% of
    # predictions were within 10% of the asking price.
    price_range_pct: float = Field(default=0.10, gt=0, lt=1)

    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]

    # SQLAlchemy connection string. Postgres by default, matching docker-compose.yml
    # (`docker compose up -d db`). The ORM code doesn't know or care which database this
    # points at, so swapping it for a different Postgres host, or another database
    # entirely, is a config change only — no code changes.
    database_url: str = "postgresql+psycopg://carprice:carprice@localhost:5432/carprice"

    # Anonymous per-browser session: an unguessable random id in an HttpOnly cookie. It scopes
    # each visitor's history to themselves (see infrastructure/session.py). Behind HTTPS set
    # CARPRICE_SESSION_COOKIE_SECURE=true; if the frontend and API are on different *sites*
    # (not just different ports), also set CARPRICE_SESSION_COOKIE_SAMESITE=none.
    session_cookie_name: str = "carvexa_sid"
    session_cookie_max_age: int = 60 * 60 * 24 * 365
    session_cookie_secure: bool = False
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"


@lru_cache
def get_settings() -> Settings:
    return Settings()
