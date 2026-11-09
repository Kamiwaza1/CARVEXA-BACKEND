"""Data access layer for history: the only code that talks to the history table.

`EstimateHistoryRow` is the ORM entity (SQLAlchemy's equivalent of a JPA `@Entity`) — the
database's shape for a history entry. It stays in this file, next to the repository that is
the only thing allowed to query it; domain.py's `HistoryEntry` is the shape everything else
in the app works with. `HistoryRepository` converts between the two so no other layer ever
sees a SQLAlchemy row.
"""
import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, Integer, String, Uuid, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.domains.history.domain import HistoryEntry, ListingCheck
from app.domains.pricing.domain import (
    Body,
    CarSpec,
    Fuel,
    PriceEstimate,
    Transmission,
)
from app.infrastructure.database import Base


class EstimateHistoryRow(Base):
    __tablename__ = "estimate_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)

    # Owner: the anonymous browser session that made this entry (see infrastructure/session.py).
    # Nullable only so the column can be ALTERed onto an existing table; rows from before it
    # existed have no owner and are visible to nobody. Postgres row-level security is keyed on
    # this column (see enable_session_rls).
    session_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True, nullable=True)

    # the request (CarSpec)
    brand: Mapped[str] = mapped_column(String(50))
    model: Mapped[str] = mapped_column(String(80))
    year: Mapped[int] = mapped_column(Integer)
    mileage_km: Mapped[int] = mapped_column(Integer)
    fuel: Mapped[str] = mapped_column(String(20))
    transmission: Mapped[str] = mapped_column(String(20))
    body: Mapped[str] = mapped_column(String(20))
    num_options: Mapped[int | None] = mapped_column(Integer, nullable=True)
    power_kw: Mapped[float | None] = mapped_column(Float, nullable=True)
    doors: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # the result (PriceEstimate)
    estimated_price_eur: Mapped[int] = mapped_column(Integer)
    range_low_eur: Mapped[int] = mapped_column(Integer)
    range_high_eur: Mapped[int] = mapped_column(Integer)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    model_version: Mapped[str] = mapped_column(String(100))

    # only set for entries that came from a listing check (kind == "listing")
    kind: Mapped[str] = mapped_column(String(20), default="estimate", server_default="estimate")
    listing_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    listing_source: Mapped[str | None] = mapped_column(String(30), nullable=True)
    listing_title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    listed_price_eur: Mapped[int | None] = mapped_column(Integer, nullable=True)
    verdict: Mapped[str | None] = mapped_column(String(30), nullable=True)
    diff_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Snapshot of the full listing-check response as the visitor saw it (images, spec, estimate,
    # verdict), so the result page can be reopened later at /result/<id> exactly as it was.
    # Null for manual estimates and for listing checks recorded before this column existed.
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Random id used in URLs instead of the sequential primary key, so result pages can't be
    # enumerated (/result/1, /result/2, ...). Null only for rows that predate the column.
    public_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, unique=True, index=True, nullable=True, default=uuid.uuid4)


def _to_domain(row: EstimateHistoryRow) -> HistoryEntry:
    spec = CarSpec(
        brand=row.brand, model=row.model, year=row.year, mileage_km=row.mileage_km,
        fuel=Fuel(row.fuel), transmission=Transmission(row.transmission),
        body=Body(row.body),
        num_options=row.num_options, power_kw=row.power_kw, doors=row.doors,
    )
    estimate = PriceEstimate(
        price_eur=row.estimated_price_eur, low_eur=row.range_low_eur, high_eur=row.range_high_eur,
        warnings=tuple(row.warnings), model_version=row.model_version,
    )
    listing = None
    if row.kind == "listing":
        listing = ListingCheck(
            url=row.listing_url or "", source=row.listing_source or "", title=row.listing_title or "",
            listed_price_eur=row.listed_price_eur, verdict=row.verdict or "", diff_pct=row.diff_pct,
        )
    return HistoryEntry(id=row.id, created_at=row.created_at, spec=spec, estimate=estimate, listing=listing,
        result_id=row.public_id if row.result is not None else None,
    )


class HistoryRepository:
    """Every read and write is scoped to one anonymous session: a visitor only ever sees and
    creates their own entries."""

    def __init__(self, session: Session, session_id: uuid.UUID):
        self._session = session
        self._session_id = session_id

    def add(
        self, spec: CarSpec, estimate: PriceEstimate, created_at: datetime,
        listing: ListingCheck | None = None, result: dict | None = None,
    ) -> HistoryEntry:
        row = EstimateHistoryRow(
            session_id=self._session_id,
            created_at=created_at,
            brand=spec.brand, model=spec.model, year=spec.year, mileage_km=spec.mileage_km,
            fuel=spec.fuel.value, transmission=spec.transmission.value,
            body=spec.body.value,
            num_options=spec.num_options, power_kw=spec.power_kw, doors=spec.doors,
            estimated_price_eur=estimate.price_eur, range_low_eur=estimate.low_eur,
            range_high_eur=estimate.high_eur, warnings=list(estimate.warnings),
            model_version=estimate.model_version,
            kind="listing" if listing else "estimate",
            listing_url=listing.url if listing else None,
            listing_source=listing.source if listing else None,
            listing_title=listing.title if listing else None,
            listed_price_eur=listing.listed_price_eur if listing else None,
            verdict=listing.verdict if listing else None,
            diff_pct=listing.diff_pct if listing else None,
            result=result,
        )
        self._session.add(row)
        self._session.commit()
        self._session.refresh(row)
        return _to_domain(row)

    def list_recent(self, limit: int = 50) -> list[HistoryEntry]:
        stmt = (
            select(EstimateHistoryRow)
            .where(EstimateHistoryRow.session_id == self._session_id)
            .order_by(EstimateHistoryRow.created_at.desc())
            .limit(limit)
        )
        rows = self._session.scalars(stmt).all()
        return [_to_domain(row) for row in rows]

    def get_result(self, result_id: uuid.UUID) -> dict | None:
        """The stored listing-check snapshot of one of *this session's* entries, or None if
        there is no such entry (or it belongs to someone else, or has no snapshot)."""
        stmt = select(EstimateHistoryRow.result).where(
            EstimateHistoryRow.public_id == result_id,
            EstimateHistoryRow.session_id == self._session_id,
        )
        return self._session.scalar(stmt)
