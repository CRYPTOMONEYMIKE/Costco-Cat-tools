"""Read-only Solana RPC client for Program Guard (port of program-guard web v2 src/lib/rpc.ts).

Only read methods are used: getAccountInfo and getBlockTime. Fixed allow-listed https hosts, redirects refused,
per-request timeout, response size cap. No API keys.

Kepler #2 v1 HIGH-IMPACT fix: when a dataSlice is requested, encoding is 'base64' (jsonParsed makes the RPC ignore
dataSlice and return the whole ~1-3 MB ELF binary).

Endpoint note (Dec 25 2026): the web v2 primary/fallback hosts (publicnode, pocket) still serve getAccountInfo.
api.mainnet-beta.solana.com is added as a third fallback so one host outage does not fail the check.
"""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

PUBLICNODE_RPC = "solana-rpc.publicnode.com"
POCKET_RPC = "solana.api.pocket.network"
MAINNET_RPC = "api.mainnet-beta.solana.com"
ENDPOINTS = [PUBLICNODE_RPC, POCKET_RPC, MAINNET_RPC]
ALLOWED_HOSTS = set(ENDPOINTS)
RPC_TIMEOUT = 8
TOTAL_DEADLINE = 20
MAX_BYTES = 4_000_000
UA = "CostcoCat-program-guard/1.0"
PUBKEY_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
READ_METHODS = {"getAccountInfo", "getBlockTime"}


class RpcUnavailableError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RpcUnavailableError("redirect refused")


_opener = urllib.request.build_opener(_NoRedirect)


def _check_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or p.username or p.password or p.port:
        raise RpcUnavailableError("endpoint not allowed")


def _read_limited(r, started):
    chunks, size = [], 0
    reader = getattr(r, "read1", r.read)
    while True:
        if time.monotonic() - started > TOTAL_DEADLINE:
            raise RpcUnavailableError("response too slow")
        part = reader(65536)
        if not part:
            break
        size += len(part)
        if size > MAX_BYTES:
            raise RpcUnavailableError("response too large")
        chunks.append(part)
    return b"".join(chunks)


def post_json(url, payload, timeout=RPC_TIMEOUT):
    _check_url(url)
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={  # noqa: S310
        "Content-Type": "application/json", "Accept": "application/json", "User-Agent": UA})
    try:
        started = time.monotonic()
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked above
            data = _read_limited(r, started)
    except urllib.error.HTTPError as e:
        raise RpcUnavailableError("RPC HTTP %s" % e.code) from e
    except RpcUnavailableError:
        raise
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RpcUnavailableError("RPC request failed (%s)" % type(e).__name__) from e
    try:
        return json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise RpcUnavailableError("RPC returned an unreadable response") from e


def read_result(payload):
    if not isinstance(payload, dict):
        raise RpcUnavailableError("RPC returned an unreadable response")
    if payload.get("error"):
        err = payload["error"]
        msg = err.get("message") if isinstance(err, dict) else None
        raise RpcUnavailableError(str(msg or "RPC error")[:120])
    if "result" not in payload:
        raise RpcUnavailableError("RPC response missing result")
    return payload["result"]


class SolanaRpcClient:
    def __init__(self, poster=None, endpoints=None, timeout=RPC_TIMEOUT):
        self.poster = poster or post_json
        self.endpoints = list(endpoints or ENDPOINTS)
        self.timeout = timeout
        self.next_id = 1
        self.calls = []  # (method, params) for tests; never contains user secrets (validated pubkeys only)

    def call(self, method, params):
        if method not in READ_METHODS:
            raise RpcUnavailableError("method not allowed")
        last = None
        for host in self.endpoints:
            try:
                payload = self.poster("https://%s/" % host,
                                      {"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params},
                                      self.timeout)
                self.next_id += 1
                return read_result(payload)
            except RpcUnavailableError as e:
                last = e
            except (OSError, ValueError) as e:
                last = RpcUnavailableError("RPC request failed (%s)" % type(e).__name__)
        raise last if last is not None else RpcUnavailableError()

    def get_account_info(self, pubkey, data_slice=None):
        if not PUBKEY_RE.match(pubkey or ""):
            raise RpcUnavailableError("bad account address")
        config = {"encoding": "base64" if data_slice else "jsonParsed", "commitment": "confirmed"}
        if data_slice:
            config["dataSlice"] = {"offset": int(data_slice["offset"]), "length": int(data_slice["length"])}
        result = self.call("getAccountInfo", [pubkey, config])
        if not isinstance(result, dict) or "value" not in result:
            raise RpcUnavailableError("RPC account response malformed")
        value = result["value"]
        if value is not None and not isinstance(value, dict):
            raise RpcUnavailableError("RPC account response malformed")
        return value

    def get_block_time(self, slot):
        try:
            result = self.call("getBlockTime", [int(slot)])
        except RpcUnavailableError:
            return None
        return result if isinstance(result, int) and not isinstance(result, bool) else None
