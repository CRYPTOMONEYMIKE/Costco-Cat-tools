"""Read-only public data client (port of web v2 src/lib/rpc.ts + the holder-list fetch in analyze.ts).

- Holder list: GET https://datapi.jup.ag/v1/holders/<mint>
- RPC: primary https://solana-rpc.publicnode.com, fallback https://solana.api.pocket.network (approved v2 endpoints).
- Read-only RPC methods only: getMultipleAccounts, getAccountInfo, getTokenSupply.
- Telegram hardening: fixed https host allow-list, redirects refused, timeouts, response size caps, JSON required.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

from .base58 import is_solana_pubkey
from .bytesutil import decode_base64
from .constants import (FALLBACK_RPC_URL, GET_MULTIPLE_ACCOUNTS_LIMIT, JUPITER_HOLDERS_URL, PRIMARY_RPC_URL,
                        TOP_HOLDER_LIMIT)

TIMEOUT_S = 12
MAX_BYTES = 8_000_000
UA = "CostcoCat-unlock-watch/1.0"
READ_METHODS = {"getMultipleAccounts", "getAccountInfo", "getTokenSupply"}
RPC_ENDPOINTS = [PRIMARY_RPC_URL, FALLBACK_RPC_URL]
ALLOWED_HOSTS = {urllib.parse.urlsplit(u).hostname for u in RPC_ENDPOINTS + [JUPITER_HOLDERS_URL]}


class RpcUnavailableError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RpcUnavailableError("redirect refused")


_opener = urllib.request.build_opener(_NoRedirect)


def _check_url(url, holders=False):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or p.username or p.password or p.port:
        raise RpcUnavailableError("endpoint not allowed")
    if holders:
        prefix = urllib.parse.urlsplit(JUPITER_HOLDERS_URL).path + "/"
        if p.hostname != urllib.parse.urlsplit(JUPITER_HOLDERS_URL).hostname or not p.path.startswith(prefix) \
                or not is_solana_pubkey(p.path[len(prefix):]):
            raise RpcUnavailableError("endpoint not allowed")
    elif p.path not in ("", "/"):
        raise RpcUnavailableError("endpoint not allowed")


def _read_json(resp):
    ctype = (resp.headers.get("Content-Type") or "").lower()
    chunks, size = [], 0
    reader = getattr(resp, "read1", resp.read)
    while True:
        part = reader(65536)
        if not part:
            break
        size += len(part)
        if size > MAX_BYTES:
            raise RpcUnavailableError("response too large")
        chunks.append(part)
    if "json" not in ctype:
        raise RpcUnavailableError("response was not JSON")
    try:
        return json.loads(b"".join(chunks).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise RpcUnavailableError("response was unreadable") from e


def http_json(url, payload=None, timeout=TIMEOUT_S):
    """GET (payload None) or POST JSON. Returns the parsed body. Raises RpcUnavailableError."""
    _check_url(url, holders=payload is None)
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json", "User-Agent": UA}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method="GET" if data is None else "POST", headers=headers)  # noqa: S310
    try:
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked above
            return _read_json(r)
    except urllib.error.HTTPError as e:
        raise RpcUnavailableError(("Holder list HTTP %s" if data is None else "RPC HTTP %s") % e.code) from e
    except RpcUnavailableError:
        raise
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RpcUnavailableError("request failed (%s)" % type(e).__name__) from e


def post_rpc(url, method, params, transport=http_json):
    if method not in READ_METHODS:
        raise RpcUnavailableError("method not allowed")
    body = transport(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    if not isinstance(body, dict):
        raise RpcUnavailableError("RPC returned an unreadable response.")
    if body.get("error"):
        err = body["error"]
        message = err.get("message") if isinstance(err, dict) and isinstance(err.get("message"), str) else "RPC error"
        raise RpcUnavailableError(message)
    if "result" not in body:
        raise RpcUnavailableError("RPC response had no result.")
    return body["result"]


def rpc_call(method, params, transport=http_json):
    last = None
    for url in RPC_ENDPOINTS:
        try:
            return post_rpc(url, method, params, transport), url
        except RpcUnavailableError as e:
            last = e
    raise RpcUnavailableError(str(last) if last is not None else "both public RPCs failed")


def parse_account(value):
    if value is None:
        return None
    if not isinstance(value, dict):
        raise RpcUnavailableError("RPC account entry was unreadable.")
    owner = value.get("owner")
    if not isinstance(owner, str):
        raise RpcUnavailableError("RPC account was missing an owner.")
    data = b""
    d = value.get("data")
    if isinstance(d, list) and d and isinstance(d[0], str):
        data = decode_base64(d[0])
    lamports = value.get("lamports")
    return {
        "owner": owner,
        "data": data,
        "lamports": lamports if isinstance(lamports, (int, float)) and not isinstance(lamports, bool) else 0,
        "executable": value.get("executable") is True,
    }


def chunk_accounts(items, size=GET_MULTIPLE_ACCOUNTS_LIMIT):
    if not isinstance(size, int) or isinstance(size, bool) or size < 1:
        raise ValueError("Chunk size must be a positive integer.")
    if size > GET_MULTIPLE_ACCOUNTS_LIMIT:
        raise ValueError("getMultipleAccounts chunks cannot exceed %d accounts." % GET_MULTIPLE_ACCOUNTS_LIMIT)
    return [list(items[i:i + size]) for i in range(0, len(items), size)]


def get_multiple_accounts_chunked(addresses, transport=http_json):
    """Fetch accounts in chunks of 10 (public RPC limit)."""
    accounts = []
    for chunk in chunk_accounts(addresses):
        result, _src = rpc_call("getMultipleAccounts", [chunk, {"encoding": "base64", "commitment": "confirmed"}],
                                transport)
        if not isinstance(result, dict) or not isinstance(result.get("value"), list) \
                or len(result["value"]) != len(chunk):
            raise RpcUnavailableError("RPC returned the wrong number of accounts.")
        for entry in result["value"]:
            accounts.append(parse_account(entry))
    return accounts


def parse_mint_account(data):
    # SPL Mint: supply is a u64 at offset 36, decimals is a u8 at offset 44.
    if len(data) < 45:
        return None
    return {"amountRaw": int.from_bytes(data[36:44], "little"), "decimals": data[44]}


def ui_from_raw(amount_raw, decimals):
    return float(amount_raw) / float(10 ** decimals)


def fetch_token_supply(mint, transport=http_json):
    """Supply is read from the mint account first (publicnode rejects getTokenSupply); getTokenSupply is the fallback."""
    last = None
    for url in RPC_ENDPOINTS:
        try:
            result = post_rpc(url, "getAccountInfo", [mint, {"encoding": "base64", "commitment": "confirmed"}],
                              transport)
            value = result.get("value") if isinstance(result, dict) else None
            if not value:
                raise RpcUnavailableError("Mint account was not found.")
            parsed = parse_mint_account(decode_base64(value["data"][0]))
            if not parsed:
                raise RpcUnavailableError("Mint account data was too short.")
            return {"amountRaw": parsed["amountRaw"], "decimals": parsed["decimals"],
                    "uiAmount": ui_from_raw(parsed["amountRaw"], parsed["decimals"]),
                    "source": url + " mint account"}
        except (RpcUnavailableError, KeyError, IndexError, TypeError, ValueError) as e:
            last = e
        try:
            result = post_rpc(url, "getTokenSupply", [mint], transport)
            value = result["value"]
            amount_raw = int(value["amount"])
            decimals = value["decimals"]
            if not isinstance(decimals, int) or isinstance(decimals, bool) or not 0 <= decimals <= 30:
                raise RpcUnavailableError("Supply decimals were unreadable.")
            ui = value.get("uiAmount")
            ui_amount = float(ui) if isinstance(ui, (int, float)) and not isinstance(ui, bool) \
                else ui_from_raw(amount_raw, decimals)
            return {"amountRaw": amount_raw, "decimals": decimals, "uiAmount": ui_amount,
                    "source": url + " getTokenSupply"}
        except (RpcUnavailableError, KeyError, TypeError, ValueError) as e:
            last = e
    raise RpcUnavailableError(str(last) if last is not None else "supply lookup failed")


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and v not in (float("inf"), float("-inf"))


def fetch_holders(mint, transport=http_json):
    if not is_solana_pubkey(mint):
        raise RpcUnavailableError("Holder list mint was not valid.")
    body = transport(JUPITER_HOLDERS_URL + "/" + mint, None)
    if not isinstance(body, dict) or "holders" not in body or not isinstance(body["holders"], list):
        raise RpcUnavailableError("Holder list was unreadable.")
    rows = []
    for item in body["holders"][:TOP_HOLDER_LIMIT]:
        if not isinstance(item, dict):
            continue
        address = item.get("address")
        amount = item.get("amount")
        if not isinstance(address, str) or not is_solana_pubkey(address):
            continue
        if not _is_number(amount):
            continue
        rows.append({"address": address, "amount": amount})
    if not rows:
        raise RpcUnavailableError("Holder list was empty.")
    return rows
