import math

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.infrastructure.model_store import ModelArtifact
from app.main import create_app


class StubPipeline:
    """Predicts log(20_000) for every row, so tests don't depend on the trained model."""

    def predict(self, features):
        return [math.log(20_000)] * len(features)


@pytest.fixture
def artifact() -> ModelArtifact:
    return ModelArtifact(
        pipeline=StubPipeline(),
        categorical=("brand", "model", "fuel", "transmission", "body", "energy_label"),
        numeric=("year", "car_age", "mileage_km", "num_options", "power_kw", "doors"),
        categories={
            "brand": ("Kia", "Other", "Volkswagen"),
            "model": ("Kia Niro", "Kia Overige modellen", "Other", "Volkswagen Golf", "Volkswagen Unknown"),
            "fuel": ("Benzine",),
            "transmission": ("Handgeschakeld",),
            "body": ("Hatchback",),
            "energy_label": ("A", "Unknown"),
        },
        train_years=(2021, 2025, 2026),
        median_options=12,
        version="test-model",
    )


@pytest.fixture
def client(artifact, tmp_path) -> TestClient:
    # a real (temp, per-test) sqlite file, not :memory: — an in-memory db is scoped to a
    # single connection, and each request opens its own, so writes from one request
    # wouldn't be visible to the next.
    db_path = tmp_path / "test.db"
    app = create_app(Settings(model_path="/nonexistent.joblib", database_url=f"sqlite:///{db_path}"))
    with TestClient(app) as c:  # lifespan has run (found no model file, but did set up the db)
        app.state.artifact = artifact
        yield c


@pytest.fixture
def car_payload() -> dict:
    return {
        "brand": "Volkswagen", "model": "Golf", "year": 2021, "mileage_km": 60000,
        "fuel": "petrol", "transmission": "manual", "body": "hatchback", "energy_label": "B",
    }
