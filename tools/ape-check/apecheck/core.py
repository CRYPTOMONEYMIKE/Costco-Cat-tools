"""Ape Checklist (/apecheck) engine: @0xbenarrd's GMGN "starter filters" run on one coin (Dec 29 2026).

Source method: https://x.com/0xbenarrd/status/2134569659789631898 - LP burnt, mint revoked, no blacklist (freeze),
age 15 min+, liquidity $20K+, market cap $100K-$1M, smart money 2+, top 10 under 30%, dev under 5%,
insiders and bundlers under 10%. Smart money is not checked (no honest free source) and the tool says so.
Data: RugCheck report (authorities, holders, insider networks, LP lock, creator balance) + DexScreener (liquidity,
market cap, pool age). Read-only. Never signs anything, never takes keys.
"""
import os
import sys
import time

SD_DIR = os.environ.get("SAME_DEV_DIR") or "/workspace/tools/same-dev"
if SD_DIR not in sys.path:
    sys.path.insert(0, SD_DIR)
CA_DIR = os.environ.get("COIN_AGE_DIR") or "/workspace/tools/coin-age"
if CA_DIR not in sys.path:
    sys.path.insert(0, CA_DIR)
from coinage import inputs as I  # noqa: E402
from samedev import net  # noqa: E402
from samedev.addresses import canonicalize_address, is_solana_address  # noqa: E402

DEFAULT_RULES = {"lp_locked_pct": 90.0, "min_age_minutes": 15, "min_liquidity_usd": 20000.0,
                 "min_mcap_usd": 100000.0, "max_mcap_usd": 1000000.0, "max_top10_pct": 30.0,
                 "max_dev_pct": 5.0, "max_insider_pct": 10.0}
# review H2: EXACT bonding-curve market types. "pump_fun_amm" (PumpSwap, after graduation) is a real AMM pool.
CURVE_MARKETS = frozenset(("pump_fun", "pumpfun", "pump_fun_bonding_curve", "meteora_dbc", "meteoradbc", "dbc",
                           "raydium_launchlab", "launchlab", "moonshot", "boop", "bonk", "letsbonk"))
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
QUOTES = {WSOL, USDC, USDT}
BURN_ADDRESSES = {"1nc1nerator11111111111111111111111111111111", "11111111111111111111111111111111"}
EXCLUDED_TYPES = ("AMM", "LOCKER", "BURN")
DEADLINE_SECONDS = 25.0
CLOCK_TOLERANCE_S = 120
RETRY_SLEEP = 1.0   # tests set 0


def _f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if v != v or v in (float("inf"), float("-inf")) else v


def parse(text):
    """('secret'|'address'|'empty'|'ticker'|'invalid', address). The address comes back canonical (review #12)."""
    try:
        r = I.parse_input((text or "").strip()[:20000])
    except Exception:  # noqa: BLE001 - fail closed on long word lists / key-like blobs
        t = (text or "").strip()
        return ("secret", None) if (len(t.split()) >= 12 or len(t) >= 64) else ("invalid", None)
    k = r.get("kind")
    if k == "address":
        a = canonicalize_address(str(r.get("address") or ""))
        if is_solana_address(a) and a.isascii():
            return "address", a
    return (k if k in ("secret", "empty", "ticker") else "invalid"), None


def validate_rules(rules, log=None):
    """review #10: custom rules must be known, finite and non-negative, with min <= max. Bad ones fall back to the
    default (reported through log(name, reason))."""
    R = dict(DEFAULT_RULES)
    for k, v in (rules or {}).items() if isinstance(rules, dict) else ():
        if k not in DEFAULT_RULES:
            if log:
                log(k, "unknown rule")
            continue
        fv = _f(v) if not isinstance(v, bool) else None
        if fv is None or fv < 0:
            if log:
                log(k, "not a number >= 0")
            continue
        R[k] = fv
    if R["min_mcap_usd"] > R["max_mcap_usd"]:
        if log:
            log("min_mcap_usd", "min above max")
        R["min_mcap_usd"], R["max_mcap_usd"] = DEFAULT_RULES["min_mcap_usd"], DEFAULT_RULES["max_mcap_usd"]
    return R


class _Ctx:
    def __init__(self, transport, deadline):
        self.transport = transport
        self.deadline = time.monotonic() + deadline
        self.problems = {}   # provider -> "rate-limited" | "unavailable" | "error"


def _provider(url):
    return "RugCheck" if "rugcheck" in url else "DexScreener"


def _get(url, ctx):
    """review #4: keep WHY a provider failed, and retry 429 / 5xx / timeout once, briefly, inside the deadline."""
    for attempt in (0, 1):
        try:
            return net.http_get_json(url, ctx.transport)
        except Exception as e:  # noqa: BLE001
            status = getattr(e, "status", None)
            retryable = bool(getattr(e, "retryable", False))
            reason = "rate-limited" if status == 429 else ("unavailable" if retryable else "error")
            if attempt == 0 and retryable and time.monotonic() + RETRY_SLEEP + 5 < ctx.deadline:
                if RETRY_SLEEP:
                    time.sleep(RETRY_SLEEP)
                continue
            prev = ctx.problems.get(_provider(url))
            if prev not in ("rate-limited", "unavailable"):
                ctx.problems[_provider(url)] = reason
            return None
    return None


def dex_pairs(addr, ctx):
    d = _get("https://api.dexscreener.com/latest/dex/tokens/" + addr, ctx)
    pairs = [p for p in ((d or {}).get("pairs") or []) if isinstance(p, dict) and p.get("chainId") == "solana"]
    return [p for p in pairs if (p.get("baseToken") or {}).get("address") == addr]


def resolve_mint(addr, ctx):
    """A pasted pool address becomes its coin's mint. review #11: only the exact Solana pair, and the coin side of a
    SOL / USDC / USDT pool whichever way round DexScreener lists it."""
    d = _get("https://api.dexscreener.com/latest/dex/pairs/solana/" + addr, ctx)
    pairs = []
    if isinstance(d, dict):
        pairs = d.get("pairs") if isinstance(d.get("pairs"), list) else ([d["pair"]] if isinstance(d.get("pair"), dict) else [])
    for p in pairs:
        if not isinstance(p, dict) or p.get("chainId") != "solana" or p.get("pairAddress") != addr:
            continue
        base = str(((p.get("baseToken") or {}).get("address")) or "")
        quote = str(((p.get("quoteToken") or {}).get("address")) or "")
        if is_solana_address(base) and base not in QUOTES:
            return base
        if base in QUOTES and is_solana_address(quote) and quote not in QUOTES:
            return quote
    return None


def _excluded_accounts(rep):
    """Pools, their vaults and owners, lockers (key, token account, owner) and burn addresses (review #7)."""
    ex = set(BURN_ADDRESSES)
    for mk in rep.get("markets") or []:
        if not isinstance(mk, dict):
            continue
        for k in ("liquidityA", "liquidityB", "pubkey"):
            if isinstance(mk.get(k), str) and mk.get(k):
                ex.add(mk[k])
        for k in ("liquidityAAccount", "liquidityBAccount"):
            acct = mk.get(k)
            if isinstance(acct, dict):
                for kk in ("owner", "pubkey"):
                    if isinstance(acct.get(kk), str) and acct.get(kk):
                        ex.add(acct[kk])
    lockers = rep.get("lockers")
    if isinstance(lockers, dict):
        for key, lk in lockers.items():
            ex.add(str(key))
            if isinstance(lk, dict):
                for kk in ("tokenAccount", "owner", "programID"):
                    if isinstance(lk.get(kk), str) and lk.get(kk):
                        ex.add(lk[kk])
    return ex


def top10_pct(rep):
    """Unrounded top-10 share, pools / lockers / burns excluded. None when any counted holder has no valid share
    (review #3: partial data is unknown, never a pass)."""
    ex, known = _excluded_accounts(rep), rep.get("knownAccounts") or {}
    known = known if isinstance(known, dict) else {}
    holders = rep.get("topHolders")
    if not isinstance(holders, list) or not holders:
        return None
    pcts = []
    for h in holders:
        if not isinstance(h, dict):
            return None
        a, o = h.get("address"), h.get("owner")
        if a in ex or o in ex:
            continue
        types = {str(((known.get(x) or {}) if isinstance(known.get(x), dict) else {}).get("type") or "").upper() for x in (a, o)}
        if types & set(EXCLUDED_TYPES):
            continue
        p = _f(h.get("pct"))
        if p is None or p < 0:
            return None
        pcts.append(p)
    return sum(sorted(pcts, reverse=True)[:10]) if pcts else None


_MISSING = object()


def _auth(rep, key):
    """(review #3) the authority address, None when revoked (field present and empty / null), _MISSING when the
    field isn't in the report at all."""
    tok = rep.get("token") if isinstance(rep.get("token"), dict) else {}
    present = False
    for src in (tok, rep):
        if key in src:
            present = True
            v = src.get(key)
            if isinstance(v, str) and v:
                return v
    return None if present else _MISSING


def _supply(rep):
    tok = rep.get("token") if isinstance(rep.get("token"), dict) else {}
    v = _f(tok.get("supply"))
    return v if v and v > 0 else None


def lp_status(rep):
    """('curve'|'amm'|'unknown', locked_pct). Exact curve market types (review H2); the biggest real pool counts."""
    mkts = [m for m in rep.get("markets") or [] if isinstance(m, dict)]
    if not mkts:
        return "unknown", None
    amm = [m for m in mkts if str(m.get("marketType") or "").strip().lower() not in CURVE_MARKETS]
    if not amm:
        return "curve", None
    best = max(amm, key=lambda m: (_f((m.get("lp") or {}).get("quoteUSD")) or 0) + (_f((m.get("lp") or {}).get("baseUSD")) or 0))
    pct = _f((best.get("lp") or {}).get("lpLockedPct"))
    if pct is None or pct < 0 or pct > 100.0001:
        return "unknown", None
    return "amm", min(pct, 100.0)


def parse_time(s, now):
    """review #9: full ISO time with its zone (naive = UTC, fractions cut to 6 digits); None if unreadable or in the
    future beyond a small clock tolerance."""
    import datetime
    import re
    if not isinstance(s, str) or not s.strip():
        return None
    t = s.strip().replace("Z", "+00:00").replace("z", "+00:00")
    t = re.sub(r"(\.\d{6})\d+", r"\1", t)
    try:
        dt = datetime.datetime.fromisoformat(t)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    ts = dt.timestamp()
    return None if ts > now + CLOCK_TOLERANCE_S else ts


def _num(v, limit=None):
    """Display a percentage; more precision when it sits right at a rule's limit (nit 15)."""
    if limit is not None and abs(v - limit) < 0.1:
        return ("%.2f" % v).rstrip("0").rstrip(".") if abs(v - limit) >= 0.005 else "%.3f" % v
    return "%.1f" % v


def _pct_label(v):
    return ("%g" % v)


def labels(R):
    return {"lp": "LP burnt or locked %s%%+" % _pct_label(R["lp_locked_pct"]) if R["lp_locked_pct"] != 90 else "LP burnt or locked",
            "mint": "Mint authority off", "freeze": "Freeze (blacklist) off",
            "age": "Age %s min+" % _pct_label(R["min_age_minutes"]),
            "liq": "Liquidity $%s+" % _money(R["min_liquidity_usd"]),
            "mcap": "Market cap $%s-$%s" % (_money(R["min_mcap_usd"]), _money(R["max_mcap_usd"])),
            "top10": "Top 10 holders under %s%%" % _pct_label(R["max_top10_pct"]),
            "dev": "Dev holds under %s%%" % _pct_label(R["max_dev_pct"]),
            "insiders": "Insiders/bundlers under %s%%" % _pct_label(R["max_insider_pct"]),
            "smart": "Smart money 2+"}


def check(addr, transport=None, now=None, rules=None, deadline=DEADLINE_SECONDS, log=None):
    now = time.time() if now is None else now
    R = validate_rules(rules, log)
    L = labels(R)
    ctx = _Ctx(transport, deadline)
    rep = _get("https://api.rugcheck.xyz/v1/tokens/%s/report" % addr, ctx)
    mint = addr
    if not isinstance(rep, dict) or rep.get("error") or not rep.get("token"):
        m2 = resolve_mint(addr, ctx)
        if m2 and m2 != addr:
            mint = m2
            rep = _get("https://api.rugcheck.xyz/v1/tokens/%s/report" % mint, ctx)
    pairs = dex_pairs(mint, ctx)
    if (not isinstance(rep, dict) or not rep.get("token")) and not pairs:
        return {"mint": mint, "ok": False, "problems": dict(ctx.problems)}
    rep = rep if isinstance(rep, dict) else {}
    best = max(pairs, key=lambda p: _f((p.get("liquidity") or {}).get("usd")) or 0) if pairs else {}
    liq = _f((best.get("liquidity") or {}).get("usd"))
    if liq is None:
        liq = _f(rep.get("totalMarketLiquidity"))
    mcap, mcap_fdv = _f(best.get("marketCap")), False
    if mcap is None and _f(best.get("fdv")) is not None:
        mcap, mcap_fdv = _f(best.get("fdv")), True
    supply = _supply(rep)
    tok = rep.get("token") if isinstance(rep.get("token"), dict) else {}
    dec = _f(tok.get("decimals"))
    if mcap is None and supply and _f(rep.get("price")) and dec is not None and 0 <= dec <= 18:
        mcap, mcap_fdv = _f(rep.get("price")) * supply / (10 ** dec), True
    created = [_f(p.get("pairCreatedAt")) / 1000 for p in pairs if _f(p.get("pairCreatedAt"))]
    created = [c for c in created if c <= now + CLOCK_TOLERANCE_S]
    age_min = max(0.0, (now - min(created)) / 60) if created else None
    if age_min is None:
        ts = parse_time(rep.get("detectedAt"), now)
        age_min = max(0.0, (now - ts) / 60) if ts is not None else None
    dev_pct = None
    if supply and _f(rep.get("creatorBalance")) is not None and _f(rep.get("creatorBalance")) >= 0:
        dev_pct = 100 * _f(rep.get("creatorBalance")) / supply
    ins_pct = None
    nets = rep.get("insiderNetworks")
    if supply and isinstance(nets, list):
        vals = [_f((n or {}).get("currentHolding")) if isinstance(n, dict) else None for n in nets]
        if all(v is not None and v >= 0 for v in vals):   # review #3: a network without a holding = unknown
            ins_pct = 100 * sum(vals) / supply
    lp, lp_pct = lp_status(rep)
    name = (best.get("baseToken") or {}).get("symbol") or ((rep.get("tokenMeta") or {}).get("symbol"))
    rows = []

    def row(key, status, detail):
        rows.append({"key": key, "label": L[key], "status": status, "detail": detail})

    rc_why = "RugCheck is rate-limited right now" if ctx.problems.get("RugCheck") == "rate-limited" else (
        "RugCheck didn't answer right now" if ctx.problems.get("RugCheck") else "RugCheck had no report")
    if not rep.get("token"):
        for k in ("lp", "mint", "freeze", "top10", "dev", "insiders"):
            row(k, "unknown", rc_why)
    else:
        if lp == "curve":
            row("lp", "na", "still on the launchpad curve, no LP to pull yet")
        elif lp_pct is None:
            row("lp", "unknown", "lock not shown")
        else:
            row("lp", "pass" if lp_pct >= R["lp_locked_pct"] else "fail", "%s%% locked/burnt" % (
                _num(lp_pct, R["lp_locked_pct"]) if abs(lp_pct - R["lp_locked_pct"]) < 0.1 else "%.0f" % lp_pct))
        for key, fld, bad, good in (("mint", "mintAuthority", "dev can still print more", "no one can print more"),
                                     ("freeze", "freezeAuthority", "dev can freeze wallets", "no one can freeze your coins")):
            v = _auth(rep, fld)
            if v is _MISSING:
                row(key, "unknown", "not in the report")
            else:
                row(key, "fail" if v else "pass", bad if v else good)
    dex_why = "DexScreener is rate-limited right now" if ctx.problems.get("DexScreener") == "rate-limited" else (
        "DexScreener didn't answer right now" if ctx.problems.get("DexScreener") else None)
    if age_min is None:
        row("age", "unknown", dex_why or "no pool date")
    else:
        row("age", "pass" if age_min >= R["min_age_minutes"] else "fail", _age(age_min))
    if liq is None:
        row("liq", "unknown", dex_why or "no pool data")
    else:
        row("liq", "pass" if liq >= R["min_liquidity_usd"] else "fail", "$" + _money(liq))
    if mcap is None:
        row("mcap", "unknown", dex_why or "no market cap")
    else:
        st = "pass" if R["min_mcap_usd"] <= mcap <= R["max_mcap_usd"] else "fail"
        why = "$" + _money(mcap) + (" (FDV estimate: total supply)" if mcap_fdv else "") + (
            "" if st == "pass" else (" (too early)" if mcap < R["min_mcap_usd"] else " (not early anymore)"))
        row("mcap", st, why)
    if rep.get("token"):
        t10 = top10_pct(rep)
        row("top10", "unknown" if t10 is None else ("pass" if t10 < R["max_top10_pct"] else "fail"),
            "holder data not shown" if t10 is None else "%s%% (pools excluded)" % _num(t10, R["max_top10_pct"]))
        row("dev", "unknown" if dev_pct is None else ("pass" if dev_pct < R["max_dev_pct"] else "fail"),
            "not shown" if dev_pct is None else "%s%%" % _num(dev_pct, R["max_dev_pct"]))
        row("insiders", "unknown" if ins_pct is None else ("pass" if ins_pct < R["max_insider_pct"] else "fail"),
            "not shown" if ins_pct is None else "%s%% in linked wallet groups" % _num(ins_pct, R["max_insider_pct"]))
    row("smart", "skip", "not checked: no honest free source")
    return {"mint": mint, "ok": True, "symbol": name, "rows": rows, "rugged": bool(rep.get("rugged")),
            "liq": liq, "mcap": mcap, "age_min": age_min, "dex": best.get("dexId"), "holders": rep.get("totalHolders"),
            "problems": dict(ctx.problems), "rules": R}


def _age(m):
    if m < 60:
        return "%d min old" % m
    if m < 2880:
        return "%.0f hours old" % (m / 60)
    return "%.0f days old" % (m / 1440)


def _money(v):
    if v >= 1e9:
        return "%.1fB" % (v / 1e9)
    if v >= 1e6:
        return "%.2fM" % (v / 1e6)
    if v >= 1e3:
        return "%.1fK" % (v / 1e3)
    return "%.0f" % v
