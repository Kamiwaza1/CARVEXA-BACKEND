def test_history_starts_empty(client):
    r = client.get("/api/v1/history")
    assert r.status_code == 200
    assert r.json() == {"items": [], "count": 0}


def test_estimate_is_recorded_in_history(client, car_payload):
    estimate = client.post("/api/v1/pricing/estimate", json=car_payload).json()

    r = client.get("/api/v1/history")
    body = r.json()
    assert body["count"] == 1
    entry = body["items"][0]
    assert entry["brand"] == "Volkswagen"
    assert entry["model"] == "Golf"
    assert entry["estimated_price_eur"] == estimate["estimated_price_eur"]
    assert entry["model_version"] == estimate["model_version"]
    assert "id" in entry and "created_at" in entry


def test_history_is_most_recent_first(client, car_payload):
    client.post("/api/v1/pricing/estimate", json=car_payload)
    client.post("/api/v1/pricing/estimate", json={**car_payload, "brand": "Kia", "model": "Niro"})

    items = client.get("/api/v1/history").json()["items"]
    assert [i["brand"] for i in items] == ["Kia", "Volkswagen"]


def test_history_limit(client, car_payload):
    for _ in range(3):
        client.post("/api/v1/pricing/estimate", json=car_payload)

    r = client.get("/api/v1/history", params={"limit": 2})
    assert r.json()["count"] == 2


def test_estimate_still_works_when_database_is_unavailable(client, car_payload):
    # simulate a database outage: pricing/estimate must still return a price, just without
    # logging it to history (see get_optional_history_service)
    client.app.state.session_factory = None

    r = client.post("/api/v1/pricing/estimate", json=car_payload)
    assert r.status_code == 200
    assert r.json()["estimated_price_eur"] == 20_000

    r = client.get("/api/v1/history")
    assert r.status_code == 503
    assert r.json()["code"] == "database_unavailable"
