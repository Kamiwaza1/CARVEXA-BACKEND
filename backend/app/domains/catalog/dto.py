"""Pydantic models for the catalog API. Pure data; see mapper.py for the domain conversion."""
from pydantic import BaseModel, Field

from app.domains.pricing.domain import Body, EnergyLabel, Fuel, Transmission


class BrandModelsResponse(BaseModel):
    brand: str
    models: list[str]


class CatalogResponse(BaseModel):
    brands: list[BrandModelsResponse]
    years: list[int] = Field(description="Model years present in the training data")
    fuels: list[Fuel]
    transmissions: list[Transmission]
    bodies: list[Body]
    energy_labels: list[EnergyLabel]
