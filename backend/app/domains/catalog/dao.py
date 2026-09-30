"""Data access layer for catalog: reads the brand/model vocabulary out of the model
artifact. No database here either — same artifact the pricing repository wraps."""
from app.infrastructure.model_store import ModelArtifact


class CatalogRepository:
    def __init__(self, artifact: ModelArtifact):
        self._artifact = artifact

    def brands(self) -> tuple[str, ...]:
        return self._artifact.categories["brand"]

    def brand_model_keys(self) -> tuple[str, ...]:
        """Model categories are stored as '<brand> <model>'."""
        return self._artifact.categories["model"]

    @property
    def train_years(self) -> tuple[int, ...]:
        return self._artifact.train_years
