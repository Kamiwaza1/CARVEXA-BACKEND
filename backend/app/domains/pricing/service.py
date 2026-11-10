"""Pricing application service: orchestrates the repository call and reliability warnings.

Works purely in domain terms (CarSpec in, PriceEstimate out) — it never sees a DTO or the
model artifact directly, only the repository.
"""
from app.domains.pricing.dao import PricingRepository
from app.domains.pricing.domain import CarSpec, PriceDriver, PriceEstimate
from app.infrastructure.model_store import HIGH_UNCERTAINTY_THRESHOLD


def _display_value(spec: CarSpec, attribute: str) -> str | None:
    """The car's value for an attribute as shown to the user; None if the user didn't give one."""
    match attribute:
        case "brand_model":
            return f"{spec.brand} {spec.model}"
        case "year":
            return str(spec.year)
        case "mileage_km":
            return f"{spec.mileage_km:,} km"
        case "fuel":
            return spec.fuel.value
        case "transmission":
            return spec.transmission.value
        case "body":
            return spec.body.value
        case "num_options":
            return str(spec.num_options) if spec.num_options is not None else "typical"
        case "power":
            return f"{spec.power_kw:g} kW" if spec.power_kw is not None else None
        case "doors":
            return str(spec.doors) if spec.doors is not None else None
    return None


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

        explanation = self._repository.explain(spec)
        drivers: tuple[PriceDriver, ...] = ()
        if explanation is not None:
            # Only what pushes the price UP, largest first. Attributes the user didn't provide
            # (power, doors) have nothing to show, and an impact that rounds to 0 isn't a driver.
            drivers = tuple(
                PriceDriver(attribute=name, value=value, impact_eur=round(impact))
                for name, impact in sorted(explanation.impacts_eur.items(), key=lambda kv: -kv[1])
                if round(impact) > 0 and (value := _display_value(spec, name)) is not None
            )

        return PriceEstimate(
            price_eur=round(prediction.price_eur),
            low_eur=round(low_eur),
            high_eur=round(high_eur),
            warnings=tuple(warnings),
            model_version=self._repository.version,
            confidence_spread_pct=prediction.relative_spread,
            drivers=drivers,
        )
