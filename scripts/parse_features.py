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

print(" Cleaning and preparing features...\n")

df['brand'] = df['title'].map(clean_brand)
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

df_clean['car_age'] = 2026 - df_clean['year']

df_clean = df_clean[[
    'item_id', 'title', 'brand', 'model', 'year',
    'mileage_km', 'fuel', 'transmission', 'body', 'energy_label',
    'num_options', 'price_type', 'price_euro', 'location', 'seller', 'description',
]]

df_clean.to_csv('data/processed/marktplaats_cars_parsed.csv', index=False, encoding='utf-8')

print(f"✅ SUCCESS!")
print(f"📊 Total cars (raw file):         {n_raw}")
if n_dup_ids:
    print(f"📊 Duplicate item_id rows dropped: {n_dup_ids}")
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
