"""Data access layer for listing lookups: fetches a Marktplaats/AutoScout24 listing page and
parses the site's own embedded page-state JSON — the same technique scrapers/
marktplaats_api_scraper.py uses for bulk search, just aimed at one URL instead. Undocumented
or not: neither site publishes a listing-lookup API, so this is what's available. Each parser
raises ListingParseError loudly on anything unexpected rather than guessing, since a silently
wrong brand/year/mileage would make the price verdict actively misleading.
"""
import json
import re
from urllib.parse import urlparse

import requests

from app.core.exceptions import ListingParseError
from app.domains.listing.domain import ListingSource, ScrapedListing
from app.domains.pricing.dao import BODY_LABELS, FUEL_LABELS, TRANSMISSION_LABELS
from app.domains.pricing.domain import Body, CarSpec, Fuel, Transmission

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
}

_FUEL_BY_LABEL = {label.lower(): fuel for fuel, label in FUEL_LABELS.items()}
_BODY_BY_LABEL = {label.lower(): body for body, label in BODY_LABELS.items()}
# spellings seen on listing pages that don't exactly match the training labels
_BODY_ALIASES = {
    "suv": Body.SUV, "suv/terreinwagen": Body.SUV, "suv / terreinwagen": Body.SUV,
    "off-road/pick-up": Body.SUV, "stationwagen": Body.STATION_WAGON, "combi": Body.STATION_WAGON,
    "estate car": Body.STATION_WAGON, "coupe": Body.COUPE, "saloon": Body.SEDAN, "cabrio": Body.CONVERTIBLE,
    "convertible": Body.CONVERTIBLE, "van/minibus": Body.MPV, "compact": Body.HATCHBACK,
}


def detect_source(url: str) -> ListingSource:
    host = urlparse(url).netloc.lower()
    if "marktplaats.nl" in host:
        return ListingSource.MARKTPLAATS
    if "autoscout24" in host:
        return ListingSource.AUTOSCOUT24
    raise ListingParseError(f"Unrecognised host '{host}'; only Marktplaats and AutoScout24 listing URLs are supported.")


def _fetch(url: str) -> str:
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.exceptions.RequestException as e:
        raise ListingParseError(f"Could not fetch the listing page: {e}") from e
    return resp.text


def _scan_balanced_json(html: str, start: int) -> dict:
    """Reads one JSON object out of `html` starting at `start` (the position of its opening
    '{'), stopping at the matching closing brace — for pulling a page's embedded state
    blob out of surrounding <script> markup without depending on where it ends."""
    depth = 0
    in_str = False
    esc = False
    j = start
    while j < len(html):
        c = html[j]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    j += 1
                    break
        j += 1
    if depth != 0:
        raise ListingParseError("Could not find the end of the page's embedded listing data.")
    try:
        return json.loads(html[start:j])
    except json.JSONDecodeError as e:
        raise ListingParseError(f"Could not parse the page's embedded listing data: {e}") from e


def _extract_after(html: str, pattern: str) -> dict:
    m = re.search(pattern, html)
    if not m:
        raise ListingParseError(
            "Expected page data not found — the site's page layout may have changed, or this isn't a listing page."
        )
    return _scan_balanced_json(html, m.end())


def _to_int(value: object) -> int | None:
    """'152.876' / '152,876' / 152876 / 152876.0 -> 152876; None/'' -> None."""
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).replace(".", "").replace(",", "")))
    except ValueError:
        return None


def _match_fuel(label: str) -> Fuel:
    return _FUEL_BY_LABEL.get(label.strip().lower(), Fuel.OTHER)


def _match_transmission(label: str) -> Transmission:
    low = label.lower()
    if "automa" in low:  # "Automaat", "Automatic"
        return Transmission.AUTOMATIC
    return Transmission.MANUAL  # "Handgeschakeld ...", or unrecognised: manual is the common case


def _match_body(label: str | None) -> Body:
    if not label:
        return Body.UNKNOWN
    low = label.strip().lower()
    return _BODY_BY_LABEL.get(low) or _BODY_ALIASES.get(low, Body.OTHER)


_MAX_IMAGES = 12


def _marktplaats_image_urls(listing: dict) -> tuple[str, ...]:
    raw = ((listing.get("gallery") or {}).get("imageUrls")) or []
    urls = []
    for u in raw[:_MAX_IMAGES]:
        # protocol-relative ("//images.marktplaats.com/...") and carries a size template
        # ("...$_#.jpg") the site's own JS fills in client-side; any size code works, the
        # CDN serves the same image regardless (verified against a live listing).
        u = u.replace("$_#", "$_L")
        if u.startswith("//"):
            u = "https:" + u
        urls.append(u)
    return tuple(urls)


def _autoscout24_image_urls(listing: dict) -> tuple[str, ...]:
    urls = listing.get("images") or []
    if not urls and listing.get("headerImage"):
        urls = [listing["headerImage"]]
    return tuple(urls[:_MAX_IMAGES])


def _parse_marktplaats(html: str, url: str) -> ScrapedListing:
    data = _extract_after(html, r"window\.__CONFIG__ = ")
    listing = data.get("listing")
    if not listing:
        raise ListingParseError("No listing data on this page — is this a Marktplaats car listing URL?")

    details = listing.get("carDetails") or {}
    attrs_by_key: dict[str, object] = {}
    for group in (listing.get("carAttributes") or {}).get("groupedWithIcons") or []:
        for attr in group.get("attributes") or []:
            attrs_by_key.setdefault(attr["key"], attr.get("value"))

    year = _to_int(attrs_by_key.get("constructionYear"))
    mileage = _to_int(attrs_by_key.get("mileage"))
    if year is None or mileage is None:
        raise ListingParseError("This listing is missing a construction year or mileage; can't price it.")

    power_pk = attrs_by_key.get("powerInHorsePower")
    power_kw = round(float(power_pk) * 0.7355, 1) if power_pk not in (None, "") else None

    price_info = listing.get("priceInfo") or {}
    price_cents = price_info.get("priceCents")

    spec = CarSpec(
        brand=str(details.get("brand") or "Other"),
        model=str(details.get("model") or "Other"),
        year=year,
        mileage_km=mileage,
        fuel=_match_fuel(str(attrs_by_key.get("fuel", ""))),
        transmission=_match_transmission(str(attrs_by_key.get("transmission", ""))),
        body=_match_body(attrs_by_key.get("vehicleType")),
        power_kw=power_kw,
        doors=_to_int(attrs_by_key.get("numberOfDoors")),
    )
    return ScrapedListing(
        source=ListingSource.MARKTPLAATS,
        url=url,
        title=str(listing.get("title") or ""),
        spec=spec,
        listed_price_eur=round(price_cents / 100) if price_cents else None,
        is_auction_bid=price_info.get("priceType") == "MIN_BID",
        license_plate=listing.get("licensePlate"),
        image_urls=_marktplaats_image_urls(listing),
    )


def _parse_autoscout24(html: str, url: str) -> ScrapedListing:
    data = _extract_after(html, r'<script id="__NEXT_DATA__"[^>]*>')
    listing = (((data or {}).get("props") or {}).get("pageProps") or {}).get("listingDetails")
    if not listing:
        raise ListingParseError("No listing data on this page — is this an AutoScout24 car listing URL?")

    vehicle = listing.get("vehicle") or {}
    year_raw = vehicle.get("firstRegistrationDateRaw")
    year = int(str(year_raw)[:4]) if year_raw else None
    mileage = _to_int(vehicle.get("mileageInKmRaw"))
    if year is None or mileage is None:
        raise ListingParseError("This listing is missing a first-registration date or mileage; can't price it.")

    fuel_label = ((vehicle.get("fuelCategory") or {}).get("formatted")) or ""
    power_kw = vehicle.get("rawPowerInKw")

    price = ((listing.get("prices") or {}).get("public") or {}).get("priceRaw")

    spec = CarSpec(
        brand=str(vehicle.get("make") or "Other"),
        model=str(vehicle.get("model") or "Other"),
        year=year,
        mileage_km=mileage,
        fuel=_match_fuel(fuel_label),
        transmission=_match_transmission(str(vehicle.get("transmissionType", ""))),
        body=_match_body(vehicle.get("bodyType")),
        power_kw=float(power_kw) if power_kw not in (None, "") else None,
        doors=_to_int(vehicle.get("numberOfDoors")),
    )
    return ScrapedListing(
        source=ListingSource.AUTOSCOUT24,
        url=url,
        title=f"{spec.brand} {spec.model}",  # the listing "id" is a UUID, not a human-readable title
        spec=spec,
        listed_price_eur=_to_int(price),
        is_auction_bid=None,  # no auction/bidding concept on AutoScout24
        license_plate=vehicle.get("licensePlate"),
        image_urls=_autoscout24_image_urls(listing),
    )


_PARSERS = {
    ListingSource.MARKTPLAATS: _parse_marktplaats,
    ListingSource.AUTOSCOUT24: _parse_autoscout24,
}


class ListingRepository:
    def fetch(self, url: str) -> ScrapedListing:
        source = detect_source(url)
        html = _fetch(url)
        return _PARSERS[source](html, url)
