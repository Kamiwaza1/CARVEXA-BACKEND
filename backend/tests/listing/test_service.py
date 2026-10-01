import pytest

from app.domains.listing.dao import ListingRepository
from app.domains.listing.domain import ListingSource, ScrapedListing, Verdict
from app.domains.listing.service import ListingEvaluationService
from app.domains.pricing.dao import PricingRepository
from app.domains.pricing.domain import CarSpec, Fuel, Transmission
from app.domains.pricing.service import PricingService


def make_listing(**kw) -> ScrapedListing:
    base = dict(
        source=ListingSource.MARKTPLAATS, url="https://example.test/1", title="t",
        spec=CarSpec(brand="Volkswagen", model="Golf", year=2021, mileage_km=60000,
                     fuel=Fuel.PETROL, transmission=Transmission.MANUAL),
        listed_price_eur=20_000, is_auction_bid=False, license_plate=None,
    )
    return ScrapedListing(**{**base, **kw})


class FakeListingRepository(ListingRepository):
    def __init__(self, listing: ScrapedListing):
        self._listing = listing

    def fetch(self, url: str) -> ScrapedListing:
        return self._listing


def evaluate(artifact, listing: ScrapedListing):
    # StubPipeline (see conftest.py) always predicts EUR 20,000, flat +/-10% range (no
    # estimators_, so no per-tree confidence signal) -> never "too uncertain" here.
    pricing = PricingService(PricingRepository(artifact), range_pct=0.10)
    service = ListingEvaluationService(FakeListingRepository(listing), pricing)
    return service.evaluate(listing.url)


def test_fair_price(artifact):
    result = evaluate(artifact, make_listing(listed_price_eur=20_000))
    assert result.verdict == Verdict.FAIR
    assert result.diff_pct == pytest.approx(0.0)


def test_overpriced(artifact):
    result = evaluate(artifact, make_listing(listed_price_eur=30_000))
    assert result.verdict == Verdict.OVERPRICED
    assert result.diff_pct == pytest.approx(0.5)


def test_underpriced(artifact):
    result = evaluate(artifact, make_listing(listed_price_eur=10_000))
    assert result.verdict == Verdict.UNDERPRICED
    assert result.diff_pct == pytest.approx(-0.5)


def test_within_fair_band_either_side_is_still_fair(artifact):
    for price in (19_500, 20_500):  # +/-2.5%, inside the 5% band
        assert evaluate(artifact, make_listing(listed_price_eur=price)).verdict == Verdict.FAIR


def test_auction_bid_is_not_judged(artifact):
    # a MIN_BID starting price, however low, is not an asking price to compare against
    result = evaluate(artifact, make_listing(listed_price_eur=1, is_auction_bid=True))
    assert result.verdict == Verdict.LOW_CONFIDENCE
    assert result.diff_pct is None


def test_missing_listed_price_is_not_judged(artifact):
    result = evaluate(artifact, make_listing(listed_price_eur=None))
    assert result.verdict == Verdict.LOW_CONFIDENCE
    assert result.diff_pct is None
