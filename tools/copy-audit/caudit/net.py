"""HTTPS transport for Copy-Trader Wallet Audit.

Only https://api.dexscreener.com (GET), https://solana-rpc.publicnode.com and https://api.mainnet-beta.solana.com
(JSON-RPC POST) are allowed. Redirects are refused, responses are size-capped, and every request has a timeout.
Tests and parity runs inject their own transport, so nothing here is called offline."""
import json
import socket
import urllib.error
import urllib.parse
import urllib.request

ALLOWED_GET_HOSTS = ("api.dexscreener.com",)
ALLOWED_RPC_HOSTS = ("solana-rpc.publicnode.com", "api.mainnet-beta.solana.com")
MAX_BYTES = 4_000_000
TIMEOUT_S = 12.0


class HttpResult:
    def __init__(self, status, body=None, bad_json=False, error=None):
        self.status = status          # HTTP status, or 0 for a network failure
        self.body = body              # parsed JSON (may be None)
        self.bad_json = bad_json
        self.error = error            # "network" | "timeout" | None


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


def _do(req, timeout_s):
    try:
        with _opener.open(req, timeout=timeout_s) as resp:  # noqa: S310 - scheme/host checked by callers
            body, bad = _read(resp)
            return HttpResult(resp.status, body, bad)
    except urllib.error.HTTPError as e:
        try:
            body, bad = _read(e)
        except Exception:  # noqa: BLE001
            body, bad = None, True
        return HttpResult(e.code, body, bad)
    except (socket.timeout, TimeoutError):
        return HttpResult(0, error="timeout")
    except urllib.error.URLError as e:
        if isinstance(getattr(e, "reason", None), (socket.timeout, TimeoutError)):
            return HttpResult(0, error="timeout")
        return HttpResult(0, error="network")
    except Exception:  # noqa: BLE001
        return HttpResult(0, error="network")


def http_get_json(url, timeout_s=TIMEOUT_S):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_GET_HOSTS:
        return HttpResult(0, error="network")
    req = urllib.request.Request(url, method="GET", headers={  # noqa: S310 - https + allow-list enforced above
        "Accept": "application/json", "User-Agent": "CostcoCat-copy-audit/1.0"})
    return _do(req, timeout_s)


def rpc_post_json(url, payload, timeout_s=TIMEOUT_S):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_RPC_HOSTS:
        return HttpResult(0, error="network")
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={  # noqa: S310 - https + allow-list enforced above
        "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "CostcoCat-copy-audit/1.0"})
    return _do(req, timeout_s)
