"""Faithful port of the Copy-Trader Wallet Audit web app src/lib/solanaScan.ts.

Live scan of a public Solana wallet's recent window via public RPC (getSignaturesForAddress, getTransaction) and
DexScreener token markets. Read-only JSON-RPC calls only."""
import math
import re
import threading
import time

from . import dexscreener as DX
from . import net
from .base58 import is_solana_public_key
from .pnl import reconstruct_closed_trades

# Health fix Dec 29 2026: mainnet-beta first. PublicNode drops older history (0 of 1,000 signatures
# for the Binance hot wallet, 1 of 14 for a quiet wallet), which made this audit say "no recent transactions".
MAINNET_RPC = "https://api.mainnet-beta.solana.com"
_LAST_RPC = threading.local()  # per thread, so concurrent scans cannot mix up endpoints
RPCS = [MAINNET_RPC, "https://solana-rpc.publicnode.com"]
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
QUOTES = {WSOL, USDC, USDT}
MAX_SIGNATURES = 60
MAX_EVENTS = 50

RPC_IMPL = None     # (url, payload) -> net.HttpResult
SLEEP_IMPL = None   # (ms) -> None
NOW_MS = None       # () -> ms


class ScanError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _now_ms():
    return NOW_MS() if NOW_MS else time.time() * 1000.0


def _sleep(ms):
    if SLEEP_IMPL:
        SLEEP_IMPL(ms)
    else:
        time.sleep(ms / 1000.0)


def rpc_call(method, params):
    last_error = None
    post = RPC_IMPL or net.rpc_post_json
    for url in RPCS:
        for attempt in range(3):
            try:
                res = post(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
                if res.status == 429:
                    last_error = ScanError("rate_limit", "Public Solana RPC is rate-limited. Wait a few seconds and try again, or open an educational preset.")
                    _sleep(400 * (attempt + 1))
                    continue
                if res.status == 403:
                    last_error = ScanError("rpc", "Public RPC refused this request. Trying another public endpoint\u2026")
                    break
                if res.error or not (200 <= res.status < 300):
                    if res.status:
                        last_error = ScanError("rpc", "Public RPC returned HTTP %d." % res.status)
                    else:
                        last_error = ConnectionError("fetch failed")  # JS: fetch rejects with a TypeError
                    continue
                if res.bad_json:
                    # fetch().json() rejects: treated like a failed request and retried.
                    last_error = ValueError("Unexpected end of JSON input")
                    continue
                body = res.body
                if not isinstance(body, dict):
                    # JS reads body.error on a null/array body and throws a TypeError (not retried).
                    raise TypeError("Cannot read properties of %s (reading 'error')" % ("null" if body is None else "object"))
                err = body.get("error")
                if err:
                    msg = (err.get("message") if isinstance(err, dict) else None) or "RPC error"
                    code = err.get("code") if isinstance(err, dict) else None
                    if re.search(r"rate|limit|429", str(msg), re.IGNORECASE) or code == 429:
                        last_error = ScanError("rate_limit", "Public Solana RPC is rate-limited. Wait a few seconds and try again, or open an educational preset.")
                        _sleep(400 * (attempt + 1))
                        continue
                    last_error = ScanError("rpc", str(msg))
                    continue
                _LAST_RPC.url = url
                return body.get("result")
            except ScanError:
                raise
            except Exception as err:  # noqa: BLE001
                last_error = err if isinstance(err, Exception) else ScanError("rpc", "RPC request failed")
    if last_error is not None:
        raise last_error
    raise ScanError("rpc", "Public Solana RPC is unavailable right now.")


def key_list(raw):
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw:
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict) and "pubkey" in item:
            v = item["pubkey"]
            out.append(_js_string(v))
        else:
            out.append("")
    return out


def _js_string(v):
    if isinstance(v, str):
        return v
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        from .jsutil import js_number_to_string
        return js_number_to_string(v)
    return str(v)


def normalize_transaction(signature, raw):
    if not raw or not isinstance(raw, dict):
        return None
    meta = raw.get("meta")
    tx = raw.get("transaction")
    msg = tx.get("message") if isinstance(tx, dict) else None
    if not meta or not isinstance(msg, dict):
        return None
    if not isinstance(meta, dict):
        return None
    return {
        "slot": raw["slot"] if raw.get("slot") is not None else 0,
        "blockTime": raw.get("blockTime") if raw.get("blockTime") is not None else None,
        "signature": signature,
        "err": meta.get("err") if meta.get("err") is not None else None,
        "accountKeys": key_list(msg.get("accountKeys")),
        "preBalances": meta["preBalances"] if meta.get("preBalances") is not None else [],
        "postBalances": meta["postBalances"] if meta.get("postBalances") is not None else [],
        "preTokenBalances": meta["preTokenBalances"] if meta.get("preTokenBalances") is not None else [],
        "postTokenBalances": meta["postTokenBalances"] if meta.get("postTokenBalances") is not None else [],
        "fee": meta["fee"] if meta.get("fee") is not None else 0,
    }


def _num(v, default=0):
    if v is None:
        return default
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return v
    return v


def token_map(bals, owner):
    m = {}
    if not isinstance(bals, list):
        return m
    for bal in bals:
        if not isinstance(bal, dict):
            continue
        if bal.get("owner") != owner or not bal.get("mint"):
            continue
        ui = bal.get("uiTokenAmount")
        amt = 0
        if isinstance(ui, dict) and ui.get("uiAmount") is not None:
            amt = ui["uiAmount"]
        m[bal["mint"]] = m.get(bal["mint"], 0) + amt
    return m


def _get(lst, i):
    try:
        v = lst[i]
    except (IndexError, TypeError, KeyError):
        return None
    return v


def events_from_transaction(tx, wallet, sol_price_usd):
    if tx["err"]:
        return []
    try:
        idx = tx["accountKeys"].index(wallet)
    except ValueError:
        idx = -1
    pre_sol = (_num(_get(tx["preBalances"], idx)) or 0) / 1e9 if idx >= 0 else 0
    post_sol = (_num(_get(tx["postBalances"], idx)) or 0) / 1e9 if idx >= 0 else 0
    fee_sol = tx["fee"] / 1e9 if idx == 0 else 0
    sol_delta = post_sol - pre_sol + fee_sol

    pre = token_map(tx["preTokenBalances"], wallet)
    post = token_map(tx["postTokenBalances"], wallet)
    mints = list(dict.fromkeys(list(pre.keys()) + list(post.keys())))
    deltas = []
    for mint in mints:
        delta = post.get(mint, 0) - pre.get(mint, 0)
        if abs(delta) > 1e-9:
            deltas.append({"mint": mint, "delta": delta})

    quote_delta_usd = (sol_delta * sol_price_usd
                       + (post.get(USDC, 0) - pre.get(USDC, 0))
                       + (post.get(USDT, 0) - pre.get(USDT, 0)))

    interesting = [d for d in deltas if d["mint"] not in QUOTES]
    if len(interesting) == 0:
        return []
    interesting = sorted(interesting, key=lambda d: -abs(d["delta"]))
    main = interesting[0]

    if main["delta"] > 0 and quote_delta_usd < -1:
        side = "buy"
    elif main["delta"] < 0 and quote_delta_usd > 1:
        side = "sell"
    elif main["delta"] > 0:
        side = "transfer_in"
    else:
        side = "transfer_out"

    token_amount = abs(main["delta"])
    quote_usd = abs(quote_delta_usd) if side in ("buy", "sell") else 0
    block_time = tx["blockTime"] if tx["blockTime"] is not None else math.floor(_now_ms() / 1000)

    return [{
        "id": "%s-%s" % (tx["signature"], main["mint"]),
        "signature": tx["signature"],
        "slot": tx["slot"],
        "blockTime": block_time,
        "mint": main["mint"],
        "symbol": main["mint"][:4],
        "side": side,
        "tokenAmount": token_amount,
        "quoteUsd": quote_usd,
        "priceUsd": quote_usd / token_amount if token_amount > 0 and quote_usd > 0 else 0,
    }]


def scan_wallet(address, on_progress=None):
    from .jsutil import js_trim
    wallet = js_trim(address)
    if not is_solana_public_key(wallet):
        raise ScanError("invalid", "That does not look like a public Solana wallet address.")

    if on_progress:
        on_progress("Reading recent signatures from public RPC\u2026")
    signatures = rpc_call("getSignaturesForAddress", [wallet, {"limit": MAX_SIGNATURES}])
    # Health fix Dec 29 2026: if mainnet-beta was down and a fallback answered with fewer signatures than
    # the window, that answer may be missing older history. Say the lookup failed instead of "no transactions".
    if (RPC_IMPL is None and isinstance(signatures, list) and len(signatures) < MAX_SIGNATURES
            and getattr(_LAST_RPC, "url", None) != MAINNET_RPC):
        raise ScanError("rpc", "Public Solana RPC returned incomplete wallet history. Please try again shortly.")
    ok_sigs = [row for row in (signatures or []) if isinstance(row, dict) and not row.get("err")]
    if len(ok_sigs) == 0:
        raise ScanError("empty", "No recent transactions found for this wallet in the public RPC window.")

    if on_progress:
        on_progress("Pricing SOL from DexScreener\u2026")
    sol_price_usd = DX.fetch_sol_price_usd()

    events = []
    fetched = 0
    skipped_txs = 0
    for row in ok_sigs:
        if len(events) >= MAX_EVENTS:
            break
        if on_progress:
            on_progress("Reading transaction %d of %d (recent window)\u2026" % (fetched + 1, len(ok_sigs)))
        try:
            raw = rpc_call("getTransaction", [row.get("signature"), {
                "encoding": "jsonParsed", "maxSupportedTransactionVersion": 1, "commitment": "confirmed"}])
        except Exception:  # noqa: BLE001
            if RPC_IMPL is not None:
                raise  # injected transports (parity with the web app) keep the web behaviour
            # Health fix Dec 29 2026: mainnet-beta getTransaction can take 6-12 s and sometimes times out.
            # One unreadable transaction used to abort the whole audit ("Public Solana RPC could not be
            # reached"). Skip it and mark the history partial instead.
            fetched += 1
            skipped_txs += 1
            continue
        fetched += 1
        parsed = normalize_transaction(row.get("signature"), raw)
        if not parsed:
            if RPC_IMPL is None and not raw:
                # Review fix M1: the node answered but had no transaction body, so it was not read.
                skipped_txs += 1
            continue
        if parsed["blockTime"] is None and row.get("blockTime"):
            parsed["blockTime"] = row["blockTime"]
        events.extend(events_from_transaction(parsed, wallet, sol_price_usd))
        _sleep(80)

    if len(events) == 0 and skipped_txs > 0:
        raise ScanError("rpc", "Public Solana RPC could not read this wallet's recent transactions. Please try again shortly.")
    if len(events) == 0:
        raise ScanError("empty", "Recent history had no token buys, sells, or transfers this scanner could read.")

    if on_progress:
        on_progress("Looking up token names and liquidity on DexScreener\u2026")
    markets = DX.fetch_token_markets([e["mint"] for e in events])
    for event in events:
        market = markets.get(event["mint"])
        if not market:
            continue
        event["symbol"] = market["symbol"]
        if market.get("marketCapUsd") is not None:
            event["marketCapUsd"] = market["marketCapUsd"]
        else:
            event.pop("marketCapUsd", None)
        if market.get("liquidityUsd") is not None:
            event["liquidityUsd"] = market["liquidityUsd"]
        else:
            event.pop("liquidityUsd", None)
        if event["priceUsd"] <= 0 and market["priceUsd"] > 0:
            event["priceUsd"] = market["priceUsd"]

    trades = reconstruct_closed_trades(events)
    return {
        "meta": {
            "source": "live",
            "label": "Live public scan",
            "address": wallet,
            "partialHistory": True,
            "windowNote": ("Recent window / partial history: last %d confirmed transactions, capped at %d signatures and %d token events. Public RPC is not a full archive." % (
                fetched - skipped_txs, MAX_SIGNATURES, MAX_EVENTS)) + (
                "" if skipped_txs == 0 else " %d transaction%s could not be read, so this audit may be missing trades." % (
                    skipped_txs, "" if skipped_txs == 1 else "s")),
            "txCount": fetched - skipped_txs,
            "eventCount": len(events),
            "solPriceUsd": sol_price_usd,
            "scannedAt": _now_ms(),
        },
        "events": events,
        "trades": trades,
    }
