# Car price estimator

Estimates used-car asking prices in the Netherlands from scraped Marktplaats.nl listings.

## Layout

```
scrapers/    Marktplaats scrapers (bucketed API scraper, generic CLI scraper)
backend/     FastAPI service serving the model (see below)
notebooks/   one notebook per model (car_price_model_random_forest.ipynb, car_price_model_gb.executed.ipynb,
             car_price_model_knn.ipynb). Each starts from data/raw and contains every step up to the saved
             model; the data-preparation cells are identical in all three, only the model differs
docs/        Write-up of the scraping step
data/        raw/ and processed/ CSVs   (git-ignored)
models/      trained .joblib models      (git-ignored)
```

## Usage

Run everything from the repository root.

```bash
pip install -r requirements.txt
make scrape-api   # -> data/raw/marktplaats_cars.csv
make train        # runs the three model notebooks (or open them one by one in Jupyter)
```

## Model

Random forest (`RandomForestRegressor`) on `log(price)`, using brand, model,
fuel, transmission, body, year, mileage, number of options and power/doors
parsed from the description. Auction (`MIN_BID`) listings and placeholder prices under
EUR 500 are dropped.

The model is only reliable for the model years present in the training data.

## Backend

FastAPI service in `backend/`, organised by domain with the same six layers repeated per
domain (each depends only on the layer below it: controller -> mapper + service -> dao ->
infrastructure):

```
backend/app/
  core/            settings (env: CARPRICE_*), error types, shared dto (ErrorResponse)
  infrastructure/  model_store.py loads the joblib artifact once at startup
                   database.py: SQLAlchemy engine/session/declarative base
  domains/
    pricing/       controller.py (HTTP) -> mapper.py (dto<->domain) + service.py (use case)
                   -> dao.py (PricingRepository: builds model features, predicts)
                   domain.py: CarSpec, PriceEstimate, enums (plain Python, no framework deps)
    catalog/       same shape; brands/models/years the model accepts, for building dropdowns
    history/       same shape; logs every pricing estimate to a database table and serves
                   it back via GET /history (see below)
    health/        controller.py + dto.py only — no business logic to layer, just an
                   app.state read
```

```bash
make db-up         # starts Postgres in Docker (needed before api-run; see docker-compose.yml)
make api-install   # venv + dependencies
make api-run       # http://localhost:8000/docs
make api-test      # runs against SQLite instead (see note below), Postgres not required
```

- `POST /api/v1/pricing/estimate` - price estimate with a range, reliability warnings and `drivers`: the attributes that pushed the price up and the EUR each added (exact Shapley values; GB model only)
- `GET /api/v1/catalog` - valid brands, models, years and enum values
- `GET /api/v1/history` - past estimates, most recent first (`?limit=`, default 50, max 200)

Persistence: `POST /pricing/estimate` logs every estimate to a Postgres table
(`estimate_history`, via SQLAlchemy — no raw SQL anywhere in the app) that `GET /history`
reads back. `docker-compose.yml` runs Postgres locally; `CARPRICE_DATABASE_URL` (default
`postgresql+psycopg://carprice:carprice@localhost:5432/carprice`) points at it, and points at
anything else — a different host, a managed Postgres — with no code changes, since the DAO
only ever talks to SQLAlchemy. **Tests use a temporary SQLite file instead** (see
`backend/tests/conftest.py`), not the Postgres container: this project's tests should not need
Docker running to pass, and SQLite is real enough for the ORM code exercised in every backend
test to be genuinely tested, not mocked away.

Config: `CARPRICE_MODEL_PATH` (default `models/car_price_model_gb_shared.joblib`),
`CARPRICE_PRICE_RANGE_PCT`, `CARPRICE_CORS_ORIGINS`, `CARPRICE_DATABASE_URL`. Both the model
and the database degrade gracefully rather than crashing the app: if the model file is
missing, `/health` reports `degraded` and pricing/catalog return 503; if the database is
unreachable, `/history` returns 503 but pricing/estimate keeps working, it just stops logging
history for that request.
