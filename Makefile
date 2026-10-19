PYTHON ?= python3
# plain `jupyter` may use a different interpreter than the one with the packages installed
JUPYTER ?= $(PYTHON) -m jupyter
# the frontend lives in a sibling directory
FRONTEND_DIR ?= ../Carvexa frontend

.PHONY: help parse train pipeline scrape-api scrape \
        api-install api-run api-test \
        frontend-install frontend-run \
        db-up db-down db-wait db-logs db-psql db-reset \
        up down logs dev

help:
	@printf '%s\n' \
		'make parse       Clean data/raw/marktplaats_cars.csv into data/processed/marktplaats_cars_parsed.csv' \
		'make train       Execute the car price model notebook' \
		'make pipeline    Run feature parsing and model training' \
		'make scrape-api  Run the bucketed API scraper' \
		'make scrape      Run the configurable API scraper (pass its arguments manually)' \
		'' \
		'make up          Build and start all containers (database, API, frontend) in the background' \
		'make down        Stop all containers' \
		'make logs        Tail logs from all containers' \
		'make dev         Start only the database in Docker, run API and frontend locally (Ctrl+C stops both)' \
		'' \
		'make api-install Create backend/.venv and install dependencies' \
		'make api-run     Start the API on http://localhost:8000 (docs at /docs) — assumes the database is already up' \
		'make frontend-install  Install frontend dependencies (npm install)' \
		'make frontend-run      Start the frontend on http://localhost:3000' \
		'make api-test    Run backend tests (uses SQLite, not the Postgres container)' \
		'' \
		'make db-up       Start the Postgres container' \
		'make db-wait     Block until Postgres is accepting connections' \
		'make db-down     Stop the Postgres container' \
		'make db-logs     Tail the Postgres container logs' \
		'make db-psql     Open a psql shell into the running database' \
		'make db-reset    Stop the database and delete its data volume (irreversible)'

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

up:
	docker compose up -d --build
	@echo "Frontend: http://localhost:3000  API: http://localhost:8000/docs"

down:
	docker compose down

logs:
	docker compose logs -f

dev: db-up db-wait
	@# backend and frontend run in parallel; Ctrl+C (or either one exiting) stops both
	@trap 'kill 0' INT TERM EXIT; \
	$(MAKE) --no-print-directory api-run & \
	$(MAKE) --no-print-directory frontend-run & \
	wait

api-run:
	cd backend && .venv/bin/uvicorn app.main:app --reload

frontend-install:
	$(MAKE) -C "$(FRONTEND_DIR)" install

frontend-run:
	$(MAKE) -C "$(FRONTEND_DIR)" run

api-test:
	cd backend && .venv/bin/python -m pytest

db-up:
	docker compose up -d db

db-wait:
	@echo "Waiting for Postgres..."
	@until docker compose exec -T db pg_isready -U carprice >/dev/null 2>&1; do sleep 1; done
	@echo "Postgres is ready."

db-down:
	docker compose down

db-logs:
	docker compose logs -f db

db-psql:
	docker compose exec db psql -U carprice -d carprice

db-reset:
	docker compose down -v
