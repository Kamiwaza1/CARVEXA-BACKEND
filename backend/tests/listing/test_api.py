import uuid

from app.domains.listing.controller import get_listing_repository
from app.domains.listing.dao import ListingRepository
from app.domains.listing.domain import ListingSource, ScrapedListing
from app.domains.pricing.domain import CarSpec, Fuel, Transmission


class FakeListingRepository(ListingRepository):
    def fetch(self, url: str) -> ScrapedListing:
        return ScrapedListing(
            source=ListingSource.MARKTPLAATS, url=url, title="VW Golf",
            spec=CarSpec(brand="Volkswagen", model="Golf", year=2021, mileage_km=60_000,
                         fuel=Fuel.PETROL, transmission=Transmission.MANUAL),
            listed_price_eur=30_000, is_auction_bid=False, license_plate=None,
        )


def test_evaluate_listing(client):
    client.app.dependency_overrides[get_listing_repository] = lambda: FakeListingRepository()
    try:
        r = client.post("/api/v1/listing/evaluate", json={"url": "https://www.marktplaats.nl/v/auto-s/m1"})
    finally:
        client.app.dependency_overrides.pop(get_listing_repository, None)

    assert r.status_code == 200
    body = r.json()
    assert body["listing"]["brand"] == "Volkswagen"
    assert body["listing"]["listed_price_eur"] == 30_000
    assert body["estimate"]["estimated_price_eur"] == 20_000  # StubPipeline, see conftest.py
    assert body["verdict"] == "overpriced"
    assert body["diff_pct"] == 0.5


def test_evaluate_listing_rejects_unknown_host(client):
    r = client.post("/api/v1/listing/evaluate", json={"url": "https://www.example.com/car/1"})
    assert r.status_code == 422
    assert r.json()["code"] == "listing_parse_error"


def _evaluate(client):
    client.app.dependency_overrides[get_listing_repository] = lambda: FakeListingRepository()
    try:
        return client.post("/api/v1/listing/evaluate", json={"url": "https://www.marktplaats.nl/v/auto-s/m1"})
    finally:
        client.app.dependency_overrides.pop(get_listing_repository, None)


def test_result_can_be_reopened_by_id(client):
    evaluated = _evaluate(client).json()
    assert evaluated["result_id"] is not None

    r = client.get(f"/api/v1/listing/results/{evaluated['result_id']}")
    assert r.status_code == 200
    assert r.json() == evaluated  # same snapshot the visitor saw, including result_id


def test_result_of_another_browser_is_not_found(client):
    from fastapi.testclient import TestClient

    result_id = _evaluate(client).json()["result_id"]

    stranger = TestClient(client.app)  # different cookie jar = different visitor
    r = stranger.get(f"/api/v1/listing/results/{result_id}")
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"


def test_unknown_result_is_not_found(client):
    assert client.get(f"/api/v1/listing/results/{uuid.uuid4()}").status_code == 404


def test_result_id_is_an_unguessable_uuid_not_a_sequential_id(client):
    result_id = _evaluate(client).json()["result_id"]
    assert uuid.UUID(result_id).version == 4
    assert client.get("/api/v1/listing/results/1").status_code == 422  # not a UUID


def test_history_flags_which_entries_can_be_reopened(client, car_payload):
    result_id = _evaluate(client).json()["result_id"]
    client.post("/api/v1/pricing/estimate", json=car_payload)  # manual estimate: no snapshot

    items = client.get("/api/v1/history").json()["items"]
    assert sorted(i["result_id"] is not None for i in items) == [False, True]
    assert {i["result_id"] for i in items} - {None} == {result_id}
