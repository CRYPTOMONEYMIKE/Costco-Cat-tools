"""Read-only Solana RPC client (port of nonce-guard web v2 src/lib/rpc.ts).

- Primary https://solana-rpc.publicnode.com, fallback https://solana.api.pocket.network (approved v2 endpoints).
- 7 s timeout, 2 retries with 350 ms * attempt backoff; a maxSupportedTransactionVersion error is not retried.
- getTransaction: version 0 first; retries version 1 only when the RPC says a newer version is required; a null
  (missing / pruned) transaction moves straight to the next endpoint (v2 polish fix).
- Read-only methods only. Fixed https allow-list, redirects refused, response size cap, JSON content type required.
"""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from .constants import FALLBACK_RPC, PRIMARY_RPC, RPC_RETRIES, RPC_TIMEOUT_MS
from .nonce_parse import as_record

RPC_TIMEOUT_S = RPC_TIMEOUT_MS / 1000.0
MAX_BYTES = 8_000_000
UA = "CostcoCat-nonce-guard/1.0"
READ_METHODS = {"getAccountInfo", "getSignaturesForAddress", "getTransaction"}
ALLOWED_HOSTS = {urllib.parse.urlsplit(PRIMARY_RPC).hostname, urllib.parse.urlsplit(FALLBACK_RPC).hostname}


class RpcError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RpcError("redirect refused")


_opener = urllib.request.build_opener(_NoRedirect)


def _check_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or p.username or p.password or p.port or p.path not in ("", "/"):
        raise RpcError("endpoint not allowed")


def http_post_json(endpoint, payload, timeout=RPC_TIMEOUT_S):
    """POST JSON-RPC. Returns parsed JSON body. Raises RpcError on any failure."""
    _check_url(endpoint)
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(endpoint, data=data, method="POST", headers={  # noqa: S310
        "Content-Type": "application/json", "Accept": "application/json", "User-Agent": UA})
    try:
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked above
            ctype = (r.headers.get("Content-Type") or "").lower()
            chunks, size = [], 0
            reader = getattr(r, "read1", r.read)
            while True:
                part = reader(65536)
                if not part:
                    break
                size += len(part)
                if size > MAX_BYTES:
                    raise RpcError("response too large")
                chunks.append(part)
    except urllib.error.HTTPError as e:
        raise RpcError("RPC HTTP %s" % e.code) from e
    except RpcError:
        raise
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RpcError("RPC request failed (%s)" % type(e).__name__) from e
    if "json" not in ctype:
        raise RpcError("RPC response was not JSON")
    try:
        return json.loads(b"".join(chunks).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise RpcError("RPC request failed") from e


def needs_higher_transaction_version(message):
    return re.search(r"maxSupportedTransactionVersion", message or "", re.I) is not None


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def preview_data(data):
    if isinstance(data, str):
        return data[:120]
    if isinstance(data, list) and data and isinstance(data[0], str):
        return str(data[0])[:120]
    record = as_record(data)
    if not record:
        return None
    try:
        return json.dumps(record, separators=(",", ":"))[:180]
    except (TypeError, ValueError):
        return None


def snapshot_from_account_info(result):
    root = as_record(result)
    value = root.get("value") if root else None
    if value is None:
        return None
    account = as_record(value)
    if not account:
        return None
    data = account.get("data")
    drec = as_record(data)
    parsed_program = drec.get("program") if drec else None
    return {
        "owner": account.get("owner") if isinstance(account.get("owner"), str) else None,
        "lamports": account.get("lamports") if _is_number(account.get("lamports")) else None,
        "executable": account.get("executable") if isinstance(account.get("executable"), bool) else None,
        "space": account.get("space") if _is_number(account.get("space")) else None,
        "dataPreview": preview_data(data),
        "parsedProgram": parsed_program if isinstance(parsed_program, str) else None,
    }


class NonceGuardClient:
    """Scan dependencies used by scan.scan_wallet (same shape as web v2 ScanDeps)."""

    def __init__(self, transport=None, primary=PRIMARY_RPC, fallback=FALLBACK_RPC, sleep=None, deadline_s=75):
        self.transport = transport or http_post_json
        self.primary = primary
        self.fallback = fallback
        self.sleep = sleep or time.sleep
        self.next_id = 1
        self.calls = []  # (endpoint, method) for tests; only validated public addresses are ever sent
        self.deadline = time.monotonic() + deadline_s if deadline_s else None

    # ---- low level
    def _post(self, endpoint, method, params):
        if method not in READ_METHODS:
            raise RpcError("method not allowed")
        if self.deadline and time.monotonic() > self.deadline:
            raise RpcError("scan took too long")
        self.calls.append((endpoint, method))
        self.next_id += 1
        payload = self.transport(endpoint, {"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params},
                                 RPC_TIMEOUT_S)
        if not isinstance(payload, dict):
            raise RpcError("RPC request failed")
        if payload.get("error"):
            err = payload["error"]
            msg = err.get("message") if isinstance(err, dict) else None
            raise RpcError(str(msg or "RPC error"))
        return payload.get("result")

    def _with_retry(self, endpoint, method, params):
        last = None
        for attempt in range(RPC_RETRIES + 1):
            try:
                return self._post(endpoint, method, params)
            except RpcError as e:
                last = e
                if needs_higher_transaction_version(str(e)):
                    raise
                if self.deadline and time.monotonic() > self.deadline:
                    raise
                if attempt < RPC_RETRIES:
                    self.sleep(0.350 * (attempt + 1))
        raise last if last is not None else RpcError("RPC request failed")

    def rpc_call(self, method, params):
        try:
            return self._with_retry(self.primary, method, params), self.primary
        except RpcError:
            return self._with_retry(self.fallback, method, params), self.fallback

    # ---- ScanDeps
    def get_account_info(self, address, signal=None):
        result, endpoint = self.rpc_call("getAccountInfo", [address, {"encoding": "jsonParsed"}])
        return {"snapshot": snapshot_from_account_info(result), "raw": result, "endpoint": endpoint}

    def get_signatures_for_address(self, address, limit, signal=None):
        result, endpoint = self.rpc_call("getSignaturesForAddress", [address, {"limit": limit}])
        if not isinstance(result, list):
            raise RpcError("Unexpected signatures response")
        signatures = []
        for item in result:
            rec = as_record(item)
            sig = rec.get("signature") if rec else None
            if isinstance(sig, str) and sig:
                signatures.append(sig)
        return {"signatures": signatures, "endpoint": endpoint}

    def _fetch_transaction(self, endpoint, signature, version):
        return self._with_retry(endpoint, "getTransaction",
                                [signature, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": version}])

    def get_transaction(self, signature, signal=None):
        last = None
        for endpoint in (self.primary, self.fallback):
            for version in (0, 1):
                try:
                    result = self._fetch_transaction(endpoint, signature, version)
                    if result is not None:
                        return result
                    last = RpcError("Transaction not found")
                    break  # v2: a null version-0 read means missing, not a newer version requirement
                except RpcError as e:
                    last = e
                    if version == 0 and needs_higher_transaction_version(str(e)):
                        continue
                    break
        raise last if last is not None else RpcError("RPC request failed")
