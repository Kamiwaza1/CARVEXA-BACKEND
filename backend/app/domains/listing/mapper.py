"""DTO <-> domain conversion for listing. The controller is the only caller."""
from app.domains.listing.domain import ListingEvaluation, ScrapedListing
from app.domains.listing.dto import ListingEvaluationResponse, ScrapedListingResponse
from app.domains.pricing.mapper import to_response as pricing_to_response


def _listing_to_response(listing: ScrapedListing) -> ScrapedListingResponse:
    return ScrapedListingResponse(
        source=listing.source.value,
        url=listing.url,
        title=listing.title,
        brand=listing.spec.brand,
        model=listing.spec.model,
        year=listing.spec.year,
        mileage_km=listing.spec.mileage_km,
        fuel=listing.spec.fuel.value,
        transmission=listing.spec.transmission.value,
        body=listing.spec.body.value,
        power_kw=listing.spec.power_kw,
        doors=listing.spec.doors,
        listed_price_eur=listing.listed_price_eur,
        image_urls=list(listing.image_urls),
        is_auction_bid=listing.is_auction_bid,
        license_plate=listing.license_plate,
    )


def to_response(evaluation: ListingEvaluation) -> ListingEvaluationResponse:
    return ListingEvaluationResponse(
        listing=_listing_to_response(evaluation.listing),
        estimate=pricing_to_response(evaluation.estimate),
        verdict=evaluation.verdict.value,
        diff_pct=evaluation.diff_pct,
    )
