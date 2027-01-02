"""HTTPS transport for Rug-Check Scorecard.

Only HTTPS GET to api.rugcheck.xyz and api.dexscreener.com is allowed (the same public endpoints as the web app).
Redirects are refused, responses are size-capped, and every request has a timeout. Tests and parity runs inject
their own transport, so nothing here is called offline."""
import json
import socket
import urllib.error
import urllib.parse
import urllib.request

ALLOWED_GET_HOSTS = ("api.rugcheck.xyz", "api.dexscreener.com")
MAX_BYTES = 6_000_000


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def _read(resp):
    chunks, size = [], 0
    while True:
        chunk = resp.read(65536)
        if not chunk:
            break
        size += len(chunk)
        if size > MAX_BYTES:
            return None, True
        chunks.append(chunk)
    raw = b"".join(chunks)
    try:
        return json.loads(raw.decode("utf-8")), False
    except Exception:  # noqa: BLE001
        return None, True


def live_fetch(url, timeout_ms=8000):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_GET_HOSTS:
        raise ValueError("blocked host")
    req = urllib.request.Request(url, method="GET", headers={  # noqa: S310 - https + allow-list enforced above
        "Accept": "application/json", "User-Agent": "CostcoCat-rug-check-scorecard/1.0"})
    timeout_s = max(0.5, float(timeout_ms) / 1000.0)
    try:
        with _opener.open(req, timeout=timeout_s) as resp:  # noqa: S310 - https + allow-list enforced above
            body, bad = _read(resp)
            return {"status": resp.status, "body": body, "bad_json": bad}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "body": None, "bad_json": True}
    except (socket.timeout, TimeoutError):
        raise TimeoutError("timed out") from None
    except urllib.error.URLError as e:
        if isinstance(getattr(e, "reason", None), (socket.timeout, TimeoutError)):
            raise TimeoutError("timed out") from None
        raise ConnectionError("unavailable") from None
