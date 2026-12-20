"""Tiny stdlib-only HTTP/JSON helper with honest error classification (same style as Phase 9 net.py)."""
import json
import socket
import urllib.error
import urllib.request

USER_AGENT = "CostcoCat-EvmSafetyScanner/1.0 (read-only)"
DEFAULT_TIMEOUT = 12.0


class FetchError(Exception):
    """Raised when a public API could not be read. kind is one of:
    rate_limited, timeout, http_error, network, bad_json."""

    def __init__(self, kind, message, status=None):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status = status


def get_json(url, timeout=DEFAULT_TIMEOUT, headers=None):
    """GET a URL and parse JSON. Raises FetchError (never a raw network exception)."""
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise FetchError("rate_limited", "The public API is rate-limiting requests right now (HTTP 429).", 429)
        raise FetchError("http_error", "The public API returned HTTP %s." % e.code, e.code)
    except socket.timeout:
        raise FetchError("timeout", "The public API took too long to answer (timeout).")
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
            raise FetchError("timeout", "The public API took too long to answer (timeout).")
        raise FetchError("network", "Couldn't reach the public API (%s)." % reason)
    except (TimeoutError, ConnectionError, OSError) as e:
        if isinstance(e, (socket.timeout, TimeoutError)):
            raise FetchError("timeout", "The public API took too long to answer (timeout).")
        raise FetchError("network", "Couldn't reach the public API (%s)." % e)
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        raise FetchError("bad_json", "The public API sent back data that couldn't be read as JSON.")
