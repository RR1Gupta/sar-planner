"""Bayesian update of sub-area probabilities after an unsuccessful search.

This is the step that turns a static search area into a *planning loop*. Each sub-area i has a prior
probability p_i (the model's share of simulated tracks) and, once searched, a probability of detection
d_i (POD). If the search failed to find the target, Bayes' rule gives

    posterior_i = p_i * (1 - d_i) / P(fail),      P(fail) = sum_j p_j * (1 - d_j) = 1 - POS

where POS = sum_j p_j * d_j is the probability of success of the search so far. Cells that were searched
with a high POD lose probability to the cells that were not searched, which is exactly why a searcher is
sent somewhere new rather than back to the same place.

Conventions
-----------
* Priors are renormalised to sum to 1, i.e. they are *conditional on the target being inside the search
  area*. The model's overall POC (probability the target is inside the area at all) can be passed in as
  ``poc``; it only scales the reported overall POS and never changes the posteriors.
* Repeated searches of one cell may be given as a list of PODs; they combine as 1 - prod(1 - d_k),
  assuming independent looks.
* POD values are user inputs. The illustrative POD used elsewhere in the app is an approximation and is not
  validated against IAMSAR Vol. II.
"""
import math

MAX_CELLS = 144           # 12 x 12, the largest grid the planner can build
MAX_LOOKS = 20            # repeated searches accepted per cell
EPS = 1e-12


def _num(v, label, lo=None, hi=None):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError(f"{label} must be a number.")
    x = float(v)
    if not math.isfinite(x):
        raise ValueError(f"{label} must be a finite number.")
    if (lo is not None and x < lo) or (hi is not None and x > hi):
        want = f"between {lo:g} and {hi:g}" if hi is not None else f"at least {lo:g}"
        raise ValueError(f"{label} must be {want} (got {x:g}).")
    return x


def combine_pod(looks):
    """Combined POD of independent looks at one cell: 1 - prod(1 - d_k). Accepts a number or a list."""
    if not isinstance(looks, (list, tuple)):
        looks = [looks]
    if len(looks) > MAX_LOOKS:
        raise ValueError(f"At most {MAX_LOOKS} searches per sub-area are accepted.")
    miss = 1.0
    for d in looks:
        miss *= 1.0 - _num(d, "POD", 0.0, 1.0)
    return 1.0 - miss


def update_posterior(prior, pod=None, areas=None, poc=1.0):
    """Return posterior probabilities for every sub-area after the searches described by ``pod``.

    prior : {id: share >= 0}; renormalised to sum 1.
    pod   : {id: POD in [0, 1] or [POD, ...]}; ids missing here were not searched (POD 0).
    areas : optional {id: km2}; enables the probability-density ranking ("search here next").
    poc   : optional probability the target is inside the whole area, used only for the overall POS.
    """
    if not isinstance(prior, dict) or not prior:
        raise ValueError("'prior' must be an object mapping sub-area ids to probability shares.")
    if len(prior) > MAX_CELLS:
        raise ValueError(f"At most {MAX_CELLS} sub-areas are accepted.")
    pod = pod or {}
    if not isinstance(pod, dict):
        raise ValueError("'pod' must be an object mapping sub-area ids to a probability of detection.")
    if areas is not None and not isinstance(areas, dict):
        raise ValueError("'areas' must be an object mapping sub-area ids to km2.")
    poc = _num(poc, "POC", 0.0, 1.0)

    ids = [str(k) for k in prior]
    p = {str(k): _num(v, f"Prior for {k}", 0.0, 1.0) for k, v in prior.items()}
    total = sum(p.values())
    if total <= 0:
        raise ValueError("Prior probabilities must not all be zero.")
    p = {k: v / total for k, v in p.items()}

    unknown = [str(k) for k in pod if str(k) not in p]
    if unknown:
        raise ValueError(f"Unknown sub-area id(s) in 'pod': {', '.join(sorted(unknown)[:5])}.")
    d = {k: 0.0 for k in ids}
    for k, v in pod.items():
        d[str(k)] = combine_pod(v)

    pos = sum(p[k] * d[k] for k in ids)               # probability the search so far succeeds
    p_fail = 1.0 - pos
    if p_fail < EPS:
        raise ValueError("The searches entered already account for all of the probability (POS = 100 %); "
                         "nothing is left to update. Lower a POD or check the inputs.")

    area = {}
    if areas:
        for k in ids:
            a = areas.get(k)
            if a is not None:
                area[k] = _num(a, f"Area for {k}", 0.0)

    cells = []
    for k in ids:
        post = p[k] * (1.0 - d[k]) / p_fail
        row = {"id": k, "prior": p[k], "pod": d[k], "posterior": post, "pos": p[k] * d[k],
               "searched": d[k] > 0.0}
        if area.get(k):
            row["density_per_1000km2"] = post / area[k] * 1000.0
        cells.append(row)

    key = (lambda c: c.get("density_per_1000km2", -1.0)) if area else (lambda c: c["posterior"])
    ranked = sorted(cells, key=lambda c: (-key(c), c["id"]))
    for r, c in enumerate(ranked, start=1):
        c["rank"] = r

    return {
        "cells": cells,
        "pos_conditional": pos,                       # P(find | target in area) from the searches so far
        "pos_overall": pos * poc,                     # scaled by the model's POC
        "prob_not_found": p_fail,
        "ranking": [c["id"] for c in ranked],
        "ranked_by": "posterior probability per km2" if area else "posterior probability",
        "n_searched": sum(1 for c in cells if c["searched"]),
    }
