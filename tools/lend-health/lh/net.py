"""Read-only HTTP JSON client for lend-health.

- Only the fixed public Jupiter Lend host is contacted, over https, redirects refused.
- The wallet is validated as a 32-byte base58 public key before it is placed in the query string.
- Strict timeout, whole-body deadline, size cap. No API keys. Short in-memory cache.
"""
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

JUP_HOST = "lite-api.jup.ag"
ALLOWED_HOSTS = {JUP_HOST}
POSITIONS_PATH = "/lend/v1/borrow/positions"
TIMEOUT = 10
TOTAL_DEADLINE = 20
MAX_BYTES = 6_000_000
CACHE_SECONDS = 30
UA = "CostcoCat-lend-health/1.0"
WALLET_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")

_cache = {}
_lock = threading.Lock()


class NetError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise NetError("redirect refused")


_opener = urllib.request.build_opener(_NoRedirect)


def _check_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or p.username or p.password or p.port:
        raise NetError("endpoint not allowed")


def get_json(url, timeout=TIMEOUT):
    _check_url(url)
    now = time.monotonic()
    with _lock:
        hit = _cache.get(url)
        if hit and now - hit[0] < CACHE_SECONDS:
            return hit[1]
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"}, method="GET")  # noqa: S310
    try:
        started = time.monotonic()
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked above
            if getattr(r, "status", 200) != 200:
                raise NetError("HTTP %s" % getattr(r, "status", "?"))
            chunks, size = [], 0
            reader = getattr(r, "read1", r.read)
            while True:
                if time.monotonic() - started > TOTAL_DEADLINE:
                    raise NetError("response too slow")
                part = reader(65536)
                if not part:
                    break
                size += len(part)
                if size > MAX_BYTES:
                    raise NetError("response too large")
                chunks.append(part)
        data = json.loads(b"".join(chunks).decode("utf-8"))
    except NetError:
        raise
    except (urllib.error.URLError, OSError, ValueError, UnicodeDecodeError) as e:
        raise NetError("%s: %s" % (type(e).__name__, str(e)[:120])) from e
    with _lock:
        if len(_cache) > 500:
            _cache.clear()
        _cache[url] = (time.monotonic(), data)
    return data


def clear_cache():
    with _lock:
        _cache.clear()


def fetch_positions(wallet):
    if not WALLET_RE.match(wallet or ""):
        raise NetError("invalid wallet")
    url = "https://%s%s?users=%s" % (JUP_HOST, POSITIONS_PATH, urllib.parse.quote(wallet, safe=""))
    data = get_json(url)
    if not isinstance(data, list):
        raise NetError("position list was not an array")
    return data
