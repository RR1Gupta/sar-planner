# Mathematical methodology

All maths lives in `app/core/` as pure functions with unit tests in `tests/`.
Internal units: metres, seconds, m/s, degrees true. Conversions are in `units.py`
(1 NM = 1852 m, 1 ft = 0.3048 m, 1 kt = 1852/3600 m/s).

## 1. Geodesy
* Forward/inverse geodesic problems on the WGS84 ellipsoid via `pyproj.Geod`.
* Geometry (buffer, clip, grid, rotation) is done in a local **azimuthal-equidistant** frame centred on the LKP
  (`+proj=aeqd`), then converted back to lat/lon. Lat/lon are never treated as Cartesian.
* Areas are **ellipsoidal** (`Geod.geometry_area_perimeter`), not planar.

## 2. Movement estimation
* Ground velocity: `GS = TAS_vec + Wind_vec`. Heading `h` (deg true): `TAS_vec = TAS*(sin h, cos h)` (east, north).
  Wind is given as the direction it blows **from**, so `Wind_vec = Ws*(sin(w+180), cos(w+180))`.
* `Distance = GS x t_eff`, where `t_eff = min(elapsed, endurance, glide_range / TAS)`.
  `glide_range = altitude x glide_ratio` is applied only for engine-failure / descending states.
* Nominal position = LKP + `GS_vec x t_eff` (geodesic-exact from the centre of the local frame).

## 3. Uncertainty (Monte-Carlo)
5000 tracks (fixed seed, reproducible), each with 12 segments:
heading bias ~ N(0, sigma_h), speed ~ TAS(1 + N(0, sigma_s)), random turn per segment ~ N(0, sigma_t) (cumulative),
wind speed error 25 % and direction error 20 deg (only if wind given), LKP error with sigma = r95 / 2.4477.
All sigmas are **editable assumptions** (defaults are placeholders, not measured values).

## 4. Search region
* Gaussian fit of the end points (mean, covariance + 500 m numeric floor).
* Ellipse containing probability p: semi-axes `k*sqrt(lambda_i)`, `k = sqrt(-2 ln(1-p))` (k = 2.45 for p = 0.95).
* Circle: radius = p-quantile of distance from the nominal position. Polygon: convex hull of the p-quantile
  (by Mahalanobis distance) of the simulated tracks. Optional safety margin = buffer.
* Heatmap = smoothed 2-D histogram of the simulated end points; contours = hulls at 50/90/99 %.
  **Illustrative only: not an operationally validated probability distribution.**

## 5. Coverage
* `Coverage % = searched area / total area x 100`; target = total x desired %; remaining = max(target - already, 0).
* `Coverage factor C = W / S` (sweep width / track spacing). For a generated route, `C = (route length x W) / area`.
* Illustrative `POD = 1 - exp(-C)` (exponential-detection approximation). **Coverage is not POD.**
  `POS = POC x POD`; POC here is the model's share of simulated tracks inside the region.

## 6. Patterns (local metre frame)
* **Parallel track:** rotate region so legs are horizontal, intersect lines spaced S apart (first at S/2 from the edge)
  with the region, alternate direction, rotate back. Transitions are included in the length.
* **Expanding square:** from the datum, legs S, S, 2S, 2S, 3S, ... with 90 deg right turns, clipped to the region.
* **Sector:** from the datum, equilateral triangles of side R (turns of 120 deg), each triangle rotated by a
  user-set angle (default 4 triangles x 30 deg); R <= largest circle inside the region.
* Regions are convex (circle/ellipse/hull/grid cell) so legs and transitions stay inside (checked in tests).

These are simplified geometric constructions, **not** reproductions of IAMSAR procedures.

## 7. Overlap-aware coverage (v1.1)
* **Search effort** `E = route length x W` counts every metre flown, including legs that re-cover the same ground.
* **Unique coverage** is the area of the union of the swept corridors (each leg buffered by W/2, flat caps) intersected with the
  region, divided by the region area. It never double-counts, and ignores strips outside the region.
* **Overlap %** = `(effort - unique area) / effort`. Parallel track is small (mostly transitions and edge effects); sector
  search is large because every leg crosses the datum. The exponential POD model is still driven by effort (coverage factor C),
  which is the standard convention for random-search detection; unique coverage is reported alongside it.

## 8. Deterministic datum cross-check (v1.1)
A hand-checkable calculation next to the Monte-Carlo result (`app/core/datum.py`):
`E = sqrt(X_along^2 + X_cross^2 + Y^2 + W^2)`, `R = 1.1 x E`, `A = (2R)^2`, with `X_along = distance x speed-sigma`,
`X_cross = distance x tan(heading-sigma)`, `Y` = LKP error, `W` = wind-speed error x time. Component errors are on a ~1-sigma
basis, so this is deliberately **smaller** than a 95 % Monte-Carlo region. Its purpose is to sanity-check the order of
magnitude and to show the reasoning an SMC can do on paper. The 1.1 safety factor and the component models are documented
assumptions; verify against IAMSAR Vol. II before any operational use.

## 9. Sub-area layouts (v1.2)
`app/core/subareas.py`. Three layouts, all built as `rows x cols` rectangles intersected with the (convex) region, so every cell
stays convex and a search pattern always fits inside it:
* **north**: bounding-box grid, north-up. Simple, but on a tilted ellipse the corner cells are slivers.
* **aligned**: the region and grid are rotated by the bearing of the covariance major axis (`principal_bearing`, signed so row A is the
  northern end), cut, and rotated back. Cells follow the shape of the ellipse.
* **equal_prob** (default): aligned, but cut positions are quantiles of the simulated tracks inside the region (rows first, then columns within
  each row band), so each cell holds about the same probability share. Areas differ on purpose: cells are small where tracks are dense.

Demo incident, 3 x 3: north-up shares 0.5 % to 36.8 %; aligned 2.8 % to 33.8 %; equal-probability 10.6 % each.
Note the demo ellipse is longest *across* the ground track (cross-track 1-sigma 44 km, along-track 19 km), because heading and turn error
accumulate sideways faster than speed error accumulates along the track.

## 10. Sensitivity analysis (v1.2)
`app/core/sensitivity.py`. For each driver (turn per segment, heading error, speed error, LKP uncertainty, wind speed) the value is scaled to
50 % and 150 % with everything else, including the random seed, held fixed, and the search-region area is recomputed from the same 5,000
tracks. Drivers whose value is zero are skipped (scaling zero changes nothing). Results are ranked by swing = |A(1.5x) - A(0.5x)| / A(base).
Demo incident (95 % ellipse, base 15,799 km2):

| Driver | x0.5 | x1.5 | Swing |
|---|---|---|---|
| Turn per segment (1-sigma) | -26 % | +38 % | 65 % |
| Speed error (1-sigma) | -29 % | +35 % | 64 % |
| Heading error (1-sigma) | -15 % | +23 % | 39 % |
| Wind speed | -11 % | +17 % | 28 % |
| LKP uncertainty | -2 % | +3 % | 5 % |

Reading: the area is driven by the *assumed* error terms (turn and speed) far more than by the LKP or the wind input. That is the honest
limit of the model, and why those defaults are editable. One-at-a-time scaling ignores interactions between drivers.

## 11. Bayesian update after an unsuccessful search (v1.3)

Each sub-area *i* has a prior share p_i (share of simulated tracks, renormalised to sum to 1, i.e. conditional on the target being inside the area)
and, once searched, a probability of detection d_i. If the search found nothing, Bayes' rule gives

    posterior_i = p_i (1 - d_i) / P(not found),     P(not found) = sum_j p_j (1 - d_j) = 1 - POS

where POS = sum_j p_j d_j is the probability of success so far (multiplied by the model's POC for the overall figure). Repeated independent looks at one
cell combine as d = 1 - prod(1 - d_k). Cells are ranked for "search next" by posterior probability **per km2**, because for equal effort the best
return is the densest cell, not the biggest one.

Hand check (`tests/test_bayes.py`): priors 0.5 / 0.3 / 0.2, cell 1 searched with POD 0.8 -> P(not found) = 0.1 + 0.3 + 0.2 = 0.6 -> posteriors 1/6, 1/2, 1/3.
Property tests assert the posterior sums to 1, stays in [0, 1], satisfies posterior x P(not found) = prior x (1 - POD), and that two failed searches give the same
result whether applied together or one after the other.

Limits: PODs are user assumptions (the app's 1 - exp(-C) is only illustrative); looks are assumed independent; the target is assumed stationary between searches
(no drift or movement of the datum); an all-covering POD of 100 % is rejected because the posterior would be undefined.

## 12. Input safety
All numeric fields reject NaN/inf. Ranges are checked **after** conversion to SI so limits mean the same in every unit.
Travel above 20,000 km (half the Earth's circumference) is rejected because a local planar frame is meaningless beyond it.
