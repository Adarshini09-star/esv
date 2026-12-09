"""
Stage 8 research reports: access control, validation and snapshot integrity, against a running Next.js server backed by
Postgres and FastAPI (same pattern as test_reports_security.py).

    TERRASENSE_BASE_URL=http://localhost:3000 pytest tests/integration/test_research_reports_security.py -v

Signs up two fresh users (A and B). Run separately from the other integration files if the sign-up rate limit is hit.
"""
import os
import uuid

import httpx
import pytest

BASE = os.environ.get("TERRASENSE_BASE_URL", "http://localhost:3000")
ORIGIN = {"Origin": BASE}


def _server_up() -> bool:
    try:
        httpx.get(BASE, timeout=5, follow_redirects=False)
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _server_up(), reason=f"No server at {BASE}")


def _signed_in_client(label: str) -> httpx.Client:
    c = httpx.Client(base_url=BASE, headers=ORIGIN, timeout=30)
    email = f"rr-{label}-{uuid.uuid4().hex[:10]}@example.test"
    r = c.post("/api/auth/sign-up/email", json={"email": email, "password": "Test-password-123", "name": f"User {label}"})
    assert r.status_code == 200, f"sign-up failed for {label}: {r.status_code} {r.text[:200]}"
    jar = "; ".join(sc.split(";", 1)[0] for sc in r.headers.get_list("set-cookie"))
    c.headers["Cookie"] = jar
    c.cookies.clear()
    assert c.get("/api/auth/get-session").json()["user"]["email"] == email
    return c


@pytest.fixture(scope="module")
def users():
    a, b = _signed_in_client("a"), _signed_in_client("b")
    r = a.post("/api/research-reports", json={"kind": "station", "targetId": "739", "note": "Baitarni check"})
    assert r.status_code == 201, r.text
    e = a.post("/api/research-reports", json={"kind": "event", "targetId": "739-75"})
    assert e.status_code == 201, e.text
    yield a, b, r.json()["report"]["id"], e.json()["report"]["id"]
    a.close(); b.close()


def test_signed_out_is_refused():
    assert httpx.get(f"{BASE}/api/research-reports", timeout=20).status_code == 401
    assert httpx.get(f"{BASE}/api/research-reports/1", timeout=20).status_code == 401
    assert httpx.post(f"{BASE}/api/research-reports", headers=ORIGIN, json={"kind": "station", "targetId": "739"}, timeout=20).status_code == 401
    assert httpx.delete(f"{BASE}/api/research-reports/1", headers=ORIGIN, timeout=20).status_code == 401


def test_cross_site_writes_are_refused(users):
    a, _, sid, _ = users
    evil = {"Origin": "https://evil.example"}
    assert a.post("/api/research-reports", headers=evil, json={"kind": "station", "targetId": "739"}).status_code == 403
    assert a.delete(f"/api/research-reports/{sid}", headers=evil).status_code == 403
    assert a.get(f"/api/research-reports/{sid}").status_code == 200          # still there


def test_owner_lists_and_reads_snapshot_equal_to_research_api(users):
    a, _, sid, eid = users
    ids = [r["id"] for r in a.get("/api/research-reports").json()["reports"]]
    assert sid in ids and eid in ids
    rep = a.get(f"/api/research-reports/{sid}").json()["report"]
    assert "userId" not in rep and rep["kind"] == "station" and rep["targetId"] == "739" and rep["note"] == "Baitarni check"
    assert rep["title"] == "Station report: Anandapur (gauge 739)"
    live = httpx.get(f"{BASE}/api/py/research/stations/739", timeout=30).json()
    assert rep["snapshot"] == live                                             # exactly what the research API returns
    assert rep["dataVersions"]["model_sha256"].startswith("89222322198152f6")
    assert rep["dataVersions"]["events_sha256"].startswith("6f4b4e49")
    assert rep["dataVersions"]["presentation_config"] == "research_presentation_v1.2"
    ev = a.get(f"/api/research-reports/{eid}").json()["report"]["snapshot"]
    assert abs(ev["experimental_model"]["probability"]["value"] - 0.904043) < 1e-6
    assert ev["model_period"]["sample"] == "in_sample"


def test_client_cannot_supply_the_snapshot_or_owner(users):
    a, b, _, _ = users
    r = a.post("/api/research-reports", json={"kind": "station", "targetId": "243", "snapshotJson": '{"history":{"rate":{"value":0.99}}}',
                                              "userId": "someone-else", "snapshot": {"fake": True}})
    assert r.status_code == 201
    rid = r.json()["report"]["id"]
    rep = a.get(f"/api/research-reports/{rid}").json()["report"]
    assert "fake" not in rep["snapshot"] and rep["snapshot"]["history"]["rate"]["value"] is None   # reservoir: null, from the API
    assert rid not in [x["id"] for x in b.get("/api/research-reports").json()["reports"]]
    assert a.delete(f"/api/research-reports/{rid}").status_code == 200


def test_other_user_cannot_list_read_or_delete(users):
    a, b, sid, _ = users
    assert sid not in [x["id"] for x in b.get("/api/research-reports").json()["reports"]]
    assert b.get(f"/api/research-reports/{sid}").status_code == 404
    assert b.delete(f"/api/research-reports/{sid}").status_code == 404
    assert a.get(f"/api/research-reports/{sid}").status_code == 200


def test_missing_and_foreign_ids_look_the_same(users):
    _, b, sid, _ = users
    missing = b.get("/api/research-reports/999999999")
    foreign = b.get(f"/api/research-reports/{sid}")
    assert missing.status_code == foreign.status_code == 404 and missing.json() == foreign.json()


@pytest.mark.parametrize("body,status", [
    ({"kind": "alert", "targetId": "739"}, 400),
    ({"kind": "station", "targetId": "739-75"}, 400),
    ({"kind": "event", "targetId": "739"}, 400),
    ({"kind": "station", "targetId": "../meta"}, 400),
    ({"kind": "station", "targetId": "99998"}, 404),
    ({"kind": "event", "targetId": "739-9999"}, 404),
    ({"kind": "station", "targetId": "739", "title": "x" * 301}, 400),
    ({"kind": "station", "targetId": "739", "note": "x" * 2001}, 400),
    ([1, 2], 400),
])
def test_input_validation(users, body, status):
    a, _, _, _ = users
    assert a.post("/api/research-reports", json=body).status_code == status


def test_invalid_id_format(users):
    a, _, _, _ = users
    for bad in ("abc", "0", "-1", "1.5", "99999999999"):
        assert a.get(f"/api/research-reports/{bad}").status_code == 400, bad


def test_owner_can_delete(users):
    a, _, _, eid = users
    assert a.delete(f"/api/research-reports/{eid}").status_code == 200
    assert a.get(f"/api/research-reports/{eid}").status_code == 404
