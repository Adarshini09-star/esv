"""
With FastAPI stopped, the Next.js proxy must return 503 backend_unavailable and no numbers.

    # stop FastAPI first, keep Next.js running
    TERRASENSE_BASE_URL=http://localhost:3000 pytest tests/integration/test_backend_down.py -v
"""
import json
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
    pytest.mark.skipif(_port_open(FASTAPI), reason="FastAPI is running; stop it to run the backend-down tests"),
]

GETS = ["locations?mode=demo", "risk/riverbend?mode=demo", "risk/east-valley?mode=demo",
        "history/riverbend?mode=demo", "alerts/riverbend?mode=demo", "ml/metrics", "risk/riverbend"]


def _numbers(obj):
    if isinstance(obj, bool):
        return []
    if isinstance(obj, (int, float)):
        return [obj]
    if isinstance(obj, dict):
        return [n for v in obj.values() for n in _numbers(v)]
    if isinstance(obj, list):
        return [n for v in obj for n in _numbers(v)]
    return []


@pytest.mark.parametrize("path", GETS)
def test_get_returns_503_without_values(path):
    r = httpx.get(f"{BASE}/api/py/{path}", timeout=30)
    assert r.status_code == 503
    body = r.json()
    assert body["error"] == "backend_unavailable"
    assert _numbers(body) == [], f"numeric values in body: {body}"
    for field in ("flood_probability", "sensor_readings", "decision", "flood", "points", "alerts"):
        assert field not in json.dumps(body)


def test_what_if_returns_503_without_values():
    r = httpx.post(f"{BASE}/api/py/risk/riverbend/what-if?mode=demo", json={"rainfall_24h_mm": 150}, timeout=30)
    assert r.status_code == 503
    assert r.json()["error"] == "backend_unavailable"
    assert _numbers(r.json()) == []
