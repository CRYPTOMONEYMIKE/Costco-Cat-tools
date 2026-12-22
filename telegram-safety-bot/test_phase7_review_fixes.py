#!/usr/bin/env python3
"""Regression tests for Kepler #2's Wave 7A+7B review fixes (Dec 19 2026), applied to Phase 7 incl. Wave 7C.

 1. CMD_SHAPE includes every Phase 7 command (fund/map/poison/caller/exit/fresh/launchcheck) + link
 2. /poison maps SPL token-account (ATA) destinations to owners and normalizes raw amounts by decimals
 3. ST.cached skips failed results (ok: False) for fund/map/poison/exit/fresh
 4. Local phishing blocklist: trailing dots + multi-level subdomains
 5. /fund and /poison never say green when nothing was checked
 6. /caller quiet-hours race, local_info init, long caption follow-up
 7. /poison cached + failed transactions skipped
 9. DM /fund /map /exit /fresh pass the ticker resolver
10. Paper sell card uses structured trade data
11. Timestamps use America/Los_Angeles
12. Launch Check ignores the shared launchpad vault BwWK...de6s for bundled flags
Network is mocked; nothing is posted.
"""
import inspect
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
import phase7_cards as PC
import caller_lookup as CL

passed = failed = 0
outputs = []


def chk(cond, label, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS {label}")
    else:
        failed += 1
        print(f"FAIL {label} :: {detail}")


CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
BW = "BwWK17cbHxwWBKZkUYvzxLcNQ1YVyaFezduWbtm2de6s"

# 1 CMD_SHAPE
for cmd in ("fund", "map", "poison", "caller", "exit", "fresh", "launchcheck", "link", "scan", "check"):
    line = f"/{cmd} {BONK}" if cmd != "launchcheck" else "/launchcheck"
    chk(bool(bot.CMD_SHAPE.match(line)), f"1: CMD_SHAPE exempts {line}")
chk(not bot.CMD_SHAPE.match(f"buy now {BONK} moon"), "1: plain shill text is still not command-shaped")

# 3 cache skip
calls = {"n": 0}
def flaky():
    calls["n"] += 1
    return {"ok": False, "error": "http 429"} if calls["n"] == 1 else {"ok": True, "v": 1}
k = "regress_fail_%d" % int(time.time() * 1000)
r1 = ST.cached(k, flaky)
r2 = ST.cached(k, flaky)
chk(r1.get("ok") is False and r2.get("ok") is True and calls["n"] == 2, "3: failed (ok: False) result is not cached; next call retries", (r1, r2, calls))
r3 = ST.cached(k, flaky)
chk(r3.get("ok") is True and calls["n"] == 2, "3: successful result is still cached")
for fn_name, src_mod in (("fund_info", P7), ("map_info", P7), ("poison_info", P7)):
    chk("ST.cached(" in inspect.getsource(getattr(src_mod, fn_name)), f"3/7: {fn_name} goes through ST.cached")

# 4 phishing suffixes
ps = ST._get_phish_set()
sample = next((d for d in ps if d.count(".") == 1 and len(d) > 8), None)
chk(bool(sample), "4: local phishing set loaded", len(ps))
if sample:
    chk(ST.check_local_phish(sample, sample), "4: exact listed domain matches", sample)
    chk(ST.check_local_phish(sample + ".", sample + "."), "4: trailing dot cannot bypass blocklist", sample)
    chk(ST.check_local_phish("login.secure." + sample, sample), "4: multi-level subdomain of listed domain matches", sample)
    chk(ST.check_local_phish("a.b.c." + sample + ".", sample), "4: deep subdomain + trailing dot matches", sample)
    chk(not ST.check_local_phish("costcocat.com", "costcocat.com"), "4: official costcocat.com not flagged")
    lc = ST.link_checks("https://" + sample + "./path")
    chk(lc and not lc["host"].endswith("."), "4: link_checks strips trailing dot from host", lc and lc.get("host"))
chk(not ST.check_local_phish("", ""), "4: empty host safe")

# 2 ATA mapping
WAL = "WALLET" + "1" * 38
ATA_W = "ATAWALLET" + "2" * 35
ATA_S = "ATASEND" + "3" * 37
POIS = "POISON" + "4" * 38
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
tx = {
    "transaction": {"message": {"accountKeys": [{"pubkey": POIS}, {"pubkey": ATA_S}, {"pubkey": ATA_W}, {"pubkey": WAL}],
                                "instructions": [{"parsed": {"type": "transfer", "info": {"source": ATA_S, "destination": ATA_W,
                                                                                          "authority": POIS, "amount": "10"}},
                                                  "program": "spl-token"}]}},
    "meta": {"preTokenBalances": [{"accountIndex": 1, "owner": POIS, "mint": USDC, "uiTokenAmount": {"decimals": 6}},
                                  {"accountIndex": 2, "owner": WAL, "mint": USDC, "uiTokenAmount": {"decimals": 6}}],
             "postTokenBalances": []},
}
trs = P7._extract_tx_transfers(tx, WAL)
chk(len(trs) == 1 and trs[0]["direction"] == "in" and trs[0]["counterparty"] == POIS,
    "2: SPL transfer into the wallet's ATA is attributed to the wallet (owner mapping)", trs)
chk(trs and abs(trs[0]["amount"] - 0.00001) < 1e-12 and trs[0]["is_dust"], "2: raw amount 10 with 6 decimals -> 0.00001 dust", trs)

tx2 = json.loads(json.dumps(tx))
tx2["transaction"]["message"]["instructions"][0]["parsed"]["info"] = {
    "source": ATA_W, "destination": ATA_S, "authority": WAL, "tokenAmount": {"amount": "2500000", "decimals": 6}}
trs2 = P7._extract_tx_transfers(tx2, WAL)
chk(len(trs2) == 1 and trs2[0]["direction"] == "out" and trs2[0]["counterparty"] == POIS and abs(trs2[0]["amount"] - 2.5) < 1e-9,
    "2: outgoing SPL transfer from wallet ATA -> destination owner, tokenAmount.amount normalized", trs2)

tx3 = json.loads(json.dumps(tx))
tx3["transaction"]["message"]["instructions"][0]["parsed"]["info"] = {
    "source": ATA_S, "destination": ATA_W, "authority": POIS, "tokenAmount": {"uiAmount": 5.0, "decimals": 6}}
trs3 = P7._extract_tx_transfers(tx3, WAL)
chk(trs3 and trs3[0]["amount"] == 5.0 and not trs3[0]["is_dust"], "2: uiAmount still used when present", trs3)

# 7 failed tx skipped
seen_sigs = []
def rpc_poison(method, params, timeout=10, deadline=None, tries=2):
    if method == "getAccountInfo":
        return {"value": None}, None
    if method == "getSignaturesForAddress":
        bad = [{"signature": f"bad{i}", "err": {"InstructionError": [0, "x"]}} for i in range(12)]
        good = [{"signature": f"good{i}", "err": None} for i in range(3)]
        return bad + good, None
    if method == "getTransaction":
        seen_sigs.append(params[0])
        return {"transaction": {"message": {"accountKeys": [], "instructions": []}}, "meta": {}}, None
    return None, "unexpected"
orig_rpc2, orig_cached = ST.rpc2, ST.cached
ST.rpc2 = rpc_poison
ST.cached = lambda k, f: f()
try:
    info = P7.poison_info(BONK)
finally:
    ST.rpc2, ST.cached = orig_rpc2, orig_cached
chk(seen_sigs == ["good0", "good1", "good2"] and info.get("txs_inspected") == 3, "7: failed transactions skipped before taking latest 12", (seen_sigs, info))

# 5 verdict downgrades
fund_base = {"ok": True, "mint": BONK, "symbol": "Bonk", "creator": "CREATOR", "funder": "FUNDER", "funder_sol": 1.0,
             "funded_at": 1797000000, "shared_funder_buyers": [], "creator_funded_buyers": [], "checked_buyers": 0}
t = P7.format_fund_report(dict(fund_base)); outputs.append(t)
chk("🟡" in t and "🟢" not in t, "5: /fund with 0 checked holders is yellow, not green", t[:300])
t = P7.format_fund_report(dict(fund_base, checked_buyers=5)); outputs.append(t)
chk("🟢" in t, "5: /fund with checked holders and no shared funder stays green", t[:300])
pz = {"ok": True, "wallet": BONK, "sigs_found": 8, "txs_inspected": 0, "dust_count": 0, "suspicious": [], "rpc_limited": True}
t = P7.format_poison_report(pz); outputs.append(t)
chk("🟡" in t and "🟢" not in t, "5: /poison with sigs but 0 inspected is yellow, not green", t[:300])
t = P7.format_poison_report(dict(pz, sigs_found=0, rpc_limited=False)); outputs.append(t)
chk("🟢" not in t, "5: /poison with no history is not green", t[:300])
t = P7.format_poison_report(dict(pz, txs_inspected=6, rpc_limited=False)); outputs.append(t)
chk("🟢" in t, "5: /poison with inspected clean history stays green", t[:300])

# 6 caller_lookup source checks
src = inspect.getsource(CL)
chk("quiet = in_quiet()" in src and "local_info = None\n" in src, "6: quiet captured once and local_info initialized")
chk("command:/caller:queued:continued" in src and "ack[1024:]" in src, "6: long ack sends follow-up instead of truncating")
seg = src[src.index("quiet = in_quiet()"):src.index('log(ev="queued", handle=h, uid=uid, tier=tier)')]
chk("in_quiet()" not in seg.replace("quiet = in_quiet()", ""), "6: no second in_quiet() call inside the ack block")

# 9 DM resolvers
wb = open(os.path.join(HERE, "watch_bot.py")).read()
for call in ("safety_tools.exit_reply(rest, features.resolve)", "safety_tools.fresh_reply(rest, features.resolve)",
             "safety_tools.fund_reply(rest, features.resolve)", "safety_tools.map_full(rest, features.resolve)"):
    chk(call in wb, f"9: DM passes ticker resolver: {call}")
chk(C.resolve_mint("BONK", features.resolve) == features.resolve("BONK")[0] and ST.valid_pubkey(C.resolve_mint("BONK", features.resolve)), "9: 7C resolver unwraps ticker tuple", C.resolve_mint("BONK", features.resolve))

# 10 paper sell structured
src_ps = inspect.getsource(features.paper_sell_full)
chk("re.match" not in src_ps and "detail" in src_ps, "10: paper_sell_full no longer regex-parses the sell text")
chk("detail" in inspect.signature(features.paper_sell).parameters, "10: paper_sell accepts detail dict")

# 11 timezones
os.environ["TZ"] = "UTC"
time.tzset()
try:
    a = P7._fmt_ts(1797000000)
    b = C._pt(1797000000)
    from datetime import datetime
    from zoneinfo import ZoneInfo
    exp = datetime.fromtimestamp(1797000000, ZoneInfo("America/Los_Angeles"))
    chk(exp.strftime("%-I:%M %p") in a and exp.strftime("%-I:%M %p") in b, "11: timestamps render Pacific time even when box TZ is UTC", (a, b))
    chk("localtime" not in inspect.getsource(PC._pt_stamp), "11: card stamp no longer uses time.localtime")
finally:
    os.environ.pop("TZ", None)
    time.tzset()

# 12 launch check infra vault
chk(BW in C.INFRA_HOLDERS and BW in C._pool_like({}), "12: BwWK vault treated as pool-like")
rc_launch = {"creator": "CREATOR", "topHolders": [
    {"owner": "PUMPCURVE", "address": "PUMPCURVE", "pct": 50.0},
    {"owner": BW, "address": "BWATA", "pct": 49.5},
    {"owner": "REALHOLDER", "address": "RH", "pct": 0.4}],
    "markets": [{"marketType": "pump_fun", "pubkey": "PUMPCURVE"}], "knownAccounts": {"PUMPCURVE": {"name": "Pump Fun", "type": "AMM"}},
    "risks": [], "totalMarketLiquidity": 100}
mint = "MintX" + "1" * 39
saved = (ST.get_json, ST.scan_info, ST.scan_score, ST.rugcheck, C._watched_mints, C.time.sleep)
ST.get_json = lambda url, timeout=12: [{"id": mint, "symbol": "LX", "audit": {"devMints": 1}}] if "jup" in url else []
ST.scan_info = lambda m: {"bundle": {"insider_now_pct": 0, "biggest": {"owner": BW, "pct": 49.5}}}
ST.scan_score = lambda d: {"score": 80, "band_icon": "🟢", "band_label": "", "flags": []}
ST.rugcheck = lambda m: rc_launch
C._watched_mints = lambda limit=5: []
C.time.sleep = lambda s: None
try:
    info = C.launchcheck_info()
    chk(info["results"] and info["results"][0]["bundled"] is False, "12: launch where BwWK holds ~50% is not flagged bundled", info["results"])
    rc_launch["topHolders"].append({"owner": "BUNDLER", "address": "B1", "pct": 25.0})
    info = C.launchcheck_info()
    chk(info["results"] and info["results"][0]["bundled"] is True, "12: real 25% non-pool holder is still flagged bundled", info["results"])
finally:
    ST.get_json, ST.scan_info, ST.scan_score, ST.rugcheck, C._watched_mints, C.time.sleep = saved

tw = C._tracked_wallets(dict(rc_launch, creatorBalance=0, token={"supply": "1000000000", "decimals": 6}))
chk(BW not in tw, "12: dev-sell tracking skips the BwWK vault", tw)

bad = [o for o in outputs if ST.BANNED.search(str(o).replace("RugCheck", ""))]
chk(not bad, "banned-word audit clean on changed reports", bad)

print(f"\n{passed}/{passed + failed} passed; FAILS: {failed}")
sys.exit(0 if failed == 0 else 1)
