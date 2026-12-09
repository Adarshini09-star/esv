"""
Report access-control tests, run against a running Next.js server backed by Postgres.

    TERRASENSE_BASE_URL=http://localhost:3000 pytest tests/integration/test_reports_security.py -v

Each test run signs up two fresh users (A and B) through Better Auth.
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
    c = httpx.Client(base_url=BASE, headers=ORIGIN, timeout=20)
    email = f"sec-{label}-{uuid.uuid4().hex[:10]}@example.test"
    r = c.post("/api/auth/sign-up/email",
               json={"email": email, "password": "Test-password-123", "name": f"User {label}"})
    assert r.status_code == 200, f"sign-up failed for {label}: {r.status_code} {r.text[:200]}"
    # A production build marks the session cookie Secure, which httpx will not send over plain
    # http on localhost. Carry the cookies explicitly instead.
    jar = "; ".join(sc.split(";", 1)[0] for sc in r.headers.get_list("set-cookie"))
    c.headers["Cookie"] = jar
    c.cookies.clear()
    me = c.get("/api/auth/get-session").json()
    assert me and me["user"]["email"] == email
    return c


def _report_payload(title: str) -> dict:
    return {"title": title, "location": "Riverbend District", "summary": "security test",
            "riskLevel": "Moderate", "riskScore": 40, "decision": "test", "recommendation": "test",
            "dataMode": "demo"}


@pytest.fixture(scope="module")
def users():
    a, b = _signed_in_client("a"), _signed_in_client("b")
    r = a.post("/api/reports", json=_report_payload("A private report"))
    assert r.status_code == 201, r.text
    report_id = r.json()["report"]["id"]
    yield a, b, report_id
    a.close(); b.close()


def test_owner_can_list_and_read_own_report(users):
    a, _, rid = users
    ids = [r["id"] for r in a.get("/api/reports").json()["reports"]]
    assert rid in ids
    assert a.get(f"/api/reports/{rid}").status_code == 200


def test_other_user_cannot_see_report_in_list(users):
    _, b, rid = users
    ids = [r["id"] for r in b.get("/api/reports").json()["reports"]]
    assert rid not in ids


def test_other_user_cannot_read_report(users):
    _, b, rid = users
    assert b.get(f"/api/reports/{rid}").status_code == 404


def test_other_user_cannot_delete_report(users):
    a, b, rid = users
    assert b.delete(f"/api/reports/{rid}").status_code == 404
    assert a.get(f"/api/reports/{rid}").status_code == 200, "report must survive B's delete attempt"


def test_anonymous_cannot_list_reports():
    r = httpx.get(f"{BASE}/api/reports", timeout=20)
    assert r.status_code == 401


def test_anonymous_cannot_read_report(users):
    _, _, rid = users
    assert httpx.get(f"{BASE}/api/reports/{rid}", timeout=20).status_code == 401


def test_anonymous_cannot_delete_report(users):
    a, _, rid = users
    assert httpx.delete(f"{BASE}/api/reports/{rid}", headers=ORIGIN, timeout=20).status_code == 401
    assert a.get(f"/api/reports/{rid}").status_code == 200, "report must survive anonymous delete"


def test_anonymous_cannot_create_report():
    r = httpx.post(f"{BASE}/api/reports", json=_report_payload("anon"), headers=ORIGIN, timeout=20)
    assert r.status_code == 401


def test_owner_can_delete_own_report(users):
    a, _, _ = users
    rid = a.post("/api/reports", json=_report_payload("to delete")).json()["report"]["id"]
    assert a.delete(f"/api/reports/{rid}").status_code == 200
    assert a.get(f"/api/reports/{rid}").status_code == 404


def test_owner_cannot_be_set_from_request_body(users):
    """The owner comes from the session. A userId in the body must be ignored."""
    a, b, _ = users
    b_id = b.get("/api/auth/get-session").json()["user"]["id"]
    r = a.post("/api/reports", json={**_report_payload("spoof attempt"), "userId": b_id})
    assert r.status_code == 201
    created = r.json()["report"]
    assert created["userId"] != b_id
    assert created["id"] not in [x["id"] for x in b.get("/api/reports").json()["reports"]]


@pytest.mark.parametrize("bad_id", ["abc", "-1", "0", "1.5", "99999999999", "1;DROP TABLE saved_reports"])
def test_malformed_report_ids_rejected(users, bad_id):
    a, _, _ = users
    assert a.get(f"/api/reports/{bad_id}").status_code in (400, 404)
    assert a.delete(f"/api/reports/{bad_id}").status_code in (400, 404)


def test_invalid_data_mode_rejected(users):
    a, _, _ = users
    r = a.post("/api/reports", json={**_report_payload("bad mode"), "dataMode": "live"})
    assert r.status_code == 400
    r = a.post("/api/reports", json={k: v for k, v in _report_payload("no mode").items() if k != "dataMode"})
    assert r.status_code == 400


def test_saved_report_records_data_mode(users):
    a, _, _ = users
    rid = a.post("/api/reports", json=_report_payload("mode check")).json()["report"]["id"]
    assert a.get(f"/api/reports/{rid}").json()["report"]["dataMode"] == "demo"
