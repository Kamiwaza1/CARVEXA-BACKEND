PYTHON ?= python3
# plain `jupyter` may use a different interpreter than the one with the packages installed
JUPYTER ?= $(PYTHON) -m jupyter

.PHONY: help parse train pipeline scrape-api scrape api-install api-run api-test

help:
	@printf '%s\n' \
		'make parse       Clean data/raw/marktplaats_cars.csv into data/processed/marktplaats_cars_parsed.csv' \
		'make train       Execute the car price model notebook' \
		'make pipeline    Run feature parsing and model training' \
		'make scrape-api  Run the bucketed API scraper' \
		'make scrape      Run the configurable API scraper (pass its arguments manually)' \
		'make api-install Create backend/.venv and install dependencies' \
		'make api-run     Start the API on http://localhost:8000 (docs at /docs)' \
		'make api-test    Run backend tests'

parse:
	$(PYTHON) scripts/parse_features.py

train:
	cd notebooks && $(JUPYTER) nbconvert --to notebook --execute --output car_price_model.executed.ipynb car_price_model.ipynb

pipeline: parse train

scrape-api:
	$(PYTHON) scrapers/marktplaats_api_scraper.py

scrape:
	$(PYTHON) scrapers/marktplaats_scraper.py

api-install:
	cd backend && $(PYTHON) -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

api-run:
	cd backend && .venv/bin/uvicorn app.main:app --reload

api-test:
	cd backend && .venv/bin/python -m pytest
