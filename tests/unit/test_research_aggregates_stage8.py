"""Stage 8: aggregate endpoints reconcile with the station and event pages, use the same exclusions and severity
definition, never turn missing values into zero, and leave the frozen model's outputs unchanged."""
import json
import math
import pathlib

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.research import analytics as A
from backend.research import service as svc

REPO = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def store():
    return svc.ResearchStore()


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


@pytest.fixture(scope="module")
def ov(store):
    return A.overview(store)


def test_overview_totals_reconcile_with_national_average_and_raw_data(store, ov):
    e = pd.read_csv(REPO / "backend/research/data/events.csv")
    inc = e[~e.excluded.astype(bool) & e.severe.notna()]
    t = ov["totals"]
    assert t["events_recorded"] == len(e) == 4548
    assert t["events_excluded"] == int(e.excluded.astype(bool).sum()) == 213
    assert t["events_included"] == len(inc) == ov["national_average"]["events"] == 4239
    assert t["severe_events"] == int(inc.severe.sum()) == ov["national_average"]["severe_events"] == 1424
    assert t["events_included"] + t["events_excluded"] + t["events_without_danger_level"] == t["events_recorded"]
    assert abs(ov["national_average"]["rate"] - 1424 / 4239) < 1e-12
    # severity is the derived flag (peak reached the danger level), never INDOFLOODS' published flood type
    assert ((inc.peak_level_m >= inc.danger_level_m) == inc.severe.astype(bool)).all()
    assert int((e.flood_type_published == "Severe Flood").sum()) == 1629 != t["severe_events"]   # all events incl. excluded


def test_breakdowns_sum_to_totals(ov):
    t = ov["totals"]
    for key in ("by_month", "by_decade", "by_state"):
        assert sum(r["included_events"] for r in ov[key]) == t["events_included"], key
        assert sum(r["severe_events"] for r in ov[key]) == t["severe_events"], key
    assert sum(ov["station_types"].values()) == t["stations"] == 155
    assert ov["station_types"] == {"river": 101, "unknown": 41, "reservoir": 12, "barrage": 1}
    assert sum(b["stations"] for b in ov["station_rate_distribution"]["bins"]) == ov["rate_basis_counts"]["station"] == 104


def test_every_station_rate_equals_the_station_page(store, ov):
    for s in ov["stations"]:
        page = store.station(s["gauge_id"])
        assert s["historical_rate"] == page["history"]["rate"]["value"], s["gauge_id"]
        assert s["rate_basis"] == page["history"]["basis"], s["gauge_id"]
        assert s["eligible_events"] == page["experimental_model"]["events_with_probability"], s["gauge_id"]
        if page["history"]["rate"]["value"] is None:          # reservoirs / no danger level stay null, never 0
            assert s["historical_rate"] is None


def test_station_list_extra_fields_match_station_page(store, client):
    items = client.get("/research/stations").json()["items"]
    assert len(items) == 155
    for it in items[::7]:
        page = store.station(it["gauge_id"])
        assert (it["latitude"], it["longitude"], it["basin"]) == (page["station"]["latitude"], page["station"]["longitude"], page["station"]["basin"])
        assert it["included_events"] == page["history"]["included_events"] and it["severe_events"] == page["history"]["severe_events"]


def test_model_cohort_equals_event_pages_and_eligibility(store, client):
    co = client.get("/research/model/cohort").json()
    assert co["available"] is True and len(co["events"]) == 3665
    assert co["summary"]["in_sample"]["events"] == 3346 and co["summary"]["held_out"]["events"] == 319
    elig = {k for k, v in store.eligibility_map().items() if v}
    assert {r["event_id"] for r in co["events"]} == elig
    for r in co["events"]:                                   # every eligible event, against the event page
        ev = store.event(r["event_id"])
        assert ev["experimental_model"]["eligible"] is True
        assert abs(ev["experimental_model"]["probability"]["value"] - r["probability"]) < 6e-7
        assert abs(ev["experimental_model"]["shown_alongside"]["historical_rate_at_event"] - r["historical_rate_at_event"]) < 6e-7
        assert ev["model_period"]["sample"] == r["sample"]
    s = co["summary"]["in_sample"]["correlation_estimate_vs_historical_rate"]
    assert 0.87 < s < 0.90                                     # documented: "correlates 0.88 with the station's historical rate"
    assert co["approved_evaluation"]["pr_auc_model"] == 0.543
    assert "PR-AUC 0.543 against 0.487" in (REPO / "docs/research/limitations.md").read_text(encoding="utf-8")


def test_probability_values_unchanged(store):
    assert abs(store.event("739-75")["experimental_model"]["probability"]["value"] - 0.904043) < 1e-6
    assert abs(store.event("739-78")["experimental_model"]["probability"]["value"] - 0.630788) < 1e-6


def test_analytics_reconcile_and_keep_missing_as_missing(store, client):
    an = client.get("/research/analytics").json()
    n, k = 4239, 1424
    for key in ("seasonality", "by_year", "by_basin", "by_state", "by_station_type"):
        assert sum(r["included_events"] for r in an[key]) == n, key
        assert sum(r["severe_events"] for r in an[key]) == k, key
    assert sum(b["included_events"] for b in an["duration"]["bins"]) + an["duration"]["events_missing"] == n
    assert sum(b["included_events"] for b in an["peak_vs_danger"]["bins"]) == n
    # severe == peak at/above danger: every severe event is in an "above" bin
    above = sum(b["severe_events"] for b in an["peak_vs_danger"]["bins"] if "above" in b["bin"])
    assert above == k and sum(b["severe_events"] for b in an["peak_vs_danger"]["bins"] if "below" in b["bin"]) == 0
    for w, r in an["rainfall"]["windows"].items():
        assert r["events_with_value"] + r["events_missing"] == n, w
    e = store.events; inc = e[~e.excluded & e.severe.notna()]
    for w in ("T1d", "T3d", "T7d", "T10d"):                         # counted from non-missing values only, never zero-filled
        assert an["rainfall"]["windows"][w]["events_with_value"] == int(inc[w].notna().sum())
        assert an["rainfall"]["windows"][w]["severe_median_mm"] == float(inc[inc.severe.astype(bool)][w].dropna().median())
    assert an["rainfall"]["timing_caveat"] == store.config["rainfall"]["timing_caveat"]


def test_compare_uses_station_page_values_and_validates_ids(store, client):
    r = client.get("/research/compare?stations=739,29,243").json()
    for s in r["stations"]:
        assert s["historical_rate"] == store.station(s["gauge_id"])["history"]["rate"]["value"]
        assert sum(m["included_events"] for m in s["by_month"]) == s["included_events"]
    reservoir = [s for s in r["stations"] if s["gauge_id"] == "243"][0]
    assert reservoir["historical_rate"] is None and reservoir["rate_basis"] == "not_applicable"
    assert client.get("/research/compare?stations=739").status_code == 400
    assert client.get("/research/compare?stations=739,739").status_code == 400
    assert client.get("/research/compare?stations=739,abc").status_code == 400
    assert client.get("/research/compare?stations=739,99998").status_code == 404
    assert client.get("/research/compare?stations=1,2,3,4,5").status_code == 400


def test_aggregate_responses_are_strict_json_without_live_or_forecast_claims(client):
    for u in ("/research/overview", "/research/analytics", "/research/model/cohort", "/research/compare?stations=739,29"):
        b = client.get(u)
        assert b.status_code == 200
        body = json.loads(b.text, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))   # NaN/Infinity rejected
        assert body["live_data"] is False
        txt = b.text.lower()
        for phrase in ("flood warning issued", "evacuat", "24-hour forecast", "live rainfall", "real-time rainfall", "flood alert"):
            assert phrase not in txt, (u, phrase)


def test_meta_exposes_no_build_machine_paths(client):
    txt = client.get("/research/meta").text
    assert "/home/" not in txt and "C:\\\\" not in txt
    m = client.get("/research/meta").json()
    f = m["data_files"]["model/lr_setC_frozen.joblib"]
    assert f["sha256"].startswith("89222322198152f6") and f["source"] == "lr_setC_reconstructed.joblib"   # hash kept, path removed
