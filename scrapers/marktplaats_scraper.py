#!/usr/bin/env python3
"""Scrape listings from Marktplaats.nl's internal search API (/lrp/api/search).

Example:
    python3 marktplaats_scraper.py --category 91 --attributes 482,484,488 --max-items 500
    python3 marktplaats_scraper.py --query "kia proceed" --max-pages 10 --output kia.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Iterator

import requests

API_URL = "https://www.marktplaats.nl/lrp/api/search"

HEADERS = {
    "accept": "*/*",
    "accept-language": "nl-NL,nl;q=0.9,en-US;q=0.8,en;q=0.7",
    "user-agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36"
    ),
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "referer": "https://www.marktplaats.nl/",
}

FIELDNAMES = [
    "itemId",
    "title",
    "description",
    "priceCents",
    "priceType",
    "city",
    "country",
    "date",
    "sellerId",
    "sellerName",
    "isVerified",
    "categoryId",
    "url",
]


@dataclass
class ScrapeConfig:
    l1_category_id: int | None = None
    attributes_by_id: list[int] = field(default_factory=list)
    query: str | None = None
    limit: int = 30
    max_items: int | None = None
    max_pages: int | None = None
    delay: float = 1.0
    max_retries: int = 5


def build_params(cfg: ScrapeConfig, offset: int) -> dict[str, Any]:
    params: dict[str, Any] = {
        "limit": cfg.limit,
        "offset": offset,
        "viewOptions": "list-view",
    }
    if cfg.l1_category_id is not None:
        params["l1CategoryId"] = cfg.l1_category_id
    if cfg.attributes_by_id:
        params["attributesById[]"] = cfg.attributes_by_id
    if cfg.query:
        params["query"] = cfg.query
    return params


def fetch_page(session: requests.Session, cfg: ScrapeConfig, offset: int) -> dict[str, Any]:
    params = build_params(cfg, offset)
    for attempt in range(1, cfg.max_retries + 1):
        resp = session.get(API_URL, params=params, headers=HEADERS, timeout=20)
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code in (403, 429, 503):
            wait = min(2 ** attempt, 60)
            print(
                f"  [warn] status={resp.status_code} at offset={offset}, "
                f"retrying in {wait}s (attempt {attempt}/{cfg.max_retries})",
                file=sys.stderr,
            )
            time.sleep(wait)
            continue
        resp.raise_for_status()
    raise RuntimeError(f"Failed to fetch offset={offset} after {cfg.max_retries} retries")


def flatten_listing(listing: dict[str, Any]) -> dict[str, Any]:
    price_info = listing.get("priceInfo") or {}
    location = listing.get("location") or {}
    seller = listing.get("sellerInformation") or {}
    vip_url = listing.get("vipUrl") or ""
    return {
        "itemId": listing.get("itemId"),
        "title": listing.get("title"),
        "description": listing.get("description"),
        "priceCents": price_info.get("priceCents"),
        "priceType": price_info.get("priceType"),
        "city": location.get("cityName"),
        "country": location.get("countryName"),
        "date": listing.get("date"),
        "sellerId": seller.get("sellerId"),
        "sellerName": seller.get("sellerName"),
        "isVerified": seller.get("isVerified"),
        "categoryId": listing.get("categoryId"),
        "url": f"https://www.marktplaats.nl{vip_url}" if vip_url else None,
    }


def scrape(cfg: ScrapeConfig) -> Iterator[dict[str, Any]]:
    session = requests.Session()
    offset = 0
    seen = 0
    page_num = 0

    while True:
        if cfg.max_pages is not None and page_num >= cfg.max_pages:
            break

        data = fetch_page(session, cfg, offset)
        listings = data.get("listings") or []
        total = data.get("totalResultCount", 0)
        max_page = data.get("maxAllowedPageNumber")

        print(
            f"[page {page_num}] offset={offset} got={len(listings)} "
            f"total={total} maxAllowedPageNumber={max_page}"
        )

        if not listings:
            break

        for listing in listings:
            yield flatten_listing(listing)
            seen += 1
            if cfg.max_items is not None and seen >= cfg.max_items:
                return

        offset += cfg.limit
        page_num += 1

        if offset >= total:
            break
        if max_page is not None and (offset // cfg.limit) > max_page:
            print("[info] reached maxAllowedPageNumber, stopping", file=sys.stderr)
            break

        time.sleep(cfg.delay)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--category", type=int, dest="l1_category_id", help="l1CategoryId, e.g. 91 for Auto's")
    p.add_argument("--attributes", type=str, default="", help="Comma-separated attributesById, e.g. 482,484,488")
    p.add_argument("--query", type=str, default=None, help="Free-text search query")
    p.add_argument("--limit", type=int, default=30, help="Page size (default 30)")
    p.add_argument("--max-items", type=int, default=None, help="Stop after this many listings")
    p.add_argument("--max-pages", type=int, default=None, help="Stop after this many pages")
    p.add_argument("--delay", type=float, default=1.0, help="Seconds to sleep between requests")
    p.add_argument("--output", type=str, default="listings.csv", help="Output file (.csv or .jsonl)")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    attrs = [int(a) for a in args.attributes.split(",") if a.strip()]

    cfg = ScrapeConfig(
        l1_category_id=args.l1_category_id,
        attributes_by_id=attrs,
        query=args.query,
        limit=args.limit,
        max_items=args.max_items,
        max_pages=args.max_pages,
        delay=args.delay,
    )

    is_jsonl = args.output.endswith(".jsonl")
    count = 0

    if is_jsonl:
        with open(args.output, "w", encoding="utf-8") as f:
            for row in scrape(cfg):
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                count += 1
    else:
        with open(args.output, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
            for row in scrape(cfg):
                writer.writerow(row)
                count += 1

    print(f"\nDone. Wrote {count} listings to {args.output}")


if __name__ == "__main__":
    main()
