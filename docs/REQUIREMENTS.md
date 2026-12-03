# Requirements map: UI section -> code -> tests

The app's nine sections follow the AAI search-area-planning problem statement. Each row says where the requirement is implemented and
which tests pin it. "Not done" items are listed at the bottom on purpose.

| # | Section | What it must do | Implemented in | Tested in |
|---|---|---|---|---|
| 1 | Overview Dashboard | Summary tiles (incident, LKP, estimate, area, coverage, pattern, route, sub-areas) and charts | `static/js/app.js` (`renderTiles`, `drawCharts`) | UI jsdom smoke run (manual, see below) |
| 2 | New SAR Incident | Name, notes, save / load / delete incidents | `routes.py`, `db.py` | `tests/test_api.py` (save, load, delete, 404s, sanitised state) |
| 3 | Aircraft Information | LKP, speed, heading, elapsed time, altitude, flight state, wind, LKP uncertainty, explicit units | `core/validation.py`, `core/units.py` | `tests/test_validation.py` (units, ranges, NaN/inf), `tests/test_core.py` |
| 4 | Search Area Calculator | Estimated position (dead reckoning with wind), circle / ellipse / polygon, confidence, margin, area in km2, visible calculation log | `core/movement.py`, `geodesy.py`, `uncertainty.py`, `area.py`, `datum.py`, `engine.py` | `tests/test_regression.py` (worked example, datum cross-check, monotonic confidence, margin), `tests/test_core.py` |
| 4b | Assumption sensitivity | Show which assumptions drive the area | `core/sensitivity.py` | `tests/test_subareas_sensitivity.py` (ranking, monotonic, zero drivers, no mutation) |
| 5 | GIS Map | LKP, estimate, track, area, contours, heatmap, sub-areas (labelled), route, legend, layer toggles, pick LKP on map | `static/js/app.js` (`renderMap`), Leaflet | `tests/test_api.py` (GeoJSON kinds); UI jsdom smoke run |
| 6 | Search Patterns | Parallel track, expanding square, sector; adjustable sweep width, spacing, bearing; stays inside region; explanation text | `core/patterns.py` | `tests/test_patterns.py`, `tests/test_api.py` (all shapes x patterns) |
| 7 | Search Coverage | Desired %, already covered, remaining; coverage vs POD vs POS kept separate; overlap-aware unique coverage | `core/coverage.py` | `tests/test_core.py`, `tests/test_regression.py` (overlap bounded, sector overlaps more than parallel) |
| 8 | Search Sub-Areas | Grid up to 12 x 12 with IDs, areas, probability shares, asset assignment, searched tracking; balanced layouts | `core/subareas.py`, `db.py` | `tests/test_patterns.py`, `tests/test_subareas_sensitivity.py` (partition, convexity, balance, property-based) |
| 9 | Reports | PDF search plan with inputs, results, cross-check, sensitivity, sub-areas, schematic map, log, limitations; GeoJSON export | `reports/pdf.py`, `static/js/app.js` | `tests/test_api.py` (PDF 200, escaping), `tests/test_subareas_sensitivity.py` |

## Non-functional requirements
| Requirement | How it is met |
|---|---|
| Correctness you can check by hand | `docs/WORKED_EXAMPLE.md`; numbers pinned in `tests/test_regression.py` |
| Robust to bad input | NaN/inf rejected, SI-unit range checks, readable 400s, JSON-only API errors |
| Reproducible | Fixed Monte-Carlo seed (`seed` input) |
| Secure basics | Request-size cap, rate limit, escaped UI output, sanitised stored state, non-root Docker user |
| Deployable | `Dockerfile`, `docker-compose.yml`, `render.yaml`, `gunicorn run:app`, `/health` |
| Automated checks | GitHub Actions: ruff, pytest (3.10, 3.12), coverage artifact, Docker build + health check |
| Works offline (except tiles) | Leaflet / Chart.js vendored in `app/static/vendor/` |

## Not done (so nobody is surprised)
* Not validated against IAMSAR worked examples; uncertainty defaults are assumptions (the sensitivity panel shows their effect).
* No leeway / sea drift, terrain, variable wind, multi-asset optimisation, or probability-map updating after a failed search.
* No automated browser (Playwright / Cypress) tests; the UI was exercised with a jsdom smoke run (page loads, demo computes, tiles, sensitivity table, 9 sub-areas with labels, layout switch recomputes).
* CI workflow validated as YAML and its commands run locally, but it has not yet run on GitHub.
