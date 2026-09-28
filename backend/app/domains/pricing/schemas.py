"""Pydantic models for the pricing API (presentation layer).

Requests are validated strictly (unknown fields rejected, ranges enforced); the response
model documents exactly what clients can rely on.
"""
from datetime import date
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domains.pricing.domain import (
    Body,
    CarSpec,
    EnergyLabel,
    Fuel,
    PriceEstimate,
    Transmission,
)

MIN_YEAR = 2000


class CarSpecRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={
            "example": {
                "brand": "Volkswagen",
                "model": "Golf",
                "year": 2021,
                "mileage_km": 60000,
                "fuel": "petrol",
                "transmission": "manual",
                "body": "hatchback",
                "energy_label": "B",
            }
        },
    )

    brand: str = Field(min_length=1, max_length=50, description="Make, e.g. 'Volkswagen'")
    model: str = Field(min_length=1, max_length=80, description="Model, e.g. 'Golf'")
    year: int = Field(ge=MIN_YEAR, description="Model year (construction year)")
    mileage_km: int = Field(ge=0, le=1_000_000, description="Odometer reading in km")
    fuel: Fuel
    transmission: Transmission
    body: Body = Body.UNKNOWN
    energy_label: EnergyLabel = EnergyLabel.UNKNOWN
    num_options: int | None = Field(
        default=None, ge=0, le=200,
        description="Number of options listed on the ad. Omit for the typical value.",
    )
    power_kw: float | None = Field(default=None, gt=0, le=1500, description="Engine power in kW")
    doors: int | None = Field(default=None, ge=1, le=6)

    @field_validator("year")
    @classmethod
    def year_not_in_far_future(cls, v: int) -> int:
        # next year's models are already advertised
        if v > date.today().year + 1:
            raise ValueError(f"year cannot be later than {date.today().year + 1}")
        return v

    def to_domain(self) -> CarSpec:
        return CarSpec(**self.model_dump())


class PriceEstimateResponse(BaseModel):
    estimated_price_eur: int = Field(description="Point estimate of the asking price")
    range_low_eur: int
    range_high_eur: int
    currency: str = "EUR"
    warnings: list[str] = Field(
        default_factory=list,
        description="Reasons the estimate may be unreliable (unknown model, year outside training data)",
    )
    model_version: str

    @classmethod
    def from_domain(cls, estimate: PriceEstimate) -> Self:
        return cls(
            estimated_price_eur=estimate.price_eur,
            range_low_eur=estimate.low_eur,
            range_high_eur=estimate.high_eur,
            warnings=list(estimate.warnings),
            model_version=estimate.model_version,
        )
