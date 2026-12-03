"""Orchestrates one full planning run: movement -> region -> sub-areas -> pattern -> coverage."""
import math

import numpy as np
import shapely
from shapely.geometry import LineString, Point, mapping
from . import movement as M, uncertainty as U, area as A, coverage as C, patterns as P, subareas as S, datum as D, sensitivity as SN
from .geodesy import LocalFrame, inverse
from .units import m_to_km, m_to_nm, ms_to_kt
from .validation import validate_incident, FLIGHT_STATES


class PlanError(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(errors))
        self.errors = errors


def _f(v, default):
    """Parse an optional float; rejects NaN/inf so bad input becomes a readable 400, never a 500."""
    try:
        x = float(v) if v not in (None, "") else default
    except (TypeError, ValueError):
        raise PlanError([f"'{v}' is not a number."])
    if x is not None and not math.isfinite(x):
        raise PlanError([f"'{v}' is not a finite number."])
    return x


def _i(v, default, lo, hi, label):
    """Parse an optional integer within [lo, hi]."""
    x = _f(v, default)
    if not lo <= x <= hi:
        raise PlanError([f"{label} must be between {lo} and {hi} (got {x:g})."])
    return int(x)


def _feat(geom_wgs, **props):  # geometry arrives already in lon/lat
    return {"type": "Feature", "properties": props, "geometry": mapping(geom_wgs)}


def run_plan(payload):
    inc, errs = validate_incident(payload.get("incident", {}))
    if errs:
        raise PlanError(errs)
    rcfg, pcfg = payload.get("region", {}), payload.get("pattern", {})
    ccfg, scfg = payload.get("coverage", {}), payload.get("subareas", {})
    shape = rcfg.get("shape", "ellipse")
    conf = _f(rcfg.get("confidence"), 0.95)
    margin_m = _f(rcfg.get("margin_km"), 0.0) * 1000.0
    seed = _i(payload.get("seed"), 42, 0, 2**31 - 1, "Seed")
    if shape not in A.SHAPES:
        raise PlanError(["Region shape must be circle, ellipse or polygon."])
    if not 0.5 <= conf <= 0.999:
        raise PlanError(["Confidence level must be between 0.50 and 0.999."])
    if margin_m < 0:
        raise PlanError(["Safety margin cannot be negative."])

    frame = LocalFrame(inc["lat"], inc["lon"])
    nom = M.nominal_estimate(inc)
    est_xy = (nom["dx"], nom["dy"])
    est_lat, est_lon = frame.to_latlon(*est_xy)
    samples = M.simulate(inc, nom, seed=seed)
    region, rinfo, (mean, cov) = A.build_region(samples, est_xy, conf, shape, margin_m)
    total_km2 = A.region_area_km2(region, frame)
    s_along, s_cross = U.along_cross_sigma(cov, nom["track_deg"])

    # ---------- sub-areas ----------
    rows, cols = _i(scfg.get("rows"), 3, 1, 12, "Sub-area rows"), _i(scfg.get("cols"), 3, 1, 12, "Sub-area columns")
    layout = scfg.get("layout") or "equal_prob"
    axis_bearing = S.principal_bearing(cov)
    try:
        subs = S.grid_subareas(region, rows, cols, frame, samples, layout=layout, bearing_deg=axis_bearing)
    except ValueError as e:
        raise PlanError([str(e)])
    poc = float(np.mean(shapely.contains_xy(region, samples[:, 0], samples[:, 1])))

    # ---------- pattern ----------
    ptype = pcfg.get("type", "parallel")
    W = _f(pcfg.get("sweep_width_km"), 1.0) * 1000.0
    Sp = _f(pcfg.get("spacing_km"), 0) * 1000.0 or W
    bearing = _f(pcfg.get("bearing"), inc["heading"]) % 360.0
    target = pcfg.get("target", "all")
    if W <= 0 or Sp <= 0:
        raise PlanError(["Sweep width and track spacing must be positive."])
    preg, center = region, Point(*est_xy)
    if target != "all":
        match = [s for s in subs if s["id"] == target]
        if not match:
            raise PlanError([f"Unknown sub-area '{target}'."])
        preg = match[0]["geom"]
        center = preg.centroid
    if not preg.contains(center):
        center = preg.representative_point()
    cxy = (center.x, center.y)
    try:
        if ptype == "parallel":
            route = P.parallel_track(preg, Sp, bearing, bool(pcfg.get("flip")))
        elif ptype == "expanding":
            route = P.expanding_square(preg, cxy, Sp, bearing)
        elif ptype == "sector":
            rad = _f(pcfg.get("sector_radius_km"), 0) * 1000.0 or None
            route = P.sector_search(preg, cxy, rad, bearing, _i(pcfg.get("triangles"), 4, 1, 36, "Number of sector triangles"),
                                    _f(pcfg.get("rotation"), 30.0))
        else:
            raise PlanError(["Pattern must be parallel, expanding or sector."])
    except ValueError as e:
        raise PlanError([str(e)])
    if route["n_legs"] > 150:
        route["notes"].append(f"{route['n_legs']} legs is very dense for this area; increase track spacing for a readable map and a realistic plan.")
    pa_km2 = A.region_area_km2(preg, frame)
    swept_km2 = route["length_m"] * W / 1e6                    # search EFFORT = length x W (counts overlap)
    c_factor = swept_km2 / pa_km2 if pa_km2 else 0.0           # coverage factor C = effort / area
    unique_frac = C.unique_swept_area_fraction(route["legs"], preg, W)   # corridor union, overlap removed
    geo_cov_pct = unique_frac * 100.0                          # true geometric coverage of the region
    unique_km2 = unique_frac * pa_km2
    overlap_pct = max(swept_km2 - unique_km2, 0.0) / swept_km2 * 100.0 if swept_km2 else 0.0
    pod = C.illustrative_pod(c_factor)
    desired_pct = _f(ccfg.get("desired_pct"), 75.0)
    if not 1.0 <= desired_pct <= 100.0:
        raise PlanError(["Desired coverage must be between 1 and 100 %."])
    already_km2 = _f(ccfg.get("already_km2"), 0.0)
    if already_km2 < 0:
        raise PlanError(["Already-covered area cannot be negative."])
    covr = C.coverage_summary(total_km2, desired_pct, already_km2)
    # Reconcile coverage with the pattern: how long a route would the target need?
    need_len_km = covr["remaining_km2"] / (W / 1000.0) if W else None

    # ---------- GeoJSON ----------
    lat_lon = lambda pts: [frame.to_latlon(x, y)[::-1] for x, y in pts]  # (lon,lat)
    seg = lambda g: frame.geom_to_wgs(shapely.segmentize(g, 15000.0))   # follow true edges on the map
    feats = [
        _feat(Point(inc["lon"], inc["lat"]), kind="lkp", name="Last Known Position"),
        _feat(Point(est_lon, est_lat), kind="estimate", name="Estimated position (dead reckoning)"),
        _feat(frame.geom_to_wgs(LineString([(0, 0), est_xy])), kind="track", name="Estimated track"),
        _feat(seg(region), kind="search_area", area_km2=round(total_km2, 2)),
    ]
    contours = U.probability_contours(samples, mean, cov)
    for lv, g in contours.items():
        feats.append(_feat(seg(g), kind="contour", level=lv))
    for s in subs:
        feats.append(_feat(seg(s["geom"]), kind="subarea", id=s["id"],
                           area_km2=round(s["area_km2"], 2), prob_share=s["prob_share"]))
    def densify(leg, step=15000.0):          # add vertices so long legs follow the true line on the map
        out = [leg[0]]
        for (x1, y1), (x2, y2) in zip(leg[:-1], leg[1:]):
            k = max(int(np.hypot(x2 - x1, y2 - y1) // step), 1)
            out += [(x1 + (x2 - x1) * t / k, y1 + (y2 - y1) * t / k) for t in range(1, k + 1)]
        return out
    legs_wgs = [lat_lon(densify(l)) for l in route["legs"]]
    feats.append({"type": "Feature", "properties": {"kind": "route", "pattern": ptype,
                  "length_km": round(m_to_km(route["length_m"]), 2)},
                  "geometry": {"type": "MultiLineString", "coordinates": legs_wgs}})
    sx, sy = route["start"]
    slat, slon = frame.to_latlon(sx, sy)
    feats.append(_feat(Point(slon, slat), kind="start", name="Search start"))

    X, Y, H = U.density_grid(samples, mean, cov)
    keep = H > H.max() * 0.03
    lons, lats = frame._inv.transform(X[keep], Y[keep])
    heat = [[round(float(a), 5), round(float(b), 5), round(float(w / H.max()), 4)] for a, b, w in zip(lats, lons, H[keep])]

    wind_err_m = (M.WIND_SPEED_SIGMA * (inc["wind_ms"] or 0.0)) * nom["t_eff_s"]
    datum = D.datum_search_area(nom["distance_m"], inc["speed_sigma_pct"], inc["heading_sigma_deg"],
                                inc["pos_uncertainty_m"], wind_err_m)

    sens = SN.area_sensitivity(inc, conf, shape, margin_m, seed)
    top = sens["drivers"][0] if sens["drivers"] else None

    # ---------- transparent calculation log ----------
    log = [
        f"Ground speed = |TAS vector + wind vector| = {ms_to_kt(nom['gs_ms']):.1f} kt "
        f"(TAS {ms_to_kt(inc['speed_ms']):.1f} kt, heading {inc['heading']:.0f} deg); ground track {nom['track_deg']:.1f} deg.",
        f"Elapsed time {inc['elapsed_s']/3600:.2f} h; effective time used {nom['t_eff_s']/3600:.2f} h.",
        f"Distance = ground speed x effective time = {m_to_km(nom['distance_m']):.1f} km "
        f"({m_to_nm(nom['distance_m']):.1f} NM). Naive speed x elapsed time = {m_to_km(nom['naive_distance_m']):.1f} km.",
        f"Estimated position via geodesic on WGS84: {est_lat:.4f}, {est_lon:.4f}.",
        f"Monte-Carlo: 5000 tracks, 12 segments each; heading 1-sigma {inc['heading_sigma_deg']:g} deg, speed {inc['speed_sigma_pct']:g}%, "
        f"turns {inc['turn_sigma_deg']:g} deg/segment, LKP 95% radius {m_to_km(inc['pos_uncertainty_m']):.1f} km"
        + (f", wind error {M.WIND_SPEED_SIGMA*100:.0f}% / {M.WIND_DIR_SIGMA:.0f} deg." if inc["wind_ms"] else "."),
        f"Region = {int(conf*100) if conf*100==int(conf*100) else conf*100}% {shape}"
        + (f" + {margin_m/1000:.1f} km margin" if margin_m else "") + f"; ellipsoidal area = {total_km2:,.1f} km2.",
        f"Coverage % = searched / total x 100. Target = {covr['desired_pct']:g}% x {total_km2:,.1f} = {covr['target_km2']:,.1f} km2.",
        f"Route length {m_to_km(route['length_m']):,.1f} km x sweep width {W/1000:g} km = {swept_km2:,.1f} km2 swept "
        f"over a {pa_km2:,.1f} km2 region -> coverage factor {c_factor:.2f}; unique (non-overlapping) coverage "
        f"{geo_cov_pct:.1f}% ({overlap_pct:.1f}% of effort is overlap).",
        f"Deterministic cross-check (IAMSAR-style): E = {datum['total_probable_error_km']:.1f} km, "
        f"R = {datum['safety_factor']:g} x E = {datum['search_radius_km']:.1f} km, "
        f"square area (2R)^2 = {datum['square_area_km2']:,.0f} km2 (hand-check on a ~1-sigma basis, so smaller than the {int(conf*100)}% Monte-Carlo region by design; verify vs IAMSAR).",
        f"Sub-areas: {rows} x {cols} {'north-up' if layout == 'north' else 'aligned to the ' + format(axis_bearing, '.0f') + ' deg major axis'}"
        + (", cuts at probability quantiles" if layout == "equal_prob" else "") + f"; {len(subs)} cells.",
    ] + ([f"Sensitivity: scaling each assumption to 50% / 150% moves the area most for '{top['label']}' "
          f"({top['low_pct']:+.0f}% / {top['high_pct']:+.0f}%)."] if top else []) + nom["notes"]

    return {
        "incident": {k: inc[k] for k in ("incident_name", "aircraft_id", "notes", "lat", "lon", "heading", "flight_state", "units", "raw")},
        "flight_state_label": FLIGHT_STATES[inc["flight_state"]],
        "movement": {
            "ground_speed_kt": ms_to_kt(nom["gs_ms"]), "track_deg": nom["track_deg"],
            "distance_km": m_to_km(nom["distance_m"]), "naive_distance_km": m_to_km(nom["naive_distance_m"]),
            "t_eff_h": nom["t_eff_s"] / 3600.0, "est_lat": est_lat, "est_lon": est_lon,
            "glide_range_km": m_to_km(nom["glide_range_m"]) if nom["glide_range_m"] else None,
            "bearing_from_lkp": inverse(inc["lat"], inc["lon"], est_lat, est_lon)[0],
            "sigma_along_km": m_to_km(s_along), "sigma_cross_km": m_to_km(s_cross),
            "notes": nom["notes"],
        },
        "region": {"shape": shape, "confidence": conf, "margin_km": margin_m / 1000.0, "area_km2": total_km2,
                   "poc": poc, "info": rinfo},
        "subareas": [{"id": s["id"], "area_km2": s["area_km2"], "prob_share": s["prob_share"]} for s in subs],
        "subarea_layout": {"layout": layout, "axis_bearing_deg": axis_bearing,
                           "max_share": max((s["prob_share"] or 0.0) for s in subs) if subs else 0.0,
                           "min_share": min((s["prob_share"] or 0.0) for s in subs) if subs else 0.0},
        "sensitivity": sens,
        "pattern": {"type": ptype, "name": P.EXPLANATIONS[ptype][0], "explanation": P.EXPLANATIONS[ptype][1],
                    "target": target, "target_area_km2": pa_km2, "length_km": m_to_km(route["length_m"]),
                    "n_legs": route["n_legs"], "sweep_width_km": W / 1000.0, "spacing_km": Sp / 1000.0 if ptype != "sector" else None,
                    "bearing": bearing, "axis_bearing": axis_bearing, "swept_km2": swept_km2, "geo_coverage_pct": geo_cov_pct,
                    "coverage_factor": c_factor, "unique_swept_km2": unique_km2, "overlap_pct": overlap_pct,
                    "illustrative_pod": pod, "illustrative_pos": C.pos(poc, pod) if target == "all" else None,
                    "start": [slat, slon], "notes": route["notes"], "route_needed_km": need_len_km},
        "coverage": covr,
        "datum_check": datum,
        "calc_log": log,
        "geojson": {"type": "FeatureCollection", "features": feats},
        "heat": heat,
        "all_pattern_explanations": {k: v[1] for k, v in P.EXPLANATIONS.items()},
    }
