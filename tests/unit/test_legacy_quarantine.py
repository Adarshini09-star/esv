"""The legacy synthetic Random Forest is quarantined (decision of 2026-12-01; backend/legacy/quarantine.py).

These tests prove that its output cannot be mistaken for a real flood prediction:
  - by default it is not loaded and no legacy endpoint returns a number from it (every probability field is null);
  - its metrics endpoint answers 410 with a quarantine code;
  - every legacy response carries a header naming it a Phase 0 interface study with the model quarantined;
  - the research, V2, weather and forecasting APIs never call it and never carry that header;
  - the artifact itself is kept, byte for byte;
  - the developer override still labels every output as synthetic, and only for fictional demo sites.
"""
import hashlib
import json
import os
import pathlib
import subprocess
import sys

from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.pop("TERRASENSE_LEGACY_SYNTHETIC_MODEL", None)
import backend.main as main                                                     # noqa: E402

client = TestClient(main.app)
LEGACY_GET = ["/locations?mode=demo", "/risk/riverbend?mode=demo", "/risk/harbor-coast?mode=demo", "/alerts?mode=demo",
              "/alerts/riverbend?mode=demo", "/environmental/riverbend?mode=demo", "/history/riverbend?mode=demo", "/rules", "/health"]


def _numbers_under_probability_keys(obj, path=""):
    """Every value whose key mentions 'probability' and is a number (bool excluded)."""
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}"
            if "probability" in k and isinstance(v, (int, float)) and not isinstance(v, bool):
                found.append((p, v))
            found += _numbers_under_probability_keys(v, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found += _numbers_under_probability_keys(v, f"{path}[{i}]")
    return found


def test_model_is_not_loaded_by_default():
    assert main.ml_artifacts is None and main.ml_metrics is None


def test_no_legacy_endpoint_returns_a_model_number():
    for path in LEGACY_GET:
        r = client.get(path)
        assert r.status_code == 200, path
        nums = [(p, v) for p, v in _numbers_under_probability_keys(r.json())
                if not p.endswith(("weights.flood_model_probability", "weights.flood_rule_index"))]   # weights 0.0 / 1.0
        assert nums == [], (path, nums)
    risk = client.get("/risk/riverbend?mode=demo").json()
    ml = risk["flood"]["ml_prediction"]
    assert ml["flood_probability"] is None and ml["predicted_flood"] is None and ml["status"] == "quarantined" and ml["synthetic_model"] is True
    assert risk["forecast"]["current_conditions_model"]["probability"] is None
    assert risk["decision_engine"]["synthetic_model_status"] == "quarantined"
    assert risk["model_feature_importances"] == []                              # the synthetic importances are not served
    assert all(h["available"] is False and h["warning_probability"] is None for h in risk["forecast"]["horizons"])


def test_what_if_returns_no_model_number():
    w = client.post("/risk/riverbend/what-if?mode=demo", json={"rainfall_24h_mm": 200, "river_gauge_m": 6.0}).json()
    assert _numbers_under_probability_keys(w) == []
    assert w["deltas"]["delta_probability_pct"] is None


def test_model_alert_never_fires_and_rule_says_inactive():
    alerts = client.get("/alerts?mode=demo").json()["alerts"]
    assert not any(a["id"].endswith("MODEL-ELEVATED") for a in alerts)
    w = client.post("/risk/riverbend/what-if?mode=demo", json={"rainfall_24h_mm": 300, "river_gauge_m": 9.0, "soil_saturation_pct": 100}).json()
    assert not any(a["id"].endswith("MODEL-ELEVATED") for a in w["scenario"]["alerts"])
    rule = next(r for r in client.get("/rules").json()["alert_rules"] if r["id"] == "MODEL-ELEVATED")
    assert "quarantined" in rule["threshold_source"]


def test_metrics_endpoint_is_gone():
    r = client.get("/ml/metrics")
    assert r.status_code == 410
    d = r.json()["detail"]
    assert d["code"] == "legacy_model_quarantined" and "not a flood prediction model" in d["message"]
    assert "roc_auc" not in json.dumps(r.json()) and "pr_auc" not in json.dumps(r.json())


def test_legacy_responses_are_marked_and_others_are_not():
    for path in LEGACY_GET + ["/ml/metrics"]:
        h = client.get(path).headers
        assert h.get("x-terrasense-legacy") == "phase0-interface-study; synthetic-model=quarantined", path
        assert h.get("deprecation") == "true", path
    for path in ["/research/meta", "/v2/meta", "/forecast/meta"]:
        r = client.get(path)
        assert r.status_code == 200, path
        assert "x-terrasense-legacy" not in r.headers, path


def test_artifact_is_kept_unchanged():
    from backend.legacy import quarantine
    art = ROOT / quarantine.ARTIFACT
    assert art.exists()
    assert hashlib.sha256(art.read_bytes()).hexdigest().startswith(quarantine.ARTIFACT_SHA256)


def test_real_research_code_never_imports_the_synthetic_model():
    for pkg in ("backend/research", "backend/v2", "backend/weather", "backend/forecast", "backend/ai"):
        for f in (ROOT / pkg).rglob("*.py"):
            src = f.read_text(encoding="utf-8")
            assert "flood_model.joblib" not in src and "ml_artifacts" not in src and "backend.main" not in src, f


def test_frontend_never_shows_a_synthetic_number_as_real():
    pages = ROOT / "components/ts/pages"
    for name in ("overview.tsx", "forecasts.tsx", "reports.tsx"):
        s = (pages / name).read_text(encoding="utf-8")
        assert "probability === null" in s, name                              # quarantined branch exists
        assert "Developer override" in s, name                                 # the override branch is labelled
    sc = (pages / "scenario.tsx").read_text(encoding="utf-8")
    assert "flood_ml_probability === null" in sc and "synthetic model quarantined" in sc
    for name in ("forecasts.tsx", "methodology.tsx"):
        assert "legacy_model_quarantined" in (pages / name).read_text(encoding="utf-8"), name
    assert "is now quarantined" in (ROOT / "components/ts/legacy-labels.ts").read_text(encoding="utf-8")
    note = (ROOT / "components/ts/quarantine-note.tsx").read_text(encoding="utf-8")
    assert "Synthetic model quarantined" in note
    # the new forecasting page and its client never reach the legacy endpoints
    for f in ("components/platform/forecast-view.tsx", "lib/forecast-api.ts", "app/forecast/page.tsx"):
        src = (ROOT / f).read_text(encoding="utf-8")
        for legacy in ("/risk", "/alerts", "ml/metrics", "intelligence-dashboard", "components/ts/"):
            assert legacy not in src, (f, legacy)


def test_developer_override_still_labels_everything_synthetic():
    code = r"""
import json, os, sys
sys.path.insert(0, %r)
from fastapi.testclient import TestClient
import backend.main as m
c = TestClient(m.app)
r = c.get('/risk/riverbend?mode=demo').json()
w = c.post('/risk/riverbend/what-if?mode=demo', json={'rainfall_24h_mm': 110.0, 'river_gauge_m': 5.8, 'soil_saturation_pct': 95.0}).json()
print(json.dumps({'ml': r['flood']['ml_prediction'], 'w': r['flood']['weights'], 'cs': r['flood']['combined_score'],
                  'rule': r['flood']['current_risk']['score'], 'op': c.get('/risk/riverbend').status_code,
                  'metrics': c.get('/ml/metrics').status_code, 'hdr': c.get('/rules').headers.get('x-terrasense-legacy'),
                  'dp': w['deltas']['delta_probability_pct']}))
""" % str(ROOT)
    env = {**os.environ, "TERRASENSE_LEGACY_SYNTHETIC_MODEL": "enabled", "PYTHONDONTWRITEBYTECODE": "1"}
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120, cwd=str(ROOT))
    assert out.returncode == 0, out.stderr[-2000:]
    d = json.loads(out.stdout.strip().splitlines()[-1])
    ml = d["ml"]
    assert 0.0 <= ml["flood_probability"] <= 1.0 and ml["status"] == "legacy_synthetic_demo" and ml["synthetic_model"] is True
    assert ml["model"]["training_data"] == "synthetic" and ml["calibrated"] is False
    assert d["w"] == {"flood_rule_index": 0.4, "flood_model_probability": 0.6}
    assert d["cs"] == round(d["rule"] * 0.4 + ml["flood_probability"] * 100 * 0.6)
    assert d["dp"] > 0                                                          # the prototype's behaviour, kept for the record
    assert d["op"] == 503                                                       # never outside demo mode (fictional sites)
    assert d["metrics"] == 200
    assert d["hdr"] == "phase0-interface-study; synthetic-model=legacy_synthetic_demo"
