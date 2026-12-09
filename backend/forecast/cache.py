"""A thread-safe, single-flight cache for the forecasting data loads (3 December 2026).

FastAPI runs the forecast endpoints in a thread pool. The page asks for occurrence, level and inputs at the same time,
and with plain functools.lru_cache each of those first requests missed the cache and repeated the same expensive load
(about 3 s each, 9.7 s together on a cold API). `single_flight` keeps lru_cache's behaviour but holds one lock per
argument tuple, so the first caller loads and every simultaneous caller waits for that one result."""
from __future__ import annotations

import threading
from functools import lru_cache, wraps


def single_flight(maxsize: int = 1):
    def deco(fn):
        cached = lru_cache(maxsize=maxsize)(fn)
        guard, locks = threading.Lock(), {}

        @wraps(fn)
        def wrapper(*args):
            with guard:
                lock = locks.setdefault(args, threading.Lock())
            with lock:
                return cached(*args)

        def cache_clear():
            with guard:
                cached.cache_clear()
                locks.clear()

        wrapper.cache_clear, wrapper.cache_info = cache_clear, cached.cache_info
        return wrapper
    return deco
