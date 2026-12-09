"""
Alert acknowledgement API (Next.js + FastAPI + Postgres running).
    TERRASENSE_BASE_URL=http://localhost:3000 pytest tests/integration/test_acknowledgements.py -v
"""
import os
import uuid

import httpx
import pytest

BASE = os.environ.get("TERRASENSE_BASE_URL", "http://localhost:3000")
ORIGIN = {"Origin": BASE}


def _up():
    try:
        return httpx.get(f"{BASE}/api/py/health", timeout=5).status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _up(), reason="Next.js and FastAPI must be running")


def _client(label):
    c = httpx.Client(base_url=BASE, headers=ORIGIN, timeout=20)
    r = c.post("/api/auth/sign-up/email", json={"email": f"ack-{label}-{uuid.uuid4().hex[:8]}@example.test",
                                                "password": "Test-password-123", "name": label})
    assert r.status_code == 200, r.text
    c.headers["Cookie"] = "; ".join(sc.split(";", 1)[0] for sc in r.headers.get_list("set-cookie"))
    c.cookies.clear()
    return c


@pytest.fixture(scope="module")
def ctx():
    a, b = _client("a"), _client("b")
    alert_id = httpx.get(f"{BASE}/api/py/alerts?mode=demo").json()["alerts"][0]["id"]
    yield a, b, alert_id
    a.close(); b.close()


def test_anonymous_cannot_list_or_acknowledge(ctx):
    _, _, alert_id = ctx
    assert httpx.get(f"{BASE}/api/acknowledgements?mode=demo").status_code == 401
    r = httpx.post(f"{BASE}/api/acknowledgements", headers=ORIGIN, json={"alertId": alert_id, "dataMode": "demo"})
    assert r.status_code == 401


def test_acknowledge_records_once_and_is_idempotent(ctx):
    a, _, alert_id = ctx
    r1 = a.post("/api/acknowledgements", json={"alertId": alert_id, "dataMode": "demo", "note": "seen at shift start"})
    assert r1.status_code == 201 and r1.json()["created"] is True
    ack = r1.json()["acknowledgement"]
    assert ack["alertId"] == alert_id and ack["note"] == "seen at shift start"
    station, rule = alert_id.split(":")
    assert ack["stationId"] == station and ack["ruleId"] == rule
    r2 = a.post("/api/acknowledgements", json={"alertId": alert_id, "dataMode": "demo"})
    assert r2.status_code == 200 and r2.json()["created"] is False
    assert r2.json()["acknowledgement"]["id"] == ack["id"]


def test_acknowledgements_are_private_to_each_user(ctx):
    a, b, alert_id = ctx
    a.post("/api/acknowledgements", json={"alertId": alert_id, "dataMode": "demo"})
    assert alert_id in [x["alertId"] for x in a.get("/api/acknowledgements?mode=demo").json()["acknowledgements"]]
    assert alert_id not in [x["alertId"] for x in b.get("/api/acknowledgements?mode=demo").json()["acknowledgements"]]


@pytest.mark.parametrize("alert_id", ["riverbend:NOT-A-RULE", "nowhere:STAGE-DANGER"])
def test_inactive_or_unknown_alert_rejected(ctx, alert_id):
    a, _, _ = ctx
    assert a.post("/api/acknowledgements", json={"alertId": alert_id, "dataMode": "demo"}).status_code == 404


@pytest.mark.parametrize("payload", [
    {"alertId": "x", "dataMode": "demo"},
    {"alertId": "riverbend:STAGE-APPROACH", "dataMode": "live"},
    {"alertId": "<script>:X", "dataMode": "demo"},
    {"alertId": "riverbend:STAGE-APPROACH"},
])
def test_invalid_payload_rejected(ctx, payload):
    a, _, _ = ctx
    assert a.post("/api/acknowledgements", json=payload).status_code == 400


def test_operational_acknowledgement_refused_without_operational_alerts(ctx):
    a, _, alert_id = ctx
    assert a.post("/api/acknowledgements", json={"alertId": alert_id, "dataMode": "operational"}).status_code == 409
