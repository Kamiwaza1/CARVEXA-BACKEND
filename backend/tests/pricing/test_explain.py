import numpy as np
import pandas as pd
import pytest
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

from app.domains.pricing.dao import PricingRepository
from app.domains.pricing.domain import CarSpec, Fuel, Transmission
from app.domains.pricing.service import PricingService
from app.infrastructure.model_store import ModelArtifact, PriceExplanation

CATEGORICAL = ("brand", "model", "fuel", "transmission", "body")
NUMERIC = ("year", "mileage_km", "num_options", "power_kw", "doors")


def trained_gb_artifact() -> ModelArtifact:
    """A tiny real HistGradientBoosting pipeline where price depends strongly on mileage and
    transmission and not at all on doors, so the explanation has a known right answer."""
    rng = np.random.default_rng(0)
    n = 600
    df = pd.DataFrame({
        "brand": "Volkswagen", "model": "Volkswagen Golf", "fuel": "Benzine", "body": "Hatchback",
        "transmission": rng.choice(["Handgeschakeld", "Automaat"], n),
        "year": rng.integers(2015, 2024, n).astype(float),
        "mileage_km": rng.integers(5_000, 200_000, n).astype(float),
        "num_options": rng.integers(0, 30, n).astype(float),
        "power_kw": rng.integers(60, 150, n).astype(float),
        "doors": rng.integers(3, 6, n).astype(float),
    })
    price = (30_000 - 0.08 * df.mileage_km + 3_000 * (df.transmission == "Automaat")
             + 500 * (df.year - 2015))
    pipe = Pipeline([
        ("pre", ColumnTransformer(
            [("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan),
              list(CATEGORICAL))], remainder="passthrough")),
        ("model", HistGradientBoostingRegressor(max_iter=100, random_state=0)),
    ])
    pipe.fit(df[[*CATEGORICAL, *NUMERIC]], np.log(price))
    return ModelArtifact(
        pipeline=pipe, categorical=CATEGORICAL, numeric=NUMERIC,
        categories={c: (str(df[c].iloc[0]),) for c in CATEGORICAL},
        train_years=(2020,), median_options=10, version="gb-test",
    )


def features(**overrides) -> pd.DataFrame:
    row = {"brand": "Volkswagen", "model": "Volkswagen Golf", "fuel": "Benzine", "body": "Hatchback",
           "transmission": "Handgeschakeld", "year": 2020, "mileage_km": 60_000,
           "num_options": 10, "power_kw": 81.0, "doors": 5, **overrides}
    return pd.DataFrame([row])


def test_impacts_add_up_exactly_to_the_price():
    artifact = trained_gb_artifact()
    f = features()
    explanation = artifact.explain(f)
    assert explanation is not None
    price = artifact.predict(f).price_eur
    assert explanation.baseline_eur + sum(explanation.impacts_eur.values()) == pytest.approx(price, rel=1e-6)


def test_attributes_the_price_actually_depends_on_matter_most():
    artifact = trained_gb_artifact()
    impacts = artifact.explain(features(mileage_km=190_000)).impacts_eur
    # very high mileage must lower the price; doors never influenced it
    assert impacts["mileage_km"] < 0
    assert abs(impacts["doors"]) < abs(impacts["mileage_km"]) / 10
    assert max(impacts, key=lambda k: abs(impacts[k])) in {"mileage_km", "transmission", "year"}


def test_explain_is_none_for_a_model_that_cannot_handle_missing_values(artifact):
    # the stub pipeline in conftest has no steps -> no meaningful "attribute unknown" input
    assert artifact.explain(features()) is None


class FakeExplainingArtifact:
    """Wraps the stub artifact but returns a fixed explanation."""

    def __init__(self, base: ModelArtifact, explanation: PriceExplanation):
        self._base, self._explanation = base, explanation

    def __getattr__(self, name):
        return getattr(self._base, name)

    def explain(self, _features):
        return self._explanation


def spec(**kw) -> CarSpec:
    base = dict(brand="Volkswagen", model="Golf", year=2021, mileage_km=60000,
                fuel=Fuel.PETROL, transmission=Transmission.MANUAL)
    return CarSpec(**{**base, **kw})


def test_service_reports_only_price_raising_drivers_largest_first(artifact):
    explanation = PriceExplanation(
        baseline_eur=21_000.4,
        impacts_eur={"fuel": -50.0, "mileage_km": 1_543.6, "transmission": -7_090.2, "year": 468.2,
                     "brand_model": 5_419.0, "power": 0.0, "doors": 0.0, "num_options": 0.4},
    )
    est = PricingService(PricingRepository(FakeExplainingArtifact(artifact, explanation)), 0.10).estimate(spec())

    # negatives are dropped, and so is num_options (+0.4 rounds to 0); power/doors weren't given
    assert [d.attribute for d in est.drivers] == ["brand_model", "mileage_km", "year"]
    assert all(d.impact_eur > 0 for d in est.drivers)
    by_attr = {d.attribute: d for d in est.drivers}
    assert by_attr["brand_model"].value == "Volkswagen Golf"
    assert by_attr["brand_model"].impact_eur == 5_419
    assert by_attr["mileage_km"].value == "60,000 km"


def test_service_shows_power_and_doors_when_provided_and_positive(artifact):
    explanation = PriceExplanation(baseline_eur=20_000.0, impacts_eur={"power": 800.0, "doors": 5.0})
    est = PricingService(PricingRepository(FakeExplainingArtifact(artifact, explanation)), 0.10).estimate(
        spec(power_kw=81, doors=5))
    assert {(d.attribute, d.value) for d in est.drivers} == {("power", "81 kW"), ("doors", "5")}


def test_service_reports_no_drivers_when_nothing_raises_the_price(artifact):
    explanation = PriceExplanation(baseline_eur=20_000.0, impacts_eur={"fuel": -50.0, "year": -900.0})
    est = PricingService(PricingRepository(FakeExplainingArtifact(artifact, explanation)), 0.10).estimate(spec())
    assert est.drivers == ()


def test_estimate_without_explanation_has_no_drivers(artifact):
    est = PricingService(PricingRepository(artifact), 0.10).estimate(spec())
    assert est.drivers == ()


def test_api_returns_drivers_field(client, car_payload):
    body = client.post("/api/v1/pricing/estimate", json=car_payload).json()
    assert "baseline_eur" not in body
    assert body["drivers"] == []   # stub model can't explain itself
