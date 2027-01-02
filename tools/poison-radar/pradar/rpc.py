"""Port of lib/rpc.ts (Poison Radar web app): read-only live wallet scan.

The web app tries https://solana-rpc.publicnode.com and falls back to its own same-origin /api/rpc proxy (which only
forwards getSignaturesForAddress and getTransaction). From Telegram there is no same-origin proxy, so the default
transport posts to the public RPC only, with the same read-only methods, timeouts and retries. Tests and parity runs
inject a transport, so nothing is fetched offline."""
import threading
import json
import socket
import time
import urllib.error
import urllib.request

from .addresses import is_solana_address, normalize_address_input
from .parse_tx import parse_transaction_transfers
from .poison import analyze_transfers
from .web_secrets import inspect_secret_input

PUBLIC_RPC_URL = "https://solana-rpc.publicnode.com"
# Health fix Dec 29 2026: mainnet-beta keeps full history; PublicNode returned 0 of 1,000
# signatures for the Binance hot wallet and 1 of 14 for a quiet wallet, so it is only a fallback.
MAINNET_RPC_URL = "https://api.mainnet-beta.solana.com"
FULL_HISTORY_HOST = "api.mainnet-beta.solana.com"
FALLBACK_RPC_PATH = "/api/rpc"
SCAN_SIGNATURE_LIMIT = 40
_LAST_ENDPOINT = threading.local()  # per thread, so concurrent scans cannot mix up endpoints
_UNREAD = threading.local()  # review fix L2
MAX_BYTES = 8_000_000


class RpcError(Exception):
    def __init__(self, message, code="rpc"):
        super().__init__(message)
        self.name = "RpcError"
        self.code = code


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def live_fetch(url, body, timeout_ms):
    """POST JSON to the public RPC. Returns (status, parsed_json_or_None, bad_json)."""
    if url not in (PUBLIC_RPC_URL, MAINNET_RPC_URL):
        raise RpcError("blocked endpoint", "network")
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={  # noqa: S310 - fixed https endpoint
        "Content-Type": "application/json", "User-Agent": "CostcoCat-poison-radar/1.0"})
    try:
        with _opener.open(req, timeout=max(0.5, timeout_ms / 1000.0)) as resp:  # noqa: S310 - fixed https endpoint
            raw = resp.read(MAX_BYTES + 1)
            status = resp.status
    except urllib.error.HTTPError as e:
        return e.code, None, True
    except (socket.timeout, TimeoutError):
        raise RpcError("RPC request timed out", "timeout") from None
    except urllib.error.URLError as e:
        if isinstance(getattr(e, "reason", None), (socket.timeout, TimeoutError)):
            raise RpcError("RPC request timed out", "timeout") from None
        raise RpcError("RPC network error", "network") from None
    except OSError:
        raise RpcError("RPC network error", "network") from None
    if len(raw) > MAX_BYTES:
        return status, None, True
    try:
        return status, json.loads(raw.decode("utf-8")), False
    except Exception:  # noqa: BLE001
        return status, None, True


def _post_json(url, body, timeout_ms, fetch_impl):
    try:
        status, parsed, bad = fetch_impl(url, body, timeout_ms)
    except RpcError:
        raise
    except TimeoutError:
        raise RpcError("RPC request timed out", "timeout") from None
    except Exception as e:  # noqa: BLE001
        raise RpcError(str(e) or "RPC network error", "network") from None
    if not (200 <= int(status) < 300):
        raise RpcError("RPC HTTP %s" % status, "network")
    if bad:
        # fetch's response.json() rejects here; the web app wraps that SyntaxError as a network RpcError.
        raise RpcError(bad if isinstance(bad, str) else "RPC response was not valid JSON",
                       "network")
    return parsed


def rpc_request(payload, options=None):
    options = options or {}
    fetch_impl = options.get("fetchImpl") or live_fetch
    timeout_ms = options.get("timeoutMs", 12_000)
    retries = options.get("retries", 3)
    endpoints = [MAINNET_RPC_URL, PUBLIC_RPC_URL] if options.get("telegram", True) else (
        [FALLBACK_RPC_PATH, PUBLIC_RPC_URL] if options.get("preferFallback") else [PUBLIC_RPC_URL, FALLBACK_RPC_PATH])
    sleep = options.get("sleep") or time.sleep
    last_error = None
    for endpoint in endpoints:
        for attempt in range(retries):
            try:
                out = _post_json(endpoint, payload, timeout_ms, fetch_impl)
                _LAST_ENDPOINT.url = endpoint
                return out
            except RpcError as error:
                last_error = error
                if attempt < retries - 1:
                    sleep(0.3 * 2 ** attempt)
    if isinstance(last_error, RpcError):
        raise last_error
    raise RpcError("All RPC endpoints failed", "network")


def _unwrap(js):
    if not js or not isinstance(js, (dict, list)):
        raise RpcError("Malformed RPC response", "rpc")
    if isinstance(js, dict) and js.get("error"):
        err = js.get("error")
        msg = err.get("message") if isinstance(err, dict) else None
        raise RpcError(msg or "RPC error", "rpc")
    return js.get("result") if isinstance(js, dict) else None


def fetch_recent_transfers(wallet, options=None):
    options = options or {}
    address = normalize_address_input(wallet)
    secret = inspect_secret_input(address)
    if secret["blocked"]:
        raise RpcError(secret["message"], "invalid")
    if not is_solana_address(address):
        raise RpcError("Enter a valid public Solana wallet address.", "invalid")

    signatures_json = rpc_request({
        "jsonrpc": "2.0", "id": 1, "method": "getSignaturesForAddress",
        "params": [address, {"limit": SCAN_SIGNATURE_LIMIT}],
    }, options)
    signatures = _unwrap(signatures_json)
    if not isinstance(signatures, list):
        raise RpcError("Unexpected signatures response", "rpc")

    sigs = []
    for item in signatures:
        sigs.append(str(item["signature"]) if isinstance(item, dict) and "signature" in item else "")
    sigs = [s for s in sigs if s][:SCAN_SIGNATURE_LIMIT]
    # Health fix Dec 29 2026: a short answer from an endpoint that drops older history is not a clean scan.
    if (options.get("telegram", True) and len(signatures) < SCAN_SIGNATURE_LIMIT
            and FULL_HISTORY_HOST not in str(getattr(_LAST_ENDPOINT, "url", None) or "")):
        raise RpcError("Public RPC returned incomplete wallet history", "incomplete_history")

    transfers = []
    unread = 0  # review fix L2: transactions whose getTransaction could not be read
    for i in range(0, len(sigs), 10):
        chunk = sigs[i:i + 10]
        batch = [{
            "jsonrpc": "2.0", "id": i + index + 1, "method": "getTransaction",
            "params": [signature, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}],
        } for index, signature in enumerate(chunk)]
        try:
            batch_json = rpc_request(batch, options)
        except RpcError as error:
            # Telegram addition: publicnode now refuses batches with more than one getTransaction call
            # ("Maximum number of 'getTransaction' calls in a batch request is 1"). Fall back to the same
            # read-only getTransaction calls one at a time, in the same order. Injected transports (tests,
            # parity) keep the web app's batch behaviour unless they opt in.
            if len(chunk) < 2 or not options.get("single_fallback", options.get("fetchImpl") is None) \
                    or error.code in ("invalid", "aborted"):
                raise
            rows = []
            for call in batch:
                try:
                    single = rpc_request(call, options)
                except RpcError:
                    rows.append(None)
                    continue
                rows.append(single[0] if isinstance(single, list) and single else single)
            single_mode = True
        else:
            rows = batch_json if isinstance(batch_json, list) else [batch_json]
            single_mode = False
        for j, sig in enumerate(chunk):
            row = rows[j] if j < len(rows) else None
            if single_mode and row is None and j < len(rows):
                unread += 1  # the single getTransaction call failed
                continue
            if not row or not isinstance(row, dict) or row.get("error"):
                unread += 1
                continue
            result = row.get("result")
            if result is None:
                unread += 1  # node has no body for this confirmed signature
                continue
            transfers.extend(parse_transaction_transfers(address, sig, result))
    _UNREAD.count = unread
    return transfers


def unread_transaction_count():
    """Review fix L2: unread getTransaction count from the last fetch_recent_transfers on this thread."""
    return getattr(_UNREAD, "count", 0)


def scan_wallet_live(wallet, options=None):
    _UNREAD.count = 0
    transfers = fetch_recent_transfers(wallet, options)
    report = analyze_transfers(normalize_address_input(wallet), transfers, {"source": "live"})
    unread = unread_transaction_count()
    # Review fix L2: only the live Telegram-style scan (no injected transport) is held to this rule, so
    # injected transports used by tests and web parity keep their old behaviour.
    if unread > 0 and options is None or (unread > 0 and isinstance(options, dict) and options.get("telegram", True)
                                          and options.get("fetchImpl") is None):
        report["unreadTxCount"] = unread
        report["partialHistory"] = True
        word = "transaction" if unread == 1 else "transactions"
        if report["verdict"] == "CLEAN":
            raise RpcError("%d recent %s could not be read" % (unread, word), "incomplete_history")
        report["technical"].append("%d recent %s could not be read, so this scan is partial and may miss a "
                                   "lookalike address." % (unread, word))
    return report
