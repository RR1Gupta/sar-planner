"""Explicit unit conversions. Internal units: metres, seconds, m/s, degrees."""

NM_M = 1852.0          # 1 nautical mile = 1852 m (exact, by definition)
FT_M = 0.3048          # 1 foot = 0.3048 m (exact)
KT_MS = NM_M / 3600.0  # 1 knot = 1 NM/h = 0.514444... m/s

SPEED_TO_MS = {"kt": KT_MS, "kmh": 1000.0 / 3600.0, "ms": 1.0}
DIST_TO_M = {"km": 1000.0, "nm": NM_M, "m": 1.0}
ALT_TO_M = {"ft": FT_M, "m": 1.0}
TIME_TO_S = {"min": 60.0, "hr": 3600.0}


def _conv(value, unit, table, kind):
    if unit not in table:
        raise ValueError(f"Unknown {kind} unit '{unit}'. Use one of: {', '.join(table)}")
    return float(value) * table[unit]


def speed_to_ms(v, unit): return _conv(v, unit, SPEED_TO_MS, "speed")
def dist_to_m(v, unit): return _conv(v, unit, DIST_TO_M, "distance")
def alt_to_m(v, unit): return _conv(v, unit, ALT_TO_M, "altitude")
def time_to_s(v, unit): return _conv(v, unit, TIME_TO_S, "time")
def m_to_km(m): return m / 1000.0
def m_to_nm(m): return m / NM_M
def ms_to_kt(v): return v / KT_MS
