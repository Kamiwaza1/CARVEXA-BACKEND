"""DTO <-> domain conversion for pricing. The controller is the only caller."""
from app.domains.pricing.domain import CarSpec, PriceEstimate
from app.domains.pricing.dto import CarSpecRequest, PriceDriverResponse, PriceEstimateResponse


def to_domain(dto: CarSpecRequest) -> CarSpec:
    return CarSpec(**dto.model_dump())


def to_response(estimate: PriceEstimate) -> PriceEstimateResponse:
    return PriceEstimateResponse(
        estimated_price_eur=estimate.price_eur,
        range_low_eur=estimate.low_eur,
        range_high_eur=estimate.high_eur,
        warnings=list(estimate.warnings),
        model_version=estimate.model_version,
        confidence_spread_pct=estimate.confidence_spread_pct,
        drivers=[
            PriceDriverResponse(attribute=d.attribute, value=d.value, impact_eur=d.impact_eur)
            for d in estimate.drivers
        ],
    )
