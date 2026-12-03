"""Gaussian uncertainty model, confidence regions and illustrative density grid.

Everything here describes the *model's* assumptions (inputs + documented defaults).
It is NOT an operationally validated probability distribution.
"""
import numpy as np
from scipy.ndimage import gaussian_filter
from shapely.geometry import MultiPoint, Point
from shapely import affinity

SIGMA_FLOOR_M = 500.0  # numerical floor so zero-uncertainty inputs do not give a degenerate region


def gaussian_fit(samples):
    mean = samples.mean(axis=0)
    cov = np.cov(samples.T) + np.eye(2) * SIGMA_FLOOR_M ** 2
    return mean, cov


def mahalanobis_sq(samples, mean, cov):
    d = samples - mean
    return np.einsum("ij,ij->i", d @ np.linalg.inv(cov), d)


def confidence_ellipse(mean, cov, p):
    """Ellipse containing probability p of a 2-D Gaussian: k = sqrt(-2 ln(1-p))."""
    k = np.sqrt(-2.0 * np.log(1.0 - p))
    vals, vecs = np.linalg.eigh(cov)
    order = np.argsort(vals)[::-1]
    vals, vecs = vals[order], vecs[:, order]
    a, b = k * np.sqrt(vals[0]), k * np.sqrt(vals[1])
    angle = np.degrees(np.arctan2(vecs[0, 0], vecs[1, 0])) % 180  # bearing of the major axis
    poly = Point(0, 0).buffer(1.0, quad_segs=48)
    poly = affinity.scale(poly, a, b)
    poly = affinity.rotate(poly, np.degrees(np.arctan2(vecs[1, 0], vecs[0, 0])), origin=(0, 0))
    poly = affinity.translate(poly, mean[0], mean[1])
    return poly, {"semi_major_m": float(a), "semi_minor_m": float(b), "major_axis_bearing_deg": float(angle)}


def hull_region(samples, mean, cov, p):
    m2 = mahalanobis_sq(samples, mean, cov)
    keep = samples[m2 <= np.quantile(m2, p)]
    hull = MultiPoint(keep).convex_hull
    if hull.geom_type != "Polygon":      # tracks collapsed onto a point/line (near-zero uncertainty)
        hull = hull.buffer(SIGMA_FLOOR_M, quad_segs=8)
    return hull


def along_cross_sigma(cov, track_deg):
    """1-sigma spread along and across the nominal ground track."""
    t = np.radians(track_deg)
    u = np.array([np.sin(t), np.cos(t)])
    v = np.array([np.cos(t), -np.sin(t)])
    return float(np.sqrt(u @ cov @ u)), float(np.sqrt(v @ cov @ v))


def probability_contours(samples, mean, cov, levels=(0.5, 0.9, 0.99)):
    return {lv: hull_region(samples, mean, cov, lv) for lv in levels}


def density_grid(samples, mean, cov, n=70, smooth=1.6):
    """Smoothed sample density: returns (xc, yc, prob) arrays; prob sums to 1 over cells."""
    half = 3.2 * np.sqrt(np.diag(cov)).max()
    lo = mean - half
    hi = mean + half
    h, xe, ye = np.histogram2d(samples[:, 0], samples[:, 1], bins=n, range=[[lo[0], hi[0]], [lo[1], hi[1]]])
    h = gaussian_filter(h, smooth)
    h = h / h.sum()
    xc, yc = (xe[:-1] + xe[1:]) / 2, (ye[:-1] + ye[1:]) / 2
    X, Y = np.meshgrid(xc, yc, indexing="ij")
    return X, Y, h
