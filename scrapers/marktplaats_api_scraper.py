import requests
import pandas as pd
import time

headers = {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
}

BASE_URL = "https://www.marktplaats.nl/lrp/api/search"
LIMIT_PER_PAGE = 30
# The API silently stops returning results past this offset, regardless of
# how many total results a query actually has. To get more listings than
# that, we split the search into year/price "buckets" small enough to stay
# under this cap, instead of paginating one giant query.
MAX_OFFSET = 2000

cars_data = []
seen_ids = set()


def build_url(year_from, year_to, price_from, price_to, offset, limit):
    return (f"{BASE_URL}"
            f"?attributeRanges[]=constructionYear:{year_from}:{year_to}"
            f"&attributeRanges[]=PriceCents:{price_from}:{price_to}"
            f"&l1CategoryId=91&limit={limit}&offset={offset}&viewOptions=list-view")


def fetch_page(year_from, year_to, price_from, price_to, offset, limit, retries=4):
    url = build_url(year_from, year_to, price_from, price_to, offset, limit)
    for attempt in range(retries):
        try:
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            wait = 2 * (attempt + 1)
            print(f"    ⚠ Request failed ({e}), retrying in {wait}s "
                  f"({attempt + 1}/{retries})...")
            time.sleep(wait)
    return {}


def get_total(year_from, year_to, price_from, price_to):
    data = fetch_page(year_from, year_to, price_from, price_to, offset=0, limit=1)
    return data.get('totalResultCount', 0) or 0


def parse_listing(listing):
    item_id = listing.get('itemId')

    price_cents = listing.get('priceInfo', {}).get('priceCents', 0)
    price_type = listing.get('priceInfo', {}).get('priceType', 'N/A')
    price_eur = price_cents / 100 if price_cents > 0 else None

    location = listing.get('location', {}).get('cityName', 'N/A')
    seller_name = listing.get('sellerInformation', {}).get('sellerName', 'N/A')
    description = listing.get('description', '')

    attrs = {a['key']: a.get('value', 'N/A') for a in listing.get('attributes', [])}
    num_options = 0
    for a in listing.get('attributes', []):
        if a['key'] == 'options':
            num_options = len(a.get('values', []))

    return item_id, {
        'item_id': item_id,
        'title': listing.get('title', 'N/A'),
        'price_euro': price_eur,
        'price_type': price_type,
        'year': attrs.get('constructionYear', 'N/A'),
        'mileage_km': attrs.get('mileage', 'N/A'),
        'fuel': attrs.get('fuel', 'N/A'),
        'transmission': attrs.get('transmission', 'N/A'),
        'body': attrs.get('body', 'N/A'),
        'model_attr': attrs.get('model', 'N/A'),
        'energy_label': attrs.get('energyLabel', 'N/A'),
        'num_options': num_options,
        'location': location,
        'seller': seller_name,
        'description': description,
    }


def fetch_bucket(year_from, year_to, price_from, price_to, target_total, depth=0):
    """Fetch every listing in a year/price bucket, splitting the price range
    in half and recursing whenever the bucket has more results than we can
    reach via pagination (MAX_OFFSET)."""

    if len(cars_data) >= target_total:
        return

    total = get_total(year_from, year_to, price_from, price_to)
    if total == 0:
        return

    too_deep_to_split = price_to - price_from < 100 or depth >= 15  # < €1 spread
    if total <= MAX_OFFSET or too_deep_to_split:
        print(f"  Bucket year {year_from}-{year_to}, price {price_from}-{price_to}c: "
              f"{total} listings, fetching...")
        offset = 0
        while offset < min(total, MAX_OFFSET) and len(cars_data) < target_total:
            data = fetch_page(year_from, year_to, price_from, price_to, offset, LIMIT_PER_PAGE)
            listings = data.get('listings', [])
            if not listings:
                break

            for listing in listings:
                try:
                    item_id, row = parse_listing(listing)
                    if item_id in seen_ids:
                        continue
                    seen_ids.add(item_id)
                    cars_data.append(row)
                except Exception as e:
                    print(f"    ⚠ Error parsing car: {e}")

            offset += LIMIT_PER_PAGE
            time.sleep(0.3)
        return

    # Too many results for one query: split the price range in half and recurse.
    mid = (price_from + price_to) // 2
    fetch_bucket(year_from, year_to, price_from, mid, target_total, depth + 1)
    fetch_bucket(year_from, year_to, mid + 1, price_to, target_total, depth + 1)


if __name__ == '__main__':
    total_to_scrape = 20000
    year_start, year_end = 1995, 2026
    max_price_cents = 100_000_000  # €1,000,000 ceiling, comfortably above any real listing

    print(f" Scraping cars from Marktplaats.nl LRP API (target: {total_to_scrape})...\n")

    for year in range(year_end, year_start - 1, -1):
        if len(cars_data) >= total_to_scrape:
            break
        print(f"Year {year} (collected so far: {len(cars_data)})")
        fetch_bucket(year, year, 0, max_price_cents, total_to_scrape)

        # Checkpoint after every year so a crash/timeout doesn't lose progress.
        if cars_data:
            pd.DataFrame(cars_data).to_csv('data/raw/marktplaats_cars.csv', index=False, encoding='utf-8')

    if cars_data:
        df = pd.DataFrame(cars_data)
        df.to_csv('data/raw/marktplaats_cars.csv', index=False, encoding='utf-8')

        print(f"\n{'='*60}")
        print(f"✅ SUCCESS!")
        print(f"{'='*60}")
        print(f"📊 Total cars scraped: {len(df)}")
        print(f"📁 File saved: data/raw/marktplaats_cars.csv")
        print(f"\n📋 Data Preview:")
        print(df.head(10).to_string())
        print(f"\n📊 Data Summary:")
        print(df.info())
    else:
        print("\n❌ No data found")
