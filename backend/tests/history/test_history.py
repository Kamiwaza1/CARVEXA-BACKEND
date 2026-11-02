from fastapi.testclient import TestClient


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


def test_each_browser_only_sees_its_own_history(client, car_payload):
    other = TestClient(client.app)  # separate cookie jar = a different visitor

    client.post("/api/v1/pricing/estimate", json=car_payload)
    other.post("/api/v1/pricing/estimate", json={**car_payload, "brand": "Kia", "model": "Niro"})

    mine = client.get("/api/v1/history").json()["items"]
    theirs = other.get("/api/v1/history").json()["items"]
    assert [i["brand"] for i in mine] == ["Volkswagen"]
    assert [i["brand"] for i in theirs] == ["Kia"]


def test_visitor_without_cookie_sees_nothing(client, car_payload):
    client.post("/api/v1/pricing/estimate", json=car_payload)

    stranger = TestClient(client.app)
    assert stranger.get("/api/v1/history").json() == {"items": [], "count": 0}


def test_session_cookie_is_httponly_and_reused(client):
    r = client.get("/api/v1/history")
    set_cookie = r.headers["set-cookie"]
    assert "carvexa_sid=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie

    # the browser now sends it back, so no new cookie is issued
    assert "set-cookie" not in client.get("/api/v1/history").headers


def test_garbage_session_cookie_is_replaced(client):
    other = TestClient(client.app)
    other.cookies.set("carvexa_sid", "not-a-uuid")

    r = other.get("/api/v1/history")
    assert r.status_code == 200
    assert "carvexa_sid=" in r.headers["set-cookie"]
