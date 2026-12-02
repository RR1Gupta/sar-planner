# SAR Planner: search-area planning for a missing aircraft

[![CI](https://github.com/<YOUR-USER>/sar-planner/actions/workflows/ci.yml/badge.svg)](https://github.com/<YOUR-USER>/sar-planner/actions)
![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![License](https://img.shields.io/badge/license-MIT-green)

**Live demo:** `<paste your Render URL after deploying>` &nbsp;|&nbsp; **Docs:** [requirements map](docs/REQUIREMENTS.md) · [worked example](docs/WORKED_EXAMPLE.md) · [methodology](docs/METHODOLOGY.md) · [API](docs/API.md) · [architecture](docs/ARCHITECTURE.md)

![Search area, contours, sub-areas and parallel-track route (engine render)](docs/screenshots/overview.png)

<sub>Figures in `docs/screenshots/` are rendered from the engine by `python scripts/make_figures.py` (no browser). They are not screenshots of the web UI.</sub>

An interactive GIS web app that estimates where a missing aircraft may be from its **Last Known Position (LKP)**, builds a
confidence-based **search area**, shows an illustrative **probability map**, computes **coverage**, generates **search patterns**
(parallel track, expanding square, sector), splits the area into **sub-areas**, and exports a **PDF report** and **GeoJSON**.

> **Status: educational / demonstration prototype.** Not an operational rescue decision system and not validated against the
> IAMSAR Manual Vol. II (ICAO Doc 9731). Use synthetic data only.

## Why this is interesting (the engineering, not just the UI)
| Problem | What this project does |
|---|---|
| Speed x time ignores wind | Ground-velocity vector, geodesic dead reckoning on WGS84. In the demo it is **19 km** more accurate than the naive estimate |
| Single-number answers hide uncertainty | 5,000-track Monte-Carlo (heading, speed, wind, turns, LKP error) -> confidence ellipse / circle / polygon, 50/90/99 % contours |
| Is the Monte-Carlo output sane? | Deterministic IAMSAR-style cross-check shown beside it, with the difference explained |
| "Coverage" is often confused with detection probability | Effort, **unique coverage**, **overlap %**, coverage factor and illustrative POD are separate, labelled numbers |
| Bad input crashes tools | NaN/inf rejected, unit-aware limits, readable 400s, property-based tests |
| Doc numbers drift from code | Regression tests pin the README / worked-example numbers |
| "Which of your assumptions matters?" | One-at-a-time **sensitivity analysis** (x0.5 / x1.5) with a ranked chart. In the demo the turn assumption moves the area by -26 % / +38 % and is the biggest driver |
| "We searched A1 and found nothing; now what?" | **Bayesian update**: posterior = prior x (1 - POD) / P(not found). Searched cells lose probability to the rest and the tool ranks where to look next by probability per km2 |
| Lopsided sub-areas (one cell 36.8 %, corners 0.5 %) | Sub-areas aligned to the ellipse axis, or **equal-probability cells** (default): every cell holds 10.6 % in the demo |

## Quick start
```bash
git clone https://github.com/<YOUR-USER>/sar-planner && cd sar-planner
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest                               # run the tests
python run.py                        # http://127.0.0.1:5000
```
Or with Docker: `docker compose up --build` -> http://localhost:8000.
Leaflet and Chart.js are vendored in `app/static/vendor/`, so the UI works offline (only map tiles need internet).
If PowerShell blocks activation: `Set-ExecutionPolicy -Scope Process Bypass`.

## Try it
Click **Load synthetic demo** (New SAR Incident), or load a file from `data/sample_incidents/` (4 scenarios: cruise, engine-failure glide cap,
strong crosswind, endurance cap). Sample input: LKP 17.0, 70.5; 250 kt; heading 250; 40 min; wind 25 kt from 300 ->
ground speed 234.7 kt, track 245.3 deg, 289.8 km, estimated position about **15.90 N, 68.04 E**, 95 % ellipse of roughly 15,800 km2.
Every step is hand-checkable in [docs/WORKED_EXAMPLE.md](docs/WORKED_EXAMPLE.md).

## Features
| Area | What it does |
|---|---|
| Input | Validated form, explicit units (kt/km/h/m/s, min/h, ft/m, NM/km), readable error messages |
| Movement | Geodesic dead reckoning with wind vector, endurance and glide-range caps, Monte-Carlo uncertainty |
| Area | Circle / ellipse / convex polygon at 50-99 % confidence, optional margin, ellipsoidal area in km2 |
| Map | Leaflet + OpenStreetMap: LKP, estimate, track, area, heatmap and contours, labelled sub-areas, route; collapsible legend and layer panel so the map stays clear |
| Coverage | Desired %, already-covered area, remaining; effort vs unique coverage vs overlap; illustrative POD |
| Patterns | Parallel track, expanding square, sector; adjustable parameters; stays inside the region |
| Sub-areas | Up to 12x12 cells in three layouts (north-up, ellipse-aligned, equal-probability), IDs, areas, asset assignment, searched tracking (SQLite) |
| Search updating | Mark cells searched with a POD: **Bayesian posterior** per cell, probability of success so far, ranked "search next" list (per km2), map shaded by updated density; also in the PDF |
| Sensitivity | Ranked tornado chart + table of how each assumption changes the search area; also in the PDF |
| Outputs | Dashboard with charts, PDF report (incl. deterministic cross-check), GeoJSON |

## Architecture
```mermaid
flowchart LR
  B[Browser: Leaflet, Chart.js] -->|JSON| R[Flask routes: limits, JSON errors]
  R --> E[core/engine.py]
  E --> C1[geodesy, units, validation]
  E --> C2[movement, uncertainty, area, datum, sensitivity]
  E --> C3[coverage, patterns, subareas]
  R --> D[(SQLite)]
  R --> P[reports/pdf.py]
```
All maths is in `app/core/` (no Flask imports). Design decisions and trade-offs: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Project layout
```
app/core/        pure maths (units, geodesy, validation, movement, uncertainty, area, datum, coverage, patterns, subareas, sensitivity, engine)
app/routes.py    Flask routes, JSON API, error handlers      app/ratelimit.py  in-memory limiter
app/reports/     PDF report        app/templates, app/static   UI
tests/           pytest + Hypothesis      docs/   methodology, worked example, API, interview guide, demo script
scripts/         make_figures.py, vendor_assets.py, benchmark.py       .github/workflows/ci.yml   CI (lint + tests + coverage gate)
```

## Quality
`make test` · `make cov` (coverage gate 85 %) · `make lint`. Unit, property-based (Hypothesis), geometry, API and regression tests (pinned to the worked example); run `make cov` for the current test count and coverage, which CI also enforces at 85 %.
CI (`.github/workflows/ci.yml`) runs ruff and pytest on Python 3.10 and 3.12, uploads a coverage report, and builds + health-checks the Docker image.
Performance (`python scripts/benchmark.py`, sandbox machine): a full plan, including the sensitivity runs, has a median of about 70 ms. Re-measure on your own machine and update this line.

![Sub-area layouts compared](docs/screenshots/subarea_layouts.png)
![Sensitivity of the search area to each assumption](docs/screenshots/sensitivity.png)

## API
`POST /api/plan` (returns the plan, sub-areas and sensitivity), `POST /api/update` (Bayesian posterior after unsuccessful searches), `POST /api/report`, `GET/POST /api/incidents`, `GET/DELETE /api/incidents/<id>`, `PUT /api/incidents/<id>/subareas`,
`GET /api/sample`, `GET /health`. Full reference with examples: [docs/API.md](docs/API.md).

## Deployment
One-click: a [`render.yaml`](render.yaml) blueprint is included (Render free tier: New -> Blueprint -> pick this repo). Or `pip install -r requirements-deploy.txt` then `gunicorn run:app`, or use the Dockerfile. Free tiers may have ephemeral disks (saved incidents may
not persist). Settings via environment: `SAR_DB`, `SAR_DEBUG`, `SAR_RATE_LIMIT`, `SAR_MAX_BODY_BYTES`. Never commit secrets or real incident data.

## Limitations
See [docs/METHODOLOGY.md](docs/METHODOLOGY.md). Illustrative probability model with editable assumptions; constant wind; no terrain, airspace or
sea-drift modelling; simplified pattern geometry; POD is an approximation; sweep width is user supplied; the deterministic check uses assumed
component models and a 1.1 safety factor that must be verified against IAMSAR.

## Known gaps (honest list)
* Not validated against IAMSAR worked examples; the uncertainty defaults (5 deg heading, 5 % speed, 3 deg turn) are assumptions. The sensitivity panel shows how much they matter.
* Default parallel-track bearing follows the aircraft heading (the UI now flags when it is more than 15 deg off the region's long axis). In the demo the ellipse is longest across the track (cross-track 1-sigma 44 km vs along-track 19 km), so legs along the long axis would be more efficient; set the bearing by hand to compare.
* The Bayesian update assumes a stationary target and independent looks, and uses POD values you enter; it is not validated against IAMSAR.
* Front-end is checked by a jsdom smoke run, not by an automated browser test suite.

## Future work
Leeway/sea drift, multi-asset route optimisation, offline tiles, user accounts.

## References
* IAMSAR Manual Vol. II, *Mission Co-ordination* (ICAO Doc 9731 Vol. II): primary reference, not reproduced here.
* Karney, C.F.F. (2013), *Algorithms for geodesics*, J. Geodesy 87 (used through PyProj).
* PyProj, Shapely, NumPy, SciPy, Flask, ReportLab, Leaflet, Chart.js documentation.

## Author
`<Your name>` · `<LinkedIn>` · `<email>`. Licensed under MIT.
