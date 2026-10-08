"""Cleans the raw scrape into data/processed/marktplaats_cars_parsed.csv.

Brand extraction lives in brand_cleaning.py (shared with the model notebook) instead of
being duplicated here, so the report below and the model always see the same brand.
"""
import pandas as pd

from brand_cleaning import clean_brand

df = pd.read_csv('data/raw/marktplaats_cars.csv')
n_raw = len(df)
n_dup_ids = df['item_id'].duplicated().sum()
if n_dup_ids:
    df = df.drop_duplicates('item_id').copy()

# The same dealer re-posts an ad under a new item_id; keep one copy of each.
n_reposts = df.duplicated(['title', 'price_euro', 'mileage_km', 'year', 'seller']).sum()
df = df.drop_duplicates(['title', 'price_euro', 'mileage_km', 'year', 'seller'], keep='last').copy()

print(" Cleaning and preparing features...\n")

# The scraper stores the brand from the site's own category; older rows fall back to the title.
from_title = df['title'].map(clean_brand)
df['brand'] = df['brand'].fillna(from_title) if 'brand' in df.columns else from_title
df['model'] = df['model_attr']

df['year'] = pd.to_numeric(df['year'], errors='coerce')
df['mileage_km'] = pd.to_numeric(df['mileage_km'], errors='coerce')

# Drop listings with no price or a non-fixed/auction price (not directly comparable)
# and obviously bad rows (e.g. missing year/mileage).
missing_price = df['price_euro'].isna().sum()
missing_year = df['year'].isna().sum()
missing_mileage = df['mileage_km'].isna().sum()

df_clean = df[
    df['price_euro'].notna()
    & df['year'].notna()
    & df['mileage_km'].notna()
].copy()

keep_cols = [
    'item_id', 'title', 'brand', 'model', 'year',
    'mileage_km', 'fuel', 'transmission', 'body', 'energy_label',
    'num_options', 'price_type', 'price_euro', 'location', 'seller', 'description',
]
# Added by the scraper's listing-page step; older raw files do not have them yet.
DETAIL_COLS = ['power_pk', 'condition', 'engine_liters', 'cylinders', 'trim', 'new_car_price_eur', 'color',
               'owners', 'last_owner_type', 'gears', 'drive', 'turbo', 'upholstery', 'apk_until',
               'first_registration', 'seller_type', 'options']
keep_cols += [c for c in DETAIL_COLS if c in df_clean.columns]
df_clean = df_clean[keep_cols]

# Even out the mix. The raw file holds far more listings for some model years (e.g. 2021) and
# some brands/models (Peugeot, Clio) than others, which skews what the model learns and how
# well it knows the rare ones. Caps are applied in this order, each keeping the rows whose
# listing page was read (power_pk present) first, then a fixed-seed shuffle so it reproduces.
# Only usable rows (fixed price >= 500) count toward the caps: auction bids and placeholder
# prices are dropped by the model anyway and must not use up a brand's or year's quota.
MODEL_CAP = 250    # per brand + model
BRAND_CAP = 1200   # per brand
YEAR_CAP = 1500    # per model year
MIN_PRICE = 500
usable = (df_clean['price_type'] == 'FIXED') & (df_clean['price_euro'] >= MIN_PRICE)
df_clean['_has_power'] = (pd.to_numeric(df_clean['power_pk'], errors='coerce').notna()
                          if 'power_pk' in df_clean.columns else False)
df_clean['_bm'] = df_clean['brand'] + ' ' + df_clean['model'].fillna('Unknown').astype(str)


def cap(frame, by, n):
    keep = (frame.sample(frac=1, random_state=42)
            .sort_values('_has_power', ascending=False, kind='stable')
            .groupby(by, sort=False).head(n).index)
    return frame.loc[frame.index.isin(keep)]


BALANCE = False    # False = keep every row of the raw file; the notebook does its own filtering
n_before_cap = int(usable.sum())
if BALANCE:
    balanced = df_clean[usable]
    for by, n in (('_bm', MODEL_CAP), ('brand', BRAND_CAP), ('year', YEAR_CAP)):
        balanced = cap(balanced, by, n)
else:
    balanced = df_clean
df_clean = (balanced.drop(columns=['_has_power', '_bm'])
            .sort_values(['year', 'item_id']).reset_index(drop=True))
print(f"Balancing {'on' if BALANCE else 'off'} (model<={MODEL_CAP}, brand<={BRAND_CAP}, year<={YEAR_CAP}): "
      f"{n_before_cap} usable rows -> {len(df_clean)}")

df_clean.to_csv('data/processed/marktplaats_cars_parsed.csv', index=False, encoding='utf-8')

print(f"✅ SUCCESS!")
print(f"📊 Total cars (raw file):         {n_raw}")
if n_dup_ids:
    print(f"📊 Duplicate item_id rows dropped: {n_dup_ids}")
print(f"📊 Re-posted ads dropped:          {n_reposts}")
print(f"📊 Dropped, missing price:         {missing_price}")
print(f"📊 Dropped, missing year:          {missing_year}")
print(f"📊 Dropped, missing mileage:       {missing_mileage}")
print(f"📊 Total cars (clean, with price+year+mileage): {len(df_clean)}")
print(f"📊 Brands found: {df_clean['brand'].nunique()}")
print(f"📁 File saved: data/processed/marktplaats_cars_parsed.csv")
print(f"\n📋 Missing values in the columns the model uses:")
report_cols = ['brand', 'model', 'fuel', 'transmission', 'body', 'energy_label', 'mileage_km', 'num_options']
miss = df_clean[report_cols].isna().mean().mul(100).round(1)
print(miss[miss > 0].sort_values(ascending=False).to_string() or '  (none)')
print(f"\n📋 Data Preview:")
print(df_clean[['brand', 'model', 'year', 'mileage_km', 'fuel', 'transmission', 'price_euro']].head(15))
