"""Turns a CarSpec into the exact feature row the model was trained on.

Must stay in sync with the feature engineering in notebooks/car_price_model.ipynb.
"""
import pandas as pd

from app.domains.pricing.domain import Body, CarSpec, EnergyLabel, Fuel, Transmission
from app.infrastructure.model_store import ModelArtifact

CURRENT_YEAR = 2026  # car_age reference year used at training time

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

    energy_label = "Unknown" if spec.energy_label is EnergyLabel.UNKNOWN else spec.energy_label.value
    row = {
        "brand": brand,
        "model": model,
        "fuel": FUEL_LABELS[spec.fuel],
        "transmission": TRANSMISSION_LABELS[spec.transmission],
        "body": BODY_LABELS[spec.body],
        "energy_label": energy_label,
        "year": spec.year,
        "car_age": CURRENT_YEAR - spec.year,
        "mileage_km": spec.mileage_km,
        # Ads from dealers list 30-40 options and private ones few; default to the typical value
        "num_options": spec.num_options if spec.num_options is not None else artifact.median_options,
        "power_kw": spec.power_kw,
        "doors": spec.doors,
    }
    return pd.DataFrame([row]), warnings
