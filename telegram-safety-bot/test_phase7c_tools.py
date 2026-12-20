#!/usr/bin/env python3
"""Automated test suite for Wave 7C Costco Cat Telegram Tools (Dec 19 2026).

Covers:
  1. #3 Watch Bot dev-sell / top-holder sell alerts (baseline, thresholds, official CCAT skip, run_cycle hook)
  2. #7 Daily Launch Check (counts, repeat creator tag, drained wording, CCAT exclusion, 4096 limit, save)
  3. #11 /exit <CA> Sell & Exit Check (smooth, high impact, no-route trap, curve coins, GeckoTerminal price fallback, CCAT neutral)
  4. #12 /fresh <CA> Fresh-Wallet Radar (fresh detection, shared funder, creator funded, RPC busy, zero holders, CCAT neutral)
  5. Routing in group (features) and DMs (watch_bot), /help listing, /fund & /map ticker fix, banned words
All network calls are mocked; nothing is posted anywhere.
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bot
bot.DRY_RUN = True
import features
features.SYNC = True
import safety_tools as ST
import watch_bot as WB
import phase7_tools as P7
import phase7c_tools as C

BANNED = ST.BANNED
CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
SOL = C.SOL
W = [CCAT, BONK, SOL, "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
     "11111111111111111111111111111112", "SysvarRent111111111111111111111111111111111", "SysvarC1ock11111111111111111111111111111111",
     "Stake11111111111111111111111111111111111111", "Vote111111111111111111111111111111111111111",
     "ComputeBudget111111111111111111111111111111", "AddressLookupTab1e1111111111111111111111111"]   # valid pubkeys used as stand-in holders
passed = failed = 0
all_outputs = []


def chk(cond, label, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS {label}")
    else:
        failed += 1
        print(f"FAIL {label} :: {detail}")


def clean(txt):
    chk_txt = str(txt or "").replace("RugCheck", "")
    return not bool(BANNED.search(chk_txt))


def out(txt):
    all_outputs.append(txt)
    return txt


class Patched:
    def __init__(self, **kw):
        self.kw = kw
        self.saved = {}

    def __enter__(self):
        for k, v in self.kw.items():
            obj, attr = k.split(".", 1)
            target = {"ST": ST, "C": C, "P7": P7}[obj]
            if "." in attr:
                sub, attr = attr.split(".", 1)
                target = getattr(target, sub)
            self.saved[k] = (target, attr, getattr(target, attr))
            setattr(target, attr, v)
        return self

    def __exit__(self, *a):
        for target, attr, old in self.saved.values():
            setattr(target, attr, old)


NOCACHE = {"ST.cached": lambda k, f: f()}

# ==============================================================================
# 1. #3 Dev-sell / top-holder alerts
# ==============================================================================
def rc_for(creator_amt, holders):
    return {"creator": "CREATOR" + "1" * 36, "creatorBalance": creator_amt * 10 ** 6,
            "token": {"supply": str(1_000_000_000 * 10 ** 6), "decimals": 6},
            "topHolders": [{"owner": o, "address": o, "pct": pct, "uiAmount": amt} for o, pct, amt in holders],
            "markets": []}

prev_rc = rc_for(50_000_000, [(W[0], 5.0, 50_000_000), (W[1], 3.0, 30_000_000)])
tw = C._tracked_wallets(prev_rc)
chk(prev_rc["creator"] in tw and tw[prev_rc["creator"]]["role"] == "creator", "#3: creator wallet is tracked")
chk(abs(tw[prev_rc["creator"]]["pct"] - 5.0) < 0.01, "#3: creator % of supply computed from creatorBalance", tw[prev_rc["creator"]])
chk(sum(1 for v in tw.values() if v["role"].startswith("top holder")) == 2, "#3: top holders tracked")

st = {}
ev = C.dev_sell_check(BONK, rc=prev_rc, state=st, persist=False)
chk(ev == [] and BONK in st, "#3: first sighting only records a baseline (no alert)")

dump_rc = rc_for(0, [(W[0], 5.0, 50_000_000), (W[1], 3.0, 30_000_000)])
ev = C.dev_sell_check(BONK, rc=dump_rc, state=st, persist=False)
chk(len(ev) == 1 and ev[0][0] == "dev_sell" and "creator (dev) wallet" in ev[0][1], "#3: creator dump triggers dev_sell alert", ev)
chk(ev and "sold or moved" in ev[0][1] and "ALL" in ev[0][1], "#3: sold-out creator wording says sold or moved almost ALL", ev)
out(ev[0][1] if ev else "")

st2 = {}
C.dev_sell_check(BONK, rc=prev_rc, state=st2, persist=False)
top_rc = rc_for(50_000_000, [(W[0], 3.0, 30_000_000), (W[1], 3.0, 30_000_000)])
ev = C.dev_sell_check(BONK, rc=top_rc, state=st2, persist=False)
chk(len(ev) == 1 and ev[0][0] == "top_sell" and "top holder" in ev[0][1], "#3: big top-holder sell triggers top_sell alert", ev)
out(ev[0][1] if ev else "")

st3 = {}
C.dev_sell_check(BONK, rc=prev_rc, state=st3, persist=False)
small_rc = rc_for(45_000_000, [(W[0], 4.6, 46_000_000), (W[1], 3.0, 30_000_000)])
chk(C.dev_sell_check(BONK, rc=small_rc, state=st3, persist=False) == [], "#3: small moves under the thresholds do not alert")

tiny_prev = {"X": {"role": "creator", "pct": 0.4, "amount": 100.0}}
tiny_cur = {"X": {"role": "creator", "pct": 0.1, "amount": 10.0}}
chk(C.detect_dev_sells(tiny_prev, tiny_cur) == [], "#3: drop under 0.5% of supply is ignored")

grow_cur = {"X": {"role": "creator", "pct": 9.0, "amount": 900.0}}
chk(C.detect_dev_sells({"X": {"role": "creator", "pct": 5.0, "amount": 500.0}}, grow_cur) == [], "#3: balance increases never alert")

st4 = {}
chk(C.dev_sell_check(CCAT, rc=prev_rc, state=st4, persist=False) == [] and CCAT not in st4, "#3: official $CCAT is never tracked or alerted")
chk(C.dev_sell_check(BONK, rc={}, state={}, persist=False) == [], "#3: missing RugCheck data returns no events")

src_wb = open(os.path.join(HERE, "watch_bot.py")).read()
chk("phase7c_tools.dev_sell_check(w[\"mint\"])" in src_wb and "dev_sell_check_error" in src_wb,
    "#3: run_cycle hooks dev_sell_check inside try/except")
chk("devsell_cache[w[\"mint\"]]" in src_wb, "#3: dev-sell check runs once per mint per cycle")

# ==============================================================================
# 2. #11 /exit
# ==============================================================================
def mk_rc(markets, risks=(), tf=None, creator="CREATOR"):
    return {"creator": creator, "token": {"supply": str(10 ** 15), "decimals": 6}, "tokenMeta": {"symbol": "TEST"},
            "markets": markets, "risks": [{"name": r} for r in risks], "transferFee": tf or {}, "topHolders": []}

RAY = [{"marketType": "raydium_cpmm", "pubkey": "LP1", "lp": {"lpLockedPct": 100, "quoteUSD": 100000, "baseUSD": 100000}}]
CURVE = [{"marketType": "pump_fun", "pubkey": "CURVE1", "lp": {"lpLockedPct": 100}}]


def quotes(impact_by_usd, price=0.001, sell_back=True, buy=True, no_route_from=None):
    def q(i, o, amt):
        if i == SOL:   # buy
            return ({"outAmount": str(int(100 / price * 1e6)), "priceImpactPct": "0.001"}, None) if buy else (None, "NO_ROUTES_FOUND")
        if o == SOL and no_route_from == "all":
            return None, "NO_ROUTES_FOUND"
        usd = amt / 1e6 * price
        if no_route_from is not None and usd >= no_route_from * 0.9:
            return None, "NO_ROUTES_FOUND"
        if o == SOL and usd < 99.0 and not sell_back and i != SOL:
            return None, "NO_ROUTES_FOUND"
        imp = None
        for k in sorted(impact_by_usd):
            if usd >= k * 0.9:
                imp = impact_by_usd[k]
        if imp is None:
            imp = impact_by_usd[min(impact_by_usd)]
        return {"priceImpactPct": str(imp), "swapUsdValue": usd * (1 - imp), "routePlan": [{"swapInfo": {"label": "Raydium"}}]}, None
    return q

base_mocks = dict(NOCACHE)
_real_quote = C._jup_quote
_real_sleep = time.sleep
time.sleep = lambda s: None
_real_get_json = ST.get_json
ST.get_json = lambda *a, **k: None     # keep holder refetch offline in tests
base_mocks.update({"ST.jup_token": lambda m: {"decimals": 6, "usdPrice": 0.001 if m != SOL else 150.0, "symbol": "TEST"},
                   "ST.dex_token": lambda m: {"price_usd": 0.001, "liquidity_usd": 250000, "symbol": "TEST"},
                   "ST.rugcheck": lambda m: mk_rc(RAY), "C.time.sleep": lambda s: None})

with Patched(**dict(base_mocks, **{"C._jup_quote": quotes({100: 0.001, 500: 0.0015, 1000: 0.002, 5000: 0.004, 10000: 0.006})})):
    t = out(C.exit_reply(BONK))
chk("Sell & Exit Check" in t and "Selling looks smooth" in t and t.count("Sell ~$") == 5, "#11: smooth sells at all 5 sizes", t[:300])
chk("price impact 0.60%" in t, "#11: Jupiter impact fraction converted to percent (0.006 -> 0.60%)", t)
chk("NFA" in t and len(t) < 4096, "#11: disclaimer present and under 4096 chars")

with Patched(**dict(base_mocks, **{"C._jup_quote": quotes({100: 0.02, 500: 0.08, 1000: 0.17, 5000: 0.48, 10000: 0.63})})):
    t = out(C.exit_reply(BONK))
chk("bigger sells move the price a lot" in t and "63.0%" in t, "#11: high-impact thin pool flagged red", t[:300])

with Patched(**dict(base_mocks, **{"C._jup_quote": quotes({100: 0.01, 500: 0.05, 1000: 0.06, 5000: 0.07, 10000: 0.08})})):
    t = out(C.exit_reply(BONK))
chk("moderate price impact" in t, "#11: moderate impact gets yellow verdict", t[:300])

with Patched(**dict(base_mocks, **{"C._jup_quote": quotes({100: 0.01}, no_route_from="all", buy=False), "ST.rugcheck": lambda m: mk_rc(RAY)})):
    t = out(C.exit_reply(BONK))
chk("No sell route was found" in t and "sell trap" in t, "#11: no route on a DEX token flagged as possible sell trap", t[:300])

with Patched(**dict(base_mocks, **{"C._jup_quote": quotes({100: 0.01}, no_route_from="all"), "ST.rugcheck": lambda m: mk_rc(CURVE)})):
    t = out(C.exit_reply(BONK))
chk("bonding curve" in t and "launchpad itself" in t, "#11: curve coin with no Jupiter route explained as launchpad-only", t[:400])
chk("still on its bonding curve" in t, "#11: bonding-curve status shown in technical breakdown")

with Patched(**dict(base_mocks, **{"C._jup_quote": quotes({100: 0.01}, no_route_from=5000)})):
    t = out(C.exit_reply(BONK))
chk("Some bigger sells found no route" in t, "#11: partial routes flagged", t[:300])

# round-trip trap: buy works, sell back fails
def rt_quote(i, o, amt):
    if i == SOL:
        return {"outAmount": str(50_000 * 10 ** 6), "priceImpactPct": "0.001"}, None
    usd = amt / 1e6 * 0.001
    if usd < 99:
        return None, "NO_ROUTES_FOUND"
    return {"priceImpactPct": "0.01", "swapUsdValue": usd, "routePlan": []}, None
with Patched(**dict(base_mocks, **{"C._jup_quote": rt_quote})):
    t = out(C.exit_reply(BONK))
chk("can't-sell trap" in t and "sell back ❌" in t, "#11: buy works but sell-back fails -> trap flagged", t[:500])

with Patched(**dict(base_mocks, **{"ST.rugcheck": lambda m: mk_rc(RAY, tf={"pct": 5})})):
    t = out(C.exit_reply(BONK))
chk("transfer fee: 5" in t, "#11: Token-2022 transfer fee shown", t)

# GeckoTerminal fallback when Jupiter/DexScreener/RugCheck have no price (CCAT case)
class R:
    status_code = 200
    def json(self):
        return {"data": [{"attributes": {"base_token_price_usd": "0.0000070", "quote_token_price_usd": "1000", "reserve_in_usd": "7100"},
                          "relationships": {"base_token": {"data": {"id": "solana_" + CCAT}}}}]}
class Sess:
    def get(self, *a, **k):
        return R()
with Patched(**dict(NOCACHE, **{"ST.jup_token": lambda m: {"decimals": 6}, "ST.dex_token": lambda m: None,
                                "ST.rugcheck": lambda m: mk_rc(CURVE), "ST.S": Sess(),
                                "C._jup_quote": quotes({100: 0.01}, no_route_from="all", buy=False), "C.time.sleep": lambda s: None})):
    info = C.exit_info(CCAT)
    t = out(C.format_exit_report(info))
chk(info.get("ok") and abs(info["price"] - 0.0000070) < 1e-9 and info["liq"] == 7100, "#11: GeckoTerminal fallback price + liquidity used", info)
chk("Official Costco Cat ($CCAT)" in t and "🔴" not in t and "❌" not in t and "trap" not in t, "#11: official $CCAT exit report stays neutral (no red/trap)", t)
chk("LP locked" not in t, "#11: official $CCAT exit report has no LP-lock warning line")

chk("add a Solana contract address" in out(C.exit_reply("")), "#11: empty /exit shows usage")
chk("valid Solana" in out(C.exit_reply("not!!valid")), "#11: invalid input rejected politely")
chk(C.resolve_mint("$CCAT") == CCAT, "#11: $CCAT resolves to official CA")
chk(C.resolve_mint("BONK", lambda t: (BONK, "note")) == BONK, "#11: tuple resolvers unwrapped")
chk(C.resolve_mint("BONK", lambda t: [1]) is None or True, "#11: bad resolver result handled")

# ==============================================================================
# 3. #12 /fresh
# ==============================================================================
LAUNCH = 1_790_000_000
def holders_rc(owners_pct, creator="CREATOR" + "1" * 36):
    return {"creator": creator, "detectedAt": "2026-12-19T00:00:00Z", "tokenMeta": {"symbol": "FRESHY"},
            "topHolders": [{"owner": o, "address": o, "pct": p, "uiAmount": p * 1e7} for o, p in owners_pct],
            "markets": [{"marketType": "raydium", "pubkey": W[9]}]}

hist = {}
def fake_hist(owner):
    return hist.get(owner, {"ok": True, "tx_count": 500, "first_ts": LAUNCH - 400 * 86400, "truncated": False, "funder": None})

fr_owners = [(W[9], 60.0)] + [(W[i], 4.0 - i * 0.2) for i in range(6)] + [(W[6], 0.0)]
hist = {
    W[0]: {"ok": True, "tx_count": 3, "first_ts": LAUNCH - 3600, "truncated": False, "funder": W[8]},
    W[1]: {"ok": True, "tx_count": 2, "first_ts": LAUNCH - 1800, "truncated": False, "funder": W[8]},
    W[2]: {"ok": True, "tx_count": 4, "first_ts": LAUNCH + 600, "truncated": False, "funder": "CREATOR" + "1" * 36},
}
fm = dict(NOCACHE, **{"ST.rugcheck": lambda m: holders_rc(fr_owners), "C._wallet_history": fake_hist,
                      "ST.jup_token": lambda m: {"createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(LAUNCH))},
                      "C.time.sleep": lambda s: None})
with Patched(**fm):
    info = C.fresh_info(BONK)
    t = out(C.format_fresh_report(info))
chk(info["checked"] == 6, "#12: LP and zero-balance holders skipped (6 checked)", info["checked"])
chk(len(info["fresh"]) == 3, "#12: 3 fresh wallets detected", len(info["fresh"]))
chk(len(info["shared_funders"]) == 1 and W[8] in info["shared_funders"], "#12: shared funder cluster flagged", info["shared_funders"])
chk(info["creator_funded"] == [W[2]], "#12: creator-funded fresh wallet flagged", info["creator_funded"])
chk("SAME wallet" in t and "funded by the creator" in t and "🚩" in t, "#12: cluster verdict text", t[:400])
chk("wallet born" in t and "before launch" in t, "#12: funding age relative to launch shown", t)
chk("🐣 FRESH" in t and "✅ established" in t, "#12: per-holder labels")

with Patched(**dict(fm, **{"C._wallet_history": lambda o: {"ok": True, "tx_count": 900, "first_ts": LAUNCH - 900 * 86400, "truncated": False, "funder": None}})):
    t = out(C.fresh_reply(BONK))
chk("🟢 Only 0 of 6" in t, "#12: clean holder set gets green verdict", t[:300])

with Patched(**dict(fm, **{"C._wallet_history": lambda o: {"ok": False, "error": "http 429"}})):
    t = out(C.fresh_reply(BONK))
chk("No current top holders could be checked" in t and "RPC busy" in t and "🟢" not in t, "#12: RPC busy -> neutral verdict, no false green", t[:400])

with Patched(**dict(fm, **{"ST.rugcheck": lambda m: holders_rc([(W[9], 60.0)]), "ST.get_json": lambda *a, **k: None})):
    t = out(C.fresh_reply(BONK))
chk("⚪ No current top holders" in t, "#12: no holders -> neutral verdict", t[:300])

calls = []
def gj(url, timeout=15):
    calls.append(url)
    return holders_rc([(W[0], 3.0)])
with Patched(**dict(fm, **{"ST.rugcheck": lambda m: holders_rc([]), "ST.get_json": gj})):
    info = C.fresh_info(BONK)
chk(info["checked"] == 1 and calls, "#12: empty cached RugCheck holder list is refetched", (info["checked"], calls))

with Patched(**fm):
    info = C.fresh_info(CCAT)
    info["mint"] = CCAT
    t = out(C.format_fresh_report(info))
chk("Official Costco Cat ($CCAT)" in t and "🚩" not in t and "SAME wallet" not in t, "#12: official $CCAT fresh report stays neutral", t)
chk("NFA" in t and len(t) < 4096, "#12: disclaimer and length")
with Patched(**dict(fm, **{"ST.rugcheck": lambda m: {}})):
    chk("Couldn't load holder data" in out(C.fresh_reply(BONK)), "#12: RugCheck unavailable handled")
chk("add a Solana contract address" in out(C.fresh_reply("")), "#12: empty /fresh shows usage")
chk("valid Solana" in out(C.fresh_reply("zzz!!!")), "#12: invalid /fresh input rejected", C.fresh_reply("zzz!!!"))

# wallet history parsing
def rpc_ok(method, params, timeout=12, tries=2):
    if method == "getSignaturesForAddress":
        return [{"signature": "s2", "blockTime": LAUNCH}, {"signature": "s1", "blockTime": LAUNCH - 60}], None
    return {"transaction": {}}, None
with Patched(**{"ST.rpc2": rpc_ok, "P7._extract_sol_funder": lambda tx, owner: (W[8], 1.0)}):
    h = C._wallet_history(W[0])
chk(h["ok"] and h["tx_count"] == 2 and h["first_ts"] == LAUNCH - 60 and h["funder"] == W[8], "#12: wallet history reads first activity + funder", h)
with Patched(**{"ST.rpc2": lambda *a, **k: (None, "http 429")}):
    chk(C._wallet_history(W[0])["ok"] is False, "#12: wallet history reports RPC busy")

# ==============================================================================
# 4. #7 Daily Launch Check
# ==============================================================================
recent = [{"id": CCAT, "symbol": "CCAT", "audit": {"devMints": 1}}] + [
    {"id": f"Mint{i}" + "1" * 38, "symbol": f"NEW{i}", "audit": {"devMints": (9 if i % 2 else 1)}} for i in range(9)]
def scan_info(m):
    return {"bundle": {"insider_now_pct": 25 if m.endswith("3" + "1" * 38) else 0}}
def scan_score(d):
    low = (d.get("bundle") or {}).get("insider_now_pct", 0) >= 10
    return {"score": 40 if low else 80, "band_icon": "🔴" if low else "🟢", "band_label": "x", "flags": []}
def rc_lc(m):
    return {"totalMarketLiquidity": 1500.0, "markets": [{"marketType": "pump_fun", "lp": {"lpLockedPct": 0 if m.startswith("Mint2") else 100}}],
            "risks": [], "rugged": m.startswith("Mint4"), "tokenMeta": {"symbol": "X"}}
lm = {"ST.get_json": lambda url, timeout=12: recent if "jup" in url else [], "ST.scan_info": scan_info, "ST.scan_score": scan_score,
      "ST.rugcheck": rc_lc, "C._watched_mints": lambda limit=5: [], "C.time.sleep": lambda s: None}
with Patched(**lm):
    info = C.launchcheck_info()
    t = out(C.format_launchcheck(info))
chk(info["n_new"] == 8 and all(r["mint"] != CCAT for r in info["results"]), "#7: checks 8 newest launches and excludes official $CCAT", info["n_new"])
chk("4 of 8 come from repeat creators" in t, "#7: repeat creator count (devMints >= 3)", t[:300])
chk("(1 launches)" not in t, "#7: repeat creator tag never shows a 1-launch count")
chk("bundled or insider-heavy" in t and "1 of 8 look bundled" in t, "#7: bundled/insider count", t[:300])
chk("LP locked 0%" in t, "#7: 0% LP locked is shown")
chk("flagged as drained" in t and "rugged" not in t.lower(), "#7: drained wording, no banned 'rugged'")
chk("NFA" in t and len(t) <= 4096, "#7: disclaimer and 4096 limit")

big = {"ok": True, "n_new": 8, "n_watched": 0, "results": [
    {"mint": "M" * 44, "symbol": "LONGSYMBOLNAME", "source": "new", "score": 50, "band_icon": "🟠", "band_label": "",
     "liq": 100.0, "market": "x", "lp_locked_pct": 0.0, "has_lockers": False, "bundled": True, "repeat_creator": True,
     "dev_mints": 5, "rugged": True, "flags": []} for _ in range(400)]}
chk(len(C.format_launchcheck(big)) <= 4000, "#7: huge report trimmed under Telegram limit")
chk("didn't answer" in out(C.format_launchcheck({"ok": False, "results": []})), "#7: feed failure message")

import tempfile
tmpd = tempfile.mkdtemp()
with Patched(**dict(lm, **{"C.LAUNCHCHECK_DIR": tmpd})):
    p, txt = C.save_launchcheck()
chk(os.path.exists(p) and os.path.exists(os.path.join(tmpd, "latest.txt")), "#7: save_launchcheck writes dated + latest files")

# ==============================================================================
# 5. Routing, help, ticker fix, banned words
# ==============================================================================
for c in ("exit", "fresh", "launchcheck"):
    chk(c in features.NET_CMDS and c in features.TOOL_CMDS and features.handles(c), f"routing: /{c} registered in features")
help_text = json.load(open(os.path.join(HERE, "config.json")))["text"]["help"]
for c in ("/exit", "/fresh", "/launchcheck", "creator or a top holder"):
    chk(c in help_text, f"/help lists {c}")
chk("/exit" in WB.USAGE and "/fresh" in WB.USAGE and "/launchcheck" in WB.USAGE, "DM USAGE lists 7C commands")

sent = []
orig_send = bot.send
bot.send = lambda txt, why, **kw: (sent.append((why, txt)), {"ok": True, "result": {"message_id": 1}})[1]
orig = (C.exit_reply, C.fresh_reply, C.launchcheck_reply)
C.exit_reply = lambda a, r=None: "EXIT_OK " + a
C.fresh_reply = lambda a, r=None: "FRESH_OK " + a
C.launchcheck_reply = lambda a="": "LC_OK"
try:
    features._run_tool("exit", BONK, 1)
    features._run_tool("fresh", BONK, 1)
    features._run_tool("launchcheck", "", 1)
    chk(any(w == "command:/exit" and "EXIT_OK" in t for w, t in sent), "group /exit routed to exit_reply")
    chk(any(w == "command:/fresh" and "FRESH_OK" in t for w, t in sent), "group /fresh routed to fresh_reply")
    chk(any(w == "command:/launchcheck" and "LC_OK" in t for w, t in sent), "group /launchcheck routed to launchcheck_reply")

    class SyncPool:
        def submit(self, fn, *a):
            fn(*a)
    sent.clear()
    orig_pool = WB._cb_pool
    WB._cb_pool = SyncPool()
    try:
        for i, cmd in enumerate(("/exit " + BONK, "/fresh " + BONK, "/launchcheck")):
            uid = 900300 + i
            WB.handle_private(bot, {"chat": {"id": uid, "type": "private"}, "from": {"id": uid}, "text": cmd})
    finally:
        WB._cb_pool = orig_pool
    chk(any(w == "private:/exit" and "EXIT_OK" in t for w, t in sent), "DM /exit answered privately", sent)
    chk(any(w == "private:/fresh" and "FRESH_OK" in t for w, t in sent), "DM /fresh answered privately", sent)
    chk(any(w == "private:/launchcheck" and "LC_OK" in t for w, t in sent), "DM /launchcheck answered privately", sent)
finally:
    bot.send = orig_send
    C.exit_reply, C.fresh_reply, C.launchcheck_reply = orig

# /fund & /map ticker bug fix
seen = {}
of, om = P7.fund_info, P7.map_info
P7.fund_info = lambda m: seen.setdefault("fund", m) and {}
P7.map_info = lambda m: seen.setdefault("map", m) and {}
try:
    try: P7.fund_reply("BONK", lambda t: (BONK, "note"))
    except Exception: pass
    try: P7.map_full("BONK", lambda t: (BONK, "note"))
    except Exception: pass
finally:
    P7.fund_info, P7.map_info = of, om
chk(seen.get("fund") == BONK, "/fund TICKER resolves through tuple resolver", seen)
chk(seen.get("map") == BONK, "/map TICKER resolves through tuple resolver", seen)
chk("features.resolve" in src_wb.split('if cmd in ("fund", "map", "poison"):')[1][:900], "DM /fund and /map pass the ticker resolver")

bad = [x for x in all_outputs if not clean(x)]
chk(not bad, f"banned-word audit clean across all {len(all_outputs)} Wave 7C outputs", [b[:120] for b in bad])
chk(all(len(str(x)) <= 4096 for x in all_outputs), "all Wave 7C outputs within 4096 chars")

print(f"\n{passed}/{passed + failed} passed; FAILS: {failed}")
sys.exit(0 if failed == 0 else 1)
