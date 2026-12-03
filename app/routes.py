import io
import logging
import os

from flask import Blueprint, current_app, jsonify, render_template, request, send_file
from werkzeug.exceptions import HTTPException

from . import db
from .core import bayes
from .core.engine import PlanError, run_plan
from .core.validation import FLIGHT_STATES
from .ratelimit import limited
from .reports.pdf import build_pdf

bp = Blueprint("main", __name__)
log = logging.getLogger(__name__)
VERSION = "1.3.0"

SAMPLE = {  # synthetic demonstration incident (not real data)
    "incident_name": "DEMO-01 synthetic incident", "aircraft_id": "VT-DEMO",
    "lat": 17.0, "lon": 70.5, "speed": 250, "speed_unit": "kt", "heading": 250,
    "elapsed": 40, "time_unit": "min", "altitude": 31000, "alt_unit": "ft",
    "flight_state": "cruise", "wind_speed": 25, "wind_dir": 300, "pos_uncertainty": 5, "dist_unit": "nm",
    "heading_sigma_deg": 5, "speed_sigma_pct": 5, "turn_sigma_deg": 3,
    "notes": "Synthetic scenario for demonstration only.",
}


@bp.get("/")
def index():
    # Use locally vendored JS/CSS (works offline) when present, else fall back to the CDN.
    vendor = os.path.join(current_app.static_folder, "vendor", "leaflet", "leaflet.js")
    return render_template("index.html", flight_states=FLIGHT_STATES, local_vendor=os.path.exists(vendor))


@bp.get("/health")
def health():
    """Liveness probe for Docker / Render / uptime monitors."""
    return jsonify({"status": "ok", "version": VERSION})


@bp.get("/api/sample")
def sample():
    return jsonify(SAMPLE)


@bp.post("/api/plan")
@limited
def plan():
    try:
        return jsonify(run_plan(request.get_json(force=True, silent=True) or {}))
    except PlanError as e:
        return jsonify({"errors": e.errors}), 400


@bp.post("/api/update")
def update():
    """Bayesian update of sub-area probabilities after unsuccessful searches (pure maths, no plan re-run)."""
    body = request.get_json(force=True, silent=True) or {}
    try:
        return jsonify(bayes.update_posterior(body.get("prior"), body.get("pod"), body.get("areas"), body.get("poc", 1.0)))
    except ValueError as e:
        return jsonify({"errors": [str(e)]}), 400


@bp.get("/api/incidents")
def incidents():
    return jsonify(db.list_incidents())


@bp.post("/api/incidents")
def save_incident():
    body = request.get_json(force=True, silent=True) or {}
    name = str(body.get("name") or body.get("payload", {}).get("incident", {}).get("incident_name") or "Untitled")[:80]
    return jsonify({"id": db.save_incident(name, body.get("payload", {}))}), 201


@bp.get("/api/incidents/<int:iid>")
def get_incident(iid):
    r = db.get_incident(iid)
    return (jsonify(r), 200) if r else (jsonify({"errors": ["Incident not found."]}), 404)


@bp.put("/api/incidents/<int:iid>/subareas")
def put_state(iid):
    if not db.get_incident(iid):
        return jsonify({"errors": ["Incident not found."]}), 404
    try:
        db.set_subarea_state(iid, (request.get_json(force=True, silent=True) or {}).get("state", {}))
    except ValueError as e:
        return jsonify({"errors": [str(e)]}), 400
    return jsonify({"ok": True})


@bp.delete("/api/incidents/<int:iid>")
def del_incident(iid):
    if not db.delete_incident(iid):
        return jsonify({"errors": ["Incident not found."]}), 404
    return jsonify({"ok": True})


@bp.post("/api/report")
@limited
def report():
    body = request.get_json(force=True, silent=True) or {}
    try:
        state = db.clean_subarea_state(body.get("subarea_state") or {})   # cheap check first
        plan_result = run_plan(body.get("payload", {}))
    except PlanError as e:
        return jsonify({"errors": e.errors}), 400
    except ValueError as e:
        return jsonify({"errors": [str(e)]}), 400
    pdf = build_pdf(plan_result, state)
    return send_file(io.BytesIO(pdf), mimetype="application/pdf", as_attachment=True,
                     download_name="SAR_search_plan.pdf")


@bp.app_errorhandler(HTTPException)
def http_error(e):
    """Always answer API clients with JSON, not an HTML error page."""
    if request.path.startswith("/api/"):
        return jsonify({"errors": [e.description or e.name]}), e.code
    return e


@bp.app_errorhandler(Exception)
def unexpected_error(e):
    log.exception("Unhandled error on %s %s", request.method, request.path)
    if request.path.startswith("/api/"):
        return jsonify({"errors": ["Internal server error. The incident was logged."]}), 500
    return "Internal server error", 500
