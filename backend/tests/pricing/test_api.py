def test_estimate_ok(client, car_payload):
    r = client.post("/api/v1/pricing/estimate", json=car_payload)
    assert r.status_code == 200
    body = r.json()
    assert body["estimated_price_eur"] == 20_000
    assert body["range_low_eur"] < body["estimated_price_eur"] < body["range_high_eur"]
    assert body["currency"] == "EUR"
    assert body["warnings"] == []


def test_estimate_warns_for_untrained_year(client, car_payload):
    r = client.post("/api/v1/pricing/estimate", json={**car_payload, "year": 2010})
    assert r.status_code == 200
    assert r.json()["warnings"]


def test_rejects_invalid_input(client, car_payload):
    for bad in ({"year": 1985}, {"year": 2999}, {"mileage_km": -1}, {"fuel": "steam"}, {"doors": 0}):
        r = client.post("/api/v1/pricing/estimate", json={**car_payload, **bad})
        assert r.status_code == 422, bad


def test_rejects_missing_and_unknown_fields(client, car_payload):
    del car_payload["fuel"]
    assert client.post("/api/v1/pricing/estimate", json=car_payload).status_code == 422
    assert client.post("/api/v1/pricing/estimate", json={**car_payload, "fuel": "petrol", "colour": "red"}).status_code == 422


def test_model_unavailable_returns_503():
    from fastapi.testclient import TestClient
    from app.core.config import Settings
    from app.main import create_app

    with TestClient(create_app(Settings(model_path="/nonexistent.joblib"))) as c:
        r = c.post("/api/v1/pricing/estimate", json={
            "brand": "Kia", "model": "Niro", "year": 2021, "mileage_km": 1,
            "fuel": "petrol", "transmission": "manual"})
        assert r.status_code == 503
        assert r.json()["code"] == "model_unavailable"
        assert c.get("/health").json() == {"status": "degraded", "model_loaded": False, "model_version": None}
