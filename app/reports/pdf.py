"""PDF search-plan report (ReportLab) with a schematic map drawn server-side (Matplotlib).

The map is schematic (no OSM tiles) so it renders reliably without internet access.
"""
import io
from datetime import datetime, timezone
from xml.sax.saxutils import escape
import numpy as np
from matplotlib.figure import Figure
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..core.bayes import update_posterior

NAVY = colors.HexColor("#0b2447")
LIMITS = [
    "Educational / demonstration prototype. It is not an operational rescue decision-making system and is not validated against IAMSAR Vol. II (ICAO Doc 9731).",
    "The probability model is an illustrative Monte-Carlo Gaussian-style model driven by user inputs and documented default uncertainties; it is not an operationally validated probability distribution.",
    "Geometric area coverage is not probability of detection (POD). POD shown is an exponential approximation of coverage factor and must be verified against IAMSAR before use.",
    "Sweep width is a user input; consult IAMSAR tables for the actual aircraft, target and conditions.",
    "Wind is assumed constant; real winds vary with altitude and time. Terrain and airspace constraints are not modelled.",
    "Expanding-square and sector patterns are simplified geometric constructions; legs are clipped to the region.",
]


def _map_png(plan, w=7.2, h=5.4):
    feats = plan["geojson"]["features"]
    fig = Figure(figsize=(w, h), dpi=150)       # Figure API (not pyplot): no global state, safe under threaded gunicorn
    ax = fig.subplots()
    lat0 = plan["incident"]["lat"]
    ax.set_aspect(1.0 / np.cos(np.radians(lat0)))

    def rings(g):
        if g["type"] == "Polygon":
            return [g["coordinates"][0]]
        return [p[0] for p in g["coordinates"]]

    for f in feats:
        k, g = f["properties"]["kind"], f["geometry"]
        if k == "search_area":
            for r in rings(g):
                xs, ys = zip(*r)
                ax.fill(xs, ys, color="#2d6cdf", alpha=0.12)
                ax.plot(xs, ys, color="#2d6cdf", lw=1.6)
        elif k == "contour":
            for r in rings(g):
                xs, ys = zip(*r)
                ax.plot(xs, ys, color="#7a5cff", lw=0.8, ls="--")
        elif k == "subarea":
            for r in rings(g):
                xs, ys = zip(*r)
                ax.plot(xs, ys, color="#556", lw=0.5)
            cx = np.mean([p[0] for p in g["coordinates"][0]])
            cy = np.mean([p[1] for p in g["coordinates"][0]])
            ax.text(cx, cy, f["properties"]["id"], fontsize=6, ha="center", va="center", color="#334")
        elif k == "route":
            for leg in g["coordinates"]:
                xs, ys = zip(*leg)
                ax.plot(xs, ys, color="#f08a00", lw=0.9)
        elif k == "track":
            xs, ys = zip(*g["coordinates"])
            ax.plot(xs, ys, color="#c0392b", lw=1.2, ls=":")
    for f in feats:
        k, g = f["properties"]["kind"], f["geometry"]
        if k == "lkp":
            ax.plot(*g["coordinates"], "o", color="#0b8a3e", ms=8, label="Last Known Position")
        elif k == "estimate":
            ax.plot(*g["coordinates"], "X", color="#c0392b", ms=9, label="Estimated position")
        elif k == "start":
            ax.plot(*g["coordinates"], "^", color="#f08a00", ms=7, label="Search start")
    ax.set_xlabel("Longitude (deg)"); ax.set_ylabel("Latitude (deg)")
    ax.grid(alpha=0.3); ax.legend(fontsize=7, loc="best")
    buf = io.BytesIO()
    fig.tight_layout(); fig.savefig(buf, format="png")
    buf.seek(0)
    return buf


def _tbl(rows, widths, header=True):
    t = Table(rows, colWidths=widths, hAlign="LEFT")
    st = [("FONTSIZE", (0, 0), (-1, -1), 8.5), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#bcc6d6")),
          ("VALIGN", (0, 0), (-1, -1), "TOP"), ("ROWBACKGROUNDS", (0, 1 if header else 0), (-1, -1), [colors.white, colors.HexColor("#f3f6fb")])]
    if header:
        st += [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    t.setStyle(TableStyle(st))
    return t


def build_pdf(plan, subarea_state=None):
    subarea_state = subarea_state or {}
    inc, mv, rg, pt, cv = plan["incident"], plan["movement"], plan["region"], plan["pattern"], plan["coverage"]
    ss = getSampleStyleSheet()
    H = ParagraphStyle("H", parent=ss["Heading2"], textColor=NAVY, spaceBefore=10, spaceAfter=4)
    B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=8.5, leading=11)
    P = lambda s, st=B: Paragraph(escape(str(s)), st)
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                            title="SAR Search Plan", author="SAR Planner prototype")
    u = inc["units"]
    story = [Paragraph("Search and Rescue - Search Plan Report", ParagraphStyle("T", parent=ss["Title"], textColor=NAVY, fontSize=18)),
             P(f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC | DEMONSTRATION PROTOTYPE - not for operational use")]
    story += [Paragraph("1. Incident information", H), _tbl([
        ["Incident", P(inc["incident_name"])], ["Aircraft", P(inc["aircraft_id"] or "-")],
        ["Flight state", P(plan["flight_state_label"])], ["Notes", P(inc["notes"] or "-")]], [38 * mm, 140 * mm], header=False)]
    r = inc["raw"]
    story += [Paragraph("2. Aircraft input parameters", H), _tbl([
        ["LKP", f"{inc['lat']:.5f}, {inc['lon']:.5f}"], ["Speed (TAS)", f"{r['speed']} {u['speed']}"],
        ["Heading", f"{inc['heading']:.0f} deg true"], ["Elapsed time", f"{r['elapsed']} {u['time']}"],
        ["Altitude", f"{r['altitude'] or '-'} {u['alt'] if r['altitude'] else ''}"],
        ["Wind", f"{r['wind_speed']} {u['speed']}" if r["wind_speed"] else "none given"],
        ["LKP uncertainty (95% radius)", f"{r['pos_uncertainty'] or 0} {u['dist']}"]], [55 * mm, 123 * mm], header=False)]
    story += [Paragraph("3. Estimated position and search area", H), _tbl([
        ["Ground speed / track", f"{mv['ground_speed_kt']:.1f} kt / {mv['track_deg']:.1f} deg"],
        ["Distance travelled (effective)", f"{mv['distance_km']:.1f} km ({mv['t_eff_h']:.2f} h)"],
        ["Estimated position", f"{mv['est_lat']:.4f}, {mv['est_lon']:.4f}"],
        ["Spread along / across track (1-sigma)", f"{mv['sigma_along_km']:.1f} km / {mv['sigma_cross_km']:.1f} km"],
        ["Search region", f"{int(rg['confidence']*100)}% {rg['shape']} (+{rg['margin_km']:g} km margin)"],
        ["Total search area", f"{rg['area_km2']:,.1f} km2"],
        ["Model containment of simulated tracks", f"{rg['poc']*100:.1f}% (illustrative)"]], [70 * mm, 108 * mm], header=False)]
    dc = plan["datum_check"]
    story += [Paragraph("3b. Deterministic cross-check (IAMSAR-style, assumption-based)", H), _tbl([
        ["Total probable error E", f"{dc['total_probable_error_km']:.1f} km"],
        [f"Search radius R = {dc['safety_factor']:g} x E", f"{dc['search_radius_km']:.1f} km"],
        ["Circle area / square area (2R)^2", f"{dc['circle_area_km2']:,.0f} km2 / {dc['square_area_km2']:,.0f} km2"],
        ["Monte-Carlo region (confidence region, for comparison)", f"{rg['area_km2']:,.0f} km2"]], [70 * mm, 108 * mm], header=False)]
    sn = plan["sensitivity"]
    srows = [["Assumption (scaled)", "Area at x0.5", "Area at x1.5", "Swing"]] + [
        [d["label"], f"{d['low_km2']:,.0f} km2 ({d['low_pct']:+.0f}%)", f"{d['high_km2']:,.0f} km2 ({d['high_pct']:+.0f}%)",
         f"{d['swing_pct']:.0f}%"] for d in sn["drivers"]]
    story += [Paragraph("3c. Sensitivity of the search area to the assumptions", H),
              P(f"One assumption is changed at a time (same {sn['n_samples']:,} simulated tracks); base area {sn['base_km2']:,.0f} km2."),
              _tbl(srows, [62 * mm, 40 * mm, 40 * mm, 20 * mm])]
    story += [Paragraph("4. Coverage requirements", H), _tbl([
        ["Desired coverage", f"{cv['desired_pct']:g}%"], ["Target area to search", f"{cv['target_km2']:,.1f} km2"],
        ["Already covered", f"{cv['already_km2']:,.1f} km2"], ["Remaining", f"{cv['remaining_km2']:,.1f} km2"]],
        [70 * mm, 108 * mm], header=False)]
    story += [Paragraph("5. Selected search pattern", H), _tbl([
        ["Pattern", f"{pt['name']} (target: {pt['target']})"], ["Route length", f"{pt['length_km']:,.1f} km in {pt['n_legs']} legs"],
        ["Sweep width / spacing", f"{pt['sweep_width_km']:g} km / {pt['spacing_km'] if pt['spacing_km'] else 'n/a'} km"],
        ["Search effort (length x W)", f"{pt['swept_km2']:,.1f} km2"],
        ["Unique geometric coverage", f"{pt['unique_swept_km2']:,.1f} km2 = {pt['geo_coverage_pct']:.1f}% of region ({pt['overlap_pct']:.1f}% of effort overlaps)"],
        ["Coverage factor (swept/area)", f"{pt['coverage_factor']:.2f}"],
        ["Illustrative POD (1-exp(-C))", f"{pt['illustrative_pod']*100:.1f}% - approximation, verify vs IAMSAR"]], [70 * mm, 108 * mm], header=False),
        Spacer(1, 3), P(pt["explanation"])]
    # Bayesian update: only possible when at least one searched cell has a POD recorded.
    pods = {k: v["pod"] for k, v in subarea_state.items() if v.get("searched") and "pod" in v}
    upd = None
    if pods:
        try:
            upd = update_posterior({x["id"]: x["prob_share"] or 0.0 for x in plan["subareas"]}, pods,
                                   {x["id"]: x["area_km2"] for x in plan["subareas"]}, rg["poc"])
        except ValueError:
            upd = None                     # e.g. every cell has POD 100 %; fall back to the plain table
    cell = {c["id"]: c for c in upd["cells"]} if upd else {}
    head = ["ID", "Area km2", "Illustr. prob. share", "Asset", "Status"] + (["POD", "Updated share", "Next"] if upd else [])
    rows = [head]
    for x in plan["subareas"]:
        st = subarea_state.get(x["id"], {})
        row = [x["id"], f"{x['area_km2']:,.1f}", f"{(x['prob_share'] or 0)*100:.1f}%", P(st.get("asset") or "-"),
               "Searched" if st.get("searched") else "Pending"]
        if upd:
            c = cell[x["id"]]
            row += [f"{c['pod']*100:.0f}%" if c["searched"] else "-", f"{c['posterior']*100:.1f}%",
                    f"#{c['rank']}" if c["rank"] <= 3 else ""]
        rows.append(row)
    ly = plan["subarea_layout"]
    names = {"equal_prob": "equal-probability cells", "aligned": f"grid aligned to the {ly['axis_bearing_deg']:.0f} deg major axis",
             "north": "north-up grid"}
    story += [Paragraph("6. Search sub-areas", H),
              P(f"Layout: {names.get(ly['layout'], ly['layout'])}; probability share per cell {ly['min_share']*100:.1f}% to {ly['max_share']*100:.1f}%."),
              _tbl(rows, [14 * mm, 24 * mm, 28 * mm, 44 * mm, 22 * mm, 16 * mm, 20 * mm, 10 * mm] if upd else [18 * mm, 30 * mm, 40 * mm, 60 * mm, 30 * mm])]
    if upd:
        top = ", ".join(upd["ranking"][:3])
        story += [Spacer(1, 3), P(
            f"Bayesian update after unsuccessful searches: assumed POD for {upd['n_searched']} searched cell(s); probability of success so far "
            f"{upd['pos_conditional']*100:.1f}% of the search-area probability ({upd['pos_overall']*100:.1f}% overall, scaled by POC "
            f"{rg['poc']*100:.1f}%). Updated share = prior x (1 - POD) / P(not found). Highest remaining probability per km2: {top}. "
            f"PODs are user assumptions, not validated against IAMSAR.")]
    story += [Paragraph("7. Map (schematic)", H), Image(_map_png(plan), width=175 * mm, height=131 * mm)]
    story += [Paragraph("8. Calculation log", H)] + [P("- " + s) for s in plan["calc_log"]]
    story += [Paragraph("9. Assumptions and limitations", H)] + [P("- " + s) for s in LIMITS]
    doc.build(story)
    return out.getvalue()
