"""Pydantic models for the pricing API (presentation layer).

Pure data — no conversion logic. DTO <-> domain conversion lives in mapper.py so this
module can be read as "what the wire format looks like" on its own.
"""
from datetime import date
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domains.pricing.domain import Body, Fuel, Transmission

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


class PriceDriverResponse(BaseModel):
    attribute: str = Field(description="brand_model, year, mileage_km, fuel, transmission, body, num_options, power or doors")
    value: str = Field(description="The car's value for this attribute")
    impact_eur: int = Field(gt=0, description="EUR this attribute adds to the estimate")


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
    confidence_spread_pct: float | None = Field(
        default=None,
        description=(
            "(range_high - range_low) / estimated_price, from how much the model's own "
            "trees disagree with each other. Higher = less reliable. None if the deployed "
            "model type doesn't expose this."
        ),
    )
    drivers: list[PriceDriverResponse] = Field(
        default_factory=list,
        description=(
            "Attributes that push the estimate up, largest effect first. Empty if the deployed "
            "model type can't explain itself."
        ),
    )
