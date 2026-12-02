# SAR Planner — Geospatial Search Area Planning

[![CI](https://github.com/RR1Gupta/sar-planner/actions/workflows/ci.yml/badge.svg)](https://github.com/RR1Gupta/sar-planner/actions)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-Web%20Application-000000?logo=flask)
![License](https://img.shields.io/badge/License-MIT-green)

**SAR Planner** is an educational geospatial web application that estimates a possible search region for a missing aircraft using its last known position, flight details, wind conditions, and configurable uncertainty assumptions.

> **Project status:** Educational / demonstration prototype. It is not an operational search-and-rescue decision system and has not been validated for operational use against the IAMSAR Manual. Use synthetic data only.

## Overview

The application combines geospatial calculations, probabilistic modelling, and an interactive map to support scenario exploration. It provides:

- Aircraft movement estimation using wind-adjusted ground velocity and WGS84 geodesic calculations.
- Monte Carlo simulation to model uncertainty in heading, speed, wind, turns, and last-known-position error.
- Confidence-based search regions and probability contours.
- Search coverage calculations, including unique coverage and overlap.
- Search-pattern generation: parallel track, expanding square, and sector.
- Search-area subdivision and tracking of searched cells.
- Bayesian probability updates after unsuccessful searches.
- Sensitivity analysis for configurable assumptions.
- PDF report and GeoJSON export.

## Technical Stack

| Layer | Technologies |
|---|---|
| Backend | Python, Flask |
| Geospatial | PyProj, Shapely |
| Numerical computing | NumPy, SciPy |
| Frontend | HTML, CSS, JavaScript |
| Mapping and visualisation | Leaflet, Chart.js |
| Data persistence | SQLite |
| Reporting | ReportLab |
| Testing | Pytest, Hypothesis |
| Deployment | Gunicorn, Docker, Render |
| Automation | GitHub Actions |

## Architecture

```text
Browser (Leaflet + Chart.js)
          |
          | HTTP / JSON
          v
     Flask application
          |
          +---- Core geospatial and probability engine
          |       +-- Geodesy and movement
          |       +-- Uncertainty and Monte Carlo simulation
          |       +-- Search-area geometry
          |       +-- Coverage and search patterns
          |       +-- Bayesian updates and sensitivity
          |
          +---- SQLite persistence
          |
          +---- PDF report generation
```

The mathematical and geospatial logic is organised under `app/core/`, separately from the Flask routes and presentation layer.

## Project Structure

```text
sar-planner/
├── app/
│   ├── core/             # Geospatial and probability calculations
│   ├── reports/          # PDF report generation
│   ├── static/           # CSS, JavaScript and vendor assets
│   ├── templates/        # Web interface
│   ├── config.py
│   ├── db.py
│   └── routes.py
├── data/
│   └── sample_incidents/ # Synthetic demonstration scenarios
├── docs/                 # Methodology, API and architecture docs
├── scripts/              # Benchmark and figure-generation utilities
├── tests/                # Unit, API and regression tests
├── .github/workflows/    # CI workflow
├── Dockerfile
├── docker-compose.yml
├── render.yaml
├── requirements.txt
├── requirements-dev.txt
├── requirements-deploy.txt
└── run.py
```

## Getting Started

### Prerequisites

- Python 3.10 or newer
- Git
- Optional: Docker Desktop

### 1. Clone the repository

```bash
git clone https://github.com/RR1Gupta/sar-planner.git
cd sar-planner
```

### 2. Create and activate a virtual environment

**Windows PowerShell**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements-dev.txt
```

### 4. Run the application

```bash
python run.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser. Load one of the included synthetic scenarios to explore the workflow.

### 5. Run tests

```bash
pytest
```

## Run with Docker

```bash
docker compose up --build
```

Then open [http://localhost:8000](http://localhost:8000).

## API Overview

| Endpoint | Method | Purpose |
|---|---|---|
| `/health` | GET | Health check |
| `/api/plan` | POST | Generate a search plan |
| `/api/update` | POST | Update probabilities after a search |
| `/api/report` | POST | Generate a PDF report |
| `/api/incidents` | GET / POST | List or create incidents |
| `/api/sample` | GET | Load a sample scenario |

See [docs/API.md](docs/API.md) for request and response details.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Methodology and assumptions](docs/METHODOLOGY.md)
- [API reference](docs/API.md)
- [Worked example](docs/WORKED_EXAMPLE.md)
- [Interview guide](docs/INTERVIEW_GUIDE.md)
- [Demo script](docs/DEMO_SCRIPT.md)
- [Requirements](docs/REQUIREMENTS.md)

## Screenshots

The repository includes generated visualisations in `docs/screenshots/`. These illustrate search-area geometry, sub-area layouts, and sensitivity analysis; they are generated figures rather than screenshots of a live deployed interface.

## Deployment

A Render Blueprint configuration is included in `render.yaml`. To deploy:

1. Push the complete project to GitHub.
2. Sign in to Render and choose **New → Blueprint**.
3. Select this repository and review the configuration.
4. Deploy the service and verify the `/health` endpoint.

The project also includes a Dockerfile and Gunicorn deployment configuration. Check the deployment configuration and environment variables before publishing. Free hosting tiers may use ephemeral storage, so locally persisted SQLite data may not survive restarts.

## Engineering Notes and Limitations

The project is intended for learning and demonstration. Its probability model uses configurable assumptions and simplifications. It does not model every operational factor such as terrain, airspace restrictions, or sea drift. Bayesian updates rely on entered probability-of-detection values and simplifying assumptions.

**Do not use this application to coordinate real search-and-rescue operations.** Operational use would require domain-expert review, validation against authoritative procedures and datasets, and safety assurance.

## License

This project is distributed under the MIT License. See [LICENSE](LICENSE).

## Author

**Riya Rajkumar Gupta**  
[LinkedIn](https://www.linkedin.com/in/riya-gupta-5754543a8/) · [GitHub](https://github.com/RR1Gupta)
