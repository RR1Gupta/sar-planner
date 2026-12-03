# Worked example (checkable by hand)

Scenario `DEMO-01` (synthetic): LKP 17.0 N, 70.5 E; TAS 250 kt on heading 250; wind 25 kt **from** 300; 40 min elapsed.
These numbers are pinned in `tests/test_regression.py`, so this page can never silently drift from the code.

## 1. Convert units
`1 kt = 1852/3600 = 0.514444 m/s` -> TAS = 128.611 m/s, wind = 12.861 m/s, t = 2400 s.

## 2. Velocity vectors (east, north)
* Aircraft: `128.611 x (sin 250, cos 250) = (-120.855, -43.991)` m/s
* Wind blows **toward** `300 + 180 = 480 = 120` deg: `12.861 x (sin 120, cos 120) = (+11.138, -6.431)` m/s
* Ground velocity = sum = `(-109.717, -50.418)` m/s

## 3. Ground speed, track, distance
* `GS = sqrt(109.717^2 + 50.418^2) = 120.74 m/s = 234.7 kt`
* `track = atan2(east, north) = 245.3 deg` (the wind pushed the aircraft ~4.7 deg to the left of its heading)
* `distance = 120.74 x 2400 = 289.8 km = 156.5 NM` (ignoring wind, speed x time would give 308.7 km: **18.9 km error**)

## 4. Estimated position
Moving 289.8 km on azimuth 245.3 deg from 17.0 N, 70.5 E (geodesic on WGS84) gives about **15.90 N, 68.04 E**.

## 5. Deterministic cross-check (`app/core/datum.py`)
* along-track error = 289.8 km x 5 % = 14.5 km
* cross-track error = 289.8 km x tan(5 deg) = 25.4 km
* LKP error = 5 NM = 9.3 km
* wind error = 25 % x 12.861 m/s x 2400 s = 7.7 km
* `E = sqrt(14.5^2 + 25.4^2 + 9.3^2 + 7.7^2) = 31.6 km`, `R = 1.1 x E = 34.8 km`, `(2R)^2 = 4,830 km2`

## 6. Why the Monte-Carlo region is bigger (~15,800 km2)
The Monte-Carlo ellipse is a **95 %** containment region and also accumulates random turns (3 deg per segment) and a
direction error on the wind; the hand-check uses roughly 1-sigma component errors. Both are shown so you can see the
effect of the confidence level, not just a single number.

## 7. Coverage
Target 75 % of 15,800 km2 = 11,850 km2. A parallel track with W = 2 km and S = 4 km gives coverage factor `C = W/S = 0.5`
and an illustrative `POD = 1 - exp(-0.5) = 39 %` (an approximation: verify against IAMSAR).
