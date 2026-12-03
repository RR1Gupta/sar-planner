"""Render README figures straight from the engine (no browser needed):  python scripts/make_figures.py

These are engine renders, NOT screenshots of the web UI. Real UI screenshots / the demo GIF go next to them
(see docs/screenshots/README.md).
"""
import os
import sys

import numpy as np
from matplotlib.figure import Figure

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.core.engine import run_plan  # noqa: E402
from app.routes import SAMPLE  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "screenshots")
BG, FG, CYAN, AMBER, RED, GREEN, VIOLET = "#0e1b30", "#dce7f6", "#3fd0e0", "#ffb020", "#ff5d5d", "#43d17c", "#9b8cff"


def _rings(g):
    return [g["coordinates"][0]] if g["type"] == "Polygon" else [p[0] for p in g["coordinates"]]


def _style(ax):
    ax.set_facecolor("#0a1626")
    ax.tick_params(colors="#8da2c0", labelsize=7)
    for s in ax.spines.values():
        s.set_color("#223756")


def _draw(ax, plan, title, show_route=False):
    ax.set_aspect(1.0 / np.cos(np.radians(plan["incident"]["lat"])))
    for f in plan["geojson"]["features"]:
        k, g, p = f["properties"]["kind"], f["geometry"], f["properties"]
        if k == "search_area":
            for r in _rings(g):
                xs, ys = zip(*r); ax.fill(xs, ys, color=CYAN, alpha=0.08); ax.plot(xs, ys, color=CYAN, lw=1.6)
        elif k == "contour":
            for r in _rings(g):
                xs, ys = zip(*r); ax.plot(xs, ys, color=VIOLET, lw=0.8, ls="--")
        elif k == "subarea":
            for r in _rings(g):
                xs, ys = zip(*r); ax.plot(xs, ys, color="#6f84a3", lw=0.8)
            ring = g["coordinates"][0] if g["type"] == "Polygon" else g["coordinates"][0][0]
            cx, cy = np.mean([q[0] for q in ring]), np.mean([q[1] for q in ring])
            ax.text(cx, cy, f"{p['id']}\n{p['prob_share'] * 100:.1f}%", color=FG, fontsize=6.5, ha="center", va="center")
        elif k == "route" and show_route:
            for leg in g["coordinates"]:
                xs, ys = zip(*leg); ax.plot(xs, ys, color=AMBER, lw=0.9)
        elif k == "track":
            xs, ys = zip(*g["coordinates"]); ax.plot(xs, ys, color=RED, lw=1.2, ls=":")
        elif k == "lkp":
            ax.plot(*g["coordinates"], "o", color=GREEN, ms=7, mec="white")
        elif k == "estimate":
            ax.plot(*g["coordinates"], "o", color=RED, ms=7, mec="white")
    ax.set_title(title, color=FG, fontsize=9)
    _style(ax)


def layouts():
    fig = Figure(figsize=(13, 4.8), dpi=140, facecolor=BG)
    axes = fig.subplots(1, 3)
    for ax, (lay, name) in zip(axes, [("north", "North-up grid (before)"), ("aligned", "Aligned to ellipse axis"),
                                      ("equal_prob", "Equal-probability cells (default)")]):
        plan = run_plan({"incident": SAMPLE, "subareas": {"layout": lay}})
        sl = plan["subarea_layout"]
        _draw(ax, plan, f"{name}\nshare per cell: {sl['min_share'] * 100:.1f}% to {sl['max_share'] * 100:.1f}%")
    fig.suptitle("Sub-area layouts on the synthetic demo incident (3 x 3)", color=FG, fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "subarea_layouts.png"), facecolor=BG)


def overview():
    plan = run_plan({"incident": SAMPLE, "pattern": {"type": "parallel", "sweep_width_km": "2", "spacing_km": "10"}})
    fig = Figure(figsize=(8, 6), dpi=140, facecolor=BG)
    ax = fig.subplots()
    _draw(ax, plan, f"Demo incident: {plan['region']['area_km2']:,.0f} km2 search area, 95% ellipse, 50/90/99% contours, parallel track", True)
    ax.set_xlabel("Longitude", color="#8da2c0", fontsize=8); ax.set_ylabel("Latitude", color="#8da2c0", fontsize=8)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "overview.png"), facecolor=BG)


def sensitivity():
    plan = run_plan({"incident": SAMPLE})
    rows = plan["sensitivity"]["drivers"][::-1]
    fig = Figure(figsize=(8, 3.6), dpi=140, facecolor=BG)
    ax = fig.subplots()
    y = np.arange(len(rows))
    ax.barh(y + 0.18, [r["low_pct"] for r in rows], 0.34, color=CYAN, label="x0.5")
    ax.barh(y - 0.18, [r["high_pct"] for r in rows], 0.34, color=AMBER, label="x1.5")
    ax.set_yticks(y); ax.set_yticklabels([r["label"] for r in rows], color=FG, fontsize=8)
    ax.axvline(0, color="#8da2c0", lw=0.8)
    ax.set_xlabel("Change in 95% search area (%)", color="#8da2c0", fontsize=8)
    ax.set_title(f"Which assumptions matter? Base area {plan['sensitivity']['base_km2']:,.0f} km2", color=FG, fontsize=9)
    ax.legend(facecolor=BG, labelcolor=FG, fontsize=7, edgecolor="#223756")
    _style(ax); fig.tight_layout(); fig.savefig(os.path.join(OUT, "sensitivity.png"), facecolor=BG)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    layouts(); overview(); sensitivity()
    print("wrote", sorted(os.listdir(OUT)))
