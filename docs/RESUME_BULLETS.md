# Resume and LinkedIn wording (edit to match what you can explain)

**One-line project title:** SAR Planner: search-area planning for a missing aircraft (Python, Flask, Shapely, Leaflet)

**Bullets (pick 3-4; every number below is reproducible with `pytest` / `python scripts/benchmark.py`):**
* Built a Flask + Leaflet web app that estimates a missing aircraft's position from last known position, speed, heading and wind using geodesic dead reckoning, and builds 50-99 % confidence search regions from a 5,000-track Monte-Carlo model.
* Added a one-at-a-time sensitivity analysis showing the turn-per-segment and speed-error assumptions move the 95 % search area by about -26 % / +38 % and -29 % / +35 %, versus about 5 % for LKP error, to make model assumptions explicit.
* Replaced a lopsided north-up sub-area grid (cell probability 0.5-36.8 %) with equal-probability cells (10.6 % each) cut at quantiles of the simulated tracks, keeping cells convex so search patterns still fit.
* Implemented parallel-track, expanding-square and sector patterns with overlap-aware coverage (effort vs unique coverage vs overlap), plus PDF and GeoJSON export.
* Wrote 131 tests (unit, Hypothesis property-based, API, regression pinned to a hand-checkable worked example) at 94 % coverage; added CI, Docker, rate limiting and JSON error handling.

**Do not claim:** operational validity, IAMSAR compliance, or a live deployment until you have deployed it and checked it yourself.

**30-second pitch:** "It estimates where a missing aircraft could be and turns that into a search plan. The part I'm proudest of is that it shows which assumptions matter: the turn assumption changes the search area by roughly a third either way, so I made it editable and documented it instead of hiding it."
