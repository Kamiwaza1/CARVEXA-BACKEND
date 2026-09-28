import pandas as pd

df = pd.read_csv('data/raw/marktplaats_cars.csv')
df.head()
df.shape
df.info()
df["item_id"].unique()

print(" Cleaning and preparing features...\n")


def extract_brand(title):
    words = str(title).split()
    return words[0] if words else "N/A"


df['brand'] = df['title'].apply(extract_brand)
df['model'] = df['model_attr']

df['year'] = pd.to_numeric(df['year'], errors='coerce')
df['mileage_km'] = pd.to_numeric(df['mileage_km'], errors='coerce')

# Drop listings with no price or a non-fixed/auction price (not directly comparable)
# and obviously bad rows (e.g. missing year/mileage).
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
print(f"📊 Total cars (raw): {len(df)}")
print(f"📊 Total cars (clean, with price+year+mileage): {len(df_clean)}")
print(f"📁 File saved: data/processed/marktplaats_cars_parsed.csv")
print(f"\n📋 Data Preview:")
print(df_clean[['brand', 'model', 'year', 'mileage_km', 'fuel', 'transmission', 'price_euro']].head(15))
