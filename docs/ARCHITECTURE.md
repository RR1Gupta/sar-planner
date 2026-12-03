# Architecture and design decisions

```mermaid
flowchart LR
  B[Browser: Leaflet, Chart.js] -->|JSON| R[Flask routes + rate limit + JSON errors]
  R --> E[core/engine.run_plan]
  E --> V[validation, units]
  E --> M[movement + uncertainty] --> A[area]
  E --> S[subareas] & P[patterns] & C[coverage + datum]
  R --> D[(SQLite)]
  R --> PDF[reports/pdf.py]
```

| Decision | Why | Trade-off |
|---|---|---|
| Pure `core/` package, no Flask imports | Every calculation is unit-testable and reusable (CLI, notebook, other UI) | Routes need a thin adapter |
| Geometry in a local azimuthal-equidistant frame, areas on the WGS84 ellipsoid | Distances from the datum are exact; lat/lon are never treated as Cartesian | Distortion grows far from the LKP (negligible at a few hundred km; travel > 20,000 km is rejected) |
| Monte-Carlo (5000 tracks, fixed seed) + Gaussian fit | Handles wind, heading, speed and turn uncertainty together; reproducible | Illustrative, not a validated probability model; the deterministic datum cross-check sits beside it |
| Coverage, effort and POD are three separate numbers | Effort counts overlap, unique coverage does not, POD is a detection model | More numbers to explain (see docs/WORKED_EXAMPLE.md) |
| SQLite via stdlib | Zero setup | Single-writer; free-tier disks may be ephemeral |
| In-memory rate limiter | No extra dependency | Per-process only: use Redis + Flask-Limiter with several workers |
| Matplotlib Figure API for the PDF map | No global pyplot state, safe with threaded workers | Slightly more verbose |
| Libraries vendored on demand (`make vendor`) | UI works offline apart from map tiles | One extra setup step |

## Failure handling
Validation returns readable 400s; unexpected exceptions are logged and returned as JSON 500s; oversized bodies 413; abuse 429.

## Scaling notes
`/api/plan` is CPU-bound (measure it on your machine with `python scripts/benchmark.py`). Scale with more gunicorn workers; move the limiter and DB to Redis/Postgres
for multi-instance deployments; cache results keyed by the hash of the payload (the calculation is deterministic).
