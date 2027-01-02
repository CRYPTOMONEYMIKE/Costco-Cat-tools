"""Live read-only lookups and analysis for the Holder Entry Map.

Given a Solana token mint, list the top holders (RugCheck report, falling back to getTokenLargestAccounts),
skip pools / lockers / burns / the dev wallet, then walk each remaining holder token account back to its first
transaction to estimate WHEN that holder got in (launch wave, early, mid-run, late) and, when the first
transaction was a buy paid in SOL or USDC/USDT, roughly at what price. Compare with today's price to estimate
unrealized profit and sell-overhang risk. Read-only: no wallet connect, no signing, no transactions."""
import datetime
import time

from . import net
from .addresses import is_solana_address

SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id
SYSTEM_PROGRAM = "11111111111111111111111111111111"  # noqa: S105  # nosec B105 - public program id
WSOL = "So11111111111111111111111111111111111111112"
STABLES = {"EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"}

MAX_HOLDERS = 10          # wallet holders whose entry is looked up
SIG_PAGE = 1000
MAX_PAGES_PER_HOLDER = 5  # up to 5,000 signatures back per holder
MAX_PAGES_TOTAL = 26      # signature pages for the whole scan
TIME_BUDGET_S = 75
LAUNCH_WAVE_S = 3600      # first hour after launch
EARLY_S = 86400           # first day after launch
LATE_WINDOW_S = 7 * 86400
PROFIT_X = 1.10
LOSS_X = 0.90
INFRA_TYPES = {"AMM", "LOCKER", "BURN", "EXCHANGE", "CEX", "BRIDGE", "VAULT"}
INFRA_WORDS = ("pool", "vault", "locker", "lock", "amm", "burn", "exchange", "raydium", "meteora", "orca", "pump fun",
               "binance", "coinbase", "okx", "kraken", "bybit", "kucoin", "bridge", "staking", "market")


def safe_addr(a):
    return isinstance(a, str) and is_solana_address(a)


def num(x):
    try:
        if x is None or isinstance(x, bool):
            return None
        v = float(x)
    except (TypeError, ValueError):
        return None
    if v != v or v in (float("inf"), float("-inf")):
        return None
    return v


def clean_label(s, n=14):
    s = "".join(ch for ch in str(s or "") if ch.isprintable() and ch not in "@<>")
    s = " ".join(s.split())
    return s[:n] if s else "?"


def parse_iso(s):
    if not isinstance(s, str) or len(s) < 19:
        return None
    try:
        base = s[:19]
        dt = datetime.datetime.strptime(base, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc)
        ts = dt.timestamp()
    except ValueError:
        return None
    if ts < 1500000000 or s.startswith("0001"):
        return None
    return ts


# ---------------------------------------------------------------- account type / links

def account_kind(address, rpc_transport=None):
    """'mint' if the address is an SPL/Token-2022 mint, 'wallet' otherwise (system account, program, or missing)."""
    res = net.try_endpoints("getAccountInfo", [address, {"encoding": "jsonParsed"}], rpc_transport)
    val = res.get("value") if isinstance(res, dict) else None
    if not isinstance(val, dict):
        return "wallet"
    data = val.get("data")
    if val.get("owner") in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM) and isinstance(data, dict):
        parsed = data.get("parsed")
        if isinstance(parsed, dict) and parsed.get("type") == "mint":
            return "mint"
        if isinstance(parsed, dict) and parsed.get("type") == "account":
            info = parsed.get("info") or {}
            if safe_addr(info.get("mint")):
                return "token_account:" + info["mint"]
    return "wallet"


def resolve_dex_pair(pair, get_transport=None):
    """DexScreener link may point at a pair; return its Solana base token mint, or the address itself."""
    try:
        d = net.http_get_json("https://api.dexscreener.com/latest/dex/pairs/solana/" + pair, get_transport)
    except Exception:  # noqa: BLE001
        return pair
    pairs = []
    if isinstance(d, dict):
        if isinstance(d.get("pairs"), list):
            pairs = d["pairs"]
        elif isinstance(d.get("pair"), dict):
            pairs = [d["pair"]]
    for p in pairs:
        base = (p or {}).get("baseToken") or {}
        addr = base.get("address")
        if safe_addr(addr):
            return addr
    return pair


# ---------------------------------------------------------------- data sources

def rugcheck_report(mint, get_transport=None):
    try:
        d = net.http_get_json("https://api.rugcheck.xyz/v1/tokens/%s/report" % mint, get_transport)
    except Exception:  # noqa: BLE001
        return None
    return d if isinstance(d, dict) and not d.get("error") else None


def dex_token(mint, get_transport=None):
    """DexScreener token pairs: price in USD and SOL, earliest pair creation, symbol, liquidity."""
    out = {"price_usd": None, "price_sol": None, "pair_created": None, "symbol": None, "name": None,
           "liquidity_usd": None, "market_cap": None, "sol_usd": None, "ok": False}
    try:
        d = net.http_get_json("https://api.dexscreener.com/latest/dex/tokens/" + mint, get_transport)
    except Exception:  # noqa: BLE001
        return out
    pairs = [p for p in ((d or {}).get("pairs") or []) if isinstance(p, dict) and p.get("chainId") == "solana"]
    mine = [p for p in pairs if ((p.get("baseToken") or {}).get("address") == mint)]
    created = [num(p.get("pairCreatedAt")) for p in pairs if num(p.get("pairCreatedAt"))]
    if created:
        out["pair_created"] = min(created) / 1000.0
    use = sorted(mine or pairs, key=lambda p: -(num((p.get("liquidity") or {}).get("usd")) or 0))
    if use:
        p = use[0]
        out["ok"] = True
        if (p.get("baseToken") or {}).get("address") == mint:
            out["price_usd"] = num(p.get("priceUsd"))
            out["price_sol"] = num(p.get("priceNative"))
            out["symbol"] = clean_label((p.get("baseToken") or {}).get("symbol"))
            out["name"] = clean_label((p.get("baseToken") or {}).get("name"), 30)
        out["liquidity_usd"] = num((p.get("liquidity") or {}).get("usd"))
        out["market_cap"] = num(p.get("marketCap")) or num(p.get("fdv"))
    # priceNative is priced in the QUOTE token, which is often USDC, so it is not always a SOL price.
    sol_quoted = [p for p in mine if (p.get("quoteToken") or {}).get("address") == WSOL and num(p.get("priceNative"))]
    if sol_quoted:
        best = max(sol_quoted, key=lambda p: num((p.get("liquidity") or {}).get("usd")) or 0)
        out["price_sol"] = num(best.get("priceNative"))
    elif out["price_sol"] is not None and out["price_usd"] and abs(out["price_sol"] - out["price_usd"]) < 1e-15:
        out["price_sol"] = None
    return out


def sol_usd_price(get_transport=None):
    try:
        d = net.http_get_json("https://api.dexscreener.com/latest/dex/tokens/" + WSOL, get_transport)
    except Exception:  # noqa: BLE001
        return None
    best, liq = None, -1
    for p in ((d or {}).get("pairs") or []):
        if not isinstance(p, dict) or (p.get("baseToken") or {}).get("address") != WSOL:
            continue
        if (p.get("quoteToken") or {}).get("symbol") not in ("USDC", "USDT"):
            continue
        lq = num((p.get("liquidity") or {}).get("usd")) or 0
        if lq > liq and num(p.get("priceUsd")):
            best, liq = num(p.get("priceUsd")), lq
    return best


def fallback_holders(mint, rpc_transport=None):
    """getTokenLargestAccounts + owners, used only when RugCheck has no holder list."""
    res = net.try_endpoints("getTokenLargestAccounts", [mint, {"commitment": "confirmed"}], rpc_transport)
    vals = (res or {}).get("value") if isinstance(res, dict) else None
    vals = [v for v in (vals or []) if isinstance(v, dict) and safe_addr(v.get("address"))][:20]
    if not vals:
        return [], None
    supply = None
    try:
        s = net.try_endpoints("getTokenSupply", [mint], rpc_transport)
    except Exception:  # noqa: BLE001
        s = None
    if isinstance(s, dict):
        supply = num((s.get("value") or {}).get("uiAmount"))
    accs = net.try_endpoints("getMultipleAccounts", [[v["address"] for v in vals], {"encoding": "jsonParsed"}],
                             rpc_transport)
    infos = (accs or {}).get("value") if isinstance(accs, dict) else []
    out = []
    for v, a in zip(vals, infos or [], strict=False):
        owner = None
        try:
            owner = a["data"]["parsed"]["info"]["owner"]
        except (TypeError, KeyError):
            owner = None
        amt = num(v.get("uiAmount"))
        pct = (amt / supply * 100.0) if (amt is not None and supply) else None
        out.append({"address": v["address"], "owner": owner, "pct": pct, "uiAmount": amt})
    return out, supply


# ---------------------------------------------------------------- holder classification

def infra_label(h, known, market_addrs):
    """Return a label if this holder is a pool, locker, burn or exchange, else None."""
    owner, acct = h.get("owner"), h.get("address")
    if owner == SYSTEM_PROGRAM or acct == SYSTEM_PROGRAM:
        return "burn"
    if owner in market_addrs or acct in market_addrs:
        return "pool"
    for key in (owner, acct):
        k = known.get(key) if key else None
        if isinstance(k, dict):
            typ = str(k.get("type") or "").upper()
            name = str(k.get("name") or "")
            if typ in INFRA_TYPES or any(w in name.lower() for w in INFRA_WORDS):
                return clean_label(name or typ.lower(), 24)
    return None


def drop_program_owners(rows, rpc_transport=None):
    """Split off holders whose owner account is owned by a program (pool / vault / bonding-curve PDAs that
    RugCheck did not label). Normal wallets are owned by the System Program (or do not exist yet)."""
    owners = [r.get("owner") for r in rows if safe_addr(r.get("owner"))]
    if not owners:
        return list(rows), []
    try:
        res = net.try_endpoints("getMultipleAccounts", [owners, {"encoding": "base64", "dataSlice": {"offset": 0, "length": 0}}],
                                rpc_transport)
        infos = (res or {}).get("value") or []
    except Exception:  # noqa: BLE001 - if this lookup fails, keep the holders
        return list(rows), []
    prog = {}
    for o, a in zip(owners, infos, strict=False):
        if isinstance(a, dict) and a.get("owner") and a.get("owner") != SYSTEM_PROGRAM:
            prog[o] = a.get("owner")
    keep, drop = [], []
    for r in rows:
        if r.get("owner") in prog:
            r = dict(r, skip="program account (pool or vault)")
            drop.append(r)
        else:
            keep.append(r)
    return keep, drop


def market_addresses(rc):
    out = set()
    for m in (rc or {}).get("markets") or []:
        if not isinstance(m, dict):
            continue
        for key in ("pubkey", "liquidityA", "liquidityB", "liquidityAAccount", "liquidityBAccount"):
            v = m.get(key)
            if safe_addr(v):
                out.add(v)
    for k in ("lockers",):
        lk = (rc or {}).get(k)
        if isinstance(lk, dict):
            for v in lk:
                if safe_addr(v):
                    out.add(v)
    return out


# ---------------------------------------------------------------- entry lookup

class Budget:
    def __init__(self, now=None, clock=time.time):
        self.clock = clock
        self.start = clock()
        self.pages = 0

    def left(self):
        return TIME_BUDGET_S - (self.clock() - self.start)

    def can_page(self):
        return self.pages < MAX_PAGES_TOTAL and self.left() > 3


def oldest_signature(token_account, budget, rpc_transport=None):
    """Walk back through a token account's signatures. Returns dict(sig, time, reached_start, pages, total)."""
    before = None
    pages = 0
    total = 0
    oldest = None
    reached = False
    while pages < MAX_PAGES_PER_HOLDER:
        if not budget.can_page():
            break
        p = {"limit": SIG_PAGE}
        if before:
            p["before"] = before
        budget.pages += 1
        pages += 1
        res = net.try_endpoints("getSignaturesForAddress", [token_account, p], rpc_transport)
        rows = [r for r in (res or []) if isinstance(r, dict) and r.get("signature")]
        total += len(rows)
        good = [r for r in rows if not r.get("err")]
        if good:
            oldest = good[-1]
        if len(rows) < SIG_PAGE:
            reached = True
            break
        before = rows[-1]["signature"]
    if oldest is None:
        return {"sig": None, "time": None, "reached_start": reached, "pages": pages, "total": total}
    return {"sig": oldest["signature"], "time": num(oldest.get("blockTime")), "reached_start": reached,
            "pages": pages, "total": total}


def _keys(tx):
    try:
        ks = tx["transaction"]["message"]["accountKeys"]
    except (KeyError, TypeError):
        return []
    out = []
    for k in ks:
        out.append(k.get("pubkey") if isinstance(k, dict) else k)
    return out


def _tok_amount(b):
    ui = (b or {}).get("uiTokenAmount") or {}
    v = num(ui.get("uiAmountString"))
    if v is None:
        v = num(ui.get("uiAmount"))
    return v or 0.0


def owner_deltas(tx, owner, mint):
    """Token change for owner+mint, SOL change for owner (fee added back if owner paid it), stable change."""
    meta = (tx or {}).get("meta") or {}
    pre = sum(_tok_amount(b) for b in meta.get("preTokenBalances") or []
              if b.get("owner") == owner and b.get("mint") == mint)
    post = sum(_tok_amount(b) for b in meta.get("postTokenBalances") or []
               if b.get("owner") == owner and b.get("mint") == mint)
    stable_pre = sum(_tok_amount(b) for b in meta.get("preTokenBalances") or []
                     if b.get("owner") == owner and b.get("mint") in STABLES)
    stable_post = sum(_tok_amount(b) for b in meta.get("postTokenBalances") or []
                      if b.get("owner") == owner and b.get("mint") in STABLES)
    wsol_pre = sum(_tok_amount(b) for b in meta.get("preTokenBalances") or []
                   if b.get("owner") == owner and b.get("mint") == WSOL)
    wsol_post = sum(_tok_amount(b) for b in meta.get("postTokenBalances") or []
                    if b.get("owner") == owner and b.get("mint") == WSOL)
    keys = _keys(tx)
    sol = 0.0
    if owner in keys:
        i = keys.index(owner)
        try:
            sol = (meta["postBalances"][i] - meta["preBalances"][i]) / 1e9
        except (KeyError, IndexError, TypeError):
            sol = 0.0
        if i == 0:
            sol += (num(meta.get("fee")) or 0) / 1e9
    sol += wsol_post - wsol_pre
    return {"token": post - pre, "sol": sol, "stable": stable_post - stable_pre}


def entry_from_tx(tx, owner, mint, sol_usd):
    """Classify the holder's first transaction: buy (with price in SOL), transfer, dev, or unknown."""
    if not isinstance(tx, dict):
        return {"how": "unknown", "price_sol": None, "tokens": None}
    d = owner_deltas(tx, owner, mint)
    if d["token"] <= 0:
        return {"how": "unknown", "price_sol": None, "tokens": None}
    # Opening a token account costs about 0.0015-0.0021 SOL of rent, so a smaller SOL drop is not a payment.
    paid_sol = -d["sol"] if d["sol"] < -0.005 else 0.0
    paid_stable = -d["stable"] if d["stable"] < -0.01 else 0.0
    if paid_sol > 0:
        return {"how": "buy", "price_sol": paid_sol / d["token"], "tokens": d["token"]}
    if paid_stable > 0 and sol_usd:
        return {"how": "buy", "price_sol": (paid_stable / sol_usd) / d["token"], "tokens": d["token"]}
    meta = tx.get("meta") or {}
    spent_other = False
    for b in meta.get("preTokenBalances") or []:
        if b.get("owner") != owner or b.get("mint") in (mint, WSOL) or b.get("mint") in STABLES:
            continue
        after = sum(_tok_amount(x) for x in meta.get("postTokenBalances") or []
                    if x.get("owner") == owner and x.get("mint") == b.get("mint")
                    and x.get("accountIndex") == b.get("accountIndex"))
        if _tok_amount(b) - after > 0:
            spent_other = True
    return {"how": "swap_other" if spent_other else "transfer", "price_sol": None, "tokens": d["token"]}


def bucket_for(entry_time, launch, now, reached_start=True):
    """launch | early | mid | late | unknown. If the start was not reached, entry_time is an upper bound."""
    if entry_time is None or launch is None:
        return "unknown"
    since = entry_time - launch
    if since <= LAUNCH_WAVE_S:
        return "launch"
    if not reached_start:
        # We only know the holder was active at entry_time or earlier; cannot tell mid from early.
        return "unknown" if since > EARLY_S else "early"
    if since <= EARLY_S:
        return "early"
    age = max(now - launch, 1)
    if now - entry_time <= LATE_WINDOW_S and age > 2 * LATE_WINDOW_S:
        return "late"
    if (now - entry_time) <= 0.2 * age and age > 5 * 86400:
        return "late"
    return "mid"


def pnl_state(entry_price, price_now):
    if not entry_price or not price_now:
        return None, None
    x = price_now / entry_price
    if x >= PROFIT_X:
        return "profit", x
    if x <= LOSS_X:
        return "loss", x
    return "flat", x


# ---------------------------------------------------------------- verdict

def verdict_for(rep):
    hs = rep["holders"]
    analyzed = [h for h in hs if h.get("bucket") != "skip"]
    tot = sum(h["pct"] or 0 for h in analyzed)
    if not analyzed or tot <= 0:
        return ("\u26AA", "unknown", "Could not read when the top holders got in, so there is no entry map for this coin.")
    def share(pred):
        return sum(h["pct"] or 0 for h in analyzed if pred(h)) / tot * 100.0
    early_share = share(lambda h: h["bucket"] in ("launch", "early"))
    launch_share = share(lambda h: h["bucket"] == "launch")
    late_share = share(lambda h: h["bucket"] == "late")
    priced = [h for h in analyzed if h.get("pnl") in ("profit", "loss", "flat")]
    ptot = sum(h["pct"] or 0 for h in priced)
    profit_share = (sum(h["pct"] or 0 for h in priced if h["pnl"] == "profit") / ptot * 100.0) if ptot else None
    loss_share = (sum(h["pct"] or 0 for h in priced if h["pnl"] == "loss") / ptot * 100.0) if ptot else None
    early_profit_share = share(lambda h: h["bucket"] in ("launch", "early") and h.get("pnl") == "profit")
    rep["stats"] = {"analyzed_pct": tot, "early_share": early_share, "launch_share": launch_share,
                    "late_share": late_share, "profit_share": profit_share, "loss_share": loss_share,
                    "early_profit_share": early_profit_share, "priced": len(priced), "count": len(analyzed)}
    if early_share >= 50 and (early_profit_share >= 25 or (profit_share or 0) >= 60):
        return ("\U0001F6A9", "high",
                "Most of the big holders got in early and are sitting on profit. If they sell, the price can drop fast. "
                "That is sell-overhang risk: early buyers can cash out on people who buy later.")
    if early_share >= 50:
        return ("\u26A0\uFE0F", "medium",
                "Most of the big holders got in early, near launch. They hold a lot of the supply, so watch whether "
                "they start selling.")
    if loss_share is not None and loss_share >= 50:
        return ("\U0001F7E1", "medium",
                "Most of the big holders bought at a higher price than today, so they are losing money on paper. "
                "Some may sell if the price bounces back to what they paid.")
    if late_share >= 50:
        return ("\U0001F7E1", "medium",
                "Most of the big holders bought recently, late in the coin's life. Late big buyers can leave quickly "
                "if the hype fades.")
    if early_share < 35 and (loss_share is None or loss_share < 50):
        return ("\U0001F7E2", "low",
                "The big holders got in at different times, not all at launch. That looks more like normal buying "
                "than a sniper or launch-wave pile-up. Still check the other safety tools.")
    return ("\U0001F7E1", "medium",
            "A good share of the big holders got in early. Mixed picture: check the holder list below.")


# ---------------------------------------------------------------- main scan

def analyze_token(mint, rpc_transport=None, get_transport=None, now=None, clock=time.time):
    now = now or time.time()
    budget = Budget(clock=clock)
    rc = rugcheck_report(mint, get_transport)
    dx = dex_token(mint, get_transport)
    sol_usd = sol_usd_price(get_transport)
    if dx.get("price_usd") and dx.get("price_sol"):
        dx["sol_usd"] = dx["price_usd"] / dx["price_sol"]
        sol_usd = sol_usd or dx["sol_usd"]
    holders_raw = list((rc or {}).get("topHolders") or [])
    source = "RugCheck"
    supply = None
    if not holders_raw:
        holders_raw, supply = fallback_holders(mint, rpc_transport)
        source = "Solana RPC"
    known = (rc or {}).get("knownAccounts") or {}
    if not isinstance(known, dict):
        known = {}
    markets = market_addresses(rc)
    creator = (rc or {}).get("creator")
    launch_candidates = [t for t in (parse_iso((rc or {}).get("detectedAt")), dx.get("pair_created")) if t]
    launch = min(launch_candidates) if launch_candidates else None
    meta = (rc or {}).get("tokenMeta") or {}
    symbol = clean_label(meta.get("symbol")) if meta.get("symbol") else dx.get("symbol")
    price_sol = dx.get("price_sol")
    if price_sol is None and dx.get("price_usd") and sol_usd:
        price_sol = dx["price_usd"] / sol_usd
    if price_sol is None and num((rc or {}).get("price")) and sol_usd:
        price_sol = num(rc.get("price")) / sol_usd

    holders = []
    skipped = []
    for h in holders_raw:
        if not isinstance(h, dict) or not safe_addr(h.get("address")):
            continue
        pct = num(h.get("pct"))
        row = {"address": h["address"], "owner": h.get("owner"), "pct": pct, "insider": bool(h.get("insider"))}
        lab = infra_label(h, known, markets)
        if lab:
            row["skip"] = lab
            skipped.append(row)
            continue
        if creator and h.get("owner") == creator:
            row["skip"] = "dev wallet"
            skipped.append(row)
            continue
        holders.append(row)
    holders.sort(key=lambda r: -(r["pct"] or 0))
    chosen, prog_skipped = drop_program_owners(holders[:MAX_HOLDERS + 6], rpc_transport)
    chosen = chosen[:MAX_HOLDERS]
    skipped.extend(prog_skipped)

    for row in chosen:
        row.update({"bucket": "unknown", "entry_time": None, "reached_start": False, "how": "unknown",
                    "entry_price_sol": None, "pnl": None, "multiple": None, "note": ""})
        if budget.left() <= 3:
            row["note"] = "time budget reached"
            continue
        try:
            o = oldest_signature(row["address"], budget, rpc_transport)
        except Exception:  # noqa: BLE001
            row["note"] = "history lookup failed"
            continue
        row["entry_time"] = o["time"]
        row["reached_start"] = o["reached_start"]
        row["sigs_seen"] = o["total"]
        if o["sig"] and o["reached_start"] and budget.left() > 2:
            try:
                tx = net.try_endpoints("getTransaction", [o["sig"], {"encoding": "jsonParsed",
                                                                   "maxSupportedTransactionVersion": 1}], rpc_transport)
            except Exception:  # noqa: BLE001
                tx = None
            e = entry_from_tx(tx, row.get("owner"), mint, sol_usd)
            row["how"] = e["how"]
            row["entry_price_sol"] = e["price_sol"]
        elif o["sig"] and not o["reached_start"]:
            row["how"] = "busy"
            row["note"] = "very busy account; first transaction not reached"
        row["bucket"] = bucket_for(row["entry_time"], launch, now, row["reached_start"])
        row["pnl"], row["multiple"] = pnl_state(row["entry_price_sol"], price_sol)

    rep = {"mint": mint, "symbol": symbol or "?", "launch": launch, "now": now, "price_sol": price_sol,
           "price_usd": dx.get("price_usd"), "sol_usd": sol_usd, "liquidity_usd": dx.get("liquidity_usd"),
           "market_cap": dx.get("market_cap"), "holders": chosen, "skipped": skipped,
           "top_listed": len(holders_raw), "wallet_holders": len(holders), "source": source,
           "creator": creator, "total_holders": (rc or {}).get("totalHolders"),
           "rugcheck_ok": rc is not None, "dex_ok": dx.get("ok"), "pages": budget.pages,
           "supply": supply}
    icon, level, verdict = verdict_for(rep)
    rep.update({"icon": icon, "level": level, "verdict": verdict})
    return rep
