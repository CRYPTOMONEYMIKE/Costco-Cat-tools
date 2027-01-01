"""Small read-only Solana JSON-RPC client (stdlib only) for the Phase 16 nonce check.

* Only read methods are allowed (allowlist below). Nothing is ever signed or sent.
* HTTPS only, fixed allowlist of public RPC hosts, redirects refused.
* Optional custom endpoint via env SOLANA_NONCE_RPC_URL; optional Helius via env HELIUS_API_KEY.
  No keys are hardcoded, logged or printed (errors never include the URL query string).
* Response size cap, timeout, and one retry on 429 / 5xx.
"""
from __future__ import annotations

import http.client
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

PUBLIC_RPCS = (
    "https://api.mainnet-beta.solana.com",
    "https://solana-rpc.publicnode.com",
)
HELIUS_HOST = "mainnet.helius-rpc.com"
ALLOWED_HOSTS = {"api.mainnet-beta.solana.com", "solana-rpc.publicnode.com", HELIUS_HOST}

READ_METHODS = frozenset({
    "getAccountInfo",
    "getMultipleAccounts",
    "getProgramAccounts",
    "getSignaturesForAddress",
    "getTransaction",
    "getBalance",
})

MAX_RESPONSE_BYTES = 4 * 1024 * 1024
UNRELIABLE_EMPTY_HOSTS = {"solana-rpc.publicnode.com"}
DEFAULT_TIMEOUT = 12
MIN_CALL_TIMEOUT = 0.2
USER_AGENT = "CostcoCatSafetyBot/1.0 (+https://costcocat.com)"


class RpcError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        raise RpcError("redirect_blocked", "RPC redirect refused.")


def _ip_literal_kind(host: str) -> str:
    import ipaddress
    h = (host or "").strip("[]")
    try:
        ipaddress.ip_address(h)
        return "ip"
    except ValueError:
        pass
    if h.replace(".", "").isdigit() or h.lower().startswith("0x"):
        return "ip"
    return "hostname"


# Low (v4 #6): Unicode dot lookalikes (U+3002, U+FF0E, U+FF61) are treated as ASCII dots.
_UNICODE_DOTS = str.maketrans({"。": ".", "．": ".", "｡": "."})


def normalize_host(h: str) -> str:
    """Lower-case, map Unicode dots to '.', and drop trailing dots."""
    return (h or "").strip().lower().translate(_UNICODE_DOTS).rstrip(".")


def _host_ok(url: str, extra_hosts: set[str] | None = None) -> bool:
    try:
        p = urllib.parse.urlparse(url)
    except ValueError:
        return False
    if p.scheme != "https" or p.username or p.password:
        return False
    try:
        host = normalize_host(p.hostname or "")
    except ValueError:
        return False
    if not host or is_local_hostname(host):
        return False
    allowed = ALLOWED_HOSTS | {normalize_host(h) for h in (extra_hosts or set()) if not is_local_hostname(h)}
    return host in allowed


LOCAL_HOST_NAMES = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback", "home.arpa"}
LOCAL_HOST_SUFFIXES = (".localhost", ".local", ".localdomain", ".internal", ".lan", ".home", ".home.arpa")


def is_local_hostname(h: str) -> bool:
    """Low (v3): local-only names are never valid RPC hosts."""
    h = normalize_host(h)
    return not h or h in LOCAL_HOST_NAMES or any(h.endswith(suf) for suf in LOCAL_HOST_SUFFIXES)


def env_extra_hosts(env: dict | None = None) -> set[str]:
    """Hosts allowed via SOLANA_NONCE_RPC_EXTRA_HOSTS (comma separated). IP literals and local names are ignored."""
    env = os.environ if env is None else env
    out = set()
    for h in (env.get("SOLANA_NONCE_RPC_EXTRA_HOSTS") or "").split(","):
        h = normalize_host(h)
        if h and _ip_literal_kind(h) == "hostname" and not is_local_hostname(h):
            out.add(h)
    return out


def rpc_endpoints(env: dict | None = None) -> list[str]:
    """Ordered endpoints. Custom env endpoint first (only if https + allowlisted/allowed), then public, then Helius."""
    env = os.environ if env is None else env
    urls: list[str] = []
    custom = (env.get("SOLANA_NONCE_RPC_URL") or "").strip()
    extra = env_extra_hosts(env)
    if custom and _host_ok(custom, extra):
        urls.append(custom)
    urls.extend(PUBLIC_RPCS)
    key = (env.get("HELIUS_API_KEY") or "").strip()
    if key:
        urls.append(f"https://{HELIUS_HOST}/?api-key={urllib.parse.quote(key)}")
    return urls


def _bad(method: str, host: str, why: str) -> RpcError:
    return RpcError("bad_response", f"{host}: malformed {method} reply ({why})")


def _is_owner(o) -> bool:
    """v4 Medium #2/#3: every real account has a non-empty string owner program id."""
    return isinstance(o, str) and bool(o.strip())


def _is_account_or_none(v) -> bool:
    # v4: a non-null account must be a dict with a valid string 'owner'.
    return v is None or (isinstance(v, dict) and _is_owner(v.get("owner")))


def is_readable_transaction(tx) -> bool:
    """v4 High #1: a getTransaction result we can actually scan.

    Needs result['transaction'] as a dict whose 'message' is a dict with a list 'instructions',
    and 'meta' missing, None or a dict. Anything else (null, string, {}, missing message,
    unparsed base64 [data, 'base64']) is malformed.
    """
    if not isinstance(tx, dict):
        return False
    t = tx.get("transaction")
    if not isinstance(t, dict):
        return False
    msg = t.get("message")
    if not isinstance(msg, dict) or not isinstance(msg.get("instructions"), list):
        return False
    meta = tx.get("meta")
    return meta is None or isinstance(meta, dict)


def validate_result(method: str, result, host: str):
    """v3: check the result shape for each read method. Raises RpcError('bad_response') on mismatch.

    Returns the result unchanged when valid.
    """
    if method == "getAccountInfo":
        if not isinstance(result, dict) or "value" not in result or not _is_account_or_none(result["value"]):
            raise _bad(method, host, "expected an object with a 'value' account or null")
    elif method == "getMultipleAccounts":
        if (not isinstance(result, dict) or not isinstance(result.get("value"), list)
                or not all(_is_account_or_none(v) for v in result["value"])):
            raise _bad(method, host, "expected an object with a 'value' list of accounts or nulls")
    elif method == "getProgramAccounts":
        if not isinstance(result, list):
            raise _bad(method, host, "expected a list")
        for a in result:
            # Low (v4 #5): an empty / owner-less account dict is malformed, not "not a nonce".
            if (not isinstance(a, dict) or not isinstance(a.get("pubkey"), str)
                    or not isinstance(a.get("account"), dict) or not _is_owner(a["account"].get("owner"))):
                raise _bad(method, host, "expected items with 'pubkey' and 'account'")
    elif method == "getSignaturesForAddress":
        if host in UNRELIABLE_EMPTY_HOSTS and (not isinstance(result, list) or len(result) == 0):
            # High (v3): null / non-list / empty from a fallback known to answer empty is a failure.
            raise RpcError("empty_result", f"{host}: address history not served")
        if not isinstance(result, list):
            raise _bad(method, host, "expected a list")
        for s in result:
            if not isinstance(s, dict) or not isinstance(s.get("signature"), str):
                raise _bad(method, host, "expected items with a 'signature'")
    elif method == "getTransaction":
        # v4 High #1: null or malformed transactions are failures so the next endpoint is tried.
        if not is_readable_transaction(result):
            raise _bad(method, host, "expected a parsed transaction with message.instructions")
    elif method == "getBalance":
        if not isinstance(result, dict) or "value" not in result:
            raise _bad(method, host, "expected an object with 'value'")
    return result


class RpcClient:
    """Tries each endpoint in order until one answers. Records which endpoints failed (host only)."""

    def __init__(self, endpoints: list[str] | None = None, timeout: float = DEFAULT_TIMEOUT,
                 transport=None, extra_hosts: set[str] | None = None):
        self.endpoints = list(endpoints if endpoints is not None else rpc_endpoints())
        self.timeout = timeout
        self.transport = transport  # optional callable(url, payload_bytes) -> bytes, for tests
        # High #3: load SOLANA_NONCE_RPC_EXTRA_HOSTS at runtime unless the caller passed a set explicitly.
        self.extra_hosts = set(extra_hosts) if extra_hosts is not None else env_extra_hosts()
        self.failures: list[str] = []
        self._opener = urllib.request.build_opener(_NoRedirect)

    @staticmethod
    def host_of(url: str) -> str:
        # Low (v4 #4): strip a trailing dot so 'solana-rpc.publicnode.com.' matches the host lists.
        try:
            return normalize_host(urllib.parse.urlparse(url).hostname or "") or "?"
        except ValueError:
            return "?"

    def _post(self, url: str, payload: bytes, call_timeout: float | None = None) -> bytes:
        if self.transport is not None:
            return self.transport(url, payload)
        if not _host_ok(url, self.extra_hosts):
            raise RpcError("blocked_endpoint", "RPC endpoint is not an allowed HTTPS host.")
        req = urllib.request.Request(url, data=payload, method="POST", headers={
            "Content-Type": "application/json", "User-Agent": USER_AGENT})
        timeout = self.timeout if call_timeout is None else call_timeout
        try:
            with self._opener.open(req, timeout=timeout) as resp:
                data = resp.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as e:
            raise RpcError(f"http_{e.code}", f"HTTP {e.code} from {self.host_of(url)}")
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as e:
            raise RpcError("network", f"Network error talking to {self.host_of(url)}: {type(e).__name__}")
        if len(data) > MAX_RESPONSE_BYTES:
            raise RpcError("too_large", "RPC response too large.")
        return data

    def call(self, method: str, params: list, deadline: float | None = None):
        if method not in READ_METHODS:
            raise RpcError("method_not_allowed", f"Only read-only RPC methods are allowed (got {method}).")
        payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
        last: RpcError | None = None
        for url in self.endpoints:
            for attempt in range(2):
                call_timeout = None
                if deadline is not None:
                    remaining = deadline - time.monotonic()
                    if remaining <= MIN_CALL_TIMEOUT:
                        raise RpcError("timeout", "Lookup took too long.")
                    # Low (v3): never exceed the remaining overall budget (no bumping a small remainder up).
                    call_timeout = min(self.timeout, remaining)
                try:
                    raw = self._post(url, payload, call_timeout)
                    try:
                        if isinstance(raw, str):
                            raw = raw.encode()
                        obj = json.loads(bytes(raw).decode("utf-8", "replace"))
                    except (ValueError, TypeError):
                        raise RpcError("bad_json", f"Non-JSON reply from {self.host_of(url)}")
                    if not isinstance(obj, dict):
                        raise RpcError("bad_json", f"Unexpected reply from {self.host_of(url)}")
                    if "error" in obj and obj["error"]:
                        err = obj["error"] if isinstance(obj["error"], dict) else {}
                        raise RpcError(f"rpc_{err.get('code', 'error')}",
                                       f"{self.host_of(url)}: {str(err.get('message', 'RPC error'))[:120]}")
                    if "result" not in obj:
                        raise RpcError("bad_json", f"Missing result from {self.host_of(url)}")
                    result = obj["result"]
                    host = self.host_of(url)
                    # Some public fallbacks answer "success" with empty data they do not serve
                    # (observed: publicnode returns null for getTransaction and [] for getSignaturesForAddress).
                    # Treat that as a failure so the next endpoint is tried, instead of reporting "no history".
                    if host in UNRELIABLE_EMPTY_HOSTS and method == "getTransaction" and result is None:
                        raise RpcError("empty_result", f"{host}: transaction not served")
                    return validate_result(method, result, host)
                except RpcError as e:
                    last = e
                except Exception as e:  # Medium #10: never let an odd reply escape as an uncaught exception
                    last = RpcError("bad_response", f"Unexpected reply from {self.host_of(url)}: {type(e).__name__}")
                    self.failures.append(last.message)
                    break
                if last is not None:
                    e = last
                    if e.code in ("http_429", "http_500", "http_502", "http_503", "http_504", "network") and attempt == 0:
                        time.sleep(0.6)
                        continue
                    self.failures.append(f"{self.host_of(url)} {method}: {e.message}")
                    break
        raise last or RpcError("no_endpoint", "No RPC endpoint available.")
