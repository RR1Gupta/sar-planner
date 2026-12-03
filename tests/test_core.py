import math
import numpy as np
import pytest
from shapely.geometry import Point
from app.core import units, geodesy, movement, coverage, patterns, subareas, uncertainty
from app.core.validation import validate_incident
from app.core.geodesy import LocalFrame, geodesic_area_km2

BASE = {"lat": 19, "lon": 73, "speed": 250, "speed_unit": "kt", "heading": 90, "elapsed": 60, "time_unit": "min"}


def inc(**kw):
    c, e = validate_incident({**BASE, **kw})
    assert not e, e
    return c


def test_units():
    assert units.speed_to_ms(1, "kt") == pytest.approx(0.514444, abs=1e-5)
    assert units.dist_to_m(1, "nm") == 1852
    assert units.alt_to_m(1000, "ft") == pytest.approx(304.8)


def test_geodesy_roundtrip_and_degree_length():
    lat2, lon2 = geodesy.forward(10, 20, 45, 100_000)
    az, d = geodesy.inverse(10, 20, lat2, lon2)
    assert d == pytest.approx(100_000, abs=0.01) and az == pytest.approx(45, abs=0.01)
    _, d = geodesy.inverse(0, 0, 1, 0)
    assert d / 1000 == pytest.approx(110.57, abs=0.1)  # 1 deg latitude at the equator


def test_geodesic_area_of_circle():
    f = LocalFrame(19, 73)
    poly = f.geom_to_wgs(Point(0, 0).buffer(50_000, quad_segs=64))
    assert geodesic_area_km2(poly) == pytest.approx(math.pi * 50 ** 2, rel=0.01)


def test_distance_equals_speed_times_time_no_wind():
    nom = movement.nominal_estimate(inc())
    assert nom["distance_m"] == pytest.approx(250 * 1852, rel=1e-9)  # 250 kt for 1 h = 250 NM
    assert nom["dx"] > 0 and abs(nom["dy"]) < 1e-6                    # heading 090 -> due east


def test_wind_conventions():
    tail = movement.ground_vector(100, 90, 20, 270)   # wind FROM west blows east: tailwind for eastbound
    head = movement.ground_vector(100, 90, 20, 90)
    cross = movement.ground_vector(100, 90, 20, 0)    # wind FROM north blows south
    assert tail[2] == pytest.approx(120) and head[2] == pytest.approx(80)
    assert cross[1] < 0 and 90 < cross[3] < 180       # pushed south -> track south of east


def test_glide_cap_and_endurance_cap():
    c = inc(flight_state="engine_failure", altitude=10000, alt_unit="m", glide_ratio=10, elapsed=120)
    nom = movement.nominal_estimate(c)
    assert nom["distance_m"] == pytest.approx(100_000, rel=1e-6)
    c2 = inc(endurance_hr=0.5)
    assert movement.nominal_estimate(c2)["t_eff_s"] == 1800


def test_simulation_is_reproducible_and_centred():
    c = inc(heading_sigma_deg=2, turn_sigma_deg=1)
    nom = movement.nominal_estimate(c)
    a, b = movement.simulate(c, nom, seed=1), movement.simulate(c, nom, seed=1)
    assert np.array_equal(a, b)
    assert a.mean(axis=0)[0] == pytest.approx(nom["dx"], rel=0.05)


def test_validation_messages():
    c, e = validate_incident({"lat": 95, "lon": "abc"})
    assert c is None and any("latitude" in x for x in e) and any("longitude" in x and "number" in x for x in e)
    _, e = validate_incident({**BASE, "flight_state": "engine_failure"})
    assert any("Altitude is required" in x for x in e)
    _, e = validate_incident({**BASE, "wind_speed": 10})
    assert any("wind" in x.lower() for x in e)


def test_coverage_formula():
    s = coverage.coverage_summary(1000, 75, 200)
    assert s["target_km2"] == 750 and s["remaining_km2"] == 550 and s["already_pct"] == 20
    assert coverage.coverage_factor(2, 4) == 0.5
    assert coverage.illustrative_pod(0) == 0 and 0 < coverage.illustrative_pod(1) < 1


def test_confidence_ellipse_contains_expected_share():
    rng = np.random.default_rng(0)
    pts = rng.multivariate_normal([0, 0], [[4e8, 0], [0, 1e8]], 20000)
    mean, cov = uncertainty.gaussian_fit(pts)
    poly, _ = uncertainty.confidence_ellipse(mean, cov, 0.95)
    import shapely
    assert shapely.contains_xy(poly, pts[:, 0], pts[:, 1]).mean() == pytest.approx(0.95, abs=0.01)


REGION = Point(0, 0).buffer(50_000, quad_segs=48)


def test_parallel_track_stays_inside():
    r = patterns.parallel_track(REGION, 5000, 70)
    from shapely.geometry import LineString
    assert LineString(r["path"]).within(REGION.buffer(1))
    assert r["n_legs"] >= 18 and r["length_m"] > 18 * 50_000


def test_expanding_square_inside_and_grows():
    r = patterns.expanding_square(REGION, (0, 0), 5000, 0)
    assert r["length_m"] > 0
    assert all(REGION.buffer(1).contains(Point(p)) for p in r["path"])


def test_sector_geometry():
    r = patterns.sector_search(REGION, (0, 0), radius_m=20_000, first_bearing=0, n_triangles=4)
    assert r["n_legs"] == 12 and r["length_m"] == pytest.approx(12 * 20_000, rel=1e-6)
    assert all(REGION.contains(Point(p)) for p in r["path"])
    p = r["legs"][0][1]
    assert p == pytest.approx((0, 20_000), abs=1e-6)


def test_subareas_partition_region():
    f = LocalFrame(19, 73)
    subs = subareas.grid_subareas(REGION, 4, 4, f)
    total = geodesic_area_km2(f.geom_to_wgs(REGION))
    assert sum(s["area_km2"] for s in subs) == pytest.approx(total, rel=0.01)
    assert len({s["id"] for s in subs}) == len(subs)
