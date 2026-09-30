"""Catalog application service: builds the Catalog domain object from the repository."""
from app.domains.catalog.dao import CatalogRepository
from app.domains.catalog.domain import BrandModels, Catalog

_PLACEHOLDERS = {"Other", "Unknown", "Overige modellen"}


class CatalogService:
    def __init__(self, repository: CatalogRepository):
        self._repository = repository

    def get_catalog(self) -> Catalog:
        model_keys = self._repository.brand_model_keys()
        brands = []
        for brand in sorted(self._repository.brands()):
            if brand in _PLACEHOLDERS:
                continue
            prefix = f"{brand} "
            models = sorted(
                key[len(prefix):]
                for key in model_keys
                if key.startswith(prefix) and key[len(prefix):] not in _PLACEHOLDERS
            )
            brands.append(BrandModels(brand=brand, models=tuple(models)))
        return Catalog(brands=tuple(brands), years=self._repository.train_years)
