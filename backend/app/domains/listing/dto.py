"""Pydantic models for the listing API. Pure data; see mapper.py for the domain conversion."""
import uuid

from pydantic import BaseModel, Field

from app.domains.pricing.dto import PriceEstimateResponse


class ListingEvaluateRequest(BaseModel):
    url: str = Field(description="A Marktplaats or AutoScout24 car listing URL")


class ScrapedListingResponse(BaseModel):
    source: str
    url: str
    title: str
    brand: str
    model: str
    year: int
    mileage_km: int
    fuel: str
    transmission: str
    body: str
    power_kw: float | None
    doors: int | None
    listed_price_eur: int | None
    image_urls: list[str] = Field(default_factory=list)
    is_auction_bid: bool | None = Field(
        default=None,
        description="True if listed_price_eur is a Marktplaats auction starting bid, not an asking price",
    )
    license_plate: str | None = Field(
        default=None,
        description="For cross-checking against RDW Open Data (opendata.rdw.nl), not used yet.",
    )


class ListingEvaluationResponse(BaseModel):
    result_id: uuid.UUID | None = Field(
        default=None,
        description="Id to reopen this result at GET /listing/results/{id}; null if it couldn't be saved",
    )
    listing: ScrapedListingResponse
    estimate: PriceEstimateResponse
    verdict: str
    diff_pct: float | None = Field(
        default=None, description="(listed_price - estimated_price) / estimated_price"
    )
