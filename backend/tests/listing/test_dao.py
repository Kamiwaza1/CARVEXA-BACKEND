"""Parser tests run against saved real HTML (backend/tests/listing/fixtures/), not the live
sites — fast, offline, and doesn't depend on Marktplaats/AutoScout24 staying up or a
specific listing staying online. If a site changes its page markup, these are the tests that
catch it (re-fetch and re-save a fixture with a real listing to update)."""
from pathlib import Path

import pytest

from app.core.exceptions import ListingParseError
from app.domains.listing.dao import _parse_autoscout24, _parse_marktplaats, detect_source
from app.domains.listing.domain import ListingSource
from app.domains.pricing.domain import Body, Fuel, Transmission

FIXTURES = Path(__file__).parent / "fixtures"


def test_detect_source():
    assert detect_source("https://www.marktplaats.nl/v/auto-s/m123") == ListingSource.MARKTPLAATS
    assert detect_source("https://www.autoscout24.nl/aanbod/foo") == ListingSource.AUTOSCOUT24
    assert detect_source("https://www.autoscout24.com/offers/foo") == ListingSource.AUTOSCOUT24


def test_detect_source_rejects_unknown_host():
    with pytest.raises(ListingParseError):
        detect_source("https://www.example.com/car/1")


def test_parse_marktplaats_listing():
    html = (FIXTURES / "marktplaats_listing.html").read_text(encoding="utf-8")
    listing = _parse_marktplaats(html, "https://www.marktplaats.nl/v/auto-s/opel/m2440947437")

    assert listing.source == ListingSource.MARKTPLAATS
    assert listing.spec.brand == "Opel"
    assert listing.spec.model == "Corsa"
    assert listing.spec.year == 2012
    assert listing.spec.mileage_km == 152876
    assert listing.spec.fuel == Fuel.PETROL
    assert listing.spec.transmission == Transmission.MANUAL
    assert listing.spec.body == Body.HATCHBACK
    assert listing.spec.power_kw == pytest.approx(74.3, abs=0.1)
    assert listing.listed_price_eur == 3650
    # this specific fixture is a real MIN_BID listing — exactly the case the verdict
    # logic must refuse to judge (see test_service.py)
    assert listing.is_auction_bid is True
    assert listing.license_plate == "89-TLS-4"
    assert len(listing.image_urls) > 0
    assert all(u.startswith("https://") and "$_#" not in u for u in listing.image_urls)


def test_parse_autoscout24_listing():
    html = (FIXTURES / "autoscout24_listing.html").read_text(encoding="utf-8")
    listing = _parse_autoscout24(html, "https://www.autoscout24.nl/aanbod/renault-megane-...")

    assert listing.source == ListingSource.AUTOSCOUT24
    assert listing.spec.brand == "Renault"
    assert listing.spec.model == "Megane"
    assert listing.spec.year == 2013
    assert listing.spec.mileage_km == 187744
    assert listing.spec.fuel == Fuel.PETROL
    assert listing.spec.transmission == Transmission.MANUAL
    assert listing.spec.body == Body.HATCHBACK
    assert listing.spec.power_kw == 85.0
    assert listing.spec.doors == 5
    assert listing.listed_price_eur == 1449
    assert listing.is_auction_bid is None
    assert listing.license_plate == "ZH-551-L"
    assert len(listing.image_urls) > 0
    assert all(u.startswith("https://") for u in listing.image_urls)


def test_parse_marktplaats_rejects_unrelated_page():
    with pytest.raises(ListingParseError):
        _parse_marktplaats("<html><body>not a listing</body></html>", "https://www.marktplaats.nl/v/x")


def test_parse_autoscout24_rejects_unrelated_page():
    with pytest.raises(ListingParseError):
        _parse_autoscout24("<html><body>not a listing</body></html>", "https://www.autoscout24.nl/aanbod/x")
