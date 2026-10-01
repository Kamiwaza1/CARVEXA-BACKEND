"""Pricing application service: orchestrates the repository call and reliability warnings.

Works purely in domain terms (CarSpec in, PriceEstimate out) — it never sees a DTO or the
model artifact directly, only the repository.
"""
from app.domains.pricing.dao import PricingRepository
from app.domains.pricing.domain import CarSpec, PriceEstimate
from app.infrastructure.model_store import HIGH_UNCERTAINTY_THRESHOLD


class PricingService:
    def __init__(self, repository: PricingRepository, range_pct: float):
        self._repository = repository
        self._range_pct = range_pct

    def estimate(self, spec: CarSpec) -> PriceEstimate:
        prediction, warnings = self._repository.predict(spec)

        years = self._repository.train_years
        if spec.year not in years:
            warnings.append(
                f"No training data for {spec.year} (model saw {', '.join(map(str, years))}); "
                "estimate is an extrapolation and unreliable."
            )

        if prediction.low_eur is not None and prediction.high_eur is not None:
            # ensemble-based range: how much the model's own trees actually disagree
            low_eur, high_eur = prediction.low_eur, prediction.high_eur
        else:
            # fallback for a model type with no per-tree predictions to draw a range from
            low_eur = prediction.price_eur * (1 - self._range_pct)
            high_eur = prediction.price_eur * (1 + self._range_pct)

        if prediction.relative_spread is not None and prediction.relative_spread > HIGH_UNCERTAINTY_THRESHOLD:
            warnings.append(
                f"The model's individual trees disagree strongly on this car (range spans "
                f"{prediction.relative_spread:.0%} of the estimate) — this combination is "
                "likely rare in the training data; treat this estimate as a rough guess."
            )

        return PriceEstimate(
            price_eur=round(prediction.price_eur),
            low_eur=round(low_eur),
            high_eur=round(high_eur),
            warnings=tuple(warnings),
            model_version=self._repository.version,
            confidence_spread_pct=prediction.relative_spread,
        )
