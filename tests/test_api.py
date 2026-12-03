import pytest
from app import create_app, ratelimit


def plan(client, sample, **over):
    body = {"incident": sample, **over}
    return client.post("/api/plan", json=body)


def test_index_and_health(client):
    r = client.get("/")
    assert r.status_code == 200 and b"SAR" in r.data
    h = client.get("/health").get_json()
    assert h["status"] == "ok"


@pytest.mark.parametrize("pattern", ["parallel", "expanding", "sector"])
@pytest.mark.parametrize("shape", ["circle", "ellipse", "polygon"])
def test_plan_all_patterns_and_shapes(client, sample, pattern, shape):
    r = plan(client, sample, region={"shape": shape, "confidence": "0.9"},
             pattern={"type": pattern, "sweep_width_km": "2", "spacing_km": "4"})
    j = r.get_json()
    assert r.status_code == 200, j
    assert j["region"]["area_km2"] > 0 and j["pattern"]["length_km"] > 0
    kinds = {f["properties"]["kind"] for f in j["geojson"]["features"]}
    assert {"lkp", "estimate", "search_area", "subarea", "route"} <= kinds


def test_plan_on_subarea_target(client, sample):
    r = plan(client, sample, pattern={"type": "parallel", "target": "B2", "sweep_width_km": "1"})
    assert r.status_code == 200 and r.get_json()["pattern"]["target"] == "B2"


def test_plan_errors_are_readable(client, sample):
    r = client.post("/api/plan", json={"incident": {**sample, "lat": 120}})
    assert r.status_code == 400 and "latitude" in r.get_json()["errors"][0]
    r = plan(client, sample, pattern={"type": "parallel", "sweep_width_km": "0.001", "spacing_km": "0.001"})
    assert r.status_code == 400 and "Spacing too small" in r.get_json()["errors"][0]


@pytest.mark.parametrize("bad", [{"subareas": {"rows": "nan"}}, {"subareas": {"rows": "inf"}},
                                 {"subareas": {"rows": 99}}, {"region": {"margin_km": "nan"}},
                                 {"coverage": {"desired_pct": 0}}, {"coverage": {"already_km2": -5}},
                                 {"pattern": {"type": "sector", "triangles": 1000}}, {"seed": "x"}])
def test_bad_numeric_options_give_400_not_500(client, sample, bad):
    r = plan(client, sample, **bad)
    assert r.status_code == 400, r.get_json()
    assert r.get_json()["errors"]


@pytest.mark.parametrize("field", ["lat", "lon", "speed", "heading", "elapsed", "wind_speed"])
def test_nan_and_inf_inputs_rejected(client, sample, field):
    for v in ("nan", "inf", "-inf"):
        r = client.post("/api/plan", json={"incident": {**sample, field: v}})
        assert r.status_code == 400, (field, v, r.get_json())


def test_units_are_range_checked_after_conversion(client, sample):
    # 5000 minutes is > 1000 h; the old code compared the raw number against 1000 for every unit
    r = client.post("/api/plan", json={"incident": {**sample, "elapsed": 70000, "time_unit": "min"}})
    assert r.status_code == 400
    r = client.post("/api/plan", json={"incident": {**sample, "elapsed": 20, "time_unit": "hr"},
                                       "pattern": {"sweep_width_km": "50", "spacing_km": "400"}})
    assert r.status_code == 200, r.get_json()


def test_report_pdf(client, sample):
    r = client.post("/api/report", json={"payload": {"incident": sample},
                                         "subarea_state": {"A1": {"asset": "Heli <1>", "searched": True}}})
    assert r.status_code == 200 and r.data.startswith(b"%PDF")


def test_report_survives_near_zero_uncertainty(client, sample):
    inc = {**sample, "heading_sigma_deg": 0, "turn_sigma_deg": 0, "pos_uncertainty": 0, "wind_speed": "", "wind_dir": ""}
    for shape in ("circle", "ellipse", "polygon"):
        r = client.post("/api/report", json={"payload": {"incident": inc, "region": {"shape": shape}}})
        assert r.status_code == 200 and r.data.startswith(b"%PDF")


def test_incident_crud(client, sample):
    iid = client.post("/api/incidents", json={"payload": {"incident": sample}}).get_json()["id"]
    assert client.get("/api/incidents").get_json()[0]["id"] == iid
    assert client.put(f"/api/incidents/{iid}/subareas",
                      json={"state": {"A1": {"searched": True, "asset": "H1"}}}).status_code == 200
    assert client.get(f"/api/incidents/{iid}").get_json()["subarea_state"]["A1"]["searched"] is True
    assert client.delete(f"/api/incidents/{iid}").status_code == 200
    assert client.get(f"/api/incidents/{iid}").status_code == 404
    assert client.delete(f"/api/incidents/{iid}").status_code == 404      # deleting twice -> 404


def test_subarea_state_is_sanitised(client, sample):
    iid = client.post("/api/incidents", json={"payload": {"incident": sample}}).get_json()["id"]
    r = client.put(f"/api/incidents/{iid}/subareas", json={"state": ["not", "a", "dict"]})
    assert r.status_code == 400
    client.put(f"/api/incidents/{iid}/subareas", json={"state": {"A1": {"asset": "x" * 500, "searched": 1, "evil": "<script>"}}})
    st = client.get(f"/api/incidents/{iid}").get_json()["subarea_state"]["A1"]
    assert len(st["asset"]) == 60 and st["searched"] is True and "evil" not in st


def test_errors_are_json(client):
    r = client.get("/api/nope")
    assert r.status_code == 404 and "errors" in r.get_json()
    r = client.post("/api/plan", data="x" * (300 * 1024), content_type="application/json")
    assert r.status_code == 413 and "errors" in r.get_json()


def test_rate_limit(tmp_path):
    ratelimit.reset()
    app = create_app({"DB_PATH": str(tmp_path / "r.db"), "TESTING": True, "RATE_LIMIT_PER_MIN": 3})
    c = app.test_client()
    codes = [c.post("/api/plan", json={"incident": {"lat": 120}}).status_code for _ in range(5)]
    assert codes[:3] == [400, 400, 400] and codes[3:] == [429, 429]
    ratelimit.reset()


def test_route_inside_region_in_local_frame(client, sample):
    from shapely.geometry import shape
    from app.core.geodesy import LocalFrame
    for ptype in ("parallel", "expanding", "sector"):
        j = plan(client, sample, pattern={"type": ptype, "sweep_width_km": "2", "spacing_km": "10"}).get_json()
        F = {f["properties"]["kind"]: shape(f["geometry"]) for f in j["geojson"]["features"]
             if f["properties"]["kind"] in ("route", "search_area")}
        fr = LocalFrame(sample["lat"], sample["lon"])
        assert fr.geom_to_local(F["route"]).difference(fr.geom_to_local(F["search_area"]).buffer(300)).length < 1


def test_vendored_frontend_assets_are_served(client):
    """The page must reference local Leaflet/Chart.js and those files must exist (offline UI, no CDN dependency)."""
    html = client.get("/").get_data(as_text=True)
    assert "vendor/leaflet/leaflet.js" in html and "unpkg.com/leaflet@" not in html
    for path in ("/static/vendor/leaflet/leaflet.js", "/static/vendor/leaflet/leaflet.css",
                 "/static/vendor/leaflet-heat.js", "/static/vendor/chart.umd.min.js"):
        assert client.get(path).status_code == 200, path


# ---------------- v1.3: Bayesian update, recommended bearing, hardened report state ----------------
def test_update_endpoint_matches_hand_calculation(client):
    r = client.post("/api/update", json={"prior": {"A1": 0.5, "A2": 0.3, "A3": 0.2}, "pod": {"A1": 0.8},
                                         "areas": {"A1": 100, "A2": 100, "A3": 100}, "poc": 0.9})
    j = r.get_json()
    assert r.status_code == 200, j
    post = {c["id"]: c["posterior"] for c in j["cells"]}
    assert post["A1"] == pytest.approx(1 / 6) and post["A2"] == pytest.approx(0.5)
    assert j["pos_overall"] == pytest.approx(0.4 * 0.9) and j["ranking"][0] == "A2"


@pytest.mark.parametrize("body", [
    {}, {"prior": {}}, {"prior": {"A": 1}, "pod": {"A": 2}}, {"prior": {"A": 1}, "pod": {"B": 0.5}},
    {"prior": {"A": 1}, "pod": {"A": 1.0}}, {"prior": {"A": 1}, "poc": 3}, {"prior": [1, 2]},
])
def test_update_endpoint_bad_input_is_400_json(client, body):
    r = client.post("/api/update", json=body)
    assert r.status_code == 400 and r.get_json()["errors"]


def test_update_works_on_a_real_plan(client, sample):
    j = plan(client, sample).get_json()
    prior = {s["id"]: s["prob_share"] for s in j["subareas"]}
    areas = {s["id"]: s["area_km2"] for s in j["subareas"]}
    r = client.post("/api/update", json={"prior": prior, "pod": {"B2": 0.7}, "areas": areas, "poc": j["region"]["poc"]})
    out = r.get_json()
    assert r.status_code == 200 and sum(c["posterior"] for c in out["cells"]) == pytest.approx(1.0)
    b2 = next(c for c in out["cells"] if c["id"] == "B2")
    assert b2["posterior"] < b2["prior"]
    assert all(c["posterior"] > c["prior"] for c in out["cells"] if c["id"] != "B2" and c["prior"] > 0)


def test_plan_exposes_region_axis_bearing(client, sample):
    pt = plan(client, sample).get_json()["pattern"]
    assert 0.0 <= pt["axis_bearing"] < 360.0


def test_subarea_state_keeps_valid_pod_and_drops_invalid(client, sample):
    iid = client.post("/api/incidents", json={"name": "t", "payload": {"incident": sample}}).get_json()["id"]
    state = {"A1": {"searched": True, "pod": 0.7}, "A2": {"searched": True, "pod": 7}, "A3": {"searched": True, "pod": True},
             "B1": {"searched": True}}
    client.put(f"/api/incidents/{iid}/subareas", json={"state": state})
    got = client.get(f"/api/incidents/{iid}").get_json()["subarea_state"]
    assert got["A1"]["pod"] == 0.7
    assert "pod" not in got["A2"] and "pod" not in got["A3"] and "pod" not in got["B1"]


def test_report_with_pod_includes_bayesian_update(client, sample):
    r = client.post("/api/report", json={"payload": {"incident": sample},
                                         "subarea_state": {"A1": {"searched": True, "pod": 0.7}, "B2": {"searched": True, "pod": 0.5}}})
    assert r.status_code == 200 and r.data[:4] == b"%PDF"


def test_report_rejects_non_object_state(client, sample):
    r = client.post("/api/report", json={"payload": {"incident": sample}, "subarea_state": [1, 2]})
    assert r.status_code == 400 and r.get_json()["errors"]
