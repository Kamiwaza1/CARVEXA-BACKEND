from app.domains.pricing.dao import PricingRepository, build_features
from app.domains.pricing.domain import CarSpec, Fuel, Transmission
from app.domains.pricing.service import PricingService


def spec(**kw) -> CarSpec:
    base = dict(brand="Volkswagen", model="Golf", year=2021, mileage_km=60000,
                fuel=Fuel.PETROL, transmission=Transmission.MANUAL)
    return CarSpec(**{**base, **kw})


def make_service(artifact, range_pct: float = 0.10) -> PricingService:
    return PricingService(PricingRepository(artifact), range_pct)


def test_estimate_and_range(artifact):
    est = make_service(artifact).estimate(spec())
    assert est.price_eur == 20_000
    assert (est.low_eur, est.high_eur) == (18_000, 22_000)
    assert est.warnings == ()
    assert est.model_version == "test-model"


def test_year_outside_training_data_warns(artifact):
    est = make_service(artifact).estimate(spec(year=2019))
    assert any("2019" in w for w in est.warnings)


def test_unknown_model_of_known_brand_falls_back_to_other(artifact):
    features, warnings = build_features(spec(model="Polo"), artifact)
    assert features.loc[0, "brand"] == "Volkswagen"
    assert features.loc[0, "model"] == "Other"
    assert warnings


def test_unknown_brand_groups_brand_and_model(artifact):
    features, warnings = build_features(spec(brand="Tesla", model="Model 3"), artifact)
    assert (features.loc[0, "brand"], features.loc[0, "model"]) == ("Other", "Other")
    assert warnings


def test_brand_and_model_match_is_case_insensitive(artifact):
    features, warnings = build_features(spec(brand="volkswagen", model="golf"), artifact)
    assert features.loc[0, "model"] == "Volkswagen Golf"
    assert warnings == []


def test_options_default_to_typical_value_and_labels_are_mapped(artifact):
    features, _ = build_features(spec(), artifact)
    assert features.loc[0, "num_options"] == 12
    assert features.loc[0, "fuel"] == "Benzine"
    assert features.loc[0, "transmission"] == "Handgeschakeld"
    assert "car_age" not in features.columns
