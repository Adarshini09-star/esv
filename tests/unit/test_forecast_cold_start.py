"""Forecast cold start (3 December 2026): concurrent first requests share one data load, and the fast timestamp parser
gives exactly the same instants as the general ISO 8601 parser. TEST FIXTURE values only, except the last test, which
reads the installed real delivery (skipped when none is installed)."""
import pathlib
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.forecast import observations, service                                       # noqa: E402
from backend.forecast.cache import single_flight                                         # noqa: E402


def test_single_flight_loads_once_for_simultaneous_callers():
    calls = []

    @single_flight(maxsize=4)
    def slow(key):
        calls.append(key)
        time.sleep(0.3)
        return {"key": key}

    with ThreadPoolExecutor(8) as ex:
        out = list(ex.map(slow, ["a"] * 6 + ["b"] * 2))
    assert calls.count("a") == 1 and calls.count("b") == 1              # one load per key, however many callers
    assert all(o is out[0] for o in out[:6]) and out[6] is out[7]          # every caller gets the same object
    slow.cache_clear()
    slow("a")
    assert calls.count("a") == 2                                          # cache_clear still works


def test_single_flight_does_not_serialise_different_keys():
    @single_flight(maxsize=4)
    def slow(key):
        time.sleep(0.4)
        return key

    t0 = time.time()
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(slow, ["x", "y", "z"]))
    assert time.time() - t0 < 1.0                                        # 3 different keys load in parallel, not 1.2 s


def test_single_flight_does_not_cache_failures():
    n = {"i": 0}

    @single_flight()
    def flaky():
        n["i"] += 1
        if n["i"] == 1:
            raise OSError("temporary")
        return "ok"

    with pytest.raises(OSError):
        flaky()
    assert flaky() == "ok"


@pytest.mark.parametrize("values", [
    ["2005-08-01T08:00:00+05:30", "2005-08-01T13:00:00+05:30", "2020-02-29T23:00:00+05:30", "1991-01-01T00:00:00+05:30"],
    ["2005-08-01T08:00:00+05:30", "2005-08-01T02:30:00Z"],                       # mixed forms: general parser
    ["2005-08-01T08:00:00.000001+05:30", "2005-08-01T08:00:00+05:30"],          # fractional: general parser
    ["2005-08-01T08:00:00+00:00"],
])
def test_fast_timestamp_parser_equals_the_general_iso_parser(values):
    s = pd.Series(values)
    fast, general = observations.parse_obs_time(s), pd.to_datetime(s, utc=True, format="ISO8601")
    assert fast.equals(general) and str(fast.dtype) == str(general.dtype)


def test_forecast_loaders_use_the_single_flight_cache():
    for fn in (observations._load, service._artifacts, service._iped_for):
        assert hasattr(fn, "cache_clear") and hasattr(fn, "cache_info") and fn.__wrapped__ is not None


REAL = ROOT / "data" / "cwc" / "validated"


@pytest.mark.skipif(not (REAL / "VALIDATION_REPORT.json").exists(), reason="no CWC delivery installed")
def test_real_delivery_fast_parse_identical_and_concurrent_load_happens_once(monkeypatch):
    raw = pd.read_parquet(REAL / "observations.parquet", columns=["obs_time"])["obs_time"]
    assert observations.parse_obs_time(raw).equals(pd.to_datetime(raw, utc=True, format="ISO8601"))
    observations._load.cache_clear()
    reads, real_table = [], observations._table

    def counting(v, name, **kw):
        if name == "observations.csv":
            reads.append(threading.get_ident())
        return real_table(v, name, **kw)
    monkeypatch.setattr(observations, "_table", counting)
    with ThreadPoolExecutor(3) as ex:
        frames = list(ex.map(lambda _: observations._load(str(REAL)), range(3)))
    assert len(reads) == 1 and frames[0] is frames[1] is frames[2] and len(frames[0]) > 600_000
    observations._load.cache_clear()
