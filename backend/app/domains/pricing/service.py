"""Pricing application service: orchestrates the repository call and reliability warnings.

Works purely in domain terms (CarSpec in, PriceEstimate out) — it never sees a DTO or the
model artifact directly, only the repository.
"""
from app.domains.pricing.dao import PricingRepository
from app.domains.pricing.domain import CarSpec, PriceEstimate


class PricingService:
    def __init__(self, repository: PricingRepository, range_pct: float):
        self._repository = repository
        self._range_pct = range_pct

    def estimate(self, spec: CarSpec) -> PriceEstimate:
        price, warnings = self._repository.predict(spec)

        years = self._repository.train_years
        if spec.year not in years:
            warnings.append(
                f"No training data for {spec.year} (model saw {', '.join(map(str, years))}); "
                "estimate is an extrapolation and unreliable."
            )

        return PriceEstimate(
            price_eur=round(price),
            low_eur=round(price * (1 - self._range_pct)),
            high_eur=round(price * (1 + self._range_pct)),
            warnings=tuple(warnings),
            model_version=self._repository.version,
        )
