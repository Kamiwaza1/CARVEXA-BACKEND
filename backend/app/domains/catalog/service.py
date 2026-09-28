"""Catalog: what the model knows about, so clients can build valid dropdowns."""
from dataclasses import dataclass

from app.infrastructure.model_store import ModelArtifact

_PLACEHOLDERS = {"Other", "Unknown", "Overige modellen"}


@dataclass(frozen=True)
class BrandModels:
    brand: str
    models: tuple[str, ...]


@dataclass(frozen=True)
class Catalog:
    brands: tuple[BrandModels, ...]
    years: tuple[int, ...]


class CatalogService:
    def __init__(self, artifact: ModelArtifact):
        self._artifact = artifact

    def get_catalog(self) -> Catalog:
        # model categories are stored as "<brand> <model>"
        model_keys = self._artifact.categories["model"]
        brands = []
        for brand in sorted(self._artifact.categories["brand"]):
            if brand in _PLACEHOLDERS:
                continue
            prefix = f"{brand} "
            models = sorted(
                key[len(prefix):]
                for key in model_keys
                if key.startswith(prefix) and key[len(prefix):] not in _PLACEHOLDERS
            )
            brands.append(BrandModels(brand=brand, models=tuple(models)))
        return Catalog(brands=tuple(brands), years=self._artifact.train_years)
