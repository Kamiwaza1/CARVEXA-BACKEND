"""History application service: works purely in domain terms, same as pricing's."""
from datetime import UTC, datetime

from app.domains.history.dao import HistoryRepository
from app.domains.history.domain import HistoryEntry, ListingCheck
from app.domains.listing.domain import ListingEvaluation
from app.domains.pricing.domain import CarSpec, PriceEstimate


class HistoryService:
    def __init__(self, repository: HistoryRepository):
        self._repository = repository

    def record(self, spec: CarSpec, estimate: PriceEstimate) -> HistoryEntry:
        return self._repository.add(spec, estimate, created_at=datetime.now(UTC))

    def record_listing(self, evaluation: ListingEvaluation) -> HistoryEntry:
        listing = evaluation.listing
        check = ListingCheck(
            url=listing.url, source=listing.source.value, title=listing.title,
            listed_price_eur=listing.listed_price_eur, verdict=evaluation.verdict.value,
            diff_pct=evaluation.diff_pct,
        )
        return self._repository.add(listing.spec, evaluation.estimate, created_at=datetime.now(UTC), listing=check)

    def recent(self, limit: int = 50) -> list[HistoryEntry]:
        return self._repository.list_recent(limit)
