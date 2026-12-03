"""One-at-a-time sensitivity of the search area to the model's assumptions.

Each driver is scaled to 50 % and 150 % of its current value while everything else (including the random
seed) stays fixed, and the search-region area is recomputed. The result answers the question a reviewer
will ask: "which of your assumptions actually moves the answer?". Pure maths, no Flask.
"""
from . import area as A, movement as M
from .geodesy import LocalFrame

LOW, HIGH = 0.5, 1.5
N_SAMPLES = 5000     # same as the main run so the base area equals the headline search area

# key in the validated incident dict -> label shown to the user
DRIVERS = {
    "turn_sigma_deg": "Turn per segment (1-sigma)",
    "heading_sigma_deg": "Heading error (1-sigma)",
    "speed_sigma_pct": "Speed error (1-sigma)",
    "pos_uncertainty_m": "LKP position uncertainty",
    "wind_ms": "Wind speed",
}


def _area_km2(inc, frame, conf, shape, margin_m, seed):
    nom = M.nominal_estimate(inc)
    samples = M.simulate(inc, nom, n=N_SAMPLES, seed=seed)
    region, _, _ = A.build_region(samples, (nom["dx"], nom["dy"]), conf, shape, margin_m)
    return A.region_area_km2(region, frame)


def area_sensitivity(inc, conf, shape, margin_m, seed):
    """Return {'base_km2', 'drivers': [...sorted by swing...], 'dominant'} (areas in km2)."""
    frame = LocalFrame(inc["lat"], inc["lon"])
    base = _area_km2(inc, frame, conf, shape, margin_m, seed)
    rows = []
    for key, label in DRIVERS.items():
        v = inc.get(key) or 0.0
        if v <= 0:
            continue                                  # scaling zero changes nothing; leave it out
        lo = _area_km2({**inc, key: v * LOW}, frame, conf, shape, margin_m, seed)
        hi = _area_km2({**inc, key: v * HIGH}, frame, conf, shape, margin_m, seed)
        rows.append({"key": key, "label": label, "low_km2": lo, "high_km2": hi,
                     "low_pct": 100.0 * (lo - base) / base, "high_pct": 100.0 * (hi - base) / base,
                     "swing_pct": 100.0 * abs(hi - lo) / base})
    rows.sort(key=lambda r: r["swing_pct"], reverse=True)
    return {"base_km2": base, "scale_low": LOW, "scale_high": HIGH, "n_samples": N_SAMPLES,
            "drivers": rows, "dominant": rows[0]["key"] if rows else None}
