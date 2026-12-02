.PHONY: install run test cov lint fmt vendor docker figures
install:  ## create venv and install dev dependencies
	python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
run:      ## start the dev server on http://127.0.0.1:5000
	python run.py
test:
	python -m pytest
cov:
	python -m pytest --cov --cov-report=term-missing
lint:
	ruff check .
fmt:
	ruff check --fix . && ruff format .
vendor:   ## download Leaflet/Chart.js locally so the UI works offline
	python scripts/vendor_assets.py
docker:
	docker compose up --build
figures: ## re-render README figures from the engine
	python scripts/make_figures.py
