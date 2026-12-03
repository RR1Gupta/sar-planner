"""Search-area construction and area calculation."""
import numpy as np
from shapely.geometry import Point
from . import uncertainty as U
from .geodesy import geodesic_area_km2

SHAPES = ("circle", "ellipse", "polygon")


def build_region(samples, nominal_xy, p, shape, margin_m=0.0):
    """Return (region polygon in local metres, params dict, (mean, cov))."""
    mean, cov = U.gaussian_fit(samples)
    info = {}
    if shape == "circle":
        d = np.hypot(samples[:, 0] - nominal_xy[0], samples[:, 1] - nominal_xy[1])
        r = max(float(np.quantile(d, p)), U.SIGMA_FLOOR_M)
        poly = Point(*nominal_xy).buffer(r, quad_segs=48)
        info = {"radius_m": r}
    elif shape == "ellipse":
        poly, info = U.confidence_ellipse(mean, cov, p)
    elif shape == "polygon":
        poly = U.hull_region(samples, mean, cov, p)
    else:
        raise ValueError(f"shape must be one of {SHAPES}")
    if margin_m > 0:
        poly = poly.buffer(margin_m, quad_segs=24)
    return poly, info, (mean, cov)


def region_area_km2(region_local, frame):
    return geodesic_area_km2(frame.geom_to_wgs(region_local))
