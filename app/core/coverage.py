"""Coverage maths. Geometric coverage and probability of detection are DIFFERENT things."""
import math


def coverage_summary(total_km2, desired_pct, already_km2=0.0):
    """Coverage % = searched / total x 100."""
    target = total_km2 * desired_pct / 100.0
    already = min(max(already_km2, 0.0), total_km2)
    return {
        "total_km2": total_km2,
        "desired_pct": desired_pct,
        "target_km2": target,
        "already_km2": already,
        "already_pct": 100.0 * already / total_km2 if total_km2 else 0.0,
        "remaining_km2": max(target - already, 0.0),
        "unsearched_total_km2": total_km2 - already,
    }


def coverage_factor(sweep_width_m, track_spacing_m):
    """IAMSAR concept: C = W / S."""
    return sweep_width_m / track_spacing_m


def spacing_for_coverage_factor(sweep_width_m, c):
    return sweep_width_m / c


def illustrative_pod(c):
    """POD ~ 1 - exp(-C): a commonly used exponential-detection *approximation*.

    Illustrative only. Verify the POD/coverage-factor relationship against IAMSAR Vol. II
    before any operational use. Sweep width itself must come from the user/IAMSAR tables.
    """
    return 1.0 - math.exp(-max(c, 0.0))


def pos(poc, pod):
    """Probability of success = containment x detection."""
    return poc * pod


def unique_swept_area_fraction(legs, region, sweep_width_m):
    """Fraction of `region` (local-metre shapely polygon) actually inside the swept corridor.

    Unlike route_length x W this does NOT double-count overlap (e.g. near the datum of a sector
    search) and ignores swept strips that fall outside the region. Returns a value in [0, 1].
    """
    import shapely
    from shapely.geometry import LineString
    strips = [LineString(leg).buffer(sweep_width_m / 2.0, cap_style="flat", quad_segs=2)
              for leg in legs if len(leg) >= 2]
    if not strips or region.area <= 0:
        return 0.0
    swept = shapely.union_all(strips).intersection(region)
    return float(min(swept.area / region.area, 1.0))
