# Car price estimator

Estimates used-car asking prices in the Netherlands from scraped Marktplaats.nl listings.

## Layout

```
scrapers/    Marktplaats scrapers (bucketed API scraper, generic CLI scraper)
backend/     FastAPI service serving the model (see below)
scripts/     Data cleaning (parse_features.py)
notebooks/   car_price_model.ipynb (cleaning, features, training, evaluation), cleaning draft
docs/        Write-up of the scraping step
data/        raw/ and processed/ CSVs   (git-ignored)
models/      trained .joblib models      (git-ignored)
```

## Usage

Run everything from the repository root.

```bash
pip install -r requirements.txt
make scrape-api   # -> data/raw/marktplaats_cars.csv
make parse        # -> data/processed/marktplaats_cars_parsed.csv
make train        # runs the notebook, saves models/car_price_model_v2.joblib
```

## Model

Gradient boosting (`HistGradientBoostingRegressor`) on `log(price)`, using brand, model,
fuel, transmission, body, energy label, year, mileage, number of options and power/doors
parsed from the description. Auction (`MIN_BID`) listings and placeholder prices under
EUR 500 are dropped.

The model is only reliable for the model years present in the training data.

## Backend

FastAPI service in `backend/`, organised by domain with layers inside each domain:

```
backend/app/
  core/            settings (env: CARPRICE_*), error types, shared schemas
  infrastructure/  model_store.py loads the joblib artifact once at startup
  domains/
    pricing/       domain.py (enums, CarSpec, PriceEstimate)  -> plain Python
                   features.py (CarSpec -> model features), service.py (use case)
                   schemas.py (pydantic request/response), router.py (HTTP)
    catalog/       brands/models/enums the model accepts, for building dropdowns
    health/        GET /health
```

```bash
make api-install   # venv + dependencies
make api-run       # http://localhost:8000/docs
make api-test
```

- `POST /api/v1/pricing/estimate` - price estimate with a +/-10% range and reliability warnings
- `GET /api/v1/catalog` - valid brands, models, years and enum values

Config: `CARPRICE_MODEL_PATH` (default `models/car_price_model_v2.joblib`),
`CARPRICE_PRICE_RANGE_PCT`, `CARPRICE_CORS_ORIGINS`. If the model file is missing the API still
starts; `/health` reports `degraded` and model endpoints return 503.
