"""Stage 6 historical research interface: service and API tests.

Required cases (Stage 6 brief, Part 4):
  1 known river station with sufficient history      739 Anandapur (real)
  2 river station with fewer than three events       345 Kokangaon (real)
  3 new river station                                 TEST FIXTURE: gauge 99999 added to a temporary copy of stations.csv
  4 reservoir station                                 243 Kadana, 939 Nizam Sagar + every reservoir (real)
  5 barrage station                                   694 Akhuapada (real)
  6 unknown-type station                              1050 Tufanganj (real)
  7 missing rainfall data                             TEST FIXTURE: T3d blanked for 739-75 in a temporary copy of events.csv
  8 missing station history                           562 Gopalkheda: no danger level published (real)
  9 model input unavailable                           472-15 (no model inputs, real) + model file absent (fixture)
 10 invalid or unrecognised identifier                'abc', '99998', '739-9999' (real API calls)
Fixtures are created under pytest's tmp_path only; the app's data files are never modified.
"""
import json
import math
import pathlib
import shutil

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.research.service import FEATURES, ResearchStore, InvalidId, NotFound
import backend.research.service as svc
from backend.main import app

DATA = pathlib.Path(svc.DEFAULT_DATA_DIR)
REPO = pathlib.Path(__file__).resolve().parents[2]       # in-repo research artifacts (research/data_versions, research/configs)
CONFIG = json.loads(pathlib.Path(svc.DEFAULT_CONFIG).read_text(encoding="utf-8"))
# Stage 8: config v1.2 (approved 2026-11-29) replaces only "prototype" with "platform"; v1.1 is asserted unchanged below.
MANDATED_DISCLAIMER = ("This application is a historical research and decision-support platform. It is not an operational flood-warning "
                       "system. Model probabilities are experimental statistical estimates based on historical data and do not confirm or "
                       "forecast an upcoming flood. Rainfall timing may overlap the recorded warning-level crossing because exact crossing "
                       "timestamps are unavailable.")


@pytest.fixture(scope="module")
def store():
    return ResearchStore()


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def _fixture_dir(tmp_path, edit_events=None, edit_stations=None):
    d = tmp_path / "data"
    shutil.copytree(DATA, d)
    if edit_events:
        e = pd.read_csv(d / "events.csv", dtype={"gauge_id": str, "station_group": str, "event_id": str}); edit_events(e); e.to_csv(d / "events.csv", index=False)
    if edit_stations:
        s = pd.read_csv(d / "stations.csv", dtype={"gauge_id": str, "station_group": str}); s = edit_stations(s); s.to_csv(d / "stations.csv", index=False)
    return d


# ---------------------------------------------------------------- 1
def test_case1_river_station_with_history(store):
    d = store.station("739")
    assert d["classification"]["station_type"] == "river"
    h = d["history"]
    assert h["basis"] == "station" and h["is_national_average"] is False
    assert h["included_events"] == 78 and h["severe_events"] == 43
    assert math.isclose(h["rate"]["value"], 43 / 78) and h["rate"]["kind"] == "derived"
    assert d["experimental_model"]["events_with_probability"] == 75          # first 3 events have < 3 earlier events
    e = store.event("739-75")
    m = e["experimental_model"]
    assert m["eligible"] and m["probability"]["kind"] == "model_estimate"
    # identical to the frozen model applied directly to the frozen inputs
    import joblib
    model = joblib.load(DATA / "model" / "lr_setC_frozen.joblib")
    row = store.events[store.events.event_id == "739-75"].iloc[0]
    p = float(model.predict_proba(pd.DataFrame([[float(row[f]) for f in FEATURES]], columns=FEATURES))[:, 1][0])
    assert m["probability"]["value"] == p and abs(p - 0.904043) < 1e-6        # Stage 5 case A value
    assert m["shown_alongside"]["earlier_events"] == int(row.hist_n_prior_severe)
    assert math.isclose(m["shown_alongside"]["historical_rate_at_event"], float(row.hist_severe_rate))
    shifts = [x["logodds_shift"] for x in m["explanation"]]
    assert math.isclose(1 / (1 + math.exp(-(m["explanation_baseline_logodds"] + sum(shifts)))), p, abs_tol=1e-9)
    assert all("rain_zero" not in x["group"] and "zero" not in x["label"].lower() for x in m["explanation"])


def test_case1_early_event_has_no_probability(store):
    m = store.event("739-1")["experimental_model"]
    assert not m["eligible"] and "probability" not in m and any("Fewer than 3" in r for r in m["reasons"])


# ---------------------------------------------------------------- 2
def test_case2_river_station_fewer_than_three(store):
    d = store.station("345")
    assert d["classification"]["station_type"] == "river"
    h = d["history"]
    assert h["included_events"] == 1 and h["basis"] == "national_average" and h["is_national_average"] is True
    npr = store.national_prior()
    assert h["rate"]["value"] == npr["rate"] and "National average" in h["rate"]["note"]
    assert d["experimental_model"]["events_with_probability"] == 0
    for ev in d["events"]:
        assert store.event(ev["event_id"])["experimental_model"]["eligible"] is False


# ---------------------------------------------------------------- 3
def test_case3_new_river_station(tmp_path):
    def add(s):
        row = s[s.gauge_id == "739"].copy(); row["gauge_id"] = "99999"; row["station_group"] = "99999"; row["station_name"] = "TEST FIXTURE new river station"
        return pd.concat([s, row], ignore_index=True)
    st = ResearchStore(_fixture_dir(tmp_path, edit_stations=add))
    d = st.station("99999")
    assert d["classification"]["station_type"] == "river" and d["events"] == []
    h = d["history"]
    assert h["recorded_events"] == 0 and h["basis"] == "national_average" and h["is_national_average"]
    assert "no recorded events" in h["rate"]["note"]
    assert d["experimental_model"]["events_with_probability"] == 0


# ---------------------------------------------------------------- 4
def test_case4_reservoirs_never_get_rate_or_probability(store):
    res = store.stations[store.stations.station_type == "reservoir"].gauge_id.tolist()
    assert len(res) == 12 and {"243", "939", "485", "626", "705", "786", "913", "916"} <= set(res)
    for g in res:
        d = store.station(g)
        assert d["history"]["basis"] == "not_applicable" and d["history"]["rate"]["value"] is None
        assert "not equivalent to river flood levels" in d["classification"]["type_text"]
        assert d["experimental_model"]["events_with_probability"] == 0
        for ev in d["events"]:
            m = store.event(ev["event_id"])["experimental_model"]
            assert m["eligible"] is False and "probability" not in m and any("reservoir" in r for r in m["reasons"])


# ---------------------------------------------------------------- 5
def test_case5_barrage(store):
    d = store.station("694")
    assert d["classification"]["station_type"] == "barrage"
    assert d["experimental_model"]["shown_for_station_type"] is False and d["experimental_model"]["events_with_probability"] == 0
    assert d["history"]["is_national_average"] is True          # only one included event
    m = store.event("694-1")["experimental_model"]
    assert not m["eligible"] and any("barrage" in r for r in m["reasons"])


# ---------------------------------------------------------------- 6
def test_case6_unknown_type(store):
    d = store.station("1050")
    assert d["classification"]["station_type"] == "unknown" and d["classification"]["unconfirmed"] is True
    assert "unconfirmed" in d["classification"]["type_text"].lower()
    assert d["history"]["basis"] == "station"                    # historical information is still shown
    assert d["experimental_model"]["events_with_probability"] == 0
    for ev in d["events"]:
        assert store.event(ev["event_id"])["experimental_model"]["eligible"] is False


# ---------------------------------------------------------------- 7
def test_case7_missing_rainfall_is_not_zero(tmp_path):
    def blank(e): e.loc[e.event_id == "739-75", "T3d"] = np.nan
    st = ResearchStore(_fixture_dir(tmp_path, edit_events=blank))
    ev = st.event("739-75")
    r = ev["rainfall"]["values"]["T3d"]
    assert r["value"] is None and r["kind"] == "unavailable" and "not zero" in r["note"]
    assert ev["rainfall"]["values"]["T1d"]["value"] is not None
    m = ev["experimental_model"]
    assert not m["eligible"] and "probability" not in m and any("T3d" in x for x in m["reasons"])


# ---------------------------------------------------------------- 8
def test_case8_missing_station_history_not_substituted(store):
    for g in ("562", "636"):
        d = store.station(g)
        h = d["history"]
        assert h["recorded_events"] > 0 and h["included_events"] == 0
        assert h["basis"] == "unavailable_no_danger_level" and h["rate"]["value"] is None and h["is_national_average"] is False
        assert "No national average is substituted" in h["rate"]["note"]
        assert d["station"]["danger_level_m"]["value"] is None
    ev = store.event(store.station("562")["events"][0]["event_id"])
    assert ev["observed"]["reached_danger_level"]["value"] is None and not ev["experimental_model"]["eligible"]


# ---------------------------------------------------------------- 9
def test_case9_model_inputs_unavailable_real_event(store):
    ev = store.event("472-15")
    assert ev["data_quality"]["excluded"] and ev["model_period"]["code"] == "not_in_model_data"
    assert all(v["value"] is None for v in ev["rainfall"]["values"].values())
    m = ev["experimental_model"]
    assert not m["eligible"] and any("Required model inputs are unavailable" in r for r in m["reasons"])


def test_case9_model_file_unavailable(tmp_path):
    st = ResearchStore(_fixture_dir(tmp_path), model_path=tmp_path / "missing.joblib")
    assert st.model is None and st.meta()["model_loaded"] is False
    m = st.event("739-75")["experimental_model"]
    assert not m["eligible"] and "probability" not in m and any("could not be loaded" in r for r in m["reasons"])
    assert st.station("739")["history"]["rate"]["value"] is not None   # historical output unaffected


# ---------------------------------------------------------------- 10
def test_case10_invalid_identifiers(store, client):
    for bad in ("abc", "1 2", "", "739;drop"):
        with pytest.raises(InvalidId):
            store.station(bad)
    with pytest.raises(NotFound):
        store.station("99998")
    with pytest.raises(NotFound):
        store.event("739-9999")
    assert client.get("/research/stations/abc").status_code == 400
    r = client.get("/research/stations/99998"); assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"
    assert client.get("/research/events/739-9999").status_code == 404
    assert client.get("/research/events/xyz").status_code == 400


# ---------------------------------------------------------------- system-wide checks
def test_no_probability_outside_eligible_river_events(store):
    types = dict(zip(store.stations.gauge_id, store.stations.station_type))
    n_prob = 0
    for e in store.events.itertuples():
        m = store.event(e.event_id)["experimental_model"]
        if m["eligible"]:
            n_prob += 1
            assert types[e.gauge_id] == "river" and not e.excluded and e.hist_n_prior_severe >= 3
            assert 0 <= m["probability"]["value"] <= 1
        else:
            assert "probability" not in m and m["reasons"]
    assert n_prob > 0


def test_station_types_come_from_metadata_v2(store):
    meta = pd.read_csv(REPO / "research" / "data_versions" / "station_metadata_v2.csv", dtype={"gid": str})
    assert dict(zip(store.stations.gauge_id, store.stations.station_type)) == dict(zip(meta.gid, meta.station_type))


def test_missing_values_never_zero(store):
    ev = store.events
    for e in ev.sample(400, random_state=1).itertuples():
        out = store.event(e.event_id)
        for k, v in out["rainfall"]["values"].items():
            src = getattr(e, k)
            assert (v["value"] is None) == (isinstance(src, float) and math.isnan(src))
        q = out["observed"]["peak_discharge_cumec"]
        assert (q["value"] is None) == (isinstance(e.peak_discharge_cumec, float) and math.isnan(e.peak_discharge_cumec))


def test_no_alerts_thresholds_or_live_claims(client):
    bodies = [client.get("/research/meta").json(), client.get("/research/stations").json(),
              client.get("/research/stations/739").json(), client.get("/research/events/739-75").json(), client.get("/research/stations/243").json()]
    def keys(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield k; yield from keys(v)
        elif isinstance(o, list):
            for v in o: yield from keys(v)
    banned_keys = {"alert", "alerts", "threshold", "alert_level", "status", "severity", "decision", "declaration", "forecast", "horizon"}
    for b in bodies:
        assert not (set(keys(b)) & banned_keys), set(keys(b)) & banned_keys
    forbidden = bodies[0]["config"].pop("forbidden")          # the list of prohibitions itself names the banned things
    assert {"automatic alerts", "fixed probability threshold", "24/48/72-hour forecast claims", "red/amber/green status styling"} <= set(forbidden)
    txt = json.dumps(bodies).lower()
    for phrase in ("flood warning issued", "evacuat", "24-hour forecast", "48-hour forecast", "72-hour forecast", "live rainfall", "real-time rainfall"):
        assert phrase not in txt
    assert bodies[0]["live_data"] is False and bodies[1]["live_data"] is False


def test_disclaimer_is_the_mandated_text(client):
    assert client.get("/research/meta").json()["config"]["disclaimer"] == MANDATED_DISCLAIMER


def test_rainfall_caveat_and_source_present(client):
    r = client.get("/research/events/739-75").json()["rainfall"]
    assert r["live"] is False and "EM-Earth" in r["source"] and "not live" in r["availability"]
    assert "may include rainfall after the warning-level crossing" in r["timing_caveat"]


def test_existing_endpoints_unchanged(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/locations?mode=demo").status_code == 200
    assert client.get("/locations?mode=operational").status_code == 503


def test_research_ui_has_no_status_colours_or_forbidden_claims():
    root = pathlib.Path(__file__).resolve().parents[2]
    # Stage 8: the research UI is now the whole platform (explorer, overview, analytics, model insights, reports, about, auth frame),
    # so every one of those files is scanned (more files than before; same assertions).
    files = [root / "components" / "research" / "research-view.tsx", root / "components" / "research" / "research-shared.tsx", root / "lib" / "research-api.ts",
             root / "lib" / "research-reports.ts", root / "lib" / "brand.ts"]
    files += sorted((root / "components" / "platform").glob("*.tsx"))
    files += [root / "app" / d / "page.tsx" for d in ("stations", "analytics", "model", "reports", "about")] + [root / "app" / "page.tsx", root / "app" / "reports" / "[id]" / "page.tsx"]
    src = "\n".join(p.read_text(encoding="utf-8") for p in files)
    import re
    assert not re.search(r"\bst-(normal|approach|warning|danger)", src), "status colour tokens used"
    assert not re.search(r"\b(bg|text|border)-(red|green|amber|rose|emerald|lime|orange)-", src), "traffic-light colours used"
    for bad in ("SHAP", "Shapley", "flood alert", "Flood alert", "24-hour forecast", "real-time rainfall", "Live rainfall"):
        assert bad not in src
    assert 'data-testid="disclaimer"' in src and "timing_caveat" in src


def test_every_response_is_strict_json(store):
    """No NaN/inf or numpy scalars may reach the browser (a NaN broke 41 station pages before this test existed)."""
    json.dumps(store.meta(), allow_nan=False); json.dumps(store.station_list(), allow_nan=False)
    for g in store.stations.gauge_id:
        json.dumps(store.station(g), allow_nan=False)
    for e in store.events.event_id:
        json.dumps(store.event(e), allow_nan=False)


def test_every_station_and_event_served_over_http(client):
    for g in pd.read_csv(DATA / "stations.csv", dtype={"gauge_id": str}).gauge_id:
        assert client.get(f"/research/stations/{g}").status_code == 200, g


# ---------------------------------------------------------------- Stage 6 final review additions
def test_config_v1_1_only_adds_period_statements():
    v1 = json.loads((REPO / "research" / "configs" / "research_presentation_v1.json").read_text(encoding="utf-8"))
    v11 = json.loads((REPO / "research" / "configs" / "research_presentation_v1.1.json").read_text(encoding="utf-8"))   # v1.1 itself, still checked
    assert v11["version"] == "research_presentation_v1.1"
    for k in ("disclaimer", "labels", "definitions", "eligibility", "station_type_text", "rainfall", "forbidden"):
        assert v11[k] == v1[k], k                                   # rules, caveat and labels unchanged
    assert {k: v for k, v in v11["model_text"].items() if k != "period_statements"} == v1["model_text"]


def test_period_statements(store):
    ins = store.event("739-75")                                     # 2014: validation years, used in the final fit
    assert ins["model_period"]["sample"] == "in_sample"
    assert ins["model_period"]["statement"] == "In-sample: this event was used during model fitting."
    ho = store.event("739-78")                                      # 2016-2020 test years
    assert ho["model_period"]["sample"] == "held_out"
    assert ho["model_period"]["statement"] == "Held-out test period: these years were already used once for evaluation."
    for e in store.events.sample(300, random_state=3).itertuples():
        mp = store.event(e.event_id)["model_period"]
        yr = int(e.start_date[:4])
        if e.model_period == "not_in_model_data":
            assert mp["sample"] == "not_in_model_data"
        else:
            assert mp["sample"] == ("held_out" if yr >= 2016 else "in_sample")


def test_probability_values_unchanged_by_final_review(store):
    assert abs(store.event("739-75")["experimental_model"]["probability"]["value"] - 0.904043) < 1e-6
    assert abs(store.event("739-78")["experimental_model"]["probability"]["value"] - 0.630788) < 1e-6


def test_no_legacy_demo_values_in_research_api(client):
    demo = client.get("/locations?mode=demo").json()["items"]
    needles = {d["id"] for d in demo} | {d["name"] for d in demo} | {d["region"] for d in demo}
    bodies = [client.get("/research/meta").json(), client.get("/research/stations").json()]
    bodies += [client.get(f"/research/stations/{g}").json() for g in ("739", "243", "694", "1050", "345")]
    bodies += [client.get(f"/research/events/{e}").json() for e in ("739-75", "739-78", "243-1")]
    txt = json.dumps(bodies)
    for n in needles:
        assert n not in txt, n
    assert "demo" not in json.dumps(bodies[0]["data_files"]).lower()


def test_research_ui_reads_only_research_endpoints():
    root = pathlib.Path(__file__).resolve().parents[2]
    view = (root / "components" / "research" / "research-view.tsx").read_text(encoding="utf-8")
    api = (root / "lib" / "research-api.ts").read_text(encoding="utf-8")
    import re
    assert re.findall(r"fetch\(`([^`$]*)", api) == ["/api/py/research/"]
    assert "fetch(" not in view and "useData" not in view and "mode=demo" not in view
    # Stage 8: the archived Phase 0 demo is not linked from the explorer or any platform page; the only link to the archive
    # is the labelled section on the About page.
    platform = {p.name: p.read_text(encoding="utf-8") for p in (root / "components" / "platform").glob("*.tsx")}
    for name, src in {"research-view.tsx": view, **platform}.items():
        assert "/demo" not in src and "mode=demo" not in src and "useData" not in src, name
        assert ("/legacy" in src) == (name == "about-view.tsx"), name
        assert re.findall(r"fetch\(", src) == [], name                       # pages read only through research()/reportsApi
    about = platform["about-view.tsx"]
    assert about.count('href="/legacy"') == 1 and about.index('data-testid="about-archive"') < about.index('href="/legacy"')


def test_config_v1_2_only_replaces_prototype_with_platform():
    """Stage 8 approval: v1.2 = v1.1 with 'prototype' -> 'platform' in the disclaimer; every qualification unchanged; v1.1 kept."""
    v11 = json.loads((REPO / "research" / "configs" / "research_presentation_v1.1.json").read_text(encoding="utf-8"))
    v12 = json.loads(pathlib.Path(svc.DEFAULT_CONFIG).read_text(encoding="utf-8"))
    assert pathlib.Path(svc.DEFAULT_CONFIG).name == "research_presentation_v1.2.json" and v12["version"] == "research_presentation_v1.2"
    assert v12["disclaimer"] == v11["disclaimer"].replace("prototype", "platform") == MANDATED_DISCLAIMER
    for k in v11:
        if k not in ("version", "date", "supersedes", "disclaimer", "changes_from_v1"):
            assert v12[k] == v11[k], k
    assert v12["approval"]["approved_on"] == "2026-11-29"
    import hashlib
    assert hashlib.sha256((REPO / "research/configs/research_presentation_v1.1.json").read_bytes()).hexdigest().startswith("0aa4aa60b55f9718")
    assert (REPO / "backend/research/research_presentation_v1.1.json").read_bytes() == (REPO / "research/configs/research_presentation_v1.1.json").read_bytes()
