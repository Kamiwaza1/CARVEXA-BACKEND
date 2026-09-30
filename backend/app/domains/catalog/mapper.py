"""DTO <-> domain conversion for catalog. The controller is the only caller."""
from app.domains.catalog.domain import Catalog
from app.domains.catalog.dto import BrandModelsResponse, CatalogResponse
from app.domains.pricing.domain import Body, EnergyLabel, Fuel, Transmission


def to_response(catalog: Catalog) -> CatalogResponse:
    return CatalogResponse(
        brands=[BrandModelsResponse(brand=b.brand, models=list(b.models)) for b in catalog.brands],
        years=list(catalog.years),
        fuels=list(Fuel),
        transmissions=list(Transmission),
        bodies=list(Body),
        energy_labels=list(EnergyLabel),
    )
