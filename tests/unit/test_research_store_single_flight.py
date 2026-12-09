"""Research store cold start (3 December 2026): simultaneous first requests share one store build."""
import pathlib
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import backend.research.service as RS                                                    # noqa: E402


@pytest.fixture()
def cold_store(monkeypatch):
    """Start with no store; put the original back afterwards."""
    saved = RS._store
    monkeypatch.setattr(RS, "_store", None)
    yield
    RS._store = saved


def test_simultaneous_first_requests_build_the_store_once(cold_store, monkeypatch):
    built, real = [], RS.ResearchStore

    def counting(*a, **kw):
        built.append(threading.get_ident())
        time.sleep(0.2)                                                   # widen the race window
        return real(*a, **kw)
    monkeypatch.setattr(RS, "ResearchStore", counting)
    with ThreadPoolExecutor(6) as ex:
        stores = list(ex.map(lambda _: RS.get_store(), range(6)))
    assert len(built) == 1
    assert all(s is stores[0] for s in stores)
    assert stores[0]._station_list is not None and stores[0]._elig is not None      # warmed before anyone received it
    assert RS.get_store() is stores[0]                                    # later calls reuse it


def test_store_is_published_only_after_the_station_list_is_warm(cold_store, monkeypatch):
    seen, real = [], RS.ResearchStore

    class Slow(real):
        def station_list(self):
            time.sleep(0.3)
            return super().station_list()
    monkeypatch.setattr(RS, "ResearchStore", Slow)
    t = threading.Thread(target=RS.get_store); t.start()
    time.sleep(0.1)
    seen.append(RS._store)                                               # mid-build: nothing published yet
    t.join()
    assert seen == [None] and RS._store is not None and RS._store._station_list is not None


def test_a_failed_build_is_not_cached_and_the_error_reaches_the_caller(cold_store, monkeypatch):
    calls, real = {"n": 0}, RS.ResearchStore

    def flaky(*a, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise FileNotFoundError("research data missing")
        return real(*a, **kw)
    monkeypatch.setattr(RS, "ResearchStore", flaky)
    with pytest.raises(FileNotFoundError):
        RS.get_store()
    assert RS._store is None
    assert RS.get_store() is not None and calls["n"] == 2


def test_research_api_responses_keep_their_shape(cold_store):
    from fastapi.testclient import TestClient
    import backend.main as main
    c = TestClient(main.app)
    st = c.get("/research/stations")
    assert st.status_code == 200 and set(st.json()) == {"items", "live_data"} and st.json()["live_data"] is False
    assert len(st.json()["items"]) == len(RS.get_store().stations)
    assert c.get("/research/meta").status_code == 200
    assert c.get("/research/stations/739").status_code == 200
    assert c.get("/research/stations/99999").status_code == 404                # error handling unchanged
    s = RS.get_store()
    assert s.station_list() is s.station_list()                               # the cached list, as before
