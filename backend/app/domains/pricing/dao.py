"""Data access layer for pricing: the only code that talks to the trained model artifact.

There is no database here — the "data source" is the joblib artifact `infrastructure/
model_store.py` loads at startup. `build_features` must stay in sync with the feature
engineering in notebooks/car_price_model.ipynb; it is a module-level function (not just a
method) so it can be unit-tested directly, the same way a query method on a repository
would be tested against a fixture, without going through the full repository object.
"""
import pandas as pd

from app.domains.pricing.domain import Body, CarSpec, Fuel, Transmission
from app.infrastructure.model_store import ModelArtifact, PriceExplanation, PricePrediction

KW_TO_PK = 1.35962  # 1 kW in metric horsepower
CURRENT_YEAR = 2026  # only for model files that still have the car_age feature

# English API vocabulary -> Marktplaats (Dutch) labels used in the training data
FUEL_LABELS = {
    Fuel.PETROL: "Benzine",
    Fuel.DIESEL: "Diesel",
    Fuel.ELECTRIC: "Elektrisch",
    Fuel.HYBRID_PETROL: "Hybride Elektrisch/Benzine",
    Fuel.HYBRID_DIESEL: "Hybride Elektrisch/Diesel",
    Fuel.LPG: "LPG",
    Fuel.CNG: "CNG (Aardgas)",
    Fuel.OTHER: "Overige brandstoffen",
}
TRANSMISSION_LABELS = {Transmission.MANUAL: "Handgeschakeld", Transmission.AUTOMATIC: "Automaat"}
BODY_LABELS = {
    Body.HATCHBACK: "Hatchback",
    Body.SUV: "SUV of Terreinwagen",
    Body.STATION_WAGON: "Stationwagon",
    Body.SEDAN: "Sedan",
    Body.MPV: "MPV",
    Body.CONVERTIBLE: "Cabriolet",
    Body.COUPE: "Coupé",
    Body.OTHER: "Overige carrosserieën",
    Body.UNKNOWN: "Unknown",
}
GROUPED = "Other"  # rare brands/models were grouped under this label when training


def _match(value: str, known: tuple[str, ...]) -> str | None:
    """Case-insensitive lookup so 'volkswagen' and 'Volkswagen' are the same brand."""
    lookup = {k.lower(): k for k in known}
    return lookup.get(value.strip().lower())


def build_features(spec: CarSpec, artifact: ModelArtifact) -> tuple[pd.DataFrame, list[str]]:
    warnings: list[str] = []

    brand = _match(spec.brand, artifact.categories["brand"])
    if brand is None or brand == GROUPED:
        warnings.append(f"Brand '{spec.brand}' is not in the training data; estimate is less reliable.")
        brand, model = GROUPED, GROUPED
    else:
        model = _match(f"{brand} {spec.model}", artifact.categories["model"])
        if model is None:
            warnings.append(
                f"Model '{spec.brand} {spec.model}' is not in the training data; estimate is less reliable."
            )
            model = GROUPED

    row = {
        "brand": brand,
        "model": model,
        "fuel": FUEL_LABELS[spec.fuel],
        "transmission": TRANSMISSION_LABELS[spec.transmission],
        "body": BODY_LABELS[spec.body],
        "year": spec.year,
        "mileage_km": spec.mileage_km,
        # Ads from dealers list 30-40 options and private ones few; default to the typical value
        "num_options": spec.num_options if spec.num_options is not None else artifact.median_options,
        "power_kw": spec.power_kw,
        "doors": spec.doors,
    }
    if "power_pk" in artifact.numeric:
        # newer model files take horsepower (pk) instead of kW
        row["power_pk"] = spec.power_kw * KW_TO_PK if spec.power_kw is not None else None
    if "car_age" in artifact.numeric:
        # older model files were trained with this redundant (CURRENT_YEAR - year) column
        row["car_age"] = CURRENT_YEAR - spec.year
    if "energy_label" in artifact.categorical:
        # the trained model still has this feature but the app no longer collects it
        row["energy_label"] = "Unknown"
    return pd.DataFrame([row]), warnings


class PricingRepository:
    """Everything the pricing service needs from the model artifact, behind one interface
    — if pricing data ever moves to a real database, this is the only class that changes."""

    def __init__(self, artifact: ModelArtifact):
        self._artifact = artifact

    @property
    def train_years(self) -> tuple[int, ...]:
        return self._artifact.train_years

    @property
    def version(self) -> str:
        return self._artifact.version

    def predict(self, spec: CarSpec) -> tuple[PricePrediction, list[str]]:
        """Builds the model's feature row for spec and predicts. Returns (prediction,
        warnings), where warnings flags things like an unrecognised brand or model."""
        features, warnings = build_features(spec, self._artifact)
        return self._artifact.predict(features), warnings

    def explain(self, spec: CarSpec) -> PriceExplanation | None:
        """Per-attribute EUR impact on the price, or None if the model type can't provide it."""
        features, _ = build_features(spec, self._artifact)
        return self._artifact.explain(features)
