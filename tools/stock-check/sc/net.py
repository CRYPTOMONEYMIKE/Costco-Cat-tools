"""Read-only network client for stock-check.

- Fixed allow-listed public hosts only: Jupiter lite token search (GET) and public Solana RPC
  getAccountInfo (POST, read-only). https only, redirects refused, timeouts, size caps, 60 s cache.
- The user input only ever goes into a URL-encoded query string or a JSON-RPC param after validation.
- No API keys.
"""
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

JUP_HOST = "lite-api.jup.ag"
RPC_HOSTS = ("solana-rpc.publicnode.com", "solana.api.pocket.network")
ALLOWED_HOSTS = {JUP_HOST, *RPC_HOSTS}
TIMEOUT = 8
TOTAL_DEADLINE = 20
MAX_BYTES = 4_000_000
CACHE_SECONDS = 60
UA = "CostcoCat-stock-check/1.0"

MINT_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
TICKER_RE = re.compile(r"^[A-Za-z0-9._\-]{1,20}$")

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


def _request(url, body=None):
    _check_url(url)
    key = url + ("|" + body.decode() if body else "")
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < CACHE_SECONDS:
            return hit[1]
    headers = {"User-Agent": UA, "Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST" if body is not None else "GET")  # noqa: S310
    try:
        started = time.monotonic()
        with _opener.open(req, timeout=TIMEOUT) as r:  # nosec B310 - https + allow-listed host checked above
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
        _cache[key] = (time.monotonic(), data)
    return data


def clear_cache():
    with _lock:
        _cache.clear()


def jup_search(query):
    q = str(query or "").strip()
    if not (TICKER_RE.match(q) or MINT_RE.match(q)):
        raise NetError("bad search query")
    url = "https://%s/tokens/v2/search?query=%s" % (JUP_HOST, urllib.parse.quote(q, safe=""))
    data = _request(url)
    if not isinstance(data, list):
        raise NetError("unexpected Jupiter search response")
    return [t for t in data if isinstance(t, dict) and isinstance(t.get("id"), str)]


def mint_account(mint):
    """getAccountInfo jsonParsed. Returns {"owner": str, "info": dict} for a mint, None if the account
    does not exist, or raises NetError if every RPC failed. Raises ValueError if it is not a mint."""
    if not MINT_RE.match(mint or ""):
        raise NetError("bad mint")
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "getAccountInfo",
                       "params": [mint, {"encoding": "jsonParsed"}]}).encode()
    last = None
    for host in RPC_HOSTS:
        try:
            data = _request("https://%s/" % host, body)
            if not isinstance(data, dict) or data.get("error"):
                raise NetError("RPC error")
            value = ((data.get("result") or {}).get("value"))
            if value is None:
                return None
            parsed = ((value.get("data") or {}) if isinstance(value.get("data"), dict) else {}).get("parsed")
            if not isinstance(parsed, dict) or parsed.get("type") != "mint":
                raise ValueError("not a mint")
            info = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}
            return {"owner": str(value.get("owner") or ""), "info": info}
        except ValueError:
            raise
        except NetError as e:
            last = e
    raise last or NetError("RPC unavailable")
