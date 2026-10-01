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
