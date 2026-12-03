"""Minimal in-memory sliding-window rate limiter (no extra dependency).

Good enough for a single-process demo deployment. For multi-worker production use a shared store
(e.g. Flask-Limiter + Redis). Documented in docs/ARCHITECTURE.md.
"""
import threading
import time
from collections import defaultdict, deque
from functools import wraps

from flask import current_app, jsonify, request

_hits = defaultdict(deque)
_lock = threading.Lock()


def reset():
    with _lock:
        _hits.clear()


def limited(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        limit = current_app.config.get("RATE_LIMIT_PER_MIN", 60)
        if limit and limit > 0:
            now, key = time.monotonic(), request.remote_addr or "?"
            with _lock:
                q = _hits[key]
                while q and now - q[0] > 60.0:
                    q.popleft()
                if len(q) >= limit:
                    retry = int(60 - (now - q[0])) + 1
                    resp = jsonify({"errors": [f"Too many requests. Try again in {retry} s."]})
                    resp.status_code = 429
                    resp.headers["Retry-After"] = str(retry)
                    return resp
                q.append(now)
        return fn(*a, **kw)
    return wrapper
