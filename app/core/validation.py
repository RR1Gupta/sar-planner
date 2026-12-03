"""Input validation with human-readable messages."""
import math

from . import units

FLIGHT_STATES = {
    "cruise": "Cruise / normal flight (loss of communication)",
    "descending": "Descending / in distress",
    "engine_failure": "Engine failure / gliding",
    "unknown": "Unknown flight state",
}

MAX_TRAVEL_M = 20_000_000.0   # ~half the Earth's circumference: beyond this a local planar frame is meaningless

# name: (label, default, min, max)
_NUM = {
    "heading_sigma_deg": ("Heading uncertainty (1-sigma, deg)", 5.0, 0, 90),
    "speed_sigma_pct": ("Speed uncertainty (1-sigma, %)", 5.0, 0, 50),
    "turn_sigma_deg": ("Possible turn per segment (1-sigma, deg)", 3.0, 0, 45),
    "glide_ratio": ("Glide ratio (distance : height)", 10.0, 1, 60),
}


def _num(d, key, label, errors, required=True, lo=None, hi=None, default=None):
    raw = d.get(key)
    if raw is None or str(raw).strip() == "":
        if required:
            errors.append(f"{label} is required.")
        return default
    try:
        v = float(raw)
    except (TypeError, ValueError):
        errors.append(f"{label} must be a number (got '{raw}').")
        return default
    if not math.isfinite(v):                      # rejects 'nan', 'inf' (NaN would otherwise pass range checks)
        errors.append(f"{label} must be a finite number (got '{raw}').")
        return default
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        errors.append(f"{label} must be between {lo} and {hi} (got {v:g}).")
        return default
    return v


def validate_incident(d):
    """Return (clean_dict, errors). clean_dict uses SI units + original unit labels."""
    e = []
    c = {}
    c["aircraft_id"] = str(d.get("aircraft_id", "")).strip()[:40]
    c["notes"] = str(d.get("notes", "")).strip()[:2000]
    c["incident_name"] = str(d.get("incident_name", "")).strip()[:80] or "Untitled incident"
    lat = _num(d, "lat", "LKP latitude", e, lo=-90, hi=90)
    lon = _num(d, "lon", "LKP longitude", e, lo=-180, hi=180)
    spd = _num(d, "speed", "Aircraft speed", e, lo=0, hi=1e6)
    hdg = _num(d, "heading", "Heading", e, lo=0, hi=360)
    el = _num(d, "elapsed", "Elapsed time", e, lo=0, hi=1e6)
    pos_unc = _num(d, "pos_uncertainty", "LKP position uncertainty", e, required=False, lo=0, hi=1e7, default=0.0)

    su, tu = d.get("speed_unit", "kt"), d.get("time_unit", "min")
    au, du = d.get("alt_unit", "ft"), d.get("dist_unit", "nm")
    for key, val, tbl in (("speed_unit", su, units.SPEED_TO_MS), ("time_unit", tu, units.TIME_TO_S),
                          ("alt_unit", au, units.ALT_TO_M), ("dist_unit", du, units.DIST_TO_M)):
        if val not in tbl:
            e.append(f"Unknown unit '{val}' for {key}.")
    state = d.get("flight_state", "cruise")
    if state not in FLIGHT_STATES:
        e.append("Unknown flight state.")
        state = "cruise"

    alt = _num(d, "altitude", "Altitude", e, required=False, lo=0, hi=100000)
    wsp = _num(d, "wind_speed", "Wind speed", e, required=False, lo=0, hi=300)
    wdir = _num(d, "wind_dir", "Wind direction", e, required=False, lo=0, hi=360)
    endu = _num(d, "endurance_hr", "Fuel endurance (hours)", e, required=False, lo=0.05, hi=40)
    if (wsp is not None and wdir is None) or (wdir is not None and wsp is None):
        e.append("Give both wind speed and wind direction, or neither.")
    if state in ("engine_failure", "descending") and alt is None:
        e.append("Altitude is required for engine-failure / descending states (glide range depends on it).")

    extra = {k: _num(d, k, lab, e, required=False, lo=lo, hi=hi, default=dflt) for k, (lab, dflt, lo, hi) in _NUM.items()}
    if e:
        return None, e
    # Range checks after conversion to SI, so limits mean the same thing in every unit.
    spd_ms = units.speed_to_ms(spd, su)
    el_s = units.time_to_s(el, tu)
    pu_m = units.dist_to_m(pos_unc, du)
    if not 0.5 <= spd_ms <= 1030.0:                       # ~1 kt .. ~2000 kt
        e.append(f"Aircraft speed must be between about 1 kt and 2000 kt (got {spd:g} {su}).")
    if not 1.0 <= el_s <= 1000 * 3600.0:
        e.append(f"Elapsed time must be between 1 second and 1000 hours (got {el:g} {tu}).")
    if pu_m > 2000 * units.NM_M:
        e.append(f"LKP position uncertainty is too large (got {pos_unc:g} {du}; limit 2000 NM).")
    t_fly = min(el_s, endu * 3600.0) if endu is not None else el_s
    if spd_ms * t_fly > MAX_TRAVEL_M:                    # keeps the local map projection meaningful
        e.append(f"Estimated travel ({spd_ms * t_fly / 1000:,.0f} km) exceeds {MAX_TRAVEL_M / 1000:,.0f} km. "
                 "Check the speed, elapsed time and units, or give a fuel endurance.")
    if e:
        return None, e
    c.update(lat=lat, lon=lon, heading=hdg % 360.0, flight_state=state, units=dict(speed=su, time=tu, alt=au, dist=du))
    c["speed_ms"] = units.speed_to_ms(spd, su)
    c["elapsed_s"] = units.time_to_s(el, tu)
    c["altitude_m"] = units.alt_to_m(alt, au) if alt is not None else None
    c["wind_ms"] = units.speed_to_ms(wsp, su) if wsp is not None else None  # wind uses the speed unit
    c["wind_from_deg"] = wdir
    c["endurance_s"] = endu * 3600.0 if endu is not None else None
    c["pos_uncertainty_m"] = units.dist_to_m(pos_unc, du)
    c.update(extra)
    c["raw"] = {k: d.get(k) for k in ("speed", "elapsed", "altitude", "wind_speed", "pos_uncertainty")}
    return c, []
