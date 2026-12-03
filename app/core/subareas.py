"""Divide a search region into sub-areas.

Three layouts (all keep every cell convex when the region is convex, which the search patterns rely on):

* ``north``      rows x cols over the bounding box, north-up (the original layout).
* ``aligned``    the same grid rotated to the region's principal (major) axis, so rows run across it and
                 columns along it; cells follow the ellipse instead of leaving slivers at the corners.
* ``equal_prob`` aligned, but the cuts are placed at quantiles of the simulated tracks so every cell holds
                 about the same probability share (best for allocating assets by likelihood).

IDs: letter = row (A is the northern end), number = column (1 is the left-most column when looking along the axis).
"""
import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import box
from .geodesy import geodesic_area_km2

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
LAYOUTS = ("north", "aligned", "equal_prob")
MIN_CELL_M2 = 1.0


def principal_bearing(cov):
    """Bearing (deg true, 0-360) of the major axis of `cov`, signed to point northward (so row A stays at the north end)."""
    vals, vecs = np.linalg.eigh(cov)
    major = vecs[:, int(np.argmax(vals))]
    b = float(np.degrees(np.arctan2(major[0], major[1])) % 360.0)
    return (b + 180.0) % 360.0 if 90.0 < b < 270.0 else b


def _clean(g):
    if g.is_empty:
        return None
    if g.geom_type != "Polygon":
        parts = [x for x in getattr(g, "geoms", []) if x.geom_type == "Polygon"]
        if not parts:
            return None
        g = max(parts, key=lambda x: x.area)
    return g if g.area >= MIN_CELL_M2 else None


def _edges(values, n, lo, hi):
    """n+1 strictly increasing cut positions: quantiles of `values`, falling back to equal spacing."""
    if len(values) >= 20 * n:
        e = np.quantile(values, np.linspace(0.0, 1.0, n + 1))
        e[0], e[-1] = lo, hi
        if np.all(np.diff(e) > 1e-6 * max(hi - lo, 1.0)):
            return e
    return np.linspace(lo, hi, n + 1)


def grid_subareas(region, rows, cols, frame, samples=None, layout="north", bearing_deg=0.0):
    if not (1 <= rows <= 12 and 1 <= cols <= 12):
        raise ValueError("Rows and columns must each be between 1 and 12.")
    if layout not in LAYOUTS:
        raise ValueError(f"Sub-area layout must be one of {', '.join(LAYOUTS)}.")
    rot = 0.0 if layout == "north" else float(bearing_deg)
    # rotating by +bearing (counter-clockwise, math convention) maps the track direction onto +y ("up")
    reg_r = affinity.rotate(region, rot, origin=(0, 0)) if rot else region
    pts_r = None
    if samples is not None and len(samples):
        c, s_ = np.cos(np.radians(rot)), np.sin(np.radians(rot))
        pts_r = np.column_stack([samples[:, 0] * c - samples[:, 1] * s_, samples[:, 0] * s_ + samples[:, 1] * c])
    minx, miny, maxx, maxy = reg_r.bounds

    # ---- cell rectangles in the (rotated) frame, listed row by row (row 0 = top) ----
    cells = []
    if layout == "equal_prob" and pts_r is not None:
        inside = pts_r[shapely.contains_xy(reg_r, pts_r[:, 0], pts_r[:, 1])]
        ye = _edges(inside[:, 1], rows, miny, maxy)
        for i in range(rows):
            top, bot = ye[rows - i], ye[rows - i - 1]
            band = inside[(inside[:, 1] >= bot) & (inside[:, 1] <= top)]
            xe = _edges(band[:, 0], cols, minx, maxx)
            cells += [(i, j, box(xe[j], bot, xe[j + 1], top)) for j in range(cols)]
    else:
        dx, dy = (maxx - minx) / cols, (maxy - miny) / rows
        cells = [(i, j, box(minx + j * dx, maxy - (i + 1) * dy, minx + (j + 1) * dx, maxy - i * dy))
                 for i in range(rows) for j in range(cols)]

    out = []
    for i, j, cell in cells:
        g = _clean(cell.intersection(reg_r))
        if g is None:
            continue
        if rot:
            g = affinity.rotate(g, -rot, origin=(0, 0))
        share = float(shapely.contains_xy(g, samples[:, 0], samples[:, 1]).mean()) if samples is not None else None
        out.append({"id": f"{LETTERS[i]}{j + 1}", "geom": g, "area_km2": geodesic_area_km2(frame.geom_to_wgs(g)),
                    "prob_share": share})
    return out
