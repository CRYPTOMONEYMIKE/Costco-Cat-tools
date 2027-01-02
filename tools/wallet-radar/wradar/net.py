"""Read-only network access for Wallet Radar.

- Solana: JSON-RPC POST getTokenAccountsByOwner (SPL Token + Token-2022) and getMultipleAccounts (jsonParsed).
  Endpoints are the web app's server list (lib/solanaScan.ts), tried in order.
- EVM: GET the public GoPlus token approval security API (lib/evmScan.ts).
- Fixed https allow-list, redirects refused, JSON content type required, response size cap, timeouts.
- Only validated public addresses are ever sent. No keys, no signing, no wallet connect.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

SOLANA_RPCS = [
    "https://api.mainnet-beta.solana.com",
    "https://api.mainnet.solana.com",
    "https://solana.dad",
    "https://rpc.aex402.com/",
]
GOPLUS_HOST = "api.gopluslabs.io"
TIMEOUT_S = 12
MAX_BYTES = 12_000_000
UA = "CostcoCat-wallet-radar/1.0"
READ_METHODS = {"getTokenAccountsByOwner", "getMultipleAccounts"}
ALLOWED_RPC_HOSTS = {urllib.parse.urlsplit(u).hostname for u in SOLANA_RPCS}


class LookupError_(Exception):
    def __init__(self, message, status=None, http_status=None):
        super().__init__(message)
        self.status = status
        self.http_status = http_status


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise LookupError_("redirect refused", "network")


_opener = urllib.request.build_opener(_NoRedirect)


def _read(resp):
    ctype = (resp.headers.get("Content-Type") or "").lower()
    chunks, size = [], 0
    reader = getattr(resp, "read1", resp.read)
    while True:
        part = reader(65536)
        if not part:
            break
        size += len(part)
        if size > MAX_BYTES:
            raise LookupError_("response too large", "upstream")
        chunks.append(part)
    if "json" not in ctype:
        raise LookupError_("response was not JSON", "upstream")
    try:
        return json.loads(b"".join(chunks).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise LookupError_("response was not JSON", "upstream") from e


def _open(req, timeout):
    try:
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked by callers
            return _read(r)
    except urllib.error.HTTPError as e:
        raise LookupError_("HTTP %s" % e.code, None, e.code) from e
    except LookupError_:
        raise
    except TimeoutError as e:
        raise LookupError_("timeout", "timeout") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        reason = getattr(e, "reason", None)
        if isinstance(reason, TimeoutError) or "timed out" in str(e).lower():
            raise LookupError_("timeout", "timeout") from e
        raise LookupError_("network error (%s)" % type(e).__name__, "network") from e


def rpc_post(endpoint, method, params, timeout=TIMEOUT_S):
    """POST one read-only JSON-RPC call. Returns the 'result' value or raises LookupError_."""
    if method not in READ_METHODS:
        raise LookupError_("method not allowed", "invalid")
    p = urllib.parse.urlsplit(endpoint)
    if p.scheme != "https" or p.hostname not in ALLOWED_RPC_HOSTS or p.username or p.password or p.port \
            or p.path not in ("", "/"):
        raise LookupError_("endpoint not allowed", "network")
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode("utf-8")
    req = urllib.request.Request(endpoint, data=body, method="POST", headers={  # noqa: S310
        "Content-Type": "application/json", "Accept": "application/json", "User-Agent": UA})
    payload = _open(req, timeout)
    if isinstance(payload, dict) and payload.get("error"):
        err = payload["error"] if isinstance(payload["error"], dict) else {}
        msg = err.get("message") if isinstance(err.get("message"), str) else ""
        code = err.get("code")
        if code == 429 or "rate" in msg.lower() or "too many" in msg.lower():
            raise LookupError_(msg or "rate limited", "rate_limit")
        raise LookupError_(msg or ("RPC error %s" % (code if code is not None else "")).strip(), "upstream")
    return payload.get("result") if isinstance(payload, dict) else None


def goplus_url(chain_id, address):
    return "https://%s/api/v2/token_approval_security/%s?addresses=%s" % (
        GOPLUS_HOST, urllib.parse.quote(str(chain_id), safe=""), urllib.parse.quote(address, safe=""))


def goplus_get(chain_id, address, timeout=TIMEOUT_S):
    url = goplus_url(chain_id, address)
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname != GOPLUS_HOST:
        raise LookupError_("endpoint not allowed", "network")
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json", "User-Agent": UA})  # noqa: S310
    return _open(req, timeout)


def classify_lookup_error(error, http_status=None):
    """Port of lib/fallback.ts classifyLookupError."""
    if http_status == 429:
        return "rate_limit", "The public lookup service is rate-limiting requests. Wait a moment and try again."
    if http_status in (403, 401):
        return "forbidden", "The public lookup service refused this request. Trying another public source."
    if http_status and http_status >= 500:
        return "upstream", "The public lookup service had a server error. Trying another public source."
    status = getattr(error, "status", None)
    text = str(error or "").lower()
    if status == "timeout" or "abort" in text or "timeout" in text or "timed out" in text:
        return "timeout", "The public lookup timed out. Check your connection and try again."
    if status == "rate_limit" or "429" in text or "rate" in text:
        return "rate_limit", "The public lookup service is rate-limiting requests. Wait a moment and try again."
    if status == "forbidden" or "403" in text or "forbidden" in text or "blocked" in text:
        return "forbidden", "A public lookup source blocked this request. Trying another public source."
    return "network", "Could not reach a public lookup service. Check your connection and try again."
