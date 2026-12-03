"""Deterministic, hand-checkable datum / search-radius estimate (IAMSAR-style).

This complements the Monte-Carlo model: it is the kind of calculation an SMC could do on paper.

    E  = sqrt(X_along^2 + X_cross^2 + Y^2)        total probable error (km)
    R  = fs * E                                   search radius, fs = safety factor (default 1.1)
    A  = (2 R)^2                                  square search area enclosing the circle

where X_along / X_cross are the along- and cross-track errors that accumulate with distance
flown and Y is the initial (LKP) position error. Component errors are taken on a ~1-sigma basis, so this
hand-check is intentionally SMALLER than a 95 % Monte-Carlo region; compare the two, do not equate them.  The component models below are simple,
documented ASSUMPTIONS (not values copied from the manual).  Verify the formulae and the
safety factor against IAMSAR Vol. II before any operational use.
"""
import math

SAFETY_FACTOR = 1.1


def total_probable_error_m(distance_m, speed_sigma_pct, heading_sigma_deg, lkp_error_m, wind_error_m=0.0):
    """Return (E, parts) in metres. All 'sigma' inputs are treated as the probable error of each term."""
    x_along = distance_m * speed_sigma_pct / 100.0
    x_cross = distance_m * math.tan(math.radians(min(heading_sigma_deg, 89.0)))
    parts = {"along_track_m": x_along, "cross_track_m": x_cross,
             "lkp_error_m": lkp_error_m, "wind_error_m": wind_error_m}
    return math.sqrt(sum(v * v for v in parts.values())), parts


def datum_search_area(distance_m, speed_sigma_pct, heading_sigma_deg, lkp_error_m, wind_error_m=0.0,
                      safety_factor=SAFETY_FACTOR):
    """Return a dict with E, R and the circle / square areas (km2)."""
    e, parts = total_probable_error_m(distance_m, speed_sigma_pct, heading_sigma_deg, lkp_error_m, wind_error_m)
    r = safety_factor * e
    return {
        "total_probable_error_km": e / 1000.0,
        "search_radius_km": r / 1000.0,
        "safety_factor": safety_factor,
        "circle_area_km2": math.pi * (r / 1000.0) ** 2,
        "square_area_km2": (2.0 * r / 1000.0) ** 2,
        "components_km": {k: v / 1000.0 for k, v in parts.items()},
    }
