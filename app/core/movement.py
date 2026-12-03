"""Aircraft movement estimation: dead reckoning + Monte-Carlo uncertainty.

Nominal estimate:   position = LKP + GS_vector * t_eff
GS_vector = TAS_vector + Wind_vector  (wind is reported as the direction it blows FROM).
t_eff is capped by fuel endurance and, for engine failure/descent, by glide range.
Monte-Carlo: heading bias, speed error, wind error, LKP error and random turns.
"""
import numpy as np

SEGMENTS = 12
P95_K = np.sqrt(-2.0 * np.log(0.05))  # 2.4477: 95% radius of a circular 2-D Gaussian in sigmas
WIND_SPEED_SIGMA = 0.25   # assumption: 25% (1-sigma) error on supplied wind speed
WIND_DIR_SIGMA = 20.0     # assumption: 20 deg (1-sigma) error on supplied wind direction


def wind_vector(wind_ms, wind_from_deg):
    """(east, north) m/s. Wind 'from' 270 (westerly) blows toward the east: (+, 0)."""
    if not wind_ms:
        return 0.0, 0.0
    toward = np.radians(wind_from_deg + 180.0)
    return wind_ms * np.sin(toward), wind_ms * np.cos(toward)


def ground_vector(tas, heading_deg, wind_ms, wind_from_deg):
    h = np.radians(heading_deg)
    wx, wy = wind_vector(wind_ms, wind_from_deg)
    ex, ny = tas * np.sin(h) + wx, tas * np.cos(h) + wy
    gs = float(np.hypot(ex, ny))
    track = float(np.degrees(np.arctan2(ex, ny)) % 360.0)
    return ex, ny, gs, track


def effective_time(inc):
    """Return (t_eff_s, [notes], glide_range_m or None)."""
    t, notes, glide = inc["elapsed_s"], [], None
    if inc["endurance_s"] and inc["endurance_s"] < t:
        t = inc["endurance_s"]
        notes.append("Time capped by fuel endurance: the aircraft cannot fly longer than its endurance.")
    if inc["flight_state"] in ("engine_failure", "descending") and inc["altitude_m"] is not None:
        glide = inc["altitude_m"] * inc["glide_ratio"]
        t_glide = glide / inc["speed_ms"]
        if t_glide < t:
            t = t_glide
            notes.append(f"Travel capped by glide range = altitude x glide ratio ({glide/1000:.1f} km); "
                         f"glide ratio {inc['glide_ratio']:g}:1 is an assumption unless supplied.")
    return t, notes, glide


def nominal_estimate(inc):
    t_eff, notes, glide = effective_time(inc)
    ex, ny, gs, track = ground_vector(inc["speed_ms"], inc["heading"], inc["wind_ms"], inc["wind_from_deg"])
    dx, dy = ex * t_eff, ny * t_eff
    return {
        "t_eff_s": t_eff, "notes": notes, "glide_range_m": glide,
        "gs_ms": gs, "track_deg": track, "dx": float(dx), "dy": float(dy),
        "distance_m": float(np.hypot(dx, dy)),
        "naive_distance_m": inc["speed_ms"] * inc["elapsed_s"],
    }


def simulate(inc, nom, n=5000, seed=42):
    """Return (n,2) array of east/north offsets (m) from the LKP."""
    rng = np.random.default_rng(seed)
    lkp_sigma = inc["pos_uncertainty_m"] / P95_K  # input is a 95% radius
    x0 = rng.normal(0, lkp_sigma, n) if lkp_sigma > 0 else np.zeros(n)
    y0 = rng.normal(0, lkp_sigma, n) if lkp_sigma > 0 else np.zeros(n)
    bias = rng.normal(0, inc["heading_sigma_deg"], n)
    spd = np.clip(inc["speed_ms"] * (1 + rng.normal(0, inc["speed_sigma_pct"] / 100.0, n)), 0.1, None)
    turns = np.cumsum(rng.normal(0, inc["turn_sigma_deg"], (n, SEGMENTS)), axis=1)
    hdg = np.radians(inc["heading"] + bias[:, None] + turns)
    if inc["wind_ms"]:
        ws = np.clip(inc["wind_ms"] * (1 + rng.normal(0, WIND_SPEED_SIGMA, n)), 0, None)
        wd = np.radians(inc["wind_from_deg"] + 180.0 + rng.normal(0, WIND_DIR_SIGMA, n))
        wx, wy = ws * np.sin(wd), ws * np.cos(wd)
    else:
        wx = wy = np.zeros(n)
    dt = nom["t_eff_s"] / SEGMENTS
    x = x0 + (spd[:, None] * np.sin(hdg)).sum(axis=1) * dt + wx * nom["t_eff_s"]
    y = y0 + (spd[:, None] * np.cos(hdg)).sum(axis=1) * dt + wy * nom["t_eff_s"]
    return np.column_stack([x, y])
