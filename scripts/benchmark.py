"""Measure /api/plan latency on YOUR machine so README numbers are real:  python scripts/benchmark.py"""
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from app.core.engine import run_plan  # noqa: E402
from app.routes import SAMPLE  # noqa: E402

N = 15
payload = {"incident": SAMPLE, "pattern": {"type": "parallel", "sweep_width_km": 2, "spacing_km": 4}}
run_plan(payload)                                    # warm-up (imports, projections)
times = []
for _ in range(N):
    t = time.perf_counter(); run_plan(payload); times.append((time.perf_counter() - t) * 1000)
times.sort()
print(f"run_plan x{N}: median {statistics.median(times):.0f} ms | p95 {times[int(0.95 * (N - 1))]:.0f} ms | max {times[-1]:.0f} ms")
