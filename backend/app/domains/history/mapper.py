"""DTO <-> domain conversion for history. The controller is the only caller."""
from app.domains.history.domain import HistoryEntry
from app.domains.history.dto import HistoryEntryResponse, HistoryListResponse


def to_response(entry: HistoryEntry) -> HistoryEntryResponse:
    return HistoryEntryResponse(
        id=entry.id,
        created_at=entry.created_at,
        brand=entry.spec.brand,
        model=entry.spec.model,
        year=entry.spec.year,
        mileage_km=entry.spec.mileage_km,
        fuel=entry.spec.fuel,
        transmission=entry.spec.transmission,
        body=entry.spec.body,
        num_options=entry.spec.num_options,
        power_kw=entry.spec.power_kw,
        doors=entry.spec.doors,
        estimated_price_eur=entry.estimate.price_eur,
        range_low_eur=entry.estimate.low_eur,
        range_high_eur=entry.estimate.high_eur,
        warnings=list(entry.estimate.warnings),
        model_version=entry.estimate.model_version,
        kind="listing" if entry.listing else "estimate",
        listing_url=entry.listing.url if entry.listing else None,
        listing_source=entry.listing.source if entry.listing else None,
        listing_title=entry.listing.title if entry.listing else None,
        listed_price_eur=entry.listing.listed_price_eur if entry.listing else None,
        verdict=entry.listing.verdict if entry.listing else None,
        diff_pct=entry.listing.diff_pct if entry.listing else None,
        has_result=entry.has_result,
    )


def to_list_response(entries: list[HistoryEntry]) -> HistoryListResponse:
    items = [to_response(e) for e in entries]
    return HistoryListResponse(items=items, count=len(items))
