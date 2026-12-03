"""Tiny SQLite persistence (stdlib only). Stores incident inputs + sub-area progress.

The database path is read from Flask's config (``DB_PATH``) at call time, so tests and deployments
can point it anywhere. Connections are always closed (``contextlib.closing``).
"""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from flask import current_app

SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  created_utc TEXT NOT NULL,
  payload TEXT NOT NULL,
  subarea_state TEXT NOT NULL DEFAULT '{}'
);
"""
MAX_STATE_ENTRIES = 200


def init_app(app):
    """Create the table once at start-up."""
    with app.app_context():
        with closing(_connect()) as c, c:
            c.execute(SCHEMA)


def _connect():
    c = sqlite3.connect(current_app.config["DB_PATH"])
    c.row_factory = sqlite3.Row
    c.execute(SCHEMA)
    return c


def save_incident(name, payload):
    with closing(_connect()) as c, c:
        cur = c.execute("INSERT INTO incidents (name, created_utc, payload) VALUES (?,?,?)",
                        (name, datetime.now(timezone.utc).isoformat(timespec="seconds"), json.dumps(payload)))
        return cur.lastrowid


def list_incidents():
    with closing(_connect()) as c:
        return [dict(r) for r in c.execute("SELECT id, name, created_utc FROM incidents ORDER BY id DESC")]


def get_incident(iid):
    with closing(_connect()) as c:
        r = c.execute("SELECT * FROM incidents WHERE id=?", (iid,)).fetchone()
    if not r:
        return None
    return {"id": r["id"], "name": r["name"], "created_utc": r["created_utc"],
            "payload": json.loads(r["payload"]), "subarea_state": json.loads(r["subarea_state"])}


def clean_subarea_state(state):
    """Keep only {id: {asset: str<=60, searched: bool[, pod: float in 0..1]}} for at most MAX_STATE_ENTRIES ids."""
    if not isinstance(state, dict):
        raise ValueError("State must be an object mapping sub-area ids to their status.")
    out = {}
    for k, v in list(state.items())[:MAX_STATE_ENTRIES]:
        if not isinstance(v, dict):
            continue
        row = {"asset": str(v.get("asset") or "")[:60], "searched": bool(v.get("searched"))}
        pod = v.get("pod")
        if isinstance(pod, (int, float)) and not isinstance(pod, bool) and 0.0 <= pod <= 1.0:   # NaN/inf fail this test
            row["pod"] = float(pod)
        out[str(k)[:8]] = row
    return out


def set_subarea_state(iid, state):
    with closing(_connect()) as c, c:
        c.execute("UPDATE incidents SET subarea_state=? WHERE id=?", (json.dumps(clean_subarea_state(state)), iid))


def delete_incident(iid):
    """Return True if a row was deleted."""
    with closing(_connect()) as c, c:
        return c.execute("DELETE FROM incidents WHERE id=?", (iid,)).rowcount > 0
