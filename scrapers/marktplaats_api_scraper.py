import argparse
import json
import os
import random
import re
from urllib.parse import quote
import time
from concurrent.futures import ThreadPoolExecutor

import requests
import pandas as pd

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
OUTPUT_PATH = 'data/raw/marktplaats_cars.csv'
SITE_URL = "https://www.marktplaats.nl"
DETAIL_WORKERS = 1  # listing pages are rate limited (4 parallel requests got HTTP 403 within a minute)
DETAIL_DELAY = 1.5  # seconds each worker waits after a listing-page request
CHECKPOINT_EVERY = 100  # rows between saves in --details-only mode
DETAILS_VERSION = '4'  # bump when DETAIL_FIELDS changes, so pages read earlier are read again
MIN_PRICE = 500  # same floor the model uses; cheaper rows are placeholders, not worth a page request

# Each listing's own page holds a structured spec sheet that the search API does not:
# {"key":"powerInHorsePower","label":"Vermogen","value":150,"unit":"pk"}. Power is kept in
# pk (metric horsepower), the unit Dutch listings and buyers use; kW is deliberately not stored.
ATTR_RE = re.compile(
    r'\{"key":"(\w+)","label":"[^"]*"(?:,"alternativeLabel":"[^"]*")?,"value":("(?:[^"\\]|\\.)*"|-?[\d.]+)')
POWER_LD_RE = re.compile(r'"enginePower":\{[^}]*?"value":(\d+)')   # schema.org copy, also pk
POWER_FALLBACK_RE = re.compile(r'"vermogen":"(\d+)"')

# listing-page attribute key -> (CSV column, kind). kind: int / float / text / eur / date.
DETAIL_FIELDS = {
    'powerInHorsePower': ('power_pk', 'int'),
    'condition': ('condition', 'text'),
    'cylinderCapacity': ('engine_liters', 'float'),
    'numberOfCylinders': ('cylinders', 'int'),
    'trim': ('trim', 'text'),                    # "Uitvoering": engine and package, e.g. 1.5 TSI Highline
    'newCarPrice': ('new_car_price_eur', 'eur'),
    'color': ('color', 'text'),
    'totalNumberOfOwners': ('owners', 'int'),
    'lastOwnerType': ('last_owner_type', 'text'),   # company/lease vs private
    'transmission': ('gears', 'gears'),             # "Automaat 7 versnellingen"
    'powerWheelDriver': ('drive', 'text'),          # front / rear / all-wheel
    'isTurbo': ('turbo', 'text'),
    'upholstery': ('upholstery', 'text'),           # cloth / half leather / leather
    'dateApk': ('apk_until', 'text'),
    'firstRecordInNl': ('first_registration', 'text'),
}
SELLER_TYPE_RE = re.compile(r'"sellerType":"(\w+)"')  # TRADER (dealer) or a private seller
DETAIL_COLUMNS = [col for col, _ in DETAIL_FIELDS.values()] + ['seller_type', 'details_done']


def _convert(raw, kind):
    """Turn a page attribute's raw JSON value into a number/text; None if it will not parse."""
    value = json.loads(raw) if raw.startswith('"') else raw
    if kind == 'text':
        return str(value).strip() or None
    text = str(value).strip()
    if kind == 'gears':
        found = re.search(r'(\d+)\s*versnelling', text)
        return int(found.group(1)) if found else None
    try:
        if kind == 'eur':        # "€ 48.910" or "€ 84,33"
            digits = re.sub(r'[^\d,]', '', text.replace('.', ''))
            return float(digits.replace(',', '.')) if digits else None
        return int(float(text)) if kind == 'int' else float(text)
    except ValueError:
        return None


fetch_failed = False  # set when a search page could not be fetched, so the model is not marked done
cars_data = []
seen_ids = set()
existing_by_id = {}  # item_id -> row dict, so old rows can be enriched in place
fetch_details_enabled = True
details_blocked = False  # set when listing pages answer 403/429: stop asking for them this run
work_done = 0  # listings processed so far this run: new rows + old rows whose page was read


def load_existing(path):
    """Marktplaats is a live marketplace: re-running this scraper mostly sees the same
    listings again, plus whatever is new since the last run and minus whatever sold. We
    keep old listings around (merge) instead of throwing them away (overwrite), since a
    sold listing disappearing from the site doesn't make it bad training data.
    """
    if not os.path.isfile(path):
        return []
    existing = pd.read_csv(path, dtype=str).to_dict('records')
    for row in existing:
        seen_ids.add(row['item_id'])
        existing_by_id[row['item_id']] = row
    print(f"Loaded {len(existing)} existing rows from {path}, will merge new listings into them.")
    return existing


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


def fetch_details(vip_url, retries=3):
    """Open one listing page and return a dict of DETAIL_COLUMNS, or None if the page could
    not be read (blocked, removed, network). A listing that exists but lacks some specs (e.g.
    vans have no power) still returns a dict, with those fields None, so it is not re-fetched.
    Never raises: a failed detail request must not lose the listing itself."""
    global details_blocked
    if not vip_url or details_blocked:
        return None
    for attempt in range(retries):
        try:
            response = requests.get(SITE_URL + vip_url, headers=headers, timeout=15)
            if response.status_code == 404:
                return {'details_done': 'gone'}  # listing was removed; do not ask again
            if response.status_code in (403, 429):
                # Rate limited. Wait it out; if it persists, stop for the rest of this run.
                time.sleep(60 * (attempt + 1))
                if attempt == retries - 1:
                    details_blocked = True
                    print(f"    ⚠ Listing pages keep returning HTTP {response.status_code}; skipping "
                          "detail lookups for the rest of this run. Re-run later to fill them in.")
                continue
            response.raise_for_status()
            time.sleep(DETAIL_DELAY)
            html = response.text
            found = {}
            for key, raw in ATTR_RE.findall(html):
                if key in DETAIL_FIELDS and DETAIL_FIELDS[key][0] not in found:
                    column, kind = DETAIL_FIELDS[key]
                    found[column] = _convert(raw, kind)
            seller = SELLER_TYPE_RE.search(html)
            found['seller_type'] = seller.group(1) if seller else None
            if found.get('power_pk') is None:
                match = POWER_LD_RE.search(html) or POWER_FALLBACK_RE.search(html)
                found['power_pk'] = int(match.group(1)) if match else None
            row = {col: found.get(col) for col in DETAIL_COLUMNS}
            row['details_done'] = DETAILS_VERSION
            return row
        except requests.exceptions.RequestException:
            time.sleep(2 * (attempt + 1))
    return None


def add_details(rows):
    """Fill the listing-page fields on the given row dicts (in place), fetching in parallel."""
    with ThreadPoolExecutor(max_workers=DETAIL_WORKERS) as pool:
        results = list(pool.map(lambda r: fetch_details(r.get('vip_url')), rows))
    for row, details in zip(rows, results):
        if details:
            row.update(details)


def wants_details(row):
    """Only listings the model can use get a page request: fixed asking prices at or above
    MIN_PRICE (auction bids and placeholder prices are filtered out downstream anyway)."""
    try:
        price = float(row.get('price_euro'))
    except (TypeError, ValueError):
        return False
    return row.get('price_type') == 'FIXED' and price >= MIN_PRICE


def needs_details(row):
    return wants_details(row) and not is_visited(row)


BRAND_BY_CATEGORY = {}  # site brand category id -> brand name, filled by load_brands()


def load_brands():
    """The site files every listing under its brand's category (Volkswagen = 157), which is
    more reliable than guessing the brand from the first word of a free-text title."""
    data = requests.get(f"{BASE_URL}?l1CategoryId=91&limit=1&offset=0&viewOptions=list-view",
                        headers=headers, timeout=15).json()
    for category in data.get('searchCategoryOptions', []):
        if category.get('parentId') == 91:
            BRAND_BY_CATEGORY[category['id']] = category['name']
    print(f"Loaded {len(BRAND_BY_CATEGORY)} brands from the site.")


def parse_listing(listing):
    item_id = listing.get('itemId')

    price_cents = listing.get('priceInfo', {}).get('priceCents', 0)
    price_type = listing.get('priceInfo', {}).get('priceType', 'N/A')
    price_eur = price_cents / 100 if price_cents > 0 else None

    location = listing.get('location', {}).get('cityName', 'N/A')
    seller_name = listing.get('sellerInformation', {}).get('sellerName', 'N/A')
    description = listing.get('description', '')

    attrs = {a['key']: a.get('value', 'N/A') for a in listing.get('attributes', [])}
    extended = {a['key']: a.get('value') for a in listing.get('extendedAttributes', [])}
    num_options, options = 0, []
    for a in listing.get('attributes', []):
        if a['key'] == 'options':
            options = a.get('values', [])
            num_options = len(options)

    return item_id, {
        'item_id': item_id,
        'title': listing.get('title', 'N/A'),
        'brand': BRAND_BY_CATEGORY.get(listing.get('categoryId')),
        'price_euro': price_eur,
        'price_type': price_type,
        'year': attrs.get('constructionYear', 'N/A'),
        'mileage_km': attrs.get('mileage', 'N/A'),
        'fuel': attrs.get('fuel', 'N/A'),
        'transmission': attrs.get('transmission', 'N/A'),
        'body': attrs.get('body', 'N/A'),
        'model_attr': attrs.get('model', 'N/A'),
        'energy_label': attrs.get('energyLabel', 'N/A'),
        'condition': attrs.get('condition') or extended.get('condition'),
        'num_options': num_options,
        'options': '|'.join(options),
        'location': location,
        'seller': seller_name,
        'description': description,
        'vip_url': listing.get('vipUrl'),
        'image_url': (listing.get('imageUrls') or [None])[0],
    }


def fetch_bucket(year_from, year_to, price_from, price_to, stop_at, depth=0):
    global work_done
    """Fetch every listing in a year/price bucket, splitting the price range
    in half and recursing whenever the bucket has more results than we can
    reach via pagination (MAX_OFFSET). `stop_at` is an absolute size for
    cars_data (a per-year cap on work_done, not the overall scrape target), so one very
    deep year cannot starve the others of requests."""

    if work_done >= stop_at:
        return

    total = get_total(year_from, year_to, price_from, price_to)
    if total == 0:
        return

    too_deep_to_split = price_to - price_from < 100 or depth >= 15  # < €1 spread
    if total <= MAX_OFFSET or too_deep_to_split:
        print(f"  Bucket year {year_from}-{year_to}, price {price_from}-{price_to}c: "
              f"{total} listings, fetching...")
        offset = 0
        while offset < min(total, MAX_OFFSET) and work_done < stop_at:
            data = fetch_page(year_from, year_to, price_from, price_to, offset, LIMIT_PER_PAGE)
            listings = data.get('listings', [])
            if not listings:
                break

            new_rows, upgrade_rows = [], []
            for listing in listings:
                try:
                    item_id, row = parse_listing(listing)
                    if item_id in seen_ids:
                        # Seen in an earlier run: if its page was never read, do it now.
                        old = existing_by_id.get(item_id)
                        if fetch_details_enabled and old is not None and needs_details(old):
                            old.update({k: row[k] for k in ('vip_url', 'image_url', 'condition')})
                            upgrade_rows.append(old)
                        continue
                    seen_ids.add(item_id)
                    new_rows.append(row)
                except Exception as e:
                    print(f"    ⚠ Error parsing car: {e}")

            if fetch_details_enabled and not details_blocked:
                to_fetch = [r for r in new_rows if wants_details(r)] + upgrade_rows
                if to_fetch:
                    add_details(to_fetch)
            cars_data.extend(new_rows)
            work_done += len(new_rows) + len(upgrade_rows)

            offset += LIMIT_PER_PAGE
            time.sleep(0.3)
        return

    # Too many results for one query: split the price range in half and recurse.
    mid = (price_from + price_to) // 2
    fetch_bucket(year_from, year_to, price_from, mid, stop_at, depth + 1)
    fetch_bucket(year_from, year_to, mid + 1, price_to, stop_at, depth + 1)


def save():
    all_rows = existing_prefix + cars_data
    df = pd.DataFrame(all_rows)
    n_dupes = df['item_id'].duplicated().sum()
    if n_dupes:
        df = df.drop_duplicates('item_id', keep='last')  # keep=last: prefer the freshest scrape of a listing
    df.to_csv(OUTPUT_PATH, index=False, encoding='utf-8')
    return df, n_dupes


def model_url(model, year, offset, limit):
    year_filter = f"attributeRanges[]=constructionYear:{year}:{year}&" if year else ""
    return (f"{BASE_URL}?{year_filter}attributesByKey[]=model:{quote(model)}"
            f"&l1CategoryId=91&limit={limit}&offset={offset}&viewOptions=list-view")


def fetch_group(model, year=None):
    global fetch_failed
    """Every search-API listing of one model (optionally one model year), search data only.
    Stops at MAX_OFFSET, the most the API will page through."""
    rows, offset = [], 0
    while offset < MAX_OFFSET:
        url = model_url(model, year, offset, LIMIT_PER_PAGE)
        listings, last_error = [], None
        for attempt in range(4):
            try:
                response = requests.get(url, headers=headers, timeout=15)
                response.raise_for_status()
                listings = response.json().get('listings', [])
                last_error = None
                break
            except (requests.exceptions.RequestException, ValueError) as e:
                last_error = e
                time.sleep(2 * (attempt + 1))
        if not listings:
            if last_error is not None:
                fetch_failed = True
                print(f"    ⚠ {model} {year or ''}: page not fetched ({last_error})")
            break
        for listing in listings:
            try:
                rows.append(parse_listing(listing)[1])
            except Exception as e:
                print(f"    ⚠ Error parsing car: {e}")
        offset += LIMIT_PER_PAGE
        time.sleep(0.3)
    return rows


def get_model_total(model):
    for attempt in range(4):
        try:
            response = requests.get(model_url(model, None, 0, 1), headers=headers, timeout=15)
            response.raise_for_status()
            return response.json().get('totalResultCount', 0) or 0
        except (requests.exceptions.RequestException, ValueError):
            time.sleep(2 * (attempt + 1))
    return None  # request failed; not the same as the site having 0 listings


def pick_spread(rows, n):
    """n rows spread evenly from cheapest to most expensive, so a group's versions (standard,
    GTI, R, ...) are all represented instead of whichever happen to come first. Keeps all
    rows when the group has n or fewer."""
    if len(rows) <= n:
        return rows
    rows = sorted(rows, key=lambda r: float(r['price_euro']))
    return [rows[i * len(rows) // n] for i in range(n)]


def run_targeted(path, cap, min_rows):
    global fetch_failed
    """For every model already in the CSV with at least min_rows listings, and every model
    year, fetch that group's listings and mark up to `cap` of them (spread over price) as
    selected. New listings are merged into the CSV; --details-only then reads the pages of
    the selected rows only."""
    df = pd.read_csv(path, dtype=str)
    counts = df['model_attr'].value_counts()
    models = counts[(counts >= min_rows) & (counts.index != 'N/A')].index.tolist()
    done_path = os.path.join(os.path.dirname(path), 'targeted_done.txt')
    done = set(open(done_path).read().split('\n')) if os.path.isfile(done_path) else set()
    models = [m for m in models if m not in done]
    rows = df.to_dict('records')
    by_id = {r['item_id']: r for r in rows}
    for r in rows:
        r['selected'] = '0'
    years = range(year_start, year_end + 1)
    print(f"{len(models)} models x {len(years)} years, up to {cap} listings each.")
    for i, model in enumerate(models, 1):
        chosen_total = 0
        # A model with few listings is fetched in one go and split by year here; only a big
        # one (more than the API can page through) needs a query per model year.
        fetch_failed = False
        total = get_model_total(model)
        if total is None:
            print(f"  [{i}/{len(models)}] {model}: ⚠ request failed (no connection?); waiting, will retry on the next run")
            time.sleep(60)
            continue
        if total <= MAX_OFFSET:
            fetched = fetch_group(model)
        else:
            fetched = [row for year in years for row in fetch_group(model, year)]
        if total and (not fetched or fetch_failed):
            print(f"  [{i}/{len(models)}] {model}: ⚠ site reports {total} listings but none came back; will retry on the next run")
            continue
        by_year = {}
        for row in fetched:
            if row['item_id'] in by_id:
                old = by_id[row['item_id']]          # keep what an earlier run already stored
                if not isinstance(old.get('brand'), str):
                    old['brand'] = row['brand']
                if not isinstance(old.get('options'), str):
                    old['options'] = row['options']
                row = old
            else:
                by_id[row['item_id']] = row
                rows.append(row)
            if wants_details(row):
                by_year.setdefault((row['model_attr'], row['year']), {})[
                    tuple(row.get(k) for k in ('title', 'price_euro', 'mileage_km', 'year', 'seller'))
                ] = row  # same ad re-posted under a new id: keep one
        for ads in by_year.values():
            for row in pick_spread(list(ads.values()), cap):
                by_id[row['item_id']]['selected'] = '1'
                chosen_total += 1
        print(f"  [{i}/{len(models)}] {model}: {chosen_total} selected")
        with open(done_path, 'a') as done_file:
            done_file.write(model + '\n')
        if i % 10 == 0 or i == len(models):
            pd.DataFrame(rows).to_csv(path, index=False, encoding='utf-8')
    pd.DataFrame(rows).to_csv(path, index=False, encoding='utf-8')


# A row only counts toward its group's target once the listing page gave all of these.
# Engine size and cylinders are left out on purpose: electric cars legitimately have none.
REQUIRED_DETAILS = ['power_pk', 'condition', 'trim', 'new_car_price_eur', 'seller_type']
ENGINE_DETAILS = ['engine_liters', 'cylinders']  # required unless the car is fully electric


def has_value(value):
    return value is not None and value == value and value != ''


def read_flag(row):
    return str(row.get('details_done')).removesuffix('.0')


def is_complete(row):
    if read_flag(row) != DETAILS_VERSION:
        return False
    needed = REQUIRED_DETAILS + ([] if row.get('fuel') == 'Elektrisch' else ENGINE_DETAILS)
    return all(has_value(row.get(c)) for c in needed + ['fuel', 'transmission'])


def is_visited(row):
    return read_flag(row) in (DETAILS_VERSION, 'gone')


def spread_order(rows):
    """Rows ordered so that any prefix is spread evenly over the price range: the middle one
    first, then the middle of each half, and so on. Stopping early still leaves the cheap
    and the expensive versions of a model represented."""
    rows = sorted(rows, key=lambda r: float(r['price_euro']))
    order, queue = [], [(0, len(rows))]
    for start, end in queue:
        if start < end:
            mid = (start + end) // 2
            order.append(rows[mid])
            queue += [(start, mid), (mid + 1, end)]
    return order


def run_details_only(path, targets):
    """Read listing pages until every model-and-year group has `target` complete listings (all
    REQUIRED_DETAILS present), for each target in turn. A listing whose page lacks a required
    field is not used: the next one in the group is read instead. Re-posted ads are skipped."""
    rows = pd.read_csv(path, dtype=str).to_dict('records')
    seen_ads, groups = set(), {}
    for row in rows:
        ad = tuple(row.get(k) for k in ('title', 'price_euro', 'mileage_km', 'year', 'seller'))
        if ad in seen_ads or not wants_details(row) or not isinstance(row.get('vip_url'), str):
            continue
        seen_ads.add(ad)
        groups.setdefault((row.get('model_attr'), row.get('year')), []).append(row)
    pools = {key: spread_order(group) for key, group in groups.items()}
    print(f"{len(pools)} model-year groups.")
    for target in targets:
        while not details_blocked:
            batch = []
            for pool in pools.values():
                need = target - sum(is_complete(r) for r in pool)
                if need > 0:
                    batch += [r for r in pool if not is_visited(r)][:need]
            if not batch:
                break
            for start in range(0, len(batch), CHECKPOINT_EVERY):
                if details_blocked:
                    break
                add_details(batch[start:start + CHECKPOINT_EVERY])
                pd.DataFrame(rows).to_csv(path, index=False, encoding='utf-8')
                if (start // CHECKPOINT_EVERY) % 20 == 0:
                    print(f"  target {target}: {min(start + CHECKPOINT_EVERY, len(batch))}/{len(batch)} pages read")
            complete = sum(is_complete(r) for pool in pools.values() for r in pool)
            print(f"  target {target}: {complete} complete listings so far")
    pd.DataFrame(rows).to_csv(path, index=False, encoding='utf-8')


def parse_args():
    p = argparse.ArgumentParser(description="Scrape Marktplaats car listings.")
    p.add_argument('--output', default=OUTPUT_PATH, help="CSV to merge into / write")
    p.add_argument('--years', default='2000-2027', help="model years, e.g. 2000-2027 or 2020-2020")
    p.add_argument('--per-year-cap', type=int, default=1500)
    p.add_argument('--targeted', action='store_true',
                   help="balance by model and year: fetch each model-year's listings and select up to --cap")
    p.add_argument('--cap', type=int, default=50, help="listings kept per model and model year")
    p.add_argument('--min-model-rows', type=int, default=10,
                   help="only models with at least this many saved listings are targeted")
    p.add_argument('--details-only', action='store_true',
                   help="do not search; read listing pages until each model-year has 3, 6, 10, 20 and then --cap complete listings")
    p.add_argument('--no-details', action='store_true',
                   help="skip the per-listing page request (no power or spec data, much faster)")
    return p.parse_args()


if __name__ == '__main__':
    args = parse_args()
    OUTPUT_PATH = args.output
    year_start, year_end = (int(y) for y in args.years.split('-'))
    load_brands()
    if args.targeted:
        run_targeted(OUTPUT_PATH, args.cap, args.min_model_rows)
        raise SystemExit
    if args.details_only:
        run_details_only(OUTPUT_PATH, sorted({3, 6, 10, 20, args.cap}))
        raise SystemExit
    fetch_details_enabled = not args.no_details
    # Per-year cap, not a global one: with a single overall target, years with huge
    # inventory (new/recent cars) hit it before the loop ever reaches older years, which
    # is how the previous run ended up with only 2021/2025/2026 in the data. Capping each
    # year keeps every model year from 2000 to 2027 in the mix.
    per_year_cap = args.per_year_cap
    year_start, year_end = (int(y) for y in args.years.split('-'))
    max_price_cents = 100_000_000  # €1,000,000 ceiling, comfortably above any real listing

    existing_prefix = load_existing(OUTPUT_PATH)
    start_total = len(existing_prefix)

    print(f"\nScraping cars from Marktplaats.nl LRP API "
          f"(years {year_start}-{year_end}, up to {per_year_cap}/year)...\n")

    per_year_counts = {}
    for year in range(year_end, year_start - 1, -1):
        before = work_done
        print(f"Year {year} (existing: {start_total}, new so far this run: {len(cars_data)})")
        fetch_bucket(year, year, 0, max_price_cents, before + per_year_cap)
        per_year_counts[year] = work_done - before

        # Checkpoint after every year so a crash/timeout doesn't lose progress. Filling in
        # old rows changes the file even when no new rows were found.
        if work_done:
            save()

    if cars_data or existing_prefix:
        df, n_dupes = save()

        print(f"\n{'='*60}")
        print(f"✅ SUCCESS!")
        print(f"{'='*60}")
        print(f"📊 Existing rows carried over: {start_total}")
        print(f"📊 New rows fetched this run:  {len(cars_data)}")
        if n_dupes:
            print(f"📊 Duplicate item_ids resolved: {n_dupes}")
        print(f"📊 Total cars in file:          {len(df)}")
        print(f"📁 File saved: {OUTPUT_PATH}")
        print(f"\n📋 New listings fetched this run, by model year:")
        for year, count in sorted(per_year_counts.items()):
            if count:
                print(f"  {year}: {count}")
        print(f"\n📋 Data Preview:")
        print(df.head(10).to_string())
    else:
        print("\n❌ No data found")
