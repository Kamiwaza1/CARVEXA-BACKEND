"""History application service: works purely in domain terms, same as pricing's."""
import uuid
from datetime import UTC, datetime

from app.core.exceptions import NotFoundError
from app.domains.history.dao import HistoryRepository
from app.domains.history.domain import HistoryEntry, ListingCheck
from app.domains.listing.domain import ListingEvaluation
from app.domains.pricing.domain import CarSpec, PriceEstimate


class HistoryService:
    def __init__(self, repository: HistoryRepository):
        self._repository = repository

    def record(self, spec: CarSpec, estimate: PriceEstimate) -> HistoryEntry:
        return self._repository.add(spec, estimate, created_at=datetime.now(UTC))

    def record_listing(self, evaluation: ListingEvaluation, snapshot: dict | None = None) -> HistoryEntry:
        """`snapshot` is the JSON-ready response shown to the visitor; keeping it is what lets
        the result be reopened later by id."""
        listing = evaluation.listing
        check = ListingCheck(
            url=listing.url, source=listing.source.value, title=listing.title,
            listed_price_eur=listing.listed_price_eur, verdict=evaluation.verdict.value,
            diff_pct=evaluation.diff_pct,
        )
        return self._repository.add(
            listing.spec, evaluation.estimate, created_at=datetime.now(UTC), listing=check, result=snapshot,
        )

    def get_listing_result(self, result_id: uuid.UUID) -> dict:
        result = self._repository.get_result(result_id)
        if result is None:
            raise NotFoundError("That result doesn't exist, or it isn't yours to view.")
        return result

    def recent(self, limit: int = 50) -> list[HistoryEntry]:
        return self._repository.list_recent(limit)
