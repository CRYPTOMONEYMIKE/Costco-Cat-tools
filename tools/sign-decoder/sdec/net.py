"""Read-only Solana JSON-RPC access for Sign Decoder.

- getTransaction (jsonParsed, maxSupportedTransactionVersion 1) for a transaction signature.
- simulateTransaction (sigVerify false, replaceRecentBlockhash true, innerInstructions true) for a pasted raw
  transaction. Simulation never signs or sends anything.
- Fixed https allow-list (the web app's publicnode endpoint first, then public fallbacks), redirects refused,
  JSON required, response size cap, timeouts. Only a validated signature or the pasted transaction bytes are sent.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

SOLANA_RPCS = [
    "https://solana-rpc.publicnode.com",
    "https://api.mainnet-beta.solana.com",
    "https://solana.drpc.org",
]
TIMEOUT_S = 12
MAX_BYTES = 8_000_000
UA = "CostcoCat-sign-decoder/1.0"
READ_METHODS = {"getTransaction", "simulateTransaction"}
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
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked below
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


def _with_fallback(method, params, transport=None):
    last = None
    for endpoint in SOLANA_RPCS:
        try:
            if transport is not None:
                return transport(endpoint, method, params)
            return rpc_post(endpoint, method, params)
        except LookupError_ as e:
            last = e
        except Exception as e:  # transport fakes may raise anything; never leak details
            last = LookupError_(type(e).__name__, "network")
    raise last or LookupError_("no endpoint", "network")


def fetch_transaction(signature, transport=None):
    return _with_fallback("getTransaction", [signature, {"encoding": "jsonParsed", "commitment": "confirmed",
                                                         "maxSupportedTransactionVersion": 1}], transport)


def simulate_raw_transaction(base64_tx, transport=None):
    result = _with_fallback("simulateTransaction", [base64_tx, {
        "encoding": "base64", "sigVerify": False, "replaceRecentBlockhash": True, "commitment": "confirmed",
        "innerInstructions": True}], transport)
    value = (result or {}).get("value") if isinstance(result, dict) else None
    if not isinstance(value, dict):
        raise LookupError_("simulation returned no value", "upstream")
    return {"ok": value.get("err") is None, "err": value.get("err"), "logs": value.get("logs") or [],
            "unitsConsumed": value.get("unitsConsumed"), "innerInstructions": value.get("innerInstructions"),
            "accounts": value.get("accounts")}


def friendly_error(error):
    status = getattr(error, "status", None)
    http = getattr(error, "http_status", None)
    if http == 429 or status == "rate_limit":
        return "the public Solana lookup is rate-limiting requests"
    if status == "timeout":
        return "the public Solana lookup timed out"
    return "the public Solana lookup could not be reached"
