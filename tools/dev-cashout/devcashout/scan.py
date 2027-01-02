"""Dev Cash-Out Trace scanner (read-only).

Given a Solana token mint, a pool address, a $TICKER, or a DexScreener / Solscan / pump.fun link, answers
"did the creator cash out, how much SOL did they take, and where did that SOL go?"

Steps:
1. Creator: RugCheck creator, Jupiter dev, GeckoTerminal developer_address. On pump.fun coins created with a
   "creator fee" setup, RugCheck creator is the fee vault (a program account owned by the pump fee program),
   not the person who launched the coin, so program-owned candidates are dropped. When the wallet sources
   disagree, both are shown and the one with real history for this coin is traced.
2. Creator token accounts for this mint (associated token accounts for SPL Token and Token-2022, plus any
   account listed by getTokenAccountsByOwner): getSignaturesForAddress, failed transactions dropped, then
   getTransaction on the successful ones (bounded). If the token accounts show nothing, the creator wallet's
   own history is read (bounded).
3. Each creator transaction is classified: bought / received at launch, sold (tokens down and SOL / wrapped SOL /
   USDC / USDT up, or a swap program), moved out (tokens down, nothing paid: a transfer, not a cash-out),
   burned, or no token change. Incoming SOL with no token sale is labelled separately (creator fees, rent
   refunds) and never counted as sell proceeds.
4. Current creator balance: getTokenAccountsByOwner (mint filter) and RugCheck creatorBalance.
5. Where the SOL went: creator wallet signatures after the first sale (bounded), outgoing SOL transfers grouped
   by destination: known exchange wallet, a fresh wallet (created by that transfer), a wallet that bought this
   coin, or another wallet. Creator SOL balance now.
6. Price context: GeckoTerminal hourly OHLCV of the main pool around the biggest sale.
7. Moved, not sold: the wallet that received the biggest transfer is followed one hop (did it sell?).

Sources (free, public): Solana RPC (mainnet-beta first for deep history), RugCheck, Jupiter lite, GeckoTerminal,
DexScreener. Helius and Birdeye are not needed. Information only: never a buy or sell signal.
"""
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from . import net
from .addresses import is_solana_address
from .ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM, associated_token_address

LAMPORTS = 1_000_000_000
SYSTEM = "11111111111111111111111111111111"
TOKEN_PROGRAMS = {SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM}
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
QUOTES = {WSOL, USDC, USDT}
BURNS = {SYSTEM, "1nc1nerator11111111111111111111111111111111"}
DEX_PROGRAMS = {
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8", "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK", "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo", "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG", "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",
}
SWAP_PROGRAMS = {
    "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4": "Jupiter",
    "JUP4Fb2cqiRUcaTHdrPC8h2gNsA2ETXiPDD33WcGuJB": "Jupiter",
    "DCA265Vj8a9CEuX1eb1LWRnDT7uK6q1xMipnNyatn23M": "Jupiter DCA",
    "jupoNjAxXgZ4rjzxzPMP4oxduvQsQtZzyknqvzYNrNu": "Jupiter limit order",
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P": "pump.fun",
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA": "PumpSwap",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8": "Raydium",
    "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C": "Raydium CPMM",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK": "Raydium CLMM",
    "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj": "Raydium LaunchLab",
    "routeUGWgWzqBWFcrCfv8tritsqukccJPu3q5GPP3xS": "Raydium router",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo": "Meteora DLMM",
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB": "Meteora",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG": "Meteora DAMM v2",
    "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN": "Meteora DBC",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc": "Orca",
    "9W959DqEETiGZocYWCQPaJ6sBmUzgfxXfqGeTEdp3aQP": "Orca",
    "MoonCVVNZFSYkqNXP6bxHLPL6QQJiMagDL3qcqUQTrG": "Moonshot",
    "boop8hVGQGqehUK2iVEMEnMrL5RbjywRzHKBmBE7ry4": "Boop",
    "HEAVENoP2qxoeuF8Dj2oT1GHEnu49U5mJYkdeC8BAX2o": "Heaven",
    "HuTkmnrv4zPnArMqpbMbFhfwzTR7xfWQZHH1aQKzDKFZ": "OKX DEX",
    "6m2CDdhRgxpH4WjvdzxAYbGxwdGUz5MziiL5jek2kBma": "OKX DEX",
    "FLUXubRmkEi2q6K3Y9kBPg9248ggaZVsoSFhtJHSrm1X": "FluxBeam",
}
KNOWN_EXCHANGES = {
    "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM": "Binance",
    "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9": "Binance",
    "H8sMJSCQxfKiFTCfDR3DUMLPwcRbM61LGFJ8N4dK3WjS": "Coinbase",
    "2AQdpHJ2JpcEgPiATUXjQxA8QmafFegfQwSLWSprPicm": "Coinbase",
}

SIG_PAGE = 1000
MAX_SIG_PAGES = 2
MAX_TOKEN_TX = 70          # successful creator token-account transactions read (newest first)
MAX_WALLET_TX = 40         # creator wallet transactions read when the token accounts show nothing
FLOW_SIG_LIMIT = 150       # creator wallet signatures listed after the first sale
FLOW_TX_CAP = 45           # ... of which this many are read
HOP_TX_CAP = 12
MIN_OUT_SOL = 0.05         # outgoing SOL transfers below this are ignored (fees, rent, dust)
SELL_SOL_MIN = 0.002       # SOL gain above this on a token decrease counts as payment
STABLE_MIN = 0.05
DUST_SHARE = 0.0005        # token changes under 0.05% of supply are dust
MOST_SOLD = 0.80           # sold >= 80% of the creator's coins: cashed out
SOME_SOLD = 0.05           # sold >= 5%: took some profit
MOVED_MOST = 0.50          # moved >= 50% of the creator's coins out without selling
MOVED_OUT_SHARE = 0.50     # >= 50% of proceeds left the creator wallet: "moved out"
FRESH_SLACK_S = 120
TIME_BUDGET_S = 75
WORKERS = 6
CACHE_TTL_S = 120

_cache = {}
_cache_lock = threading.Lock()


class NotToken(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


class TickerProblem(Exception):
    def __init__(self, kind, ticker, options=None):
        super().__init__(kind)
        self.kind = kind
        self.ticker = ticker
        self.options = options or []


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def _f(v):
    try:
        if v is None or isinstance(v, bool):
            return None
        x = float(v)
        return x if x == x and x not in (float("inf"), float("-inf")) else None
    except (TypeError, ValueError):
        return None


def _raw(bal):
    ui = bal.get("uiTokenAmount") if isinstance(bal, dict) else None
    try:
        return int(ui.get("amount")) if isinstance(ui, dict) else 0
    except (TypeError, ValueError):
        return 0


# ---------------------------------------------------------------- RPC helpers

def _rpc_each(method, params, rpc_transport, accept):
    """Like net.try_endpoints, but moves on when an endpoint answers with a result we cannot use."""
    if rpc_transport is not None:
        return rpc_transport(method, params)
    last = None
    fallback = None
    for url in net.rpc_endpoints():
        try:
            res = net.rpc_request(url, method, params, retries=1)
        except net.RpcError as e:
            last = e
            continue
        if accept(res):
            return res
        if fallback is None:
            fallback = res
    if fallback is not None:
        return fallback
    raise last if last else net.RpcError("All RPC endpoints failed")


def account_info(addr, rpc_transport=None):
    res = _rpc_each("getAccountInfo", [addr, {"encoding": "jsonParsed"}], rpc_transport, lambda r: True)
    v = res.get("value") if isinstance(res, dict) else None
    return v if isinstance(v, dict) else None


def account_kind(addr, rpc_transport=None):
    """Return (kind, info). kind: mint | token_account | pool | wallet | program | missing | rpc_failed."""
    try:
        v = account_info(addr, rpc_transport)
    except net.RpcError:
        return "rpc_failed", None
    if not v:
        return "missing", None
    owner = v.get("owner")
    data = v.get("data")
    if isinstance(data, dict):
        t = (data.get("parsed") or {}).get("type")
        if t == "mint":
            return "mint", v
        if t == "account":
            return "token_account", v
    if owner in DEX_PROGRAMS:
        return "pool", v
    if v.get("executable"):
        return "program", v
    if owner == SYSTEM:
        return "wallet", v
    return "program", v


def signatures(addr, rpc_transport=None, max_pages=MAX_SIG_PAGES, before=None, limit=SIG_PAGE):
    """Newest-first signature rows. Returns (rows, reached_oldest)."""
    rows = []
    for _ in range(max_pages):
        opts = {"limit": limit}
        if before:
            opts["before"] = before
        page = _rpc_each("getSignaturesForAddress", [addr, opts], rpc_transport, lambda r: isinstance(r, list))
        page = [r for r in page if isinstance(r, dict) and r.get("signature")] if isinstance(page, list) else []
        rows.extend(page)
        if len(page) < limit:
            return rows, True
        before = page[-1]["signature"]
    return rows, False


def get_tx(sig, rpc_transport=None):
    return _rpc_each("getTransaction", [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1,
                                              "commitment": "confirmed"}], rpc_transport,
                     lambda r: isinstance(r, dict))


def fetch_txs(rows, rpc_transport=None, deadline=None):
    """Fetch transactions in parallel. Returns list of (row, tx or None) in the same order."""
    out = [None] * len(rows)

    def one(i):
        if deadline and time.time() > deadline:
            return
        try:
            out[i] = get_tx(rows[i]["signature"], rpc_transport)
        except Exception:  # noqa: BLE001 - a missing transaction is skipped
            out[i] = None

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        list(ex.map(one, range(len(rows))))
    return list(zip(rows, out, strict=False))


def owner_token_accounts(owner, mint, rpc_transport=None):
    """Token accounts of owner for mint: list of (pubkey, ui amount). None if the lookup failed."""
    try:
        res = _rpc_each("getTokenAccountsByOwner", [owner, {"mint": mint}, {"encoding": "jsonParsed"}],
                        rpc_transport, lambda r: isinstance(r, dict) and isinstance(r.get("value"), list))
    except net.RpcError:
        return None
    vals = res.get("value") if isinstance(res, dict) else None
    if not isinstance(vals, list):
        return None
    out = []
    for v in vals:
        try:
            info = v["account"]["data"]["parsed"]["info"]
            out.append((v.get("pubkey"), float(info["tokenAmount"]["uiAmountString"])))
        except (KeyError, TypeError, ValueError):
            continue
    return out


# ---------------------------------------------------------------- HTTP sources

def _get(url, transport, tries=3):
    for i in range(tries):
        try:
            return net.http_get_json(url, transport)
        except Exception:  # noqa: BLE001 - a missing optional source is handled by the caller
            if transport is not None or i == tries - 1:
                return None
            time.sleep(0.6 * (i + 1))
    return None


def lookup_pair(addr, get_transport=None):
    d = _get("https://api.dexscreener.com/latest/dex/pairs/solana/" + addr, get_transport)
    if not isinstance(d, dict):
        return None
    pairs = d.get("pairs") or ([d["pair"]] if d.get("pair") else [])
    for p in pairs:
        if isinstance(p, dict) and p.get("pairAddress") == addr:
            return p
    for p in pairs:
        if isinstance(p, dict):
            return p
    return None


def coin_from_pair(p):
    base = (p.get("baseToken") or {}).get("address")
    quote = (p.get("quoteToken") or {}).get("address")
    if base in QUOTES and quote and is_solana_address(quote) and quote not in QUOTES:
        return quote
    if base and is_solana_address(base):
        return base
    if quote and is_solana_address(quote):
        return quote
    return None


def resolve_ticker(ticker, get_transport=None):
    """Jupiter lite token search. Returns the mint only if the ticker points at one clear coin."""
    j = _get("https://lite-api.jup.ag/tokens/v2/search?query=" + urllib.parse.quote(ticker), get_transport)
    if not isinstance(j, list):
        raise TickerProblem("lookup_failed", ticker)
    same = [t for t in j if isinstance(t, dict) and str(t.get("symbol") or "").lstrip("$").lower() == ticker.lower()
            and is_solana_address(str(t.get("id") or ""))]
    if not same:
        raise TickerProblem("not_found", ticker)
    same.sort(key=lambda t: _f(t.get("liquidity")) or 0.0, reverse=True)
    top = _f(same[0].get("liquidity")) or 0.0
    verified = [t for t in same if t.get("isVerified") or "verified" in (t.get("tags") or [])]
    if len(same) == 1:
        return same[0]["id"]
    if len(verified) == 1 and verified[0] is same[0]:
        return verified[0]["id"]
    second = _f(same[1].get("liquidity")) or 0.0
    if top >= 10000 and top >= 20 * max(second, 1.0):
        return same[0]["id"]
    raise TickerProblem("ambiguous", ticker, [(t["id"], str(t.get("symbol") or ""), _f(t.get("liquidity")))
                                              for t in same[:4]])


def fetch_sources(mint, get_transport=None):
    urls = {
        "rugcheck": "https://api.rugcheck.xyz/v1/tokens/" + mint + "/report",
        "jupiter": "https://lite-api.jup.ag/tokens/v2/search?query=" + mint,
        "gecko": "https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/info",
        "dex": "https://api.dexscreener.com/latest/dex/tokens/" + mint,
    }
    out = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        for k, f in futs.items():
            try:
                out[k] = f.result()
            except Exception:  # noqa: BLE001
                out[k] = None
    return out


def creator_candidates(mint, src):
    """Return list of (source, address) creator candidates."""
    out = []
    rc = src.get("rugcheck")
    if isinstance(rc, dict) and rc.get("creator") and is_solana_address(str(rc["creator"])):
        out.append(("RugCheck", rc["creator"]))
    j = src.get("jupiter")
    if isinstance(j, list):
        for t in j:
            if isinstance(t, dict) and t.get("id") == mint and t.get("dev") and is_solana_address(str(t["dev"])):
                out.append(("Jupiter", t["dev"]))
                break
    g = src.get("gecko")
    da = (((g or {}).get("data") or {}).get("attributes") or {}).get("developer_address") if isinstance(g, dict) \
        else None
    if da and is_solana_address(str(da)):
        out.append(("GeckoTerminal", da))
    return out


def main_pool(mint, src):
    best, best_liq = None, -1.0
    d = src.get("dex")
    if isinstance(d, dict):
        for p in d.get("pairs") or []:
            if isinstance(p, dict) and (p.get("baseToken") or {}).get("address") == mint and p.get("pairAddress"):
                liq = _f((p.get("liquidity") or {}).get("usd")) or 0.0
                if liq > best_liq:
                    best, best_liq = p["pairAddress"], liq
    return best


# ---------------------------------------------------------------- transaction parsing (pure)

def _keys(msg, meta):
    out = []
    for item in msg.get("accountKeys") if isinstance(msg.get("accountKeys"), list) else []:
        if isinstance(item, str):
            out.append({"pubkey": item, "signer": None})
        elif isinstance(item, dict):
            out.append({"pubkey": str(item.get("pubkey") or ""), "signer": item.get("signer")})
    loaded = meta.get("loadedAddresses")
    if isinstance(loaded, dict):
        for k in list(loaded.get("writable") or []) + list(loaded.get("readonly") or []):
            out.append({"pubkey": str(k), "signer": False})
    return out


def _instructions(tx, meta):
    msg = tx.get("message") or {}
    out = list(msg.get("instructions") or []) if isinstance(msg.get("instructions"), list) else []
    for inner in meta.get("innerInstructions") or [] if isinstance(meta.get("innerInstructions"), list) else []:
        if isinstance(inner, dict) and isinstance(inner.get("instructions"), list):
            out.extend(inner["instructions"])
    return [i for i in out if isinstance(i, dict)]


def _sol_delta(pubs, meta, who):
    if who not in pubs:
        return 0
    i = pubs.index(who)
    pre, post = meta.get("preBalances") or [], meta.get("postBalances") or []
    if i < len(pre) and i < len(post):
        return _int(post[i]) - _int(pre[i])
    return 0


def parse_tx(sig, raw, wallet, mint, sig_row=None):
    """Summarise one transaction from the creator wallet's point of view for one mint. None if unreadable."""
    if not isinstance(raw, dict):
        return None
    meta, tx = raw.get("meta"), raw.get("transaction")
    msg = tx.get("message") if isinstance(tx, dict) else None
    if not isinstance(meta, dict) or not isinstance(msg, dict):
        return None
    keys = _keys(msg, meta)
    pubs = [k["pubkey"] for k in keys]
    fee = _int(meta.get("fee"))
    fee_payer = pubs[0] if pubs else ""
    signers = {k["pubkey"] for k in keys if k.get("signer")}
    sol_delta = _sol_delta(pubs, meta, wallet)
    sol_flow = sol_delta + (fee if fee_payer == wallet else 0)

    acct_owner = {}
    pre_by, post_by = {}, {}
    for side, store in (("preTokenBalances", pre_by), ("postTokenBalances", post_by)):
        for b in meta.get(side) or [] if isinstance(meta.get(side), list) else []:
            if not isinstance(b, dict) or not isinstance(b.get("accountIndex"), int):
                continue
            i = b["accountIndex"]
            if 0 <= i < len(pubs):
                acct_owner[pubs[i]] = b.get("owner")
            key = (pubs[i] if 0 <= i < len(pubs) else str(i), b.get("mint"), b.get("owner"))
            store[key] = store.get(key, 0) + _raw(b)
    deltas = {key: post_by.get(key, 0) - pre_by.get(key, 0) for key in set(pre_by) | set(post_by)}

    def owner_sum(who, mints):
        return sum(d for (acc, m, o), d in deltas.items() if o == who and m in mints)

    mint_delta = owner_sum(wallet, {mint})
    wsol_delta = owner_sum(wallet, {WSOL}) if mint != WSOL else 0
    stable_delta = owner_sum(wallet, {USDC, USDT} - {mint})
    recipients, senders, burned, created_cost = {}, {}, False, 0
    programs = set()
    created = False
    ins = _instructions(tx, meta)
    for ins_ in ins:
        pid = ins_.get("programId")
        if isinstance(pid, str):
            programs.add(pid)
        parsed = ins_.get("parsed")
        if not isinstance(parsed, dict):
            continue
        info = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}
        typ = str(parsed.get("type") or "")
        prog = ins_.get("program")
        if prog in ("spl-token", "spl-token-2022"):
            if typ in ("transfer", "transferChecked", "transferCheckedWithFee"):
                src, dst = info.get("source"), info.get("destination")
                if acct_owner.get(src) == wallet and (info.get("mint") in (None, mint)):
                    dst_owner = acct_owner.get(dst) or dst
                    if dst_owner and dst_owner != wallet:
                        recipients[dst_owner] = recipients.get(dst_owner, 0) + 1
                        if dst_owner in BURNS:
                            burned = True
            elif typ in ("burn", "burnChecked") and info.get("mint") in (None, mint) \
                    and (acct_owner.get(info.get("account")) == wallet or info.get("authority") == wallet):
                burned = True
        elif prog == "system" and typ in ("createAccount", "createAccountWithSeed"):
            if info.get("source") == wallet:
                created_cost += _int(info.get("lamports"))
    for (_acc, m, o), d in deltas.items():
        if m == mint and o and o != wallet:
            if d > 0 and mint_delta < 0:
                recipients[o] = recipients.get(o, 0) + 1
            if d < 0 and mint_delta > 0:
                senders[o] = senders.get(o, 0) + 1
    logs = meta.get("logMessages") if isinstance(meta.get("logMessages"), list) else []
    for lg in logs:
        if isinstance(lg, str) and lg.strip() in ("Program log: Instruction: Create",
                                                 "Program log: Instruction: CreateV2"):
            created = True
    swap = sorted({SWAP_PROGRAMS[p] for p in programs if p in SWAP_PROGRAMS})
    bt = raw.get("blockTime")
    if not isinstance(bt, (int, float)) and sig_row:
        bt = sig_row.get("blockTime")
    return {
        "signature": sig,
        "time": int(bt) if isinstance(bt, (int, float)) else None,
        "failed": meta.get("err") is not None,
        "fee_payer": fee_payer,
        "wallet_signed": wallet in signers,
        "sol_flow": sol_flow / LAMPORTS,
        "sol_delta": sol_delta / LAMPORTS,
        "created_cost": created_cost / LAMPORTS,
        "mint_delta_raw": mint_delta,
        "wsol_delta_raw": wsol_delta,
        "stable_delta_raw": stable_delta,
        "swap_programs": swap,
        "recipients": sorted(recipients, key=lambda s: -recipients[s]),
        "senders": sorted(senders, key=lambda s: -senders[s]),
        "burned": burned,
        "created": created,
        "programs": programs,
    }


def classify_event(p, dec_mint, dec_stable=6):
    """Classify one parsed creator transaction. Returns dict with kind and amounts (ui units)."""
    tok = p["mint_delta_raw"] / (10 ** dec_mint)
    wsol = p["wsol_delta_raw"] / LAMPORTS if p["wsol_delta_raw"] else 0.0
    stable = p["stable_delta_raw"] / (10 ** dec_stable) if p["stable_delta_raw"] else 0.0
    sol = p["sol_flow"]
    ev = {"time": p["time"], "signature": p["signature"], "tokens": tok, "sol": 0.0, "stable": 0.0,
          "swap": p["swap_programs"], "signed": p["wallet_signed"], "recipients": p["recipients"]}
    if p["failed"]:
        ev["kind"] = "failed"
        return ev
    if tok > 0:
        paid = sol + p["created_cost"] < -0.003 or wsol < -1e-9 or stable < -STABLE_MIN
        ev["kind"] = "bought" if (paid or (p["swap_programs"] and p["wallet_signed"])) else "received"
        ev["paid_sol"] = max(0.0, -(sol + p["created_cost"])) + max(0.0, -wsol)
        return ev
    if tok < 0:
        gain_sol = sol + wsol
        if gain_sol > SELL_SOL_MIN or stable > STABLE_MIN:
            ev["kind"] = "sold"
            ev["sol"] = max(0.0, gain_sol)
            ev["stable"] = max(0.0, stable)
            return ev
        if p["burned"]:
            ev["kind"] = "burned"
            return ev
        if p["swap_programs"] and p["wallet_signed"] and gain_sol > -0.01 and stable >= -STABLE_MIN:
            # Sold through a router that paid out somewhere we cannot see as a creator balance change.
            ev["kind"] = "sold"
            ev["proceeds_unseen"] = True
            return ev
        ev["kind"] = "moved_out"
        return ev
    if sol > 0.001 and not p["wallet_signed"]:
        ev["kind"] = "incoming_sol"
        ev["sol"] = sol
        return ev
    if sol > 0.001:
        ev["kind"] = "incoming_sol"
        ev["sol"] = sol
        return ev
    ev["kind"] = "other"
    if p["created"] and p["wallet_signed"]:
        ev["kind"] = "created"
    return ev


def sol_transfers_from(raw, wallet):
    """Outgoing SOL transfers signed by wallet in one transaction: list of (destination, sol)."""
    if not isinstance(raw, dict) or not isinstance(raw.get("meta"), dict):
        return []
    meta, tx = raw["meta"], raw.get("transaction") or {}
    if meta.get("err") is not None:
        return []
    out = []
    for ins_ in _instructions(tx, meta):
        parsed = ins_.get("parsed")
        if ins_.get("program") != "system" or not isinstance(parsed, dict):
            continue
        info = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}
        typ = str(parsed.get("type") or "")
        if typ in ("transfer", "transferWithSeed", "createAccount", "createAccountWithSeed"):
            if info.get("source") == wallet:
                dst = info.get("destination") or info.get("newAccount")
                lam = _int(info.get("lamports"))
                if dst and dst != wallet and lam > 0:
                    out.append((dst, lam / LAMPORTS, typ.startswith("createAccount")))
    return out



# ---------------------------------------------------------------- creator choice

def choose_creator(cands, owners, activity):
    """Pick the creator wallet to trace.

    cands: [(source, address)], owners: address -> owner program (None if account missing),
    activity: address -> number of successful token-account transactions for this mint (+1 if it holds some).
    Returns dict creator, sources, others, vault (program-owned candidate), disagree."""
    grouped = {}
    for s, a in cands:
        grouped.setdefault(a, []).append(s)
    vaults = [a for a in grouped if owners.get(a) not in (None, SYSTEM) and owners.get(a) not in TOKEN_PROGRAMS]
    wallets = [a for a in grouped if a not in vaults]
    res = {"creator": None, "sources": [], "others": [], "vault": vaults[0] if vaults else None,
           "disagree": False, "candidates": grouped}
    if not wallets:
        return res
    if len(wallets) == 1:
        res["creator"] = wallets[0]
        res["sources"] = grouped[wallets[0]]
        return res
    res["disagree"] = True

    def rank(a):
        return (len(grouped[a]), activity.get(a, 0), 1 if "Jupiter" in grouped[a] else 0)

    wallets.sort(key=rank, reverse=True)
    res["creator"] = wallets[0]
    res["sources"] = grouped[wallets[0]]
    res["others"] = [{"address": a, "sources": grouped[a]} for a in wallets[1:]]
    return res


# ---------------------------------------------------------------- analysis (pure)

def analyze(events, supply_ui, balance_ui, history_complete=True):
    """Summarise classified creator events. events oldest first."""
    supply_ui = supply_ui or 0.0
    dust = max(supply_ui * DUST_SHARE, 0.0)
    got = sold_tok = moved_tok = burned_tok = 0.0
    proceeds_sol = proceeds_stable = spent_sol = fees_sol = 0.0
    running = peak = 0.0
    sells, moves, buys = [], [], []
    unseen = 0
    for e in events:
        k = e["kind"]
        t = abs(e.get("tokens") or 0.0)
        if k in ("bought", "received"):
            got += t
            running += t
            peak = max(peak, running)
            if k == "bought":
                spent_sol += e.get("paid_sol") or 0.0
                buys.append(e)
        elif k == "sold":
            if t < dust and not sells:
                continue
            sold_tok += t
            running -= t
            proceeds_sol += e.get("sol") or 0.0
            proceeds_stable += e.get("stable") or 0.0
            if e.get("proceeds_unseen"):
                unseen += 1
            sells.append(e)
        elif k == "moved_out":
            moved_tok += t
            running -= t
            moves.append(e)
        elif k == "burned":
            burned_tok += t
            running -= t
        elif k == "incoming_sol":
            fees_sol += e.get("sol") or 0.0
    base = max(peak, got)
    bal = balance_ui if balance_ui is not None else max(running, 0.0)
    inferred = None
    if not history_complete and base > 0:
        # History limit reached: some transactions were not read. Coins that left the creator but were not seen
        # leaving are assigned to the way the creator was seen moving coins out (sales vs transfers).
        gap = got - sold_tok - moved_tok - burned_tok - bal
        if gap > 0.10 * base:
            if sells and sold_tok >= moved_tok:
                sold_tok += gap
                inferred = "sold"
            elif moves:
                moved_tok += gap
                inferred = "moved"
            elif bal <= 0.05 * base:
                inferred = "unknown"
    sold_share = sold_tok / base if base > 0 else 0.0
    moved_share = moved_tok / base if base > 0 else 0.0
    held_share = bal / base if base > 0 else 0.0
    return {
        "got": got, "peak": peak, "base": base, "sold_tokens": sold_tok, "moved_tokens": moved_tok,
        "burned_tokens": burned_tok, "balance": bal, "proceeds_sol": proceeds_sol,
        "proceeds_stable": proceeds_stable, "spent_sol": spent_sol, "incoming_sol": fees_sol,
        "sells": sells, "moves": moves, "buys": buys, "sold_share": min(sold_share, 1.0),
        "moved_share": min(moved_share, 1.0), "held_share": held_share, "unseen_proceeds": unseen,
        "history_complete": history_complete, "supply": supply_ui, "inferred": inferred,
        "first_sell_time": min((s["time"] for s in sells if s.get("time")), default=None),
        "biggest_sell": max(sells, key=lambda s: (s.get("sol") or 0.0) + abs(s.get("tokens") or 0.0) * 0)
        if sells else None,
    }


def decide_verdict(a, flow=None):
    """Return verdict key: holding | partial | cashed_out | moved | unknown | no_history."""
    if a is None:
        return "unknown"
    if a.get("inferred") == "unknown":
        return "no_history"
    if a["base"] <= 0 and not a["sells"]:
        if a["balance"] and a["balance"] > 0:
            return "holding"
        return "never_held" if a["history_complete"] else "no_history"
    if a["sold_share"] >= MOST_SOLD or (a["sells"] and a["held_share"] <= 0.05 and a["sold_share"] >= 0.5):
        return "cashed_out"
    if a["sold_share"] >= SOME_SOLD or (a["sells"] and (a["proceeds_sol"] >= 0.5 or a["proceeds_stable"] >= 50)):
        return "partial"
    if a["moved_share"] >= MOVED_MOST and a["held_share"] < 0.5:
        return "moved"
    return "holding"


def price_context(candles, sell_time):
    """candles: list of [ts, open, high, low, close, vol], hourly. Returns dict or None."""
    rows = [c for c in candles or [] if isinstance(c, list) and len(c) >= 5 and _f(c[0]) is not None]
    if not rows or not sell_time:
        return None
    rows.sort(key=lambda c: c[0])
    before = [c for c in rows if c[0] <= sell_time + 3600]
    if not before:
        return None
    at = min(rows, key=lambda c: abs(c[0] + 1800 - sell_time))
    price = _f(at[4])
    high_before = max(_f(c[2]) or 0.0 for c in before)
    peak_all = max(rows, key=lambda c: _f(c[2]) or 0.0)
    if not price or high_before <= 0:
        return None
    ratio = price / high_before
    after = [c for c in rows if c[0] > sell_time]
    later_low = min((_f(c[3]) or price for c in after), default=None)
    if ratio >= 0.7:
        label = "near the top"
    elif ratio <= 0.4:
        label = "after the price had already dropped"
    else:
        label = "below the top"
    return {"price": price, "high_before": high_before, "ratio": ratio, "label": label,
            "peak_time": peak_all[0], "later_low": later_low,
            "drop_after": (1.0 - later_low / price) if later_low and price else None}



# ---------------------------------------------------------------- history gathering

def token_account_rows(creator, mint, rpc_transport=None):
    """Successful signature rows for the creator's token accounts of this mint, plus account list info."""
    accts = []
    for prog in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        a = associated_token_address(creator, mint, prog)
        if a:
            accts.append(a)
    owned = owner_token_accounts(creator, mint, rpc_transport)
    for pk, _amt in owned or []:
        if pk and pk not in accts:
            accts.append(pk)
    rows, complete, failed = {}, True, 0
    for a in accts:
        try:
            rs, reached = signatures(a, rpc_transport)
        except net.RpcError:
            complete = False
            continue
        if not reached:
            complete = False
        for r in rs:
            if r.get("err"):
                failed += 1
                continue
            rows[r["signature"]] = r
    out = sorted(rows.values(), key=lambda r: (r.get("blockTime") or 0, r.get("slot") or 0))
    bal = None if owned is None else sum(amt for _pk, amt in owned)
    return out, complete, failed, bal, len(accts)


def pick_rows(rows, cap):
    """Keep up to cap rows: the oldest half (launch) and the newest rest. rows oldest first."""
    if len(rows) <= cap:
        return rows, True
    half = cap // 2
    return rows[:half] + rows[-(cap - half):], False


def events_from_rows(rows, creator, mint, dec, rpc_transport=None, deadline=None):
    evs, unread = [], 0
    for row, tx in fetch_txs(rows, rpc_transport, deadline):
        if tx is None:
            unread += 1
            continue
        p = parse_tx(row["signature"], tx, creator, mint, row)
        if p is None:
            unread += 1
            continue
        evs.append(classify_event(p, dec))
    evs.sort(key=lambda e: e.get("time") or 0)
    return evs, unread


def wallet_events(creator, mint, dec, rpc_transport=None, deadline=None):
    """Fallback: read the creator wallet's own history (bounded) and keep transactions touching this mint."""
    try:
        rows, reached = signatures(creator, rpc_transport, max_pages=1)
    except net.RpcError:
        return [], False, 0, []
    ok = [r for r in rows if not r.get("err")]
    ok.sort(key=lambda r: (r.get("blockTime") or 0, r.get("slot") or 0))
    chosen, full = pick_rows(ok, MAX_WALLET_TX)
    evs, unread = events_from_rows(chosen, creator, mint, dec, rpc_transport, deadline)
    evs = [e for e in evs if e["kind"] in ("bought", "received", "sold", "moved_out", "burned", "created")]
    return evs, reached and full and unread == 0, len(ok), rows


def trace_sol_flow(creator, mint, first_sell_time, proceeds_sol, rpc_transport=None, deadline=None, known=None):
    """Follow outgoing SOL from the creator after the first sale. Returns dict."""
    out = {"checked": 0, "listed": 0, "destinations": [], "out_sol": 0.0, "balance_sol": None,
           "complete": True, "moved_share": None}
    try:
        rows, reached = signatures(creator, rpc_transport, max_pages=1, limit=FLOW_SIG_LIMIT)
    except net.RpcError:
        out["complete"] = False
        out["failed"] = True
        return out
    out["listed"] = len(rows)
    ok = [r for r in rows if not r.get("err")]
    after = [r for r in ok if (r.get("blockTime") or 0) >= (first_sell_time or 0)]
    oldest_listed = min((r.get("blockTime") or 0 for r in rows), default=None)
    if not reached and oldest_listed and first_sell_time and oldest_listed > first_sell_time:
        out["complete"] = False
    after.sort(key=lambda r: (r.get("blockTime") or 0))
    if len(after) > FLOW_TX_CAP:
        # Keep the transactions right after the first sale (when cash-outs usually move) and the newest ones.
        after = after[:FLOW_TX_CAP * 2 // 3] + after[-(FLOW_TX_CAP - FLOW_TX_CAP * 2 // 3):]
        out["complete"] = False
    dests = {}
    for row, tx in fetch_txs(after, rpc_transport, deadline):
        if tx is None:
            continue
        out["checked"] += 1
        p = parse_tx(row["signature"], tx, creator, mint, row)
        sold_here = False
        if p is not None:
            ev = classify_event(p, 6)
            sold_here = ev["kind"] == "sold"
        for dst, sol, created in sol_transfers_from(tx, creator):
            if sol < MIN_OUT_SOL or sold_here:
                continue
            d = dests.setdefault(dst, {"address": dst, "sol": 0.0, "n": 0, "created": False,
                                       "first_time": row.get("blockTime")})
            d["sol"] += sol
            d["n"] += 1
            d["created"] = d["created"] or created
    ranked = sorted(dests.values(), key=lambda d: -d["sol"])
    out["out_sol"] = sum(d["sol"] for d in ranked)
    for d in ranked[:4]:
        d["label"], d["kind"] = label_destination(d, creator, mint, rpc_transport, known)
    out["destinations"] = ranked[:4]
    out["more_destinations"] = max(0, len(ranked) - 4)
    try:
        v = account_info(creator, rpc_transport)
        out["balance_sol"] = (_int(v.get("lamports")) / LAMPORTS) if v else 0.0
    except net.RpcError:
        out["balance_sol"] = None
    if proceeds_sol and proceeds_sol > 0:
        out["moved_share"] = min(1.0, out["out_sol"] / proceeds_sol)
    return out


def label_destination(d, creator, mint, rpc_transport=None, known=None):
    a = d["address"]
    if a in KNOWN_EXCHANGES:
        return KNOWN_EXCHANGES[a] + " (known exchange wallet)", "exchange"
    kn = (known or {}).get(a) if isinstance(known, dict) else None
    if isinstance(kn, dict) and str(kn.get("type") or "").upper() in ("EXCHANGE", "CEX"):
        return str(kn.get("name") or "exchange") + " (labelled exchange)", "exchange"
    try:
        v = account_info(a, rpc_transport)
    except net.RpcError:
        v = None
    if v and v.get("owner") not in (SYSTEM, None):
        return "a program account", "program"
    held = owner_token_accounts(a, mint, rpc_transport)
    if held and sum(x for _p, x in held) > 0:
        return "a wallet that holds this coin", "holder"
    if d.get("created"):
        try:
            rows, reached = signatures(a, rpc_transport, max_pages=1, limit=50)
        except net.RpcError:
            rows, reached = [], False
        if reached and len(rows) <= 30:
            return "a fresh wallet (created by this transfer)", "fresh"
        return "a wallet created by this transfer", "fresh"
    return "another wallet", "wallet"


def hop_check(recipient, mint, dec, rpc_transport=None, deadline=None):
    """One hop: did the wallet that received the creator's moved coins sell them?"""
    res = {"address": recipient, "sold": False, "sold_tokens": 0.0, "proceeds_sol": 0.0, "moved_on": False,
           "checked": 0, "balance": None}
    accts = []
    for prog in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        a = associated_token_address(recipient, mint, prog)
        if a:
            accts.append(a)
    held = owner_token_accounts(recipient, mint, rpc_transport)
    res["balance"] = None if held is None else sum(x for _p, x in held)
    for pk, _x in held or []:
        if pk and pk not in accts:
            accts.append(pk)
    rows = {}
    for a in accts[:3]:
        try:
            rs, _ = signatures(a, rpc_transport, max_pages=1, limit=200)
        except net.RpcError:
            continue
        for r in rs:
            if not r.get("err"):
                rows[r["signature"]] = r
    ordered = sorted(rows.values(), key=lambda r: (r.get("blockTime") or 0))
    chosen, _full = pick_rows(ordered, HOP_TX_CAP)
    evs, _unread = events_from_rows(chosen, recipient, mint, dec, rpc_transport, deadline)
    res["checked"] = len(evs)
    for e in evs:
        if e["kind"] == "sold":
            res["sold"] = True
            res["sold_tokens"] += abs(e["tokens"])
            res["proceeds_sol"] += e.get("sol") or 0.0
        elif e["kind"] == "moved_out":
            res["moved_on"] = True
    return res


def ohlcv(pool, get_transport=None, before=None):
    if not pool:
        return None
    url = ("https://api.geckoterminal.com/api/v2/networks/solana/pools/" + pool
           + "/ohlcv/hour?aggregate=1&limit=1000&currency=usd")
    if before:
        url += "&before_timestamp=%d" % int(before)
    g = _get(url, get_transport, tries=2)
    try:
        return g["data"]["attributes"]["ohlcv_list"]
    except (KeyError, TypeError):
        return None


# ---------------------------------------------------------------- main scan

def _supply_and_decimals(mint, rc, rpc_transport=None):
    dec, supply = None, None
    tok = (rc or {}).get("token") if isinstance(rc, dict) else None
    if isinstance(tok, dict):
        dec = tok.get("decimals") if isinstance(tok.get("decimals"), int) else None
        supply = _f(tok.get("supply"))
    if dec is None or supply is None:
        try:
            v = account_info(mint, rpc_transport)
            info = ((v or {}).get("data") or {}).get("parsed", {}).get("info", {})
            if dec is None and isinstance(info.get("decimals"), int):
                dec = info["decimals"]
            if supply is None:
                supply = _f(info.get("supply"))
        except net.RpcError:
            pass
    dec = 6 if dec is None else dec
    return dec, (supply / (10 ** dec) if supply is not None else None)


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, use_cache=True, ticker=None):
    t0 = time.time()
    deadline = t0 + TIME_BUDGET_S
    if ticker:
        addr = resolve_ticker(ticker, get_transport)
    kind, info = account_kind(addr, rpc_transport)
    mint, pasted = addr, None

    def as_pool():
        nonlocal mint, pasted
        pair_obj = lookup_pair(addr, get_transport)
        if not pair_obj:
            raise NotToken("pool_unresolved")
        coin = coin_from_pair(pair_obj)
        if not coin:
            raise NotToken("pool_unresolved")
        mint = coin
        pasted = pair_obj.get("pairAddress") or addr

    if kind in ("pool", "program"):
        try:
            as_pool()
        except NotToken:
            if kind == "program":
                raise NotToken("program") from None
            raise
    elif kind == "token_account":
        raise NotToken("token_account")
    elif kind == "wallet":
        raise NotToken("wallet")
    elif kind == "missing":
        try:
            as_pool()
        except NotToken:
            raise NotToken("missing") from None
    elif kind == "rpc_failed":
        try:
            as_pool()
        except Exception:  # noqa: BLE001
            pasted = None
    if mint in QUOTES:
        raise NotToken("quote")

    if use_cache and get_transport is None and rpc_transport is None:
        with _cache_lock:
            hit = _cache.get(mint)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep["cached"] = True
            return rep

    src = fetch_sources(mint, get_transport)
    rc = src.get("rugcheck") if isinstance(src.get("rugcheck"), dict) else None
    if rc is None and not any(isinstance(src.get(k), (dict, list)) for k in ("jupiter", "gecko", "dex")):
        raise RuntimeError("all data sources failed")
    dec, supply_ui = _supply_and_decimals(mint, rc, rpc_transport)
    symbol = None
    d = src.get("dex")
    if isinstance(d, dict):
        for p in d.get("pairs") or []:
            if isinstance(p, dict) and (p.get("baseToken") or {}).get("address") == mint:
                symbol = (p.get("baseToken") or {}).get("symbol")
                break
    if not symbol:
        symbol = ((rc or {}).get("tokenMeta") or {}).get("symbol")
    if not symbol and isinstance(src.get("jupiter"), list):
        for t in src["jupiter"]:
            if isinstance(t, dict) and t.get("id") == mint:
                symbol = t.get("symbol")
    rep = {"mint": mint, "input": addr, "pasted_pair": pasted, "ticker": ticker,
           "symbol": str(symbol or "?").replace("@", "")[:16], "decimals": dec, "supply": supply_ui,
           "sources": {"rugcheck": rc is not None, "jupiter": isinstance(src.get("jupiter"), list),
                       "geckoterminal": isinstance(src.get("gecko"), dict),
                       "dexscreener": isinstance(src.get("dex"), dict)},
           "launchpad": ((rc or {}).get("launchpad") or {}).get("platform")
           if isinstance((rc or {}).get("launchpad"), dict) else None,
           "notes": []}

    cands = creator_candidates(mint, src)
    owners, activity, acct_cache = {}, {}, {}
    for _s, a in cands:
        if a in owners:
            continue
        try:
            v = account_info(a, rpc_transport)
            owners[a] = v.get("owner") if v else None
        except net.RpcError:
            owners[a] = None
    for _s, a in cands:
        if a in acct_cache or owners.get(a) not in (None, SYSTEM):
            continue
        acct_cache[a] = token_account_rows(a, mint, rpc_transport)
        rows, _c, _f_, bal, _n = acct_cache[a]
        activity[a] = len(rows) + (1 if bal else 0)
    pick = choose_creator(cands, owners, activity)
    rep["creator_pick"] = pick
    creator = pick["creator"]
    rep["creator"] = creator
    if not creator:
        rep["verdict"] = "unknown_creator"
        rep["elapsed_s"] = time.time() - t0
        return rep

    rows, complete, failed, bal, _n = acct_cache.get(creator) or token_account_rows(creator, mint, rpc_transport)
    rc_bal = _f((rc or {}).get("creatorBalance"))
    rc_creator = (rc or {}).get("creator")
    if bal is None and rc_bal is not None and rc_creator == creator:
        bal = rc_bal / (10 ** dec)
    source_hist = "token_account"
    wallet_mentions = 0
    chosen, full = pick_rows(rows, MAX_TOKEN_TX)
    evs, unread = events_from_rows(chosen, creator, mint, dec, rpc_transport, deadline)
    history_complete = complete and full and unread == 0
    n_checked = len(chosen)
    if not rows:
        wevs, wcomplete, wn, _wrows = wallet_events(creator, mint, dec, rpc_transport, deadline)
        source_hist = "wallet"
        evs = wevs
        history_complete = wcomplete
        n_checked = wn
        wallet_mentions = sum(1 for e in wevs if e["kind"] != "created")
    rep.update({"history_source": source_hist, "history_complete": history_complete, "tx_checked": n_checked,
                "tx_total_ok": len(rows), "failed_tx": failed, "creator_balance": bal,
                "rugcheck_creator_balance": (rc_bal / (10 ** dec)) if rc_bal is not None else None})
    a = analyze(evs, supply_ui, bal, history_complete)
    rep["analysis"] = a
    rep["events"] = evs
    verdict = decide_verdict(a)
    if verdict in ("never_held", "no_history") and source_hist == "wallet" and not rows and not bal \
            and wallet_mentions == 0:
        # The creator's token accounts for this coin never existed and the creator holds none. If none of the
        # creator wallet transactions we could read touched this coin, the creator never held or sold it.
        verdict = "never_held"
    elif verdict == "never_held" and not history_complete:
        verdict = "no_history"
    rep["verdict"] = verdict

    if a["sells"] and a["first_sell_time"]:
        flow = trace_sol_flow(creator, mint, a["first_sell_time"], a["proceeds_sol"], rpc_transport, deadline,
                              (rc or {}).get("knownAccounts"))
        rep["flow"] = flow
    if verdict == "moved" and a["moves"]:
        big = max(a["moves"], key=lambda e: abs(e["tokens"]))
        rcpt = next((r for r in big.get("recipients") or [] if r not in BURNS), None)
        if rcpt:
            rep["hop"] = hop_check(rcpt, mint, dec, rpc_transport, deadline)
            rep["hop"]["moved_tokens"] = abs(big["tokens"])
    if a["sells"]:
        pool = main_pool(mint, src)
        big = max(a["sells"], key=lambda s: (s.get("sol") or 0.0, abs(s.get("tokens") or 0.0)))
        if pool and big.get("time"):
            candles = ohlcv(pool, get_transport)
            ctx = price_context(candles, big["time"])
            if ctx is None and candles:
                candles2 = ohlcv(pool, get_transport, before=big["time"] + 3 * 86400)
                ctx = price_context(candles2, big["time"])
            rep["price"] = ctx
            rep["price_pool"] = pool
            rep["price_sell_time"] = big["time"]
    rep["elapsed_s"] = time.time() - t0
    rep["cached"] = False
    if use_cache and get_transport is None and rpc_transport is None and verdict not in ("no_history",):
        with _cache_lock:
            _cache[mint] = (time.time(), dict(rep))
            if len(_cache) > 300:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:150]:
                    _cache.pop(k, None)
    return rep
