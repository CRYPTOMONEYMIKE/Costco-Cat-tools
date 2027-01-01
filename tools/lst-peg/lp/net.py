"""Read-only network client for LST Peg (port of lst-peg web v1 src/lib/network.ts).

Solana RPC: only getAccountInfo, getMultipleAccounts and getEpochInfo (other methods refused). Jupiter lite price v3
for market prices. https only, fixed host allow-list, redirects refused, per-request timeout, total deadline,
response size cap. No API keys.

Kepler #2 optional note 3: the web network calls had no timeout. Every request here has a timeout and a deadline.
RPC fallbacks (pocket, mainnet-beta) are tried if publicnode fails, so one host outage does not fail the check.
"""
import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .catalog import JUPITER_PRICE_URL

PUBLICNODE_RPC = "solana-rpc.publicnode.com"
POCKET_RPC = "solana.api.pocket.network"
MAINNET_RPC = "api.mainnet-beta.solana.com"
RPC_ENDPOINTS = [PUBLICNODE_RPC, POCKET_RPC, MAINNET_RPC]
JUPITER_HOST = "lite-api.jup.ag"
ALLOWED_HOSTS = set(RPC_ENDPOINTS) | {JUPITER_HOST}
TIMEOUT = 8
TOTAL_DEADLINE = 20
MAX_BYTES = 4_000_000
UA = "CostcoCat-lst-peg/1.0"
READ_METHODS = {"getAccountInfo", "getMultipleAccounts", "getEpochInfo"}


class NetworkUnavailableError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise NetworkUnavailableError("redirect refused")


_opener = urllib.request.build_opener(_NoRedirect)


def _check_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or p.username or p.password or p.port:
        raise NetworkUnavailableError("endpoint not allowed")


def _read_limited(r, started):
    chunks, size = [], 0
    reader = getattr(r, "read1", r.read)
    while True:
        if time.monotonic() - started > TOTAL_DEADLINE:
            raise NetworkUnavailableError("response too slow")
        part = reader(65536)
        if not part:
            break
        size += len(part)
        if size > MAX_BYTES:
            raise NetworkUnavailableError("response too large")
        chunks.append(part)
    return b"".join(chunks)


def http_json(url, payload=None, timeout=TIMEOUT):
    _check_url(url)
    headers = {"Accept": "application/json", "User-Agent": UA}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET",  # noqa: S310
                                 headers=headers)
    try:
        started = time.monotonic()
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked above
            body = _read_limited(r, started)
    except urllib.error.HTTPError as e:
        raise NetworkUnavailableError("HTTP %s" % e.code) from e
    except NetworkUnavailableError:
        raise
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise NetworkUnavailableError("request failed (%s)" % type(e).__name__) from e
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise NetworkUnavailableError("unreadable response") from e


def _account(value):
    if value is None:
        return None
    if not isinstance(value, dict):
        raise NetworkUnavailableError("RPC account response malformed")
    data = value.get("data")
    if not (isinstance(data, list) and data and isinstance(data[0], str)):
        raise NetworkUnavailableError("RPC account data malformed")
    try:
        raw = base64.b64decode(data[0], validate=True)
    except (ValueError, TypeError) as e:
        raise NetworkUnavailableError("RPC account data malformed") from e
    return {"owner": value.get("owner"), "lamports": value.get("lamports"),
            "executable": bool(value.get("executable")), "data": raw}


class LstClient:
    def __init__(self, fetch=None, endpoints=None, timeout=TIMEOUT):
        self.fetch = fetch or http_json
        self.endpoints = list(endpoints or RPC_ENDPOINTS)
        self.timeout = timeout
        self.next_id = 1
        self.calls = []   # (method, target) for tests; only validated public addresses reach here

    def rpc(self, method, params):
        if method not in READ_METHODS:
            raise NetworkUnavailableError("method not allowed")
        last = None
        for host in self.endpoints:
            self.calls.append((method, host))
            try:
                payload = self.fetch("https://%s/" % host,
                                     {"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params},
                                     self.timeout)
                self.next_id += 1
                if not isinstance(payload, dict):
                    raise NetworkUnavailableError("RPC returned an unreadable response")
                if payload.get("error"):
                    err = payload["error"]
                    msg = err.get("message") if isinstance(err, dict) else None
                    raise NetworkUnavailableError(str(msg or "RPC error")[:120])
                if "result" not in payload:
                    raise NetworkUnavailableError("RPC response missing result")
                return payload["result"]
            except NetworkUnavailableError as e:
                last = e
            except (OSError, ValueError) as e:
                last = NetworkUnavailableError("RPC request failed (%s)" % type(e).__name__)
        raise last if last is not None else NetworkUnavailableError()

    def get_account(self, address):
        result = self.rpc("getAccountInfo", [address, {"encoding": "base64", "commitment": "confirmed"}])
        if not isinstance(result, dict) or "value" not in result:
            raise NetworkUnavailableError("RPC account response malformed")
        return _account(result["value"])

    def get_multiple_accounts(self, addresses):
        result = self.rpc("getMultipleAccounts", [list(addresses), {"encoding": "base64", "commitment": "confirmed"}])
        if not isinstance(result, dict) or not isinstance(result.get("value"), list):
            raise NetworkUnavailableError("RPC account response malformed")
        values = result["value"]
        if len(values) != len(addresses):
            raise NetworkUnavailableError("RPC account response malformed")
        return [_account(v) for v in values]

    def get_epoch(self):
        result = self.rpc("getEpochInfo", [])
        if not isinstance(result, dict) or not isinstance(result.get("epoch"), int):
            raise NetworkUnavailableError("RPC epoch response malformed")
        return result["epoch"]

    def get_prices(self, mints):
        mints = list(dict.fromkeys(mints))
        url = JUPITER_PRICE_URL + "?ids=" + ",".join(mints)
        self.calls.append(("jupiter", len(mints)))
        try:
            payload = self.fetch(url, None, self.timeout)
        except NetworkUnavailableError:
            return {}
        except (OSError, ValueError):
            return {}
        out = {}
        if isinstance(payload, dict):
            for mint in mints:
                row = payload.get(mint)
                if isinstance(row, dict):
                    price = row.get("usdPrice")
                    if isinstance(price, (int, float)) and not isinstance(price, bool) and price > 0:
                        out[mint] = {"usdPrice": float(price)}
        return out
