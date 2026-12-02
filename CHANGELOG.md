# Changelog

## 1.3.0
### Added
- **Bayesian probability updating** (`core/bayes.py`, `POST /api/update`): mark a sub-area as searched with a POD and the other cells' probabilities are updated
  (posterior = prior x (1 - POD) / P(not found)); the UI shows prior vs updated share, the probability of success so far, the best cells to search next
  (ranked per km2) and shades the map by updated density. POD can be set per cell (default 70 %, editable) and is saved with the incident.
- PDF: the sub-area table gains POD / updated share / next-cell columns plus an explanatory line when PODs are recorded.
- UI hint when the parallel-track bearing is more than 15 deg off the region's long axis (`pattern.axis_bearing`), closing a known gap from the README.
- `tests/test_bayes.py` (hand-checked example, input hardening, property-based invariants) and API tests for the update endpoint, saved POD and the report.
### Changed
- `/api/report` validates `subarea_state` before running the plan and answers a malformed state with a readable 400 (it was passed through unchecked).
- Version 1.3.0; the packaged zip no longer contains the local `.hypothesis/` cache.

## 1.2.0
### Added
- **Sensitivity analysis** (`core/sensitivity.py`): ranked effect of each uncertainty assumption on the search area; chart + table in the UI, table in the PDF, `sensitivity` in the API.
- **Sub-area layouts**: `north`, `aligned` (rotated to the covariance major axis) and `equal_prob` (quantile cuts, the new default). Demo share per cell: 0.5-36.8 % before, 10.6 % each now.
- Labelled sub-area cells on the map; `subarea_layout` in the API; layout selector in the UI.
- Leaflet, leaflet.heat and Chart.js vendored in `app/static/vendor/` (offline UI, no CDN dependency); third-party licences listed.
- `render.yaml` (one-click Render deploy), Dependabot config, Docker build + health-check job in CI, coverage report artifact.
- `scripts/make_figures.py` renders README figures from the engine; `docs/REQUIREMENTS.md` maps every UI section to code and tests; `docs/RESUME_BULLETS.md`.
- 35 new tests (131 total, 94 % coverage), including property-based partition tests and regression pins for the sensitivity ranking.
### Changed
- Map: layer panel and legend are collapsed by default and no longer cover the map.
- PDF: new sensitivity section and sub-area layout line.

## 1.1.0
### Fixed
- NaN / inf passed range validation (`nan < lo` is false) and could crash the engine with a 500; all numeric inputs now reject non-finite values.
- Non-numeric `rows`, `cols`, `seed`, `triangles` returned a 500; they now return readable 400s with bounds.
- Elapsed-time / speed / uncertainty limits were compared before unit conversion (1000 min vs 1000 h); now checked in SI.
- Swept area was `length x W`, double-counting overlap (large for sector search). Now reports effort, **unique coverage** and **overlap %** separately.
- SQLite connections were never closed; deleting a missing incident returned 200; sub-area state accepted arbitrary JSON.
- PDF used the global pyplot state (not thread-safe under gunicorn); now uses the Figure API.
### Added
- Deterministic IAMSAR-style datum cross-check beside the Monte-Carlo region (`core/datum.py`).
- Rate limiting, request-size cap, JSON error handlers, logging, `/health`.
- App factory with config, env-based settings, Dockerfile, docker-compose, Makefile, GitHub Actions CI, ruff, coverage gate (85 %).
- Offline mode: `make vendor` downloads Leaflet / Chart.js; the template uses them automatically.
- Expanded test suite (validation, property-based, geometry, regression pinned to the worked example, API, rate limit).
- Docs: worked example, API, architecture, interview guide, demo script. Three more sample incidents.
### Removed
- Unused `pandas` dependency; `pytest` moved to `requirements-dev.txt`.
