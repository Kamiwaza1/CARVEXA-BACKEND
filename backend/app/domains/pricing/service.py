"""Pricing application service: orchestrates feature building, prediction and reliability warnings."""
from app.domains.pricing.domain import CarSpec, PriceEstimate
from app.domains.pricing.features import build_features
from app.infrastructure.model_store import ModelArtifact


class PricingService:
    def __init__(self, artifact: ModelArtifact, range_pct: float):
        self._artifact = artifact
        self._range_pct = range_pct

    def estimate(self, spec: CarSpec) -> PriceEstimate:
        features, warnings = build_features(spec, self._artifact)

        years = self._artifact.train_years
        if spec.year not in years:
            warnings.append(
                f"No training data for {spec.year} (model saw {', '.join(map(str, years))}); "
                "estimate is an extrapolation and unreliable."
            )

        price = self._artifact.predict_price(features)
        return PriceEstimate(
            price_eur=round(price),
            low_eur=round(price * (1 - self._range_pct)),
            high_eur=round(price * (1 + self._range_pct)),
            warnings=tuple(warnings),
            model_version=self._artifact.version,
        )
