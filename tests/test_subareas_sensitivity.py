"""Sub-area layouts (north / aligned / equal-probability) and the sensitivity analysis."""
import numpy as np
import pytest
from hypothesis import given, settings, strategies as st
from shapely import affinity
from shapely.geometry import Point

from app.core import subareas, sensitivity
from app.core.engine import PlanError, run_plan
from app.core.geodesy import LocalFrame
from app.core.validation import validate_incident
from app.routes import SAMPLE

FRAME = LocalFrame(17.0, 70.5)


def _plan(layout, rows=3, cols=3, **extra):
    return run_plan({"incident": SAMPLE, "subareas": {"layout": layout, "rows": rows, "cols": cols}, **extra})


def _tilted_ellipse(angle_deg=35.0):
    poly = affinity.scale(Point(0, 0).buffer(1.0, quad_segs=48), 40_000, 15_000)
    return affinity.rotate(poly, angle_deg, origin=(0, 0))


def _samples(n=4000, seed=1, angle_deg=35.0):
    rng = np.random.default_rng(seed)
    pts = rng.normal(0, 1, (n, 2)) * [16_000, 6_000]
    a = np.radians(angle_deg)
    rot = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    return pts @ rot.T


# ---------------- layouts ----------------
@pytest.mark.parametrize("layout", subareas.LAYOUTS)
def test_every_layout_partitions_the_region(layout):
    region, pts = _tilted_ellipse(), _samples()
    subs = subareas.grid_subareas(region, 4, 3, FRAME, pts, layout=layout, bearing_deg=55.0)
    assert sum(s["geom"].area for s in subs) == pytest.approx(region.area, rel=0.005)
    ids = [s["id"] for s in subs]
    assert len(ids) == len(set(ids))
    for i, a in enumerate(subs):                                  # cells must not overlap each other
        for b in subs[i + 1:]:
            assert a["geom"].intersection(b["geom"]).area < 1e-3 * region.area


@pytest.mark.parametrize("layout", subareas.LAYOUTS)
def test_cells_stay_convex_so_patterns_fit_inside(layout):
    subs = subareas.grid_subareas(_tilted_ellipse(), 3, 3, FRAME, _samples(), layout=layout, bearing_deg=55.0)
    assert all(abs(s["geom"].convex_hull.area - s["geom"].area) < 1e-6 * s["geom"].area for s in subs)


def test_equal_prob_cells_are_balanced():
    subs = subareas.grid_subareas(_tilted_ellipse(), 3, 3, FRAME, _samples(), layout="equal_prob", bearing_deg=55.0)
    shares = [s["prob_share"] for s in subs]
    assert max(shares) - min(shares) < 0.02                       # all within 2 percentage points


def test_aligned_is_less_lopsided_than_north_up():
    region, pts = _tilted_ellipse(), _samples()
    spread = lambda lay: max(s["prob_share"] for s in subareas.grid_subareas(region, 3, 3, FRAME, pts, layout=lay, bearing_deg=55.0)) \
        - min(s["prob_share"] for s in subareas.grid_subareas(region, 3, 3, FRAME, pts, layout=lay, bearing_deg=55.0))
    assert spread("aligned") < spread("north")
    assert spread("equal_prob") < spread("aligned")


def test_unknown_layout_rejected():
    with pytest.raises(ValueError):
        subareas.grid_subareas(_tilted_ellipse(), 3, 3, FRAME, None, layout="spiral")


def test_equal_prob_without_samples_falls_back_to_a_grid():
    subs = subareas.grid_subareas(_tilted_ellipse(), 3, 3, FRAME, None, layout="equal_prob", bearing_deg=20.0)
    assert len(subs) >= 5 and all(s["prob_share"] is None for s in subs)


@pytest.mark.parametrize("cov,expected", [
    (np.diag([4.0, 1.0]), 90.0),                       # variance mostly east-west -> major axis along bearing 90
    (np.diag([1.0, 4.0]), 0.0),                        # mostly north-south -> bearing 0
    (np.array([[1.0, -1.5], [-1.5, 4.0]]), 340.0),     # negative covariance: SSE-NNW axis, signed to point north
])
def test_principal_bearing_points_north_side(cov, expected):
    b = subareas.principal_bearing(cov)
    assert (b <= 90.0 or b >= 270.0) and abs((b - expected + 180.0) % 360.0 - 180.0) < 8.0


@settings(max_examples=25, deadline=None)
@given(rows=st.integers(1, 6), cols=st.integers(1, 6), layout=st.sampled_from(subareas.LAYOUTS), ang=st.floats(0, 359))
def test_partition_property(rows, cols, layout, ang):
    region = _tilted_ellipse(30.0)
    subs = subareas.grid_subareas(region, rows, cols, FRAME, _samples(1500), layout=layout, bearing_deg=ang)
    assert subs and sum(s["geom"].area for s in subs) == pytest.approx(region.area, rel=0.01)


# ---------------- engine integration ----------------
def test_engine_default_layout_is_balanced():
    r = run_plan({"incident": SAMPLE})
    assert r["subarea_layout"]["layout"] == "equal_prob"
    assert r["subarea_layout"]["max_share"] - r["subarea_layout"]["min_share"] < 0.02


def test_engine_north_layout_reproduces_the_lopsided_grid():
    r = _plan("north")
    assert r["subarea_layout"]["max_share"] > 0.30 and r["subarea_layout"]["min_share"] < 0.02


def test_engine_aligned_improves_on_north():
    n, a = _plan("north")["subarea_layout"], _plan("aligned")["subarea_layout"]
    assert a["min_share"] > n["min_share"] and a["max_share"] < n["max_share"]


def test_engine_rejects_bad_layout():
    with pytest.raises(PlanError):
        _plan("hexagonal")


@pytest.mark.parametrize("layout", subareas.LAYOUTS)
def test_pattern_runs_inside_a_subarea_for_every_layout(layout):
    r = _plan(layout, pattern={"type": "parallel", "sweep_width_km": "1", "spacing_km": "2", "target": "B2"})
    assert r["pattern"]["target"] == "B2" and r["pattern"]["length_km"] > 0


# ---------------- sensitivity ----------------
@pytest.fixture(scope="module")
def sens():
    inc, errs = validate_incident(SAMPLE)
    assert not errs
    return sensitivity.area_sensitivity(inc, 0.95, "ellipse", 0.0, 42), inc


def test_sensitivity_base_equals_headline_area(sens):
    assert sens[0]["base_km2"] == pytest.approx(run_plan({"incident": SAMPLE})["region"]["area_km2"], rel=1e-9)


def test_sensitivity_sorted_by_swing_and_dominant(sens):
    s, _ = sens
    swings = [d["swing_pct"] for d in s["drivers"]]
    assert swings == sorted(swings, reverse=True) and s["dominant"] == s["drivers"][0]["key"]


def test_turn_assumption_dominates_in_the_demo(sens):
    s, _ = sens
    assert s["dominant"] == "turn_sigma_deg"                      # the documented interview talking point
    assert s["drivers"][0]["swing_pct"] > 40


@pytest.mark.parametrize("key", ["turn_sigma_deg", "heading_sigma_deg", "speed_sigma_pct", "wind_ms"])
def test_more_uncertainty_means_a_bigger_area(sens, key):
    d = next(x for x in sens[0]["drivers"] if x["key"] == key)
    assert d["low_km2"] < sens[0]["base_km2"] < d["high_km2"]


def test_zero_valued_drivers_are_skipped():
    inc, _ = validate_incident({**SAMPLE, "wind_speed": 0, "pos_uncertainty": 0})
    keys = {d["key"] for d in sensitivity.area_sensitivity(inc, 0.95, "ellipse", 0.0, 42)["drivers"]}
    assert "wind_ms" not in keys and "pos_uncertainty_m" not in keys


def test_all_zero_uncertainty_gives_empty_list():
    inc, _ = validate_incident({**SAMPLE, "wind_speed": 0, "pos_uncertainty": 0, "heading_sigma_deg": 0,
                                "speed_sigma_pct": 0, "turn_sigma_deg": 0})
    s = sensitivity.area_sensitivity(inc, 0.95, "ellipse", 0.0, 42)
    assert s["drivers"] == [] and s["dominant"] is None and s["base_km2"] > 0


def test_inputs_are_not_mutated(sens):
    _, inc = sens
    before = dict(inc)
    sensitivity.area_sensitivity(inc, 0.95, "circle", 0.0, 7)
    assert inc == before


def test_sensitivity_in_api_and_log(client, sample):
    j = client.post("/api/plan", json={"incident": sample}).get_json()
    assert j["sensitivity"]["drivers"] and any(l.startswith("Sensitivity:") for l in j["calc_log"])


def test_api_layout_validation(client, sample):
    ok = client.post("/api/plan", json={"incident": sample, "subareas": {"layout": "aligned"}})
    bad = client.post("/api/plan", json={"incident": sample, "subareas": {"layout": "zigzag"}})
    assert ok.status_code == 200 and bad.status_code == 400 and "layout" in bad.get_json()["errors"][0].lower()


def test_pdf_still_builds_with_sensitivity_and_layout_sections(client, sample):
    r = client.post("/api/report", json={"payload": {"incident": sample}})
    assert r.status_code == 200 and r.data[:4] == b"%PDF"
