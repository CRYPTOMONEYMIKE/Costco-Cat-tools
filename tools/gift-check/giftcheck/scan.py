"""Bought or Gifted Check scanner (read-only).

Given a PUBLIC Solana wallet (optionally plus one token mint), answers "did this wallet BUY the coins it holds,
or were they sent to it?" Token teams send free coins to famous traders' wallets so copy-traders think the
trader bought in.

Steps:
1. getAccountInfo: is the address a wallet (not a token mint / token account / program)?
2. getTokenAccountsByOwner (SPL Token + Token-2022, jsonParsed): current holdings, zero balances dropped.
   Prices / symbols / liquidity from one DexScreener batch (Jupiter lite as fallback). Keep the largest
   MAX_MINTS by USD value, and always keep the requested mint (its associated token accounts are derived, so a
   coin that was sold and whose account was closed can still be checked).
3. For each kept token account: getSignaturesForAddress (newest first, 1000 per page, up to MAX_PAGES pages)
   back to the FIRST transaction. If the first transaction is not reached, the coin is "history too long".
4. getTransaction (jsonParsed) on the oldest transactions until the one where this coin first arrived in the
   wallet. Classify how it arrived:
   - BOUGHT: a swap / DEX / launchpad / aggregator / order program is in the transaction, or the wallet paid
     (its SOL, wrapped SOL, USDC or USDT went down by more than fees and account rent) in the same transaction.
   - GIFTED: the coin arrived and nothing was paid (a plain transfer). The sender is the owner of the token
     account the coins came from (or the fee payer).
   - MINTED: the coins were minted straight into the wallet.
5. Sender link: sender == token creator (RugCheck creator, Jupiter dev, GeckoTerminal developer_address), or the
   sender's first SOL funder is the creator.
6. Later activity: did the wallet sell or move the coin afterwards (bounded scan of newer transactions).

Sources (free, public): Solana RPC, DexScreener, Jupiter lite, RugCheck, GeckoTerminal. Helius and Birdeye are not
needed. Information only: never a buy or sell signal.
"""
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from . import net
from .addresses import is_solana_address
from .ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM, associated_token_address

LAMPORTS = 1_000_000_000
SYSTEM_PROGRAM = "11111111111111111111111111111111"
TOKEN_PROGRAMS = {SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM}
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
PAY_MINTS = {WSOL, USDC, USDT}
BASE_MINTS = {WSOL, USDC, USDT}

# Swap / DEX / launchpad / aggregator / limit-order / DCA programs. A coin delivered by one of these was traded for.
SWAP_PROGRAMS = {
    "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4": "Jupiter",
    "JUP4Fb2cqiRUcaTHdrPC8h2gNsA2ETXiPDD33WcGuJB": "Jupiter",
    "JUP3c2Uh3WA4Ng34tw6kPd2G4C5BB21Xo36Je1s32Ph": "Jupiter",
    "DCA265Vj8a9CEuX1eb1LWRnDT7uK6q1xMipnNyatn23M": "Jupiter DCA",
    "jupoNjAxXgZ4rjzxzPMP4oxduvQsQtZzyknqvzYNrNu": "Jupiter limit order",
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P": "pump.fun",
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA": "PumpSwap",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8": "Raydium AMM",
    "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C": "Raydium CPMM",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK": "Raydium CLMM",
    "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj": "Raydium LaunchLab",
    "routeUGWgWzqBWFcrCfv8tritsqukccJPu3q5GPP3xS": "Raydium router",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo": "Meteora DLMM",
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB": "Meteora DAMM",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG": "Meteora DAMM v2",
    "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN": "Meteora DBC",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc": "Orca Whirlpool",
    "9W959DqEETiGZocYWCQPaJ6sBmUzgfxXfqGeTEdp3aQP": "Orca",
    "PhoeNiXZ8ByJGLkxNfZRnkUfjvmuYqLR89jjFHGqdXY": "Phoenix",
    "opnb2LAfJYbRMAHHvqjCwQxanZn7ReEHp1k81EohpZb": "OpenBook",
    "srmqPvymJeFKQ4zGQed1GFppgkRHL9kaELCbyksJtPX": "OpenBook",
    "2wT8Yq49kHgDzXuPxZSaeLaH1qbmGXtEyPy64bL7aD3c": "Lifinity",
    "FLUXubRmkEi2q6K3Y9kBPg9248ggaZVsoSFhtJHSrm1X": "FluxBeam",
    "SSwpkEEcbUqx4vtoEByFjSkhKdCT862DNVb52nZg1UZ": "Saber",
    "MoonCVVNZFSYkqNXP6bxHLPL6QQJiMagDL3qcqUQTrG": "Moonshot",
    "boop8hVGQGqehUK2iVEMEnMrL5RbjywRzHKBmBE7ry4": "Boop",
    "HEAVENoP2qxoeuF8Dj2oT1GHEnu49U5mJYkdeC8BAX2o": "Heaven",
    "HuTkmnrv4zPnArMqpbMbFhfwzTR7xfWQZHH1aQKzDKFZ": "OKX DEX",
    "6m2CDdhRgxpH4WjvdzxAYbGxwdGUz5MziiL5jek2kBma": "OKX DEX",
}

KNOWN_EXCHANGES = {
    "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM": "Binance",
    "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9": "Binance",
    "H8sMJSCQxfKiFTCfDR3DUMLPwcRbM61LGFJ8N4dK3WjS": "Coinbase",
    "2AQdpHJ2JpcEgPiATUXjQxA8QmafFegfQwSLWSprPicm": "Coinbase",
}

MAX_MINTS = 15
SIG_PAGE = 1000
MAX_PAGES = 3
ARRIVAL_TX_CAP = 6          # oldest transactions read per token account while looking for the arrival
ARRIVAL_TX_MAX = 30         # ... extended up to this many when the account was only touched, never credited
DUST_USD = 1.0              # a gifted holding worth under $1 is dust: shown, but never drives the verdict
LATER_TX_CAP = 2            # newer transactions read per token account to see sells / moves afterwards
SENDER_LINK_CAP = 6         # gifted coins whose sender is traced back to a funder
TIME_BUDGET_S = 60
WORKERS = 6
RENT_LAMPORTS = 2_100_000   # ~0.00204 SOL token-account rent; paying rent is not paying for coins
SOL_PAY_MIN = 3_000_000     # native SOL drop above fees + rent that counts as a payment (0.003 SOL)
STABLE_PAY_MIN = 0.01
SPAM_MAX_USD = 1.0          # a gifted coin worth under $1 (or with no market) is junk / spam, not a trap
SPAM_MAX_LIQ = 500.0
CACHE_TTL_S = 120

_cache = {}
_cache_lock = threading.Lock()


class NotWallet(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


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


def _ui(bal):
    ui = bal.get("uiTokenAmount") if isinstance(bal, dict) else None
    if not isinstance(ui, dict):
        return 0.0
    s = ui.get("uiAmountString")
    if isinstance(s, str):
        try:
            return float(s)
        except ValueError:
            return 0.0
    v = ui.get("uiAmount")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


def _raw(bal):
    ui = bal.get("uiTokenAmount") if isinstance(bal, dict) else None
    try:
        return int(ui.get("amount")) if isinstance(ui, dict) else 0
    except (TypeError, ValueError):
        return 0


# ---------------------------------------------------------------- RPC helpers (endpoint-aware fallbacks)

def _rpc_each(method, params, rpc_transport, accept):
    """Like net.try_endpoints, but also moves on when an endpoint answers with a result we cannot use
    (for example an empty history from a node that pruned old transactions)."""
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


def account_kind(addr, rpc_transport=None):
    """Return (kind, lamports). kind: wallet | mint | token_account | program | missing."""
    res = _rpc_each("getAccountInfo", [addr, {"encoding": "jsonParsed"}], rpc_transport, lambda r: True)
    val = res.get("value") if isinstance(res, dict) else None
    if not isinstance(val, dict):
        return "missing", 0
    owner = val.get("owner")
    data = val.get("data")
    if owner in TOKEN_PROGRAMS and isinstance(data, dict):
        typ = (data.get("parsed") or {}).get("type")
        if typ == "mint":
            return "mint", _int(val.get("lamports"))
        if typ == "account":
            return "token_account", _int(val.get("lamports"))
    if val.get("executable"):
        return "program", _int(val.get("lamports"))
    return "wallet", _int(val.get("lamports"))


def holdings(wallet, rpc_transport=None):
    """Return list of {account, mint, amount, program, state} for token accounts with a balance > 0.
    Raises net.RpcError if neither token program could be listed."""
    out, errors = [], 0
    for prog in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        try:
            res = _rpc_each("getTokenAccountsByOwner", net.token_account_params(wallet, prog), rpc_transport,
                            lambda r: isinstance(r, dict) and isinstance(r.get("value"), list))
        except net.RpcError:
            errors += 1
            continue
        vals = res.get("value") if isinstance(res, dict) else None
        if not isinstance(vals, list):
            errors += 1
            continue
        for v in vals:
            try:
                info = v["account"]["data"]["parsed"]["info"]
                amt = float(info["tokenAmount"]["uiAmountString"])
            except (KeyError, TypeError, ValueError):
                continue
            out.append({"account": v.get("pubkey"), "mint": info.get("mint"), "amount": amt, "program": prog,
                        "all": info})
    if errors == 2:
        raise net.RpcError("token accounts unavailable")
    return out


def signatures(addr, rpc_transport=None, max_pages=MAX_PAGES):
    """Newest-first signatures back to the first one, up to max_pages pages. Returns (rows, reached_first)."""
    rows, before = [], None
    for _ in range(max_pages):
        opts = {"limit": SIG_PAGE}
        if before:
            opts["before"] = before
        page = _rpc_each("getSignaturesForAddress", [addr, opts], rpc_transport, lambda r: isinstance(r, list))
        page = [r for r in page if isinstance(r, dict) and r.get("signature")] if isinstance(page, list) else []
        rows.extend(page)
        if len(page) < SIG_PAGE:
            return rows, True
        before = page[-1]["signature"]
    return rows, False


def get_tx(sig, rpc_transport=None):
    return _rpc_each("getTransaction", [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1,
                                              "commitment": "confirmed"}], rpc_transport,
                     lambda r: isinstance(r, dict))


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


def parse_tx(sig, raw, wallet, mint, sig_row=None):
    """Summarise one transaction from the wallet's point of view for one mint. None if unreadable."""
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
    sol_delta = 0
    if wallet in pubs:
        i = pubs.index(wallet)
        pre, post = meta.get("preBalances") or [], meta.get("postBalances") or []
        if i < len(pre) and i < len(post):
            sol_delta = _int(post[i]) - _int(pre[i])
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
    deltas = {}
    for key in set(pre_by) | set(post_by):
        d = post_by.get(key, 0.0) - pre_by.get(key, 0.0)
        deltas[key] = d

    def owner_sum(who, mints):
        return sum(d for (acc, m, o), d in deltas.items() if o == who and m in mints)

    mint_delta = owner_sum(wallet, {mint})
    wsol_delta = owner_sum(wallet, {WSOL}) if mint != WSOL else 0.0
    stable_delta = owner_sum(wallet, {USDC, USDT} - {mint})
    other_out = sorted({m for (acc, m, o), d in deltas.items()
                        if o == wallet and m and m != mint and m not in PAY_MINTS and d < 0})

    programs, minted, created_cost, senders, credited = set(), False, 0, {}, False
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
                dst, src = info.get("destination"), info.get("source")
                m = info.get("mint") or mint
                if acct_owner.get(dst) == wallet and (m == mint or info.get("mint") is None):
                    if m == mint or info.get("mint") is None:
                        credited = True
                    src_owner = info.get("multisigSource") or acct_owner.get(src) or info.get("authority") or src
                    if src_owner and src_owner != wallet:
                        senders[src_owner] = senders.get(src_owner, 0) + 1
            elif typ in ("mintTo", "mintToChecked") and acct_owner.get(info.get("account")) == wallet:
                minted = True
                credited = True
        elif prog == "system" and typ in ("createAccount", "createAccountWithSeed"):
            if info.get("source") == wallet:
                created_cost += _int(info.get("lamports"))
    # Fallback sender: any other owner whose balance of this mint went down.
    if not senders and mint_delta > 0:
        for (_acc, m, o), d in deltas.items():
            if m == mint and o and o != wallet and d < 0:
                senders[o] = senders.get(o, 0) + 1
    swap = sorted({SWAP_PROGRAMS[p] for p in programs if p in SWAP_PROGRAMS})
    bt = raw.get("blockTime")
    if not isinstance(bt, (int, float)) and sig_row:
        bt = sig_row.get("blockTime")
    return {
        "signature": sig,
        "mint": mint,
        "time": int(bt) if isinstance(bt, (int, float)) else None,
        "failed": meta.get("err") is not None,
        "fee_payer": fee_payer,
        "wallet_signed": wallet in signers,
        "sol_flow": sol_flow,
        "created_cost": created_cost,
        "mint_delta": mint_delta,
        "credited": credited or minted,
        "wsol_delta": wsol_delta,
        "stable_delta": stable_delta,
        "other_out": other_out,
        "swap_programs": swap,
        "minted": minted,
        "senders": sorted(senders, key=lambda s: -senders[s]),
        "n_recipients": sum(1 for (acc, m, o), d in deltas.items() if m == mint and o and o != wallet and d > 0),
    }


def classify_arrival(p, wallet):
    """Return (how, why) for the transaction where the coin arrived. how: bought | gifted | minted."""
    paid_sol = p["sol_flow"] + p["created_cost"] < -SOL_PAY_MIN
    paid_wsol = p["wsol_delta"] < -1e-9
    paid_stable = p["stable_delta"] < -STABLE_PAY_MIN
    if p["swap_programs"]:
        return "bought", "swap program in the transaction (%s)" % ", ".join(p["swap_programs"][:2])
    if paid_sol or paid_wsol or paid_stable:
        what = "SOL" if paid_sol else ("wrapped SOL" if paid_wsol else "USDC/USDT")
        return "bought", "the wallet paid %s in the same transaction" % what
    if p["other_out"] and p["wallet_signed"]:
        return "bought", "the wallet gave another token in the same transaction"
    if p["minted"]:
        return "minted", "the coins were minted straight into the wallet"
    return "gifted", "the coin arrived and the wallet paid nothing"


def sol_funder(sender, rpc_transport=None):
    """First SOL funder of a sender: who sent SOL to it in its oldest transaction. None if unknown."""
    try:
        rows, reached = signatures(sender, rpc_transport, max_pages=1)
    except net.RpcError:
        return None
    ok = [r for r in rows if not r.get("err")]
    if not ok or not reached:
        return None
    try:
        raw = get_tx(ok[-1]["signature"], rpc_transport)
    except net.RpcError:
        return None
    if not isinstance(raw, dict) or not isinstance(raw.get("meta"), dict):
        return None
    meta, tx = raw["meta"], raw.get("transaction") or {}
    keys = _keys(tx.get("message") or {}, meta)
    pubs = [k["pubkey"] for k in keys]
    for ins_ in _instructions(tx, meta):
        parsed = ins_.get("parsed")
        if ins_.get("program") == "system" and isinstance(parsed, dict):
            info = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}
            dst = info.get("destination") or info.get("newAccount")
            if dst == sender and info.get("source") and info.get("source") != sender:
                return info.get("source")
    if pubs and pubs[0] != sender:
        return pubs[0]
    return None


# ---------------------------------------------------------------- market data

def market_info(mints, get_transport=None):
    """Return {mint: {symbol, price, liquidity, created, dev}} from DexScreener (batch) + Jupiter lite (batch)."""
    info = {m: {"symbol": None, "price": None, "liquidity": None, "created": None, "dev": None, "listed": False}
            for m in mints}
    for i in range(0, len(mints), 30):
        chunk = mints[i:i + 30]
        joined = ",".join(chunk)
        try:
            d = net.http_get_json("https://api.dexscreener.com/tokens/v1/solana/" + joined, get_transport)
        except net.RpcError:
            d = None
        for p in d if isinstance(d, list) else []:
            if not isinstance(p, dict):
                continue
            base = p.get("baseToken") or {}
            quote = p.get("quoteToken") or {}
            liq = _f((p.get("liquidity") or {}).get("usd")) or 0.0
            for tok, price in ((base, _f(p.get("priceUsd"))), (quote, None)):
                m = tok.get("address")
                if m not in info:
                    continue
                cur = info[m]
                cur["listed"] = True
                if not cur["symbol"] and tok.get("symbol"):
                    cur["symbol"] = str(tok.get("symbol"))[:16]
                if price is not None and (cur["liquidity"] is None or liq >= cur["liquidity"]):
                    cur["price"] = price
                if cur["liquidity"] is None or liq > cur["liquidity"]:
                    cur["liquidity"] = liq
                c = p.get("pairCreatedAt")
                if isinstance(c, (int, float)) and (cur["created"] is None or c < cur["created"]):
                    cur["created"] = c / 1000.0
        try:
            j = net.http_get_json("https://lite-api.jup.ag/tokens/v2/search?query=" + urllib.parse.quote(joined),
                                  get_transport)
        except net.RpcError:
            j = None
        for t in j if isinstance(j, list) else []:
            if not isinstance(t, dict) or t.get("id") not in info:
                continue
            cur = info[t["id"]]
            if not cur["symbol"] and t.get("symbol"):
                cur["symbol"] = str(t.get("symbol"))[:16]
            if cur["price"] is None and _f(t.get("usdPrice")) is not None:
                cur["price"] = _f(t.get("usdPrice"))
            if cur["liquidity"] is None and _f(t.get("liquidity")) is not None:
                cur["liquidity"] = _f(t.get("liquidity"))
            if t.get("dev") and is_solana_address(str(t.get("dev"))):
                cur["dev"] = t["dev"]
            if t.get("usdPrice") is not None or t.get("liquidity") is not None:
                cur["listed"] = True
    return info


def creator_of(mint, info, get_transport=None):
    devs = set()
    if info.get("dev"):
        devs.add(info["dev"])
    try:
        r = net.http_get_json("https://api.rugcheck.xyz/v1/tokens/" + mint + "/report", get_transport)
        if isinstance(r, dict) and r.get("creator") and is_solana_address(str(r["creator"])):
            devs.add(r["creator"])
    except net.RpcError:
        pass
    if not devs:
        try:
            g = net.http_get_json("https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/info",
                                  get_transport)
            da = (((g or {}).get("data") or {}).get("attributes") or {}).get("developer_address")
            if da and is_solana_address(str(da)):
                devs.add(da)
        except net.RpcError:
            pass
    return devs


def is_spam(mint, mk, amount):
    if mint in BASE_MINTS:
        return False
    if not mk.get("listed") or (mk.get("price") is None and not mk.get("liquidity")):
        return True
    value = (mk.get("price") or 0.0) * (amount or 0.0)
    if value < SPAM_MAX_USD and (mk.get("liquidity") or 0.0) < SPAM_MAX_LIQ:
        return True
    return value < 0.01 and (mk.get("liquidity") or 0.0) < 5000


# ---------------------------------------------------------------- per-coin history

def coin_history(wallet, mint, accounts, rpc_transport, deadline, requested=False):
    """Find how a coin first arrived in the wallet. Returns a dict with status and arrival info."""
    rows_all, reached_all, read_ok = [], True, False
    for acc in accounts:
        try:
            rows, reached = signatures(acc, rpc_transport)
        except net.RpcError:
            continue
        read_ok = True
        reached_all = reached_all and reached
        for r in rows:
            r = dict(r)
            r["_acc"] = acc
            rows_all.append(r)
    if not read_ok:
        return {"status": "unreadable"}
    ok = [r for r in rows_all if not r.get("err")]
    if not ok:
        return {"status": "no_history"}
    if not reached_all:
        return {"status": "too_long", "sigs": len(rows_all)}
    ok.sort(key=lambda r: (r.get("slot") or 0))
    arrival, seen = None, []
    unreadable = 0
    limit = ARRIVAL_TX_CAP
    i = 0
    while i < min(limit, len(ok)):
        r = ok[i]
        i += 1
        if time.time() > deadline:
            return {"status": "timeout"}
        try:
            p = parse_tx(r["signature"], get_tx(r["signature"], rpc_transport), wallet, mint, r)
        except net.RpcError:
            p = None
        if p is None:
            unreadable += 1
            continue
        seen.append(p)
        if (p["mint_delta"] > 0 or p["credited"]) and not p["failed"]:
            arrival = p
            break
        if i == limit and limit < ARRIVAL_TX_MAX:
            limit = min(ARRIVAL_TX_MAX, limit + 8)
    if arrival is None:
        if unreadable and not seen:
            return {"status": "unreadable"}
        # Coins are held but no arrival was found in the oldest transactions (for example a closed and
        # re-created account). Fall back to the oldest readable transaction if it shows the coin arriving.
        return {"status": "unclear", "sigs": len(ok)}
    later = [r for r in ok if (r.get("slot") or 0) > 0 and r["signature"] != arrival["signature"]
             and (r.get("slot") or 0) >= 0]
    later_after = [r for r in ok if r["signature"] != arrival["signature"]]
    how, why = classify_arrival(arrival, wallet)
    sold, moved, checked = False, False, 0
    # "Sold / moved later" is only looked up for coins that were bought, or in single-coin mode (saves calls).
    later_rows = sorted(later_after, key=lambda r: -(r.get("slot") or 0))[:LATER_TX_CAP]         if (how == "bought" or requested) else []
    for r in later_rows:
        if time.time() > deadline:
            break
        try:
            p = parse_tx(r["signature"], get_tx(r["signature"], rpc_transport), wallet, mint, r)
        except net.RpcError:
            p = None
        if p is None or p["failed"]:
            continue
        checked += 1
        if p["mint_delta"] < 0:
            if p["swap_programs"]:
                sold = True
            else:
                moved = True
    del later
    sender = None
    if how in ("gifted", "minted"):
        cands = [s for s in arrival["senders"] if s != wallet]
        sender = cands[0] if cands else (arrival["fee_payer"] if arrival["fee_payer"] != wallet else None)
    return {"status": "ok", "how": how, "why": why, "arrival": arrival, "sender": sender, "sigs": len(ok),
            "sold_later": sold, "moved_later": moved, "later_checked": checked,
            "later_total": len(later_after)}


# ---------------------------------------------------------------- main scan

def scan_wallet(wallet, mint=None, rpc_transport=None, get_transport=None, use_cache=True):
    t0 = time.time()
    deadline = t0 + TIME_BUDGET_S
    key = (wallet, mint)
    if use_cache and rpc_transport is None and get_transport is None:
        with _cache_lock:
            hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep["cached"] = True
            return rep
    kind, lamports = account_kind(wallet, rpc_transport)
    if kind in ("mint", "token_account", "program"):
        raise NotWallet(kind)
    held = holdings(wallet, rpc_transport)
    by_mint = {}
    for h in held:
        if not h["mint"]:
            continue
        e = by_mint.setdefault(h["mint"], {"mint": h["mint"], "amount": 0.0, "accounts": [], "program": h["program"]})
        e["accounts"].append(h["account"])
        e["amount"] += h["amount"]
    nonzero = {m: e for m, e in by_mint.items() if e["amount"] > 0 and m != WSOL}
    requested_missing = False
    if mint and mint not in nonzero:
        if mint in by_mint:
            nonzero[mint] = by_mint[mint]
        else:
            accs = []
            for prog in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
                a = associated_token_address(wallet, mint, prog)
                if a:
                    accs.append(a)
            nonzero[mint] = {"mint": mint, "amount": 0.0, "accounts": accs, "program": None}
            requested_missing = True
    mk = market_info(sorted(nonzero), get_transport) if nonzero else {}
    for m, e in nonzero.items():
        info = mk.get(m) or {}
        e["usd"] = (info.get("price") or 0.0) * e["amount"]
    ranked = sorted(nonzero.values(), key=lambda e: (-(e["usd"] or 0.0), -e["amount"]))
    chosen = [e for e in ranked if e["mint"] == mint] + [e for e in ranked if e["mint"] != mint]
    skipped = max(0, len(chosen) - MAX_MINTS)
    chosen = chosen[:MAX_MINTS]

    def work(e):
        return e["mint"], coin_history(wallet, e["mint"], e["accounts"], rpc_transport, deadline, e["mint"] == mint)

    results = {}
    workers = 1 if rpc_transport is not None else WORKERS
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for m, res in pool.map(work, chosen):
            results[m] = res

    coins = []
    for e in chosen:
        m = e["mint"]
        res = results.get(m) or {"status": "unreadable"}
        info = mk.get(m) or {}
        c = {"mint": m, "amount": e["amount"], "usd": e["usd"], "symbol": info.get("symbol"),
             "liquidity": info.get("liquidity"), "status": res["status"], "requested": m == mint,
             "held_now": e["amount"] > 0, "spam": False, "dust": False, "how": None, "sender": None, "dev_link": None,
             "sigs": res.get("sigs"), "sold_later": res.get("sold_later"), "moved_later": res.get("moved_later"),
             "later_total": res.get("later_total"), "why": res.get("why"), "arrival": res.get("arrival")}
        if res["status"] == "ok":
            c["how"] = res["how"]
            c["sender"] = res["sender"]
            if res["how"] in ("gifted", "minted"):
                c["spam"] = is_spam(m, info, e["amount"])
                c["dust"] = (m not in BASE_MINTS and info.get("price") is not None
                             and (c["usd"] or 0.0) < DUST_USD)
        coins.append(c)

    # Sender link to the creator, only for gifted coins that matter (bounded). Dust and junk gifts are skipped
    # unless the coin was specifically requested.
    gifted = [c for c in coins if c["how"] in ("gifted", "minted") and c["sender"]
              and (c["requested"] or not (c["spam"] or c.get("dust")))]
    gifted.sort(key=lambda c: (c["spam"], not c["requested"], -(c["usd"] or 0.0)))
    for c in gifted[:SENDER_LINK_CAP]:
        if time.time() > deadline:
            break
        devs = creator_of(c["mint"], mk.get(c["mint"]) or {}, get_transport)
        c["creators"] = sorted(devs)
        if c["sender"] in devs:
            c["dev_link"] = "sender"
        elif devs:
            f = sol_funder(c["sender"], rpc_transport)
            c["sender_funder"] = f
            if f and f in devs:
                c["dev_link"] = "funder"

    rep = summarize(wallet, mint, coins, {
        "kind": kind, "lamports": lamports, "held_total": len([m for m in by_mint if by_mint[m]["amount"] > 0
                                                                and m != WSOL]),
        "skipped": skipped, "requested_missing": requested_missing,
    })
    rep["elapsed_s"] = time.time() - t0
    rep["cached"] = False
    if use_cache and rpc_transport is None and get_transport is None and rep["verdict"] != "unknown":
        with _cache_lock:
            _cache[key] = (time.time(), dict(rep))
            if len(_cache) > 300:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:150]:
                    _cache.pop(k, None)
    return rep


def summarize(wallet, mint, coins, meta):
    exchange = KNOWN_EXCHANGES.get(wallet)
    checked = [c for c in coins if c["status"] == "ok"]
    bought = [c for c in checked if c["how"] == "bought"]
    gifts = [c for c in checked if c["how"] in ("gifted", "minted")]
    real_gifts = [c for c in gifts if not c["spam"] and not c.get("dust")]
    spam_gifts = [c for c in gifts if c["spam"] or c.get("dust")]
    dev_gifts = [c for c in gifts if c["dev_link"]]
    dev_real = [c for c in dev_gifts if not c["spam"] and not c.get("dust")]
    unchecked = [c for c in coins if c["status"] != "ok"]
    rep = {"wallet": wallet, "mint": mint, "coins": coins, "exchange": exchange, "checked": len(checked),
           "bought": len(bought), "gifts": len(gifts), "real_gifts": len(real_gifts), "spam_gifts": len(spam_gifts),
           "dev_gifts": len(dev_gifts), "unchecked": len(unchecked), **meta}
    if mint:
        target = next((c for c in coins if c["mint"] == mint), None)
        rep["target"] = target
        if target is None or target["status"] != "ok":
            rep["verdict"] = "unknown"
        elif target["how"] == "bought":
            rep["verdict"] = "bought"
        elif target["dev_link"]:
            rep["verdict"] = "devgift"
        elif target["spam"]:
            rep["verdict"] = "spam"
        else:
            rep["verdict"] = "gifted"
        if exchange and rep["verdict"] in ("gifted", "spam", "devgift"):
            rep["verdict"] = "exchange"
        return rep
    if not coins:
        rep["verdict"] = "empty"
    elif not checked:
        rep["verdict"] = "unknown"
    elif exchange and not bought:
        rep["verdict"] = "exchange"
    elif dev_real or (dev_gifts and mint):
        rep["verdict"] = "devgift"
    elif real_gifts:
        rep["verdict"] = "gifts"
    elif len(bought) == 0 and spam_gifts and not unchecked:
        rep["verdict"] = "spam_only"
    elif len(bought) * 2 >= len(checked) or not real_gifts:
        rep["verdict"] = "bought"
    else:
        rep["verdict"] = "gifts"
    return rep
