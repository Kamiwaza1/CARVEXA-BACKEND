"""Pricing domain: vocabulary and plain value objects, no framework dependencies.

Enum values are the API's English vocabulary. The Dutch labels the model was trained on
are an implementation detail of features.py.
"""
from dataclasses import dataclass
from enum import StrEnum


class Fuel(StrEnum):
    PETROL = "petrol"
    DIESEL = "diesel"
    ELECTRIC = "electric"
    HYBRID_PETROL = "hybrid_petrol"
    HYBRID_DIESEL = "hybrid_diesel"
    LPG = "lpg"
    CNG = "cng"
    OTHER = "other"


class Transmission(StrEnum):
    MANUAL = "manual"
    AUTOMATIC = "automatic"


class Body(StrEnum):
    HATCHBACK = "hatchback"
    SUV = "suv"
    STATION_WAGON = "station_wagon"
    SEDAN = "sedan"
    MPV = "mpv"
    CONVERTIBLE = "convertible"
    COUPE = "coupe"
    OTHER = "other"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class CarSpec:
    brand: str
    model: str
    year: int
    mileage_km: int
    fuel: Fuel
    transmission: Transmission
    body: Body = Body.UNKNOWN
    num_options: int | None = None   # options listed on the ad; None -> typical value
    power_kw: float | None = None
    doors: int | None = None


@dataclass(frozen=True)
class PriceEstimate:
    price_eur: int
    low_eur: int
    high_eur: int
    warnings: tuple[str, ...]
    model_version: str
    # (high_eur - low_eur) / price_eur. None when the model type doesn't expose per-tree
    # predictions. Not just a display number — listing evaluation (domains/listing) uses
    # this to refuse to call a listing over/underpriced when the model itself is too unsure.
    confidence_spread_pct: float | None = None
