from typing import Self

from pydantic import BaseModel, Field

from app.domains.catalog.service import Catalog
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

    @classmethod
    def from_domain(cls, catalog: Catalog) -> Self:
        return cls(
            brands=[BrandModelsResponse(brand=b.brand, models=list(b.models)) for b in catalog.brands],
            years=list(catalog.years),
            fuels=list(Fuel),
            transmissions=list(Transmission),
            bodies=list(Body),
            energy_labels=list(EnergyLabel),
        )
