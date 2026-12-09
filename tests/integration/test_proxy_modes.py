"""
Through the Next.js proxy with FastAPI running: demo data is labelled, operational requests are refused,
and backend status codes pass through unchanged.

    TERRASENSE_BASE_URL=http://localhost:3000 pytest tests/integration/test_proxy_modes.py -v
"""
import os
import re
import socket

import httpx
import pytest

BASE = os.environ.get("TERRASENSE_BASE_URL", "http://localhost:3000")
FASTAPI = os.environ.get("FASTAPI_URL", "http://127.0.0.1:8000")


def _port_open(url: str) -> bool:
    host, port = re.match(r"https?://([^:/]+):(\d+)", url).groups()
    try:
        with socket.create_connection((host, int(port)), timeout=1):
            return True
    except OSError:
        return False


pytestmark = [
    pytest.mark.skipif(not _port_open(BASE), reason=f"Next.js not running at {BASE}"),
    pytest.mark.skipif(not _port_open(FASTAPI), reason="FastAPI not running"),
]


@pytest.mark.parametrize("path", ["locations", "risk/riverbend", "history/riverbend", "alerts/riverbend"])
def test_operational_view_gets_no_demo_data(path):
    for q in ("", "?mode=operational"):
        r = httpx.get(f"{BASE}/api/py/{path}{q}", timeout=30)
        assert r.status_code == 503
        assert r.json()["detail"]["code"] == "operational_data_unavailable"
        assert "sensor_readings" not in r.text and "flood_probability" not in r.text


def test_demo_data_labelled_through_proxy():
    d = httpx.get(f"{BASE}/api/py/risk/riverbend?mode=demo", timeout=30).json()
    assert d["data_mode"] == "demo" and d["provenance"]["source_type"] == "demo"
    assert d["decision_engine"]["actionable"] is False
    assert d["flood"]["ml_prediction"]["model"]["training_data"] == "synthetic"


def test_status_passthrough():
    assert httpx.get(f"{BASE}/api/py/risk/nowhere?mode=demo", timeout=30).status_code == 404
    assert httpx.get(f"{BASE}/api/py/risk/riverbend?mode=live", timeout=30).status_code == 422


def test_path_injection_rejected():
    r = httpx.get(f"{BASE}/api/py/..%2F..%2Fetc%2Fpasswd", timeout=30)
    assert r.status_code in (400, 404)


def test_operational_page_and_demo_page():
    # Stage 8: "/" is the public platform overview; the Phase 0 views are archived under /legacy and old addresses redirect.
    # "/" is now the public landing page; the platform overview moved to /overview
    r = httpx.get(f"{BASE}/", follow_redirects=False, timeout=30)
    assert r.status_code == 200 and "Understand the past." in r.text and "not live alerts" in r.text
    r = httpx.get(f"{BASE}/overview", follow_redirects=False, timeout=30)
    assert r.status_code == 200 and "Historical Flood Intelligence and Decision-Support Platform" in r.text
    # Signed out: the archived operational view still redirects to sign-in (and returns there afterwards)
    r = httpx.get(f"{BASE}/legacy/dashboard", follow_redirects=False, timeout=30)
    assert r.status_code in (302, 307) and r.headers["location"].endswith("/sign-in?next=%2Flegacy%2Fdashboard")
    r = httpx.get(f"{BASE}/legacy/dashboard?guest=true", follow_redirects=False, timeout=30)
    assert r.status_code in (302, 307) and r.headers["location"].endswith("/legacy/demo")
    r = httpx.get(f"{BASE}/demo", follow_redirects=False, timeout=30)
    assert r.status_code in (307, 308) and r.headers["location"].endswith("/legacy/demo")
    r = httpx.get(f"{BASE}/legacy/demo", timeout=30)
    assert r.status_code == 200
    r = httpx.get(f"{BASE}/research?station=739&event=739-75", follow_redirects=False, timeout=30)
    assert r.status_code in (307, 308) and r.headers["location"].endswith("/stations?station=739&event=739-75")
    r = httpx.get(f"{BASE}/research/limitations", follow_redirects=False, timeout=30)
    assert r.status_code in (307, 308) and r.headers["location"].endswith("/model#limitations")
