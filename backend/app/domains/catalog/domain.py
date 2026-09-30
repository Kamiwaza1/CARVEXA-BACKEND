"""Catalog domain: what the model knows about, so clients can build valid dropdowns."""
from dataclasses import dataclass


@dataclass(frozen=True)
class BrandModels:
    brand: str
    models: tuple[str, ...]


@dataclass(frozen=True)
class Catalog:
    brands: tuple[BrandModels, ...]
    years: tuple[int, ...]
