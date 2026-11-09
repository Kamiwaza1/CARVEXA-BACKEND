"""Pydantic models for the history API. Pure data; see mapper.py for the domain conversion."""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.domains.pricing.domain import Body, Fuel, Transmission


class HistoryEntryResponse(BaseModel):
    id: int
    created_at: datetime

    brand: str
    model: str
    year: int
    mileage_km: int
    fuel: Fuel
    transmission: Transmission
    body: Body
    num_options: int | None
    power_kw: float | None
    doors: int | None

    estimated_price_eur: int
    range_low_eur: int
    range_high_eur: int
    currency: str = "EUR"
    warnings: list[str]
    model_version: str

    kind: str = Field(default="estimate", description='"estimate" (manual) or "listing" (listing check)')
    listing_url: str | None = None
    listing_source: str | None = None
    listing_title: str | None = None
    listed_price_eur: int | None = None
    verdict: str | None = None
    diff_pct: float | None = None
    result_id: uuid.UUID | None = Field(
        default=None, description="Reopen the full result via GET /listing/results/{result_id}; null if none was saved"
    )


class HistoryListResponse(BaseModel):
    items: list[HistoryEntryResponse]
    count: int = Field(description="Number of items in this response (bounded by `limit`)")
