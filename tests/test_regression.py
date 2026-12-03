"""Pins the headline numbers quoted in README / docs/WORKED_EXAMPLE.md so documentation can never drift."""
import glob
import json
import os

import pytest

from app.core.engine import run_plan
from app.routes import SAMPLE


@pytest.fixture(scope="module")
def result():
    return run_plan({"incident": SAMPLE, "region": {"shape": "ellipse", "confidence": "0.95"},
                     "pattern": {"type": "parallel", "sweep_width_km": "2", "spacing_km": "4"}})


def test_worked_example_dead_reckoning(result):
    m = result["movement"]
    assert m["ground_speed_kt"] == pytest.approx(234.71, abs=0.05)      # |TAS + wind| (docs/WORKED_EXAMPLE.md)
    assert m["track_deg"] == pytest.approx(245.32, abs=0.05)
    assert m["distance_km"] == pytest.approx(289.79, abs=0.05)
    assert m["naive_distance_km"] == pytest.approx(308.67, abs=0.05)    # speed x time ignoring wind
    assert m["est_lat"] == pytest.approx(15.9, abs=0.05)
    assert m["est_lon"] == pytest.approx(68.04, abs=0.05)


def test_search_area_order_of_magnitude(result):
    # README quotes ~15,800 km2 for the 95 % ellipse; allow +-25 % so a harmless tweak to the MC model
    # does not break the build, but a real regression (e.g. wrong units) does.
    assert 11_800 < result["region"]["area_km2"] < 19_800


def test_results_are_reproducible():
    a = run_plan({"incident": SAMPLE})["region"]["area_km2"]
    b = run_plan({"incident": SAMPLE})["region"]["area_km2"]
    assert a == b


def test_datum_cross_check_matches_hand_calc(result):
    d = result["datum_check"]
    assert d["total_probable_error_km"] == pytest.approx(31.59, abs=0.1)
    assert d["search_radius_km"] == pytest.approx(34.75, abs=0.1)
    assert d["square_area_km2"] == pytest.approx(4830.5, rel=0.01)


def test_confidence_monotonic():
    areas = [run_plan({"incident": SAMPLE, "region": {"confidence": c}})["region"]["area_km2"]
             for c in ("0.5", "0.8", "0.95", "0.99")]
    assert areas == sorted(areas) and len(set(areas)) == 4


def test_margin_increases_area():
    a0 = run_plan({"incident": SAMPLE, "region": {"margin_km": "0"}})["region"]["area_km2"]
    a1 = run_plan({"incident": SAMPLE, "region": {"margin_km": "10"}})["region"]["area_km2"]
    assert a1 > a0


def test_subarea_areas_sum_to_region_area(result):
    total = sum(s["area_km2"] for s in result["subareas"])
    assert total == pytest.approx(result["region"]["area_km2"], rel=0.02)
    shares = sum(s["prob_share"] for s in result["subareas"])
    assert shares == pytest.approx(result["region"]["poc"], abs=0.01)


def test_overlap_is_reported_and_bounded(result):
    p = result["pattern"]
    assert 0.0 <= p["overlap_pct"] <= 100.0
    assert p["unique_swept_km2"] <= p["target_area_km2"] * 1.0001


def test_sector_search_overlaps_more_than_parallel():
    base = {"incident": SAMPLE, "pattern": {"sweep_width_km": "5", "spacing_km": "5"}}
    par = run_plan({**base, "pattern": {**base["pattern"], "type": "parallel"}})["pattern"]["overlap_pct"]
    sec = run_plan({**base, "pattern": {**base["pattern"], "type": "sector", "triangles": 6}})["pattern"]["overlap_pct"]
    assert sec > par      # sector legs all cross the datum, so overlap must be larger


_SAMPLES = sorted(glob.glob(os.path.join(os.path.dirname(__file__), "..", "data", "sample_incidents", "*.json")))


@pytest.mark.parametrize("path", _SAMPLES, ids=[os.path.basename(p) for p in _SAMPLES])
def test_every_sample_incident_runs(path):
    with open(path, encoding="utf-8") as f:
        res = run_plan(json.load(f))
    assert res["region"]["area_km2"] > 0
    assert res["pattern"]["length_km"] > 0
    assert 0 <= res["pattern"]["illustrative_pod"] <= 1


def test_glide_cap_sample_is_actually_capped():
    p = os.path.join(os.path.dirname(__file__), "..", "data", "sample_incidents", "demo02_engine_failure.json")
    with open(p, encoding="utf-8") as f:
        res = run_plan(json.load(f))
    assert res["movement"]["t_eff_h"] < 0.5 and any("glide" in n.lower() for n in res["movement"]["notes"])


def test_endurance_sample_is_actually_capped():
    p = os.path.join(os.path.dirname(__file__), "..", "data", "sample_incidents", "demo04_endurance_limited.json")
    with open(p, encoding="utf-8") as f:
        res = run_plan(json.load(f))
    assert res["movement"]["t_eff_h"] == pytest.approx(2.0)
