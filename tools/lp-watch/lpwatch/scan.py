"""Liquidity Drain Watch scanner (read-only).

Given a Solana token mint (or pool address), finds the coin's main pool, reads the pool's recent transactions and
looks at how the pool's OWN vault balances changed in each one:

- both vaults go down  -> liquidity removed (LP withdrawal), unless it is a tiny fee collection
- both vaults go up    -> liquidity added
- one side down, the other up -> a trade (buy or sell). Sells take SOL out of the pool, so the USD liquidity
  falls with the price, but nobody pulled liquidity.
- only the quote side goes down -> protocol / creator fee sweep, or a one-sided removal on a concentrated pool
- only one side changes with a Remove/Decrease liquidity instruction -> one-sided LP removal (DLMM / CLMM)

Instruction names alone are not trusted: on Dec 25 2026 PumpSwap "WithdrawV2" log lines came from router buys.
"""
import math
import time
from concurrent.futures import ThreadPoolExecutor

from . import net
from .addresses import is_solana_address

WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
QUOTES = {WSOL: "SOL", USDC: "USDC", USDT: "USDT"}
SOL_USD_FALLBACK = 125.0
CURVE_RENT_SOL = 0.00086088

PUMP_CURVE_PROGRAM = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
TOKEN_PROGRAMS = {"TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"}
DEX_PROGRAMS = {
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA": "PumpSwap",
    PUMP_CURVE_PROGRAM: "pump.fun curve",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8": "Raydium AMM v4",
    "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C": "Raydium CPMM",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK": "Raydium CLMM",
    "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj": "Raydium LaunchLab",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo": "Meteora DLMM",
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB": "Meteora DAMM v1",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG": "Meteora DAMM v2",
    "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN": "Meteora DBC curve",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc": "Orca Whirlpool",
}
MARKET_NAMES = {
    "pump_fun_amm": "PumpSwap", "pump_fun": "pump.fun curve", "raydium": "Raydium AMM v4",
    "raydium_cpmm": "Raydium CPMM", "raydium_clmm": "Raydium CLMM", "raydium_launchlab": "Raydium LaunchLab",
    "meteoraDlmm": "Meteora DLMM", "meteora_dlmm": "Meteora DLMM", "meteora_damm_v2": "Meteora DAMM v2",
    "meteora": "Meteora", "orca": "Orca Whirlpool",
}
CONCENTRATED = {"Meteora DLMM", "Orca Whirlpool", "Raydium CLMM"}
CURVES = {"pump.fun curve", "Meteora DBC curve", "Raydium LaunchLab"}

MAX_TX = 60                 # newest successful pool transactions read
SIG_LIMIT = 1000
WORKERS = 8
TIME_BUDGET_S = 75

REMOVE_WORDS = ("remove", "withdraw", "decreaseliquidity", "closeposition")
ADD_WORDS = ("addliquidity", "deposit", "increaseliquidity", "openposition")
FEE_WORDS = ("collect", "claim", "sweep", "harvest")
MIGRATE_WORDS = ("migrat",)

# Thresholds (fractions of the pool's quote reserve)
PULL_SHARE = 0.20           # net LP removal of >= 20% of the pool = LIQUIDITY PULLED
SMALL_REMOVAL_SHARE = 0.05  # 5-20% net removal = worth a look (LIQUIDITY DROPPING)
FEE_MAX_SHARE = 0.02        # fee collections below 2% are ignored
DROP_PCT = 30.0             # liquidity down >= 30% = LIQUIDITY DROPPING
DEAD_SOL = 0.5              # quote side worth under 0.5 SOL (about $60) = pool almost empty
DEAD_USD = 60.0
EPS = 1e-12


class NotToken(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


class NoPool(Exception):
    pass


def _f(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _keys(tx):
    msg = tx["transaction"]["message"]
    keys = [k["pubkey"] if isinstance(k, dict) else k for k in msg.get("accountKeys") or []]
    loaded = (tx.get("meta") or {}).get("loadedAddresses") or {}
    return keys + list(loaded.get("writable") or []) + list(loaded.get("readonly") or [])


def _signers(tx):
    msg = tx["transaction"]["message"]
    return [k["pubkey"] for k in msg.get("accountKeys") or [] if isinstance(k, dict) and k.get("signer")]


def log_names(tx):
    logs = (tx.get("meta") or {}).get("logMessages") or []
    return [ln.split("Instruction: ", 1)[1].strip() for ln in logs if "Instruction: " in ln]


def _token_amount(balances, keys, vault):
    if vault not in keys:
        return None, False
    idx = keys.index(vault)
    for b in balances or []:
        if b.get("accountIndex") == idx:
            return _f((b.get("uiTokenAmount") or {}).get("uiAmountString")), True
    return None, False


def vault_change(tx, vault, native=False):
    """(before, after) balance of a pool vault in this transaction. native=True reads lamports (pump.fun curve SOL)."""
    meta = tx.get("meta") or {}
    keys = _keys(tx)
    if vault not in keys:
        return None, None
    if native:
        i = keys.index(vault)
        pre, post = meta.get("preBalances") or [], meta.get("postBalances") or []
        if i < len(pre) and i < len(post):
            return max(0.0, pre[i] / 1e9 - CURVE_RENT_SOL), max(0.0, post[i] / 1e9 - CURVE_RENT_SOL)
        return None, None
    pre, seen_pre = _token_amount(meta.get("preTokenBalances"), keys, vault)
    post, seen_post = _token_amount(meta.get("postTokenBalances"), keys, vault)
    if not seen_pre and not seen_post:
        # The vault account is listed but holds no balance entry: report "not visible" (None) rather than 0,
        # so a missing base vault is not mistaken for an empty one.
        return None, None
    # A vault missing on one side was empty / not yet created (pool creation) or closed.
    return (pre if pre is not None else 0.0), (post if post is not None else 0.0)


def _has(names, words):
    low = [n.lower().replace("_", "") for n in names]
    return any(w in n for n in low for w in words)


def classify(db, dq, names, base_before, quote_before):
    """Classify one transaction from the pool vault changes. Returns a kind string."""
    if dq is None:
        return "unknown"
    if db is None:
        # Base vault not visible: use the instruction names only to tell trades from fee sweeps.
        if _has(names, ("sell",)):
            db = 1.0
        elif _has(names, ("buy",)):
            db = -1.0
        else:
            db = 0.0
        base_before = None
    tb = max(EPS, 1e-9 * abs(base_before or 0))
    tq = max(EPS, 1e-9 * abs(quote_before or 0))
    b_dn, b_up = db < -tb, db > tb
    q_dn, q_up = dq < -tq, dq > tq
    remove_ix = _has(names, REMOVE_WORDS)
    add_ix = _has(names, ADD_WORDS)
    fee_ix = _has(names, FEE_WORDS)
    if b_dn and q_dn:
        return "remove"
    if b_up and q_up:
        return "add"
    if q_dn and b_up:
        return "sell"
    if b_dn and q_up:
        return "buy"
    if (q_dn and not b_up) or (b_dn and not q_up):
        if fee_ix and not remove_ix:
            return "fee"
        if remove_ix:
            return "remove_one_side"
        if fee_ix:
            return "fee"
        return "one_side_out"
    if (q_up and not b_dn) or (b_up and not q_dn):
        if add_ix:
            return "add_one_side"
        return "one_side_in"
    return "none"


# ---------------------------------------------------------------------------------------------- data gathering
def _get(url, transport, tries=3):
    for i in range(tries):
        try:
            return net.http_get_json(url, transport)
        except Exception:  # noqa: BLE001 - a missing optional source is handled by the caller
            if transport is not None or i == tries - 1:
                return None
            time.sleep(0.6 * (i + 1))
    return None


def fetch_sources(addr, get_transport=None):
    urls = {
        "dex": "https://api.dexscreener.com/latest/dex/tokens/" + addr,
        "jup": "https://lite-api.jup.ag/tokens/v2/search?query=" + addr,
        "rug": "https://api.rugcheck.xyz/v1/tokens/" + addr + "/report",
    }
    with ThreadPoolExecutor(3) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        return {k: f.result() for k, f in futs.items()}


def account_kind(addr, rpc_transport=None):
    res = net.try_endpoints("getAccountInfo", [addr, {"encoding": "jsonParsed"}], rpc_transport)
    v = (res or {}).get("value")
    if not v:
        return "missing", None
    owner = v.get("owner")
    data = v.get("data")
    if isinstance(data, dict):
        t = (data.get("parsed") or {}).get("type")
        if t == "mint":
            return "mint", owner
        if t == "account":
            return "token_account", owner
    if owner in DEX_PROGRAMS:
        return "pool", owner
    if owner == "11111111111111111111111111111111":
        return "wallet", owner
    return "program", owner


def resolve_pair(addr, get_transport=None):
    d = _get("https://api.dexscreener.com/latest/dex/pairs/solana/" + addr, get_transport)
    pairs = (d or {}).get("pairs") or ([d["pair"]] if isinstance(d, dict) and d.get("pair") else [])
    for p in pairs:
        base = (p.get("baseToken") or {}).get("address")
        if base and is_solana_address(base):
            return base, p.get("pairAddress")
    return None, None


def _market_rows(rug, mint):
    rows = []
    for m in (rug or {}).get("markets") or []:
        ma, mb = m.get("mintA"), m.get("mintB")
        if ma == mint and mb != mint:
            base_v, quote_v, quote_mint = m.get("liquidityA"), m.get("liquidityB"), mb
        elif mb == mint and ma != mint:
            base_v, quote_v, quote_mint = m.get("liquidityB"), m.get("liquidityA"), ma
        else:
            continue
        lp = m.get("lp") or {}
        side_a_is_base = ma == mint
        base_acct = m.get("liquidityAAccount" if side_a_is_base else "liquidityBAccount") or {}
        quote_acct = m.get("liquidityBAccount" if side_a_is_base else "liquidityAAccount") or {}
        usd = (_f(lp.get("quoteUSD")) or 0) + (_f(lp.get("baseUSD")) or 0)
        rows.append({
            "pool": m.get("pubkey"), "market_type": m.get("marketType"),
            "dex": MARKET_NAMES.get(m.get("marketType"), m.get("marketType") or "unknown"),
            "base_vault": base_v, "quote_vault": quote_v, "quote_mint": quote_mint,
            "base_amount": _f(base_acct.get("amount")), "quote_amount": _f(quote_acct.get("amount")),
            "lp_locked_pct": _f(lp.get("lpLockedPct")), "usd": usd,
        })
    return rows


def pick_market(rows, prefer_pool=None):
    if not rows:
        return None
    if prefer_pool:
        for r in rows:
            if r["pool"] == prefer_pool:
                return r
    quoted = [r for r in rows if r["quote_mint"] in QUOTES]
    pool = quoted or rows
    # Prefer a real AMM pool over a launchpad curve when both have money; an empty curve after graduation loses.
    def score(r):
        return (r["usd"], 0 if r["dex"] in CURVES else 1)
    return max(pool, key=score)


def _current_balances(market, rpc_transport):
    vaults = [market["base_vault"], market["quote_vault"]]
    res = net.try_endpoints("getMultipleAccounts", [vaults, {"encoding": "jsonParsed"}], rpc_transport)
    vals = (res or {}).get("value") or [None, None]
    out = []
    for v in vals[:2]:
        if not v:
            out.append(0.0)
            continue
        d = v.get("data")
        if isinstance(d, dict) and (d.get("parsed") or {}).get("type") == "account":
            out.append(_f(d["parsed"]["info"]["tokenAmount"].get("uiAmountString")) or 0.0)
        else:
            out.append((v.get("lamports") or 0) / 1e9)
            market["quote_native"] = True
    return out[0], out[1]


def repair_vaults(market, mint, history):
    """Make sure the vault addresses really show up in the pool's transactions.

    RugCheck's pump.fun curve entries can name a token vault that is not the curve's real token account, and the
    curve keeps its SOL as lamports on the curve account itself. If a vault never appears, look for the token
    account owned by the pool that holds the coin (base) or the quote token (quote)."""
    base_seen = quote_seen = False
    owners = {}
    for _, tx in history:
        if not tx:
            continue
        keys = _keys(tx)
        meta = tx.get("meta") or {}
        bals = list(meta.get("preTokenBalances") or []) + list(meta.get("postTokenBalances") or [])
        for b in bals:
            acct = keys[b["accountIndex"]] if b.get("accountIndex", -1) < len(keys) else None
            if acct == market["base_vault"]:
                base_seen = True
            if acct == market["quote_vault"]:
                quote_seen = True
            if acct and b.get("owner") == market["pool"]:
                owners.setdefault((acct, b.get("mint")), 0)
                owners[(acct, b.get("mint"))] += 1
    if not base_seen:
        cands = [a for (a, m) in owners if m == mint]
        if cands:
            market["base_vault"] = max(cands, key=lambda a: owners[(a, mint)])
            market["base_vault_repaired"] = True
    if market["quote_vault"] == market["pool"]:
        market["quote_native"] = True
    elif not quote_seen and not market.get("quote_native"):
        cands = [a for (a, m) in owners if m == market.get("quote_mint")]
        if cands:
            market["quote_vault"] = max(cands, key=lambda a: owners[(a, market.get("quote_mint"))])
            market["quote_vault_repaired"] = True


def read_pool_history(pool, rpc_transport, deadline):
    sigs = net.try_endpoints("getSignaturesForAddress", [pool, {"limit": SIG_LIMIT}], rpc_transport) or []
    if rpc_transport is None:
        # Health fix Dec 29 2026: a short answer from an endpoint that drops older history (PublicNode, Pocket)
        # is not the pool's full recent history. Say the lookup failed instead of judging a partial window.
        sig_source = net.last_signature_endpoint()
        if (sig_source is not None and isinstance(sigs, list) and len(sigs) < SIG_LIMIT
                and net.FULL_HISTORY_HOST not in str(sig_source)):
            raise net.RpcError("incomplete pool history: the public RPC returned fewer pool transactions than exist")
    ok = [s for s in sigs if not s.get("err")]
    span = None
    if len(sigs) >= 2 and sigs[0].get("blockTime") and sigs[-1].get("blockTime"):
        span = sigs[0]["blockTime"] - sigs[-1]["blockTime"]
    todo = ok[:MAX_TX]

    def one(s):
        if time.time() > deadline:
            return s, None
        try:
            return s, net.try_endpoints("getTransaction", [s["signature"], {
                "encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}], rpc_transport)
        except Exception:  # noqa: BLE001
            return s, None

    with ThreadPoolExecutor(WORKERS) as ex:
        res = list(ex.map(one, todo))
    return sigs, ok, span, res


# ---------------------------------------------------------------------------------------------- analysis
def analyze_history(market, base_now, quote_now, history):
    """Turn pool transactions into classified events (oldest first) and reserve series."""
    events = []
    unreadable = 0
    native = bool(market.get("quote_native"))
    for s, tx in history:
        if not tx or (tx.get("meta") or {}).get("err"):
            unreadable += 1
            continue
        pb, qb_ = vault_change(tx, market["base_vault"], native=False)
        pq, qq = vault_change(tx, market["quote_vault"], native=native)
        names = log_names(tx)
        if pb is None and qb_ is None and pq is None and qq is None:
            kind = "unrelated"
            db = dq = None
        else:
            db = None if pb is None and qb_ is None else (qb_ or 0.0) - (pb or 0.0)
            dq = None if pq is None and qq is None else (qq or 0.0) - (pq or 0.0)
            kind = classify(db, dq, names, pb, pq)
        events.append({
            "sig": s.get("signature"), "time": s.get("blockTime") or tx.get("blockTime"), "kind": kind,
            "slot": s.get("slot") or tx.get("slot") or 0,
            "db": db, "dq": dq, "base_before": pb, "base_after": qb_, "quote_before": pq, "quote_after": qq,
            "names": names, "signer": (_signers(tx) or [None])[0],
            "migrate": _has(names, MIGRATE_WORDS),
        })
    events.sort(key=lambda e: (e["slot"], e["time"] or 0))
    return events, unreadable


def _pct(a, b):
    if a is None or b is None or a == 0:
        return None
    return (b - a) / abs(a) * 100.0


def judge(market, base_now, quote_now, events, jup_stats, sol_usd, history_ok=True):
    """Decide the verdict from events, reserve changes and Jupiter stats. Pure function (unit tested)."""
    quote_kind = QUOTES.get(market.get("quote_mint"), "quote")
    unit_usd = sol_usd if quote_kind == "SOL" else (1.0 if quote_kind in ("USDC", "USDT") else None)
    quote_usd_now = quote_now * unit_usd if unit_usd else None
    concentrated = market.get("dex") in CONCENTRATED
    curve = market.get("dex") in CURVES

    seen = [e for e in events if e["kind"] not in ("unrelated", "unknown")]
    first = seen[0] if seen else None
    quote_start = None
    base_start = None
    if first:
        quote_start = first["quote_before"] if first["quote_before"] is not None else first["quote_after"]
        base_start = first["base_before"] if first["base_before"] is not None else first["base_after"]
    created_in_window = bool(first and (first["kind"] in ("add", "add_one_side") or first.get("migrate"))
                             and (first["quote_before"] or 0) == 0)

    removals, adds, fees, fee_drains = [], [], [], []
    for e in seen:
        q_before = e["quote_before"] or 0.0
        b_before = e["base_before"] or 0.0
        share_q = abs(e["dq"] or 0) / q_before if q_before > 0 else 0.0
        share_b = abs(e["db"] or 0) / b_before if b_before > 0 else 0.0
        share = max(share_q, share_b)
        if e["kind"] in ("remove", "remove_one_side"):
            fee_like = _has(e["names"], FEE_WORDS) and not _has(e["names"], REMOVE_WORDS)
            if share < FEE_MAX_SHARE or (fee_like and share < PULL_SHARE):
                fees.append(dict(e, share=share))
            else:
                removals.append(dict(e, share=share, share_q=share_q, share_b=share_b))
        elif e["kind"] == "one_side_out":
            if _has(e["names"], FEE_WORDS):
                # Protocol / creator fee sweeps. Small ones are normal; a sweep that takes a big share of a
                # small pool is reported as a fee drain (liquidity dropping), never as an LP pull.
                if max(share_q, share_b) >= PULL_SHARE:
                    fee_drains.append(dict(e, share=max(share_q, share_b)))
                else:
                    fees.append(dict(e, share=share))
            elif share >= SMALL_REMOVAL_SHARE and not curve:
                removals.append(dict(e, share=share, share_q=share_q, share_b=share_b, one_side=True))
            elif share >= FEE_MAX_SHARE:
                fees.append(dict(e, share=share))
        elif e["kind"] in ("add", "add_one_side"):
            adds.append(e)
        elif e["kind"] == "fee":
            # Only a sweep that takes a big share (20%+) of the pool is worth a warning; sweeps of a few
            # percent of a small curve are routine.
            if max(share_q, share_b) >= PULL_SHARE:
                fee_drains.append(dict(e, share=max(share_q, share_b)))
            else:
                fees.append(dict(e, share=share))

    # Net removal: liquidity taken out minus liquidity put back afterwards (LP managers rebalance often).
    removed_q = sum(abs(e["dq"] or 0) for e in removals)
    removed_b = sum(abs(e["db"] or 0) for e in removals)
    first_removal_t = removals[0]["time"] if removals else None
    added_after_q = sum(max(e["dq"] or 0, 0) for e in adds if first_removal_t and (e["time"] or 0) >= first_removal_t
                        and not e.get("migrate"))
    ref_q = removals[0]["quote_before"] if removals else None
    net_removed_q = max(0.0, removed_q - added_after_q)
    if removals and ref_q:
        net_share = net_removed_q / ref_q
        # One-sided removal on a concentrated pool: the quote side may not move, so use the side that did.
        if all(e.get("one_side") or e["kind"] == "remove_one_side" for e in removals) and removed_q <= 0:
            net_share = max(e["share"] for e in removals)
    elif removals:
        net_share = max(e["share"] for e in removals)
    else:
        net_share = 0.0

    # Did the pool recover? The quote reserve now is back near where it was before the first removal.
    recovered = False
    if removals and ref_q:
        recovered = quote_now >= 0.8 * ref_q and net_share < PULL_SHARE

    quote_change = _pct(quote_start, quote_now) if quote_start else None
    base_change = _pct(base_start, base_now) if base_start else None
    quote_peak = max([x for e in seen for x in (e["quote_before"], e["quote_after"]) if x is not None] or [quote_now])

    jup = {}
    for k in ("1h", "6h", "24h"):
        st = (jup_stats or {}).get("stats" + k) or {}
        jup[k] = {"liquidity": _f(st.get("liquidityChange")), "price": _f(st.get("priceChange"))}
    jup_liq_drop = min([v["liquidity"] for v in jup.values() if v["liquidity"] is not None] or [0.0])
    jup_drop_window = next((k for k in ("1h", "6h", "24h") if jup[k]["liquidity"] is not None
                            and jup[k]["liquidity"] <= -DROP_PCT), None)

    sells = sum(1 for e in seen if e["kind"] == "sell")
    buys = sum(1 for e in seen if e["kind"] == "buy")

    dead_level = DEAD_SOL if quote_kind == "SOL" else (DEAD_USD if quote_kind in ("USDC", "USDT") else DEAD_SOL)
    almost_empty = quote_now < dead_level
    was_bigger = quote_peak >= max(dead_level, 4 * quote_now)

    pulled = bool(removals) and net_share >= PULL_SHARE and not recovered
    # Both reserves fell a lot together, without a classified removal: still looks like liquidity left.
    both_down = (quote_change is not None and base_change is not None and quote_change <= -DROP_PCT
                 and base_change <= -DROP_PCT and not created_in_window)
    window_drop = quote_change is not None and quote_change <= -DROP_PCT and not created_in_window
    fee_drain_share = max([e["share"] for e in fee_drains] or [0.0])

    if not history_ok and not seen:
        verdict = "unknown"
    elif pulled or (both_down and not curve):
        verdict = "pulled"
    elif almost_empty and was_bigger:
        verdict = "dead"
    elif (removals and net_share >= SMALL_REMOVAL_SHARE and not recovered) or window_drop             or jup_liq_drop <= -DROP_PCT or fee_drain_share >= PULL_SHARE:
        verdict = "dropping"
    else:
        verdict = "steady"

    # Why did liquidity fall? Sells push tokens in and take SOL out; a pull takes both out.
    cause = None
    if pulled:
        cause = "removal"
    elif fee_drain_share >= PULL_SHARE and not window_drop:
        cause = "fees"
    elif quote_change is not None and quote_change < -1:
        if base_change is not None and base_change > 0:
            cause = "sells"
        elif base_change is not None and base_change < 0:
            cause = "removal"
        elif sells > buys:
            cause = "sells"
    elif jup_liq_drop <= -DROP_PCT:
        cause = "earlier"
    return {
        "verdict": verdict, "cause": cause, "removals": removals, "adds": adds, "fees": fees,
        "fee_drains": fee_drains, "fee_drain_share": fee_drain_share,
        "net_share": net_share, "removed_q": removed_q, "removed_b": removed_b, "added_after_q": added_after_q,
        "ref_q": ref_q, "recovered": recovered, "quote_start": quote_start, "base_start": base_start,
        "quote_change": quote_change, "base_change": base_change, "quote_peak": quote_peak,
        "jup": jup, "jup_liq_drop": jup_liq_drop, "jup_drop_window": jup_drop_window,
        "sells": sells, "buys": buys, "almost_empty": almost_empty, "quote_usd_now": quote_usd_now,
        "quote_kind": quote_kind, "created_in_window": created_in_window, "concentrated": concentrated,
        "curve": curve, "both_down": both_down, "pulled_by_removal": pulled, "window_drop": window_drop,
    }


def _sol_usd(dex_pairs, mint):
    for p in dex_pairs or []:
        if (p.get("quoteToken") or {}).get("address") == WSOL:
            pu, pn = _f(p.get("priceUsd")), _f(p.get("priceNative"))
            if pu and pn:
                return pu / pn
        if (p.get("baseToken") or {}).get("address") == WSOL:
            pu = _f(p.get("priceUsd"))
            if pu:
                return pu
    return None


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None):
    """Full live check. Returns a report dict. Raises NotToken / NoPool for bad targets."""
    deadline = time.time() + TIME_BUDGET_S
    t0 = time.time()
    kind, owner = account_kind(addr, rpc_transport)
    mint, prefer_pool = addr, None
    if kind == "pool":
        base, pair = resolve_pair(addr, get_transport)
        if not base:
            raise NotToken("pool_unresolved")
        mint, prefer_pool = base, addr
    elif kind == "token_account":
        raise NotToken("token_account")
    elif kind == "wallet":
        raise NotToken("wallet")
    elif kind == "missing":
        raise NotToken("missing")
    elif kind == "program":
        raise NotToken("program")

    src = fetch_sources(mint, get_transport)
    dex_pairs = (src.get("dex") or {}).get("pairs") or []
    if not dex_pairs and kind != "mint":
        base, pair = resolve_pair(addr, get_transport)
        if base:
            mint, prefer_pool = base, addr
            src = fetch_sources(mint, get_transport)
            dex_pairs = (src.get("dex") or {}).get("pairs") or []
    rug = src.get("rug") if isinstance(src.get("rug"), dict) else None
    jup_list = src.get("jup") if isinstance(src.get("jup"), list) else []
    jup = next((t for t in jup_list if isinstance(t, dict) and t.get("id") == mint), None) or {}

    rows = _market_rows(rug, mint)
    market = pick_market(rows, prefer_pool)
    if market is None:
        # Fall back to DexScreener's top pool when RugCheck has no market list; vaults then come from pool ownership.
        cands = [p for p in dex_pairs if (p.get("baseToken") or {}).get("address") == mint and p.get("pairAddress")]
        if not cands:
            raise NoPool()
        cands.sort(key=lambda p: -((_f((p.get("liquidity") or {}).get("usd")) or 0)))
        raise NoPool()
    if not market.get("base_vault") or not market.get("quote_vault"):
        raise NoPool()

    sigs, ok, span, history = read_pool_history(market["pool"], rpc_transport, deadline)
    repair_vaults(market, mint, history)
    base_now, quote_now = _current_balances(market, rpc_transport)
    if market.get("quote_native") and market.get("quote_mint") == WSOL:
        # Curve lamports include the account's rent deposit (about 0.00086 SOL); it is not trading liquidity.
        quote_now = max(0.0, quote_now - CURVE_RENT_SOL)
    events, unreadable = analyze_history(market, base_now, quote_now, history)
    history_ok = bool(history) or not ok
    read_ok = sum(1 for _, tx in history if tx)
    if history and read_ok < max(1, len(history) // 2):
        history_ok = False

    sol_usd = _sol_usd(dex_pairs, mint) or SOL_USD_FALLBACK
    rep = judge(market, base_now, quote_now, events, jup, sol_usd, history_ok)

    times = [e["time"] for e in events if e.get("time")]
    dx = next((p for p in dex_pairs if p.get("pairAddress") == market["pool"]), None)
    symbol = ((dx or {}).get("baseToken") or {}).get("symbol") or jup.get("symbol") or \
        ((rug or {}).get("tokenMeta") or {}).get("symbol") or "?"
    rep.update({
        "mint": mint, "input": addr, "symbol": str(symbol)[:16].replace("@", ""),
        "market": market, "base_now": base_now, "quote_now": quote_now,
        "events": events, "unreadable": unreadable, "txs_read": read_ok, "signatures_seen": len(sigs),
        "pool_list_span_s": span, "window_start": min(times) if times else None,
        "window_end": max(times) if times else None,
        "partial": len(ok) > MAX_TX or len(sigs) >= SIG_LIMIT,
        "other_pools": max(0, len(rows) - 1),
        "lp_locked_pct": market.get("lp_locked_pct"),
        "dex_liquidity_usd": _f(((dx or {}).get("liquidity") or {}).get("usd")),
        "price_change_dex": (dx or {}).get("priceChange") or {},
        "sol_usd": sol_usd, "elapsed_s": time.time() - t0,
        "sources": {"dexscreener": bool(dex_pairs), "jupiter": bool(jup), "rugcheck": bool(rug)},
    })
    return rep
