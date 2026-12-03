# JSON API

All endpoints return JSON errors in the form `{"errors": ["readable message", ...]}`.
Request bodies are capped at 256 kB (`SAR_MAX_BODY_BYTES`); heavy endpoints are limited to 60 requests/min per IP (`SAR_RATE_LIMIT`).

| Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|
| GET | `/health` | liveness probe | 200 `{status, version}` | |
| GET | `/api/sample` | synthetic demo incident | 200 | |
| POST | `/api/plan` | full calculation | 200 plan JSON | 400 validation, 413, 429 |
| POST | `/api/report` | PDF report (`payload`, `subarea_state`) | 200 `application/pdf` | 400, 413, 429 |
| POST | `/api/update` | Bayesian update of sub-area probabilities after unsuccessful searches | 200 JSON | 400 |
| GET | `/api/incidents` | list saved incidents | 200 | |
| POST | `/api/incidents` | save `{name?, payload}` | 201 `{id}` | |
| GET | `/api/incidents/<id>` | load incident + sub-area state | 200 | 404 |
| PUT | `/api/incidents/<id>/subareas` | save sub-area progress `{state}` | 200 | 400, 404 |
| DELETE | `/api/incidents/<id>` | delete | 200 | 404 |

## POST /api/plan
```json
{
  "incident": {"lat": 17.0, "lon": 70.5, "speed": 250, "speed_unit": "kt", "heading": 250,
               "elapsed": 40, "time_unit": "min", "wind_speed": 25, "wind_dir": 300,
               "flight_state": "cruise", "heading_sigma_deg": 5, "speed_sigma_pct": 5, "turn_sigma_deg": 3},
  "region":   {"shape": "ellipse", "confidence": 0.95, "margin_km": 0},
  "pattern":  {"type": "parallel", "sweep_width_km": 2, "spacing_km": 4, "bearing": 250, "target": "all"},
  "coverage": {"desired_pct": 75, "already_km2": 0},
  "subareas": {"rows": 3, "cols": 3, "layout": "equal_prob"},
  "seed": 42
}
```
Units: `speed_unit` kt|kmh|ms, `time_unit` min|hr, `alt_unit` ft|m, `dist_unit` nm|km|m. `shape`: circle|ellipse|polygon.
`type`: parallel|expanding|sector. `target`: `all` or a sub-area id such as `B2`. `subareas.layout`: equal_prob (default)|aligned|north.

Key response fields: `movement` (ground speed, track, distance, estimated position), `region.area_km2`, `pattern`
(`length_km`, `swept_km2` = effort, `geo_coverage_pct` = unique coverage, `overlap_pct`, `coverage_factor`, `illustrative_pod`),
`datum_check` (deterministic cross-check), `subareas` (id, area, probability share), `subarea_layout` (layout, axis bearing, min/max share),
`sensitivity` (`base_km2`, ranked `drivers` with `low_pct`/`high_pct`/`swing_pct`, `dominant`), `calc_log` (step-by-step), `geojson`, `heat`.

```bash
curl -s -X POST http://127.0.0.1:5000/api/plan -H "Content-Type: application/json" \
     -d "$(curl -s http://127.0.0.1:5000/api/sample | python -c 'import sys,json;print(json.dumps({"incident":json.load(sys.stdin)}))')" | head -c 400
```

## `POST /api/update` (v1.3)
Pure maths, no plan re-run. Request:
```jsonc
{"prior": {"A1": 0.5, "A2": 0.3, "A3": 0.2},     // sub-area shares (renormalised to sum 1)
 "pod":   {"A1": 0.8},                           // POD per searched cell: number in [0,1] or a list of looks, e.g. [0.5, 0.5]
 "areas": {"A1": 100, "A2": 100, "A3": 100},     // optional km2, enables ranking by probability per km2
 "poc":   0.9}                                   // optional, scales pos_overall only
```
Response: `cells` (`id`, `prior`, `pod`, `posterior`, `pos`, `rank`, `density_per_1000km2` when areas are given), `pos_conditional`, `pos_overall`,
`prob_not_found`, `ranking` (best first), `ranked_by`, `n_searched`. Errors are `400 {"errors": [...]}` (unknown ids, POD outside 0-1, NaN/inf, more than 144 cells,
or searches that already account for 100 % of the probability).
The sub-area state saved with an incident (`PUT /api/incidents/<id>/subareas`) may now carry `pod` (0-1) per cell. `plan.pattern.axis_bearing` is the region's long-axis bearing.
