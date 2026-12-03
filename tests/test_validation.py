import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.core import datum, units
from app.core.validation import validate_incident

BASE = {"lat": 19, "lon": 73, "speed": 250, "speed_unit": "kt", "heading": 90, "elapsed": 60, "time_unit": "min"}


@pytest.mark.parametrize("field,val", [("lat", "nan"), ("lat", "inf"), ("speed", float("nan")), ("elapsed", "-inf"),
                                       ("heading", "NaN"), ("pos_uncertainty", "inf")])
def test_non_finite_rejected(field, val):
    c, e = validate_incident({**BASE, field: val})
    assert c is None and any("finite" in x for x in e)


def test_required_and_ranges():
    _, e = validate_incident({})
    assert len(e) >= 5
    _, e = validate_incident({**BASE, "lat": -91})
    assert any("latitude" in x for x in e)
    _, e = validate_incident({**BASE, "heading": 361})
    assert any("Heading" in x for x in e)


@pytest.mark.parametrize("unit,val,ok", [("min", 59999, True), ("min", 60001, False), ("hr", 1000, True), ("hr", 1001, False)])
def test_elapsed_limit_depends_on_unit(unit, val, ok):
    c, e = validate_incident({**BASE, "speed": 1, "elapsed": val, "time_unit": unit})
    assert (c is not None) is ok


def test_speed_limit_depends_on_unit():
    assert validate_incident({**BASE, "speed": 2000, "speed_unit": "kt"})[0] is not None
    assert validate_incident({**BASE, "speed": 4000, "speed_unit": "kmh"})[0] is None   # ~2160 kt
    assert validate_incident({**BASE, "speed": 200, "speed_unit": "ms"})[0] is not None


def test_unknown_unit_and_state():
    _, e = validate_incident({**BASE, "speed_unit": "mph"})
    assert any("Unknown unit" in x for x in e)
    _, e = validate_incident({**BASE, "flight_state": "teleporting"})
    assert any("flight state" in x for x in e)


def test_wind_must_be_complete():
    _, e = validate_incident({**BASE, "wind_dir": 270})
    assert any("wind" in x.lower() for x in e)
    c, e = validate_incident({**BASE, "wind_dir": 270, "wind_speed": 20})
    assert not e and c["wind_from_deg"] == 270


def test_notes_and_name_are_truncated():
    c, _ = validate_incident({**BASE, "notes": "x" * 5000, "incident_name": "y" * 500})
    assert len(c["notes"]) == 2000 and len(c["incident_name"]) == 80


def test_heading_is_normalised():
    c, _ = validate_incident({**BASE, "heading": 360})
    assert c["heading"] == 0


def test_datum_math():
    d = datum.datum_search_area(100_000, 0, 0, 10_000)
    assert d["total_probable_error_km"] == pytest.approx(10.0)
    assert d["search_radius_km"] == pytest.approx(11.0)
    assert d["square_area_km2"] == pytest.approx(22.0 ** 2)
    assert d["circle_area_km2"] == pytest.approx(math.pi * 11.0 ** 2)
    d2 = datum.datum_search_area(100_000, 5, 5, 0)
    assert d2["components_km"]["along_track_m"] == pytest.approx(5.0)
    assert d2["components_km"]["cross_track_m"] == pytest.approx(100 * math.tan(math.radians(5)), rel=1e-6)


def test_unit_roundtrips():
    assert units.m_to_nm(units.dist_to_m(7, "nm")) == pytest.approx(7)
    assert units.ms_to_kt(units.speed_to_ms(321, "kt")) == pytest.approx(321)
    with pytest.raises(ValueError):
        units.speed_to_ms(1, "mph")


def test_absurd_travel_distance_rejected_but_endurance_cap_allows_it():
    _, e = validate_incident({**BASE, "elapsed": 500, "time_unit": "hr"})            # 250 kt x 500 h = 231,000 km
    assert any("exceeds" in x for x in e)
    c, e = validate_incident({**BASE, "elapsed": 500, "time_unit": "hr", "endurance_hr": 5})
    assert c is not None and not e


_any = st.one_of(st.floats(allow_nan=True, allow_infinity=True), st.integers(-10**9, 10**9),
                 st.text(max_size=8), st.none())


@settings(max_examples=200, deadline=None)
@given(lat=_any, lon=_any, speed=_any, heading=_any, elapsed=_any, wind=_any)
def test_validation_never_raises_on_garbage(lat, lon, speed, heading, elapsed, wind):
    """Property: whatever the client sends, we get (clean, []) or (None, [messages]) - never an exception."""
    c, e = validate_incident({"lat": lat, "lon": lon, "speed": speed, "heading": heading, "elapsed": elapsed,
                              "wind_speed": wind})
    assert (c is None) == bool(e)
    assert all(isinstance(m, str) and m for m in e)
