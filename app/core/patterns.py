"""Search-pattern geometry in the local metre frame (x = east, y = north).

Simplified geometric constructions inspired by the standard IAMSAR patterns. They are
educational and are NOT validated operational procedures. Regions must be convex
(circle / ellipse / hull / grid cell), which guarantees legs and transitions stay inside.
"""
import numpy as np
from shapely import affinity
from shapely.geometry import LineString, MultiLineString, Point

MAX_LEGS = 1500

EXPLANATIONS = {
    "parallel": ("Parallel Track", "Straight legs parallel to a chosen bearing, evenly spaced. Generally used for large "
                 "areas, uncertain datum, or several assets working side by side; suits long/narrow shapes when legs run along the long axis."),
    "expanding": ("Expanding Square", "Square spiral outward from a datum. Generally used when the position is known "
                  "fairly well and the area is small and roughly square/circular; concentrates effort near the datum."),
    "sector": ("Sector Search", "Triangular radial legs repeatedly crossing the datum. Generally used for a small, "
               "well-defined datum area (e.g. a possible object at a known point); good for repeated looks at the centre."),
}


def _unit(bearing_deg):
    b = np.radians(bearing_deg)
    return np.array([np.sin(b), np.cos(b)])


def _segments(geom):
    if geom.is_empty:
        return []
    if geom.geom_type == "LineString":
        return [geom]
    if geom.geom_type == "MultiLineString":
        return list(geom.geoms)
    return [g for g in getattr(geom, "geoms", []) if g.geom_type == "LineString"]


def _result(name, legs, path, start, spacing=None, notes=None):
    length = sum(LineString(l).length for l in legs) if name != "parallel" else LineString(path).length
    return {"pattern": name, "legs": legs, "path": path, "start": start, "length_m": float(length),
            "spacing_m": spacing, "n_legs": len(legs), "notes": notes or []}


def parallel_track(region, spacing_m, bearing_deg, flip=False):
    theta = 90.0 - bearing_deg                      # math angle of the leg direction
    rot = affinity.rotate(region, -theta, origin=(0, 0))
    minx, miny, maxx, maxy = rot.bounds
    ys = np.arange(miny + spacing_m / 2.0, maxy, spacing_m)
    if len(ys) > MAX_LEGS:
        raise ValueError(f"Spacing too small: would need {len(ys)} legs (max {MAX_LEGS}).")
    if len(ys) == 0:                                # area narrower than the spacing: one central leg
        ys = np.array([(miny + maxy) / 2.0])
    if flip:
        ys = ys[::-1]
    legs = []
    for i, y in enumerate(ys):
        segs = sorted(_segments(LineString([(minx - 1, y), (maxx + 1, y)]).intersection(rot)),
                      key=lambda s: s.coords[0][0])
        pts = [c for s in segs for c in (s.coords[0], s.coords[-1])]
        if len(pts) < 2:
            continue
        a, b = pts[0], pts[-1]
        legs.append([a, b] if i % 2 == 0 else [b, a])
    path = [p for leg in legs for p in leg]
    rb = lambda pts: [tuple(affinity.rotate(Point(p), theta, origin=(0, 0)).coords[0]) for p in pts]
    legs = [rb(l) for l in legs]
    path = rb(path)
    return _result("parallel", legs, path, path[0], spacing_m,
                   ["Transition legs between tracks are included in the route length."])


def expanding_square(region, center, spacing_m, first_bearing=0.0):
    c = np.array(center, dtype=float)
    pt = Point(*c)
    if not region.contains(pt):
        raise ValueError("Datum is outside the region.")
    max_r = max(np.hypot(x - c[0], y - c[1]) for x, y in region.exterior.coords)
    pos, heading, legs, k = c.copy(), first_bearing, [], 0
    while True:
        k += 1
        length = spacing_m * int(np.ceil(k / 2.0))
        if length / 2.0 > max_r * 1.02 or k > MAX_LEGS:
            break
        end = pos + _unit(heading) * length
        for seg in _segments(LineString([tuple(pos), tuple(end)]).intersection(region)):
            legs.append(list(seg.coords))
        pos, heading = end, heading + 90.0          # turn 90 deg right each leg
    path = [p for l in legs for p in l]
    return _result("expanding", legs, path, tuple(c), spacing_m,
                   ["Legs are clipped to the region boundary; the length excludes any repositioning between clipped pieces."])


def sector_search(region, center, radius_m=None, first_bearing=0.0, n_triangles=4, rotation_deg=30.0):
    c = np.array(center, dtype=float)
    r_max = region.exterior.distance(Point(*c)) * 0.999
    if r_max <= 0:
        raise ValueError("Datum is outside the region.")
    R = min(radius_m, r_max) if radius_m else r_max
    legs = []
    for t in range(int(n_triangles)):
        b0 = first_bearing + t * rotation_deg
        p0 = c
        p1 = p0 + _unit(b0) * R
        p2 = p1 + _unit(b0 + 120.0) * R
        legs += [[tuple(p0), tuple(p1)], [tuple(p1), tuple(p2)], [tuple(p2), tuple(p0)]]
    path = [p for l in legs for p in l]
    notes = [f"Sector radius {R/1000:.2f} km (limited to the largest circle inside the region)."]
    return _result("sector", legs, path, tuple(c), None, notes) | {"radius_m": float(R)}


def to_multiline(legs):
    return MultiLineString([l for l in legs if len(l) >= 2])
