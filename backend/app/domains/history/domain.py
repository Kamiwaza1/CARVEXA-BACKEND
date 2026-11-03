"""History domain: a past pricing estimate, kept so it can be looked up again later.

Reuses pricing's CarSpec/PriceEstimate as the vocabulary for what was asked and what came
back — a history entry is just those two, plus when it happened and an id.
"""
from dataclasses import dataclass
from datetime import datetime

from app.domains.pricing.domain import CarSpec, PriceEstimate


@dataclass(frozen=True)
class ListingCheck:
    """What was checked when a history entry came from a listing check, not a manual estimate."""
    url: str
    source: str
    title: str
    listed_price_eur: int | None
    verdict: str
    diff_pct: float | None


@dataclass(frozen=True)
class HistoryEntry:
    id: int
    created_at: datetime
    spec: CarSpec
    estimate: PriceEstimate
    listing: ListingCheck | None = None  # None = a manual estimate
    has_result: bool = False  # a snapshot was saved, so it can be reopened at /listing/results/<id>
