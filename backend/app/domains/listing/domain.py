"""Listing domain: a car listing pulled from an external site, and our judgement of its
asking price against the pricing model's estimate."""
from dataclasses import dataclass
from enum import StrEnum

from app.domains.pricing.domain import CarSpec, PriceEstimate


class ListingSource(StrEnum):
    MARKTPLAATS = "marktplaats"
    AUTOSCOUT24 = "autoscout24"


class Verdict(StrEnum):
    UNDERPRICED = "underpriced"
    FAIR = "fair"
    OVERPRICED = "overpriced"
    LOW_CONFIDENCE = "low_confidence"  # estimate too uncertain to judge, or no listed price found


@dataclass(frozen=True)
class ScrapedListing:
    source: ListingSource
    url: str
    title: str
    spec: CarSpec
    listed_price_eur: int | None
    # True for a Marktplaats "MIN_BID" (auction starting bid, not an asking price — see
    # notebooks/car_price_model.ipynb section 1, which drops these from training for the
    # same reason). None for sources with no such concept (AutoScout24).
    is_auction_bid: bool | None
    license_plate: str | None
    image_urls: tuple[str, ...] = ()


@dataclass(frozen=True)
class ListingEvaluation:
    listing: ScrapedListing
    estimate: PriceEstimate
    verdict: Verdict
    diff_pct: float | None  # (listed_price - estimated_price) / estimated_price
