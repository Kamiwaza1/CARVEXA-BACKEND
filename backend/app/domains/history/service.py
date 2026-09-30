"""History application service: works purely in domain terms, same as pricing's."""
from datetime import UTC, datetime

from app.domains.history.dao import HistoryRepository
from app.domains.history.domain import HistoryEntry
from app.domains.pricing.domain import CarSpec, PriceEstimate


class HistoryService:
    def __init__(self, repository: HistoryRepository):
        self._repository = repository

    def record(self, spec: CarSpec, estimate: PriceEstimate) -> HistoryEntry:
        return self._repository.add(spec, estimate, created_at=datetime.now(UTC))

    def recent(self, limit: int = 50) -> list[HistoryEntry]:
        return self._repository.list_recent(limit)
