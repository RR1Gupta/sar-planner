"""Bayesian sub-area update: hand-checked numbers, invariants (property-based) and input hardening."""
import math

import pytest
from hypothesis import given, settings, strategies as st

from app.core.bayes import combine_pod, update_posterior

PRIOR = {"A1": 0.5, "A2": 0.3, "A3": 0.2}


def post(res):
    return {c["id"]: c["posterior"] for c in res["cells"]}


def test_hand_checked_example():
    # Search A1 with POD 0.8 and find nothing.
    # P(fail) = 0.5*0.2 + 0.3 + 0.2 = 0.6   ->   A1 = 0.1/0.6, A2 = 0.3/0.6, A3 = 0.2/0.6
    r = update_posterior(PRIOR, {"A1": 0.8})
    p = post(r)
    assert p["A1"] == pytest.approx(1 / 6) and p["A2"] == pytest.approx(0.5) and p["A3"] == pytest.approx(1 / 3)
    assert r["pos_conditional"] == pytest.approx(0.4) and r["prob_not_found"] == pytest.approx(0.6)


def test_no_search_leaves_prior_unchanged():
    r = update_posterior(PRIOR)
    assert post(r) == pytest.approx(PRIOR) and r["pos_conditional"] == 0 and r["n_searched"] == 0


def test_prior_is_renormalised_and_poc_only_scales_pos():
    r = update_posterior({"A": 0.2, "B": 0.2}, {"A": 0.5}, poc=0.8)      # shares sum to 0.4, not 1
    assert sum(post(r).values()) == pytest.approx(1.0)
    assert r["pos_conditional"] == pytest.approx(0.25) and r["pos_overall"] == pytest.approx(0.25 * 0.8)
    assert post(r) == pytest.approx(post(update_posterior({"A": 0.2, "B": 0.2}, {"A": 0.5}, poc=1.0)))


def test_repeated_looks_combine_independently():
    assert combine_pod([0.5, 0.5]) == pytest.approx(0.75)
    assert combine_pod(0.3) == pytest.approx(0.3)
    assert update_posterior(PRIOR, {"A1": [0.5, 0.5]})["cells"][0]["pod"] == pytest.approx(0.75)


def test_perfect_pod_removes_a_cell_but_not_the_others():
    r = update_posterior(PRIOR, {"A1": 1.0})
    assert post(r)["A1"] == 0 and post(r)["A2"] == pytest.approx(0.6) and post(r)["A3"] == pytest.approx(0.4)


def test_ranking_by_density_prefers_small_dense_cells():
    # A2 holds less probability than A1 but in a tenth of the area, so it ranks first by density.
    r = update_posterior({"A1": 0.6, "A2": 0.4}, areas={"A1": 1000.0, "A2": 100.0})
    assert r["ranking"] == ["A2", "A1"] and r["ranked_by"].endswith("per km2")
    assert r["cells"][1]["density_per_1000km2"] == pytest.approx(0.4 / 100 * 1000)
    # Without areas it falls back to plain posterior probability.
    assert update_posterior({"A1": 0.6, "A2": 0.4})["ranking"] == ["A1", "A2"]


def test_searched_cell_drops_down_the_ranking():
    before = update_posterior(PRIOR)["ranking"]
    after = update_posterior(PRIOR, {"A1": 0.9})["ranking"]
    assert before[0] == "A1" and after[0] != "A1"


@pytest.mark.parametrize("prior, pod, msg", [
    ({}, {}, "prior"),
    (None, {}, "prior"),
    ({"A": 0, "B": 0}, {}, "all be zero"),
    ({"A": -0.1, "B": 1}, {}, "between"),
    ({"A": float("nan")}, {}, "finite"),
    ({"A": "x"}, {}, "number"),
    ({"A": True}, {}, "number"),
    ({"A": 1}, {"Z": 0.5}, "Unknown"),
    ({"A": 1}, {"A": 1.5}, "between"),
    ({"A": 1}, {"A": -0.1}, "between"),
    ({"A": 1}, {"A": float("inf")}, "finite"),
    ({"A": 1}, [0.5], "'pod'"),
    ({"A": 1, "B": 1}, {"A": [0.1] * 21}, "At most"),
])
def test_bad_input_gives_readable_errors(prior, pod, msg):
    with pytest.raises(ValueError, match=msg):
        update_posterior(prior, pod)


def test_everything_searched_perfectly_is_rejected_not_divided_by_zero():
    with pytest.raises(ValueError, match="nothing is left"):
        update_posterior({"A": 0.5, "B": 0.5}, {"A": 1.0, "B": 1.0})


def test_negative_area_rejected_and_too_many_cells_rejected():
    with pytest.raises(ValueError, match="Area"):
        update_posterior({"A": 1}, areas={"A": -5})
    with pytest.raises(ValueError, match="At most"):
        update_posterior({f"C{i}": 1 for i in range(145)})


cells = st.integers(1, 12).flatmap(lambda n: st.tuples(
    st.lists(st.floats(0.0, 1.0), min_size=n, max_size=n).filter(lambda v: sum(v) > 1e-6),
    st.lists(st.floats(0.0, 0.99), min_size=n, max_size=n)))


@settings(max_examples=150, deadline=None)
@given(cells)
def test_posterior_invariants(data):
    pri, pods = data
    prior = {f"C{i}": v for i, v in enumerate(pri)}
    pod = {f"C{i}": v for i, v in enumerate(pods)}
    r = update_posterior(prior, pod)
    p = post(r)
    assert sum(p.values()) == pytest.approx(1.0)                    # a probability distribution
    assert all(0.0 <= v <= 1.0 + 1e-9 for v in p.values())
    assert 0.0 <= r["pos_conditional"] <= 1.0 and r["pos_conditional"] + r["prob_not_found"] == pytest.approx(1.0)
    tot = sum(prior.values())
    for c in r["cells"]:
        # Bayes' rule written without the division: posterior * P(fail) = prior * (1 - POD).
        assert c["posterior"] * (1 - r["pos_conditional"]) == pytest.approx(c["prior"] * (1 - c["pod"]))
        assert c["prior"] == pytest.approx(prior[c["id"]] / tot)
    assert math.isfinite(r["pos_overall"])


@settings(max_examples=100, deadline=None)
@given(cells)
def test_update_is_order_independent_for_independent_looks(data):
    """Two failed searches give the same posterior whether applied together or one after the other."""
    pri, pods = data
    prior = {f"C{i}": v for i, v in enumerate(pri)}
    first = {f"C{i}": v for i, v in enumerate(pods)}
    second = {f"C{i}": v for i, v in enumerate(reversed(pods))}
    together = update_posterior(prior, {k: [first[k], second[k]] for k in prior})
    step1 = update_posterior(prior, first)
    step2 = update_posterior({c["id"]: c["posterior"] for c in step1["cells"]}, second)
    assert post(together) == pytest.approx(post(step2), abs=1e-9)
