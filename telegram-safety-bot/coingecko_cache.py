#!/usr/bin/env python3
"""Shared bounded cache and request pacing for CoinGecko reads (medium tools round review, finding 5).

Successful JSON responses are cached for CACHE_SECONDS. Requests are spaced by MIN_GAP_SECONDS.
After HTTP 429, requests pause for the Retry-After time (capped), and the error is raised to the caller.
"""
import email.utils
import threading
import time
import urllib.error

CACHE_SECONDS = 45.0
MIN_GAP_SECONDS = 0.25
MAX_ENTRIES = 500
MAX_BACKOFF = 120.0

_LOCK = threading.Lock()
_CACHE = {}
_STATE = {"last": 0.0, "blocked_until": 0.0}
# v3 N5: one lock per URL so identical concurrent requests share a single fetch.
_URL_LOCKS = {}
_URL_WAITERS = {}


def _retry_after(err):
    try:
        raw = err.headers.get("Retry-After") if err.headers else None
    except Exception:  # noqa: BLE001
        raw = None
    if raw:
        try:
            return max(1.0, min(MAX_BACKOFF, float(raw)))
        except ValueError:
            try:
                when = email.utils.parsedate_to_datetime(raw).timestamp()
                return max(1.0, min(MAX_BACKOFF, when - time.time()))
            except Exception:  # noqa: BLE001
                pass
    return 30.0


def _fresh(url, now):
    hit = _CACHE.get(url)
    if hit and now - hit[0] < CACHE_SECONDS:
        return True, hit[1]
    return False, None


def peek(url):
    """v3 N6: (True, data) when a fresh cached answer exists, without fetching or pacing."""
    with _LOCK:
        return _fresh(url, time.monotonic())


def cached(url, fetch):
    with _LOCK:
        ok, data = _fresh(url, time.monotonic())
        if ok:
            return data
        if time.monotonic() < _STATE["blocked_until"]:
            raise urllib.error.URLError("coingecko backoff")
        lock = _URL_LOCKS.get(url)
        if lock is None:
            lock = _URL_LOCKS[url] = threading.Lock()
        _URL_WAITERS[url] = _URL_WAITERS.get(url, 0) + 1
    try:
        with lock:
            return _fetch_locked(url, fetch)
    finally:
        with _LOCK:
            _URL_WAITERS[url] -= 1
            if _URL_WAITERS[url] <= 0:
                _URL_WAITERS.pop(url, None)
                _URL_LOCKS.pop(url, None)


def _fetch_locked(url, fetch):
    with _LOCK:
        now = time.monotonic()
        ok, data = _fresh(url, now)
        if ok:
            return data
        if now < _STATE["blocked_until"]:
            raise urllib.error.URLError("coingecko backoff")
        wait = _STATE["last"] + MIN_GAP_SECONDS - now
        _STATE["last"] = max(now, _STATE["last"] + MIN_GAP_SECONDS)
    if wait > 0:
        time.sleep(min(wait, 5.0))
        with _LOCK:  # v3 N5: a 429 may have started while this request waited for its pacing delay
            if time.monotonic() < _STATE["blocked_until"]:
                raise urllib.error.URLError("coingecko backoff")
    try:
        data = fetch(url)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            with _LOCK:  # v3 N5: a shorter later 429 never shortens an existing backoff
                _STATE["blocked_until"] = max(_STATE["blocked_until"], time.monotonic() + _retry_after(e))
        raise
    with _LOCK:
        if len(_CACHE) >= MAX_ENTRIES:
            oldest = sorted(_CACHE.items(), key=lambda kv: kv[1][0])[: MAX_ENTRIES // 5]
            for key, _ in oldest:
                _CACHE.pop(key, None)
        _CACHE[url] = (time.monotonic(), data)
    return data


def clear():
    with _LOCK:
        _CACHE.clear()
        _STATE["blocked_until"] = 0.0
        _STATE["last"] = 0.0
