"""Geometry tests for patterns, sub-areas and coverage (pure shapely, no Flask)."""
import numpy as np
import pytest
from shapely.geometry import LineString, Point, box

from app.core import coverage, patterns, subareas
from app.core.geodesy import LocalFrame


REGION = Point(0, 0).buffer(50_000, quad_segs=32)       # 50 km radius disc


def test_parallel_track_stays_inside_and_spacing_is_respected():
    r = patterns.parallel_track(REGION, 5_000, 90.0)
    assert r["n_legs"] >= 15
    for leg in r["legs"]:
        assert LineString(leg).difference(REGION.buffer(1)).length < 1
    ys = sorted(round(l[0][1] / 100) * 100 for l in r["legs"])
    gaps = np.diff(ys)
    assert np.allclose(gaps, 5_000, atol=200)


def test_parallel_alternates_direction():
    r = patterns.parallel_track(REGION, 10_000, 90.0)
    dirs = [np.sign(l[-1][0] - l[0][0]) for l in r["legs"]]
    assert all(a != b for a, b in zip(dirs, dirs[1:]))


def test_parallel_too_dense_raises():
    with pytest.raises(ValueError, match="Spacing too small"):
        patterns.parallel_track(REGION, 10, 90.0)


def test_expanding_square_starts_at_datum_and_grows():
    r = patterns.expanding_square(REGION, (0, 0), 5_000, 0.0)
    assert r["start"] == (0.0, 0.0) and r["n_legs"] > 8
    lengths = [LineString(l).length for l in r["legs"][:6]]
    assert lengths[0] == pytest.approx(5_000) and lengths[2] == pytest.approx(10_000)


def test_expanding_square_datum_outside_raises():
    with pytest.raises(ValueError):
        patterns.expanding_square(REGION, (500_000, 0), 5_000, 0.0)


def test_sector_search_triangles_return_to_datum():
    r = patterns.sector_search(REGION, (0, 0), 20_000, 0.0, 3, 30.0)
    assert r["n_legs"] == 9 and r["radius_m"] == pytest.approx(20_000)
    for i in range(0, 9, 3):                      # every triangle closes on the datum
        assert r["legs"][i][0] == pytest.approx((0, 0)) and r["legs"][i + 2][-1] == pytest.approx((0, 0), abs=1e-6)


def test_sector_radius_limited_by_region():
    r = patterns.sector_search(REGION, (0, 0), 900_000, 0.0, 2, 30.0)
    assert r["radius_m"] < 50_000


def test_unique_swept_fraction_no_overlap_vs_overlap():
    sq = box(0, 0, 10_000, 10_000)
    leg = [(0, 5_000), (10_000, 5_000)]
    one = coverage.unique_swept_area_fraction([leg], sq, 2_000)
    assert one == pytest.approx(0.2, abs=0.01)
    twice = coverage.unique_swept_area_fraction([leg, leg], sq, 2_000)      # same strip twice: no extra coverage
    assert twice == pytest.approx(one, abs=1e-9)
    wide = coverage.unique_swept_area_fraction([leg], sq, 50_000)
    assert wide == pytest.approx(1.0, abs=1e-9)
    assert coverage.unique_swept_area_fraction([], sq, 2_000) == 0.0


def test_coverage_helpers():
    assert coverage.coverage_factor(2, 4) == 0.5
    assert coverage.spacing_for_coverage_factor(2, 0.5) == 4
    assert coverage.illustrative_pod(0) == 0
    assert coverage.illustrative_pod(1) == pytest.approx(0.6321, abs=1e-4)
    assert 0.99 < coverage.illustrative_pod(5) < 1
    assert coverage.pos(0.8, 0.5) == pytest.approx(0.4)
    s = coverage.coverage_summary(1000, 75, 5000)                           # already > total is clamped
    assert s["already_km2"] == 1000 and s["remaining_km2"] == 0


def test_grid_subareas_cover_region_and_have_unique_ids():
    f = LocalFrame(19, 73)
    subs = subareas.grid_subareas(REGION, 3, 4, f, None)
    ids = [s["id"] for s in subs]
    assert len(ids) == len(set(ids)) and ids[0] == "A1"
    assert sum(s["geom"].area for s in subs) == pytest.approx(REGION.area, rel=0.01)


@pytest.mark.parametrize("rows,cols", [(0, 3), (3, 13), (-1, 2)])
def test_grid_bounds(rows, cols):
    with pytest.raises(ValueError):
        subareas.grid_subareas(REGION, rows, cols, LocalFrame(19, 73), None)
