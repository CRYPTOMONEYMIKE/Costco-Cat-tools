#!/usr/bin/env python3
"""Comprehensive test suite for Phase 8 Wave 8B tools:
  1. Costco Cat Impersonation Watch (impersonation_watch.py: CT/blocklist/DNS lookalikes,
     allowlist, seen-domains ledger dedupe, zero-source guard, CLI, admin-only DM /brandwatch)
  2. /early <CA or ticker> (phase8b_tools.py + phase8b_cards.py: RPC + local early_buys,
     Holding/Trimmed/Exited classification, honest "checked N of M" coverage, $CCAT protection,
     zero-checked ok: False not cached, 1200x675 50-dot PNG card, group + DM wiring).

All network/RPC calls are mocked; nothing is posted publicly.
"""
import inspect
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bot
bot.DRY_RUN = True
import features
features.SYNC = True
import safety_tools as ST
import watch_bot as WB
import impersonation_watch as IW
import phase8b_tools as P8B
import phase8b_cards as C8B

BANNED = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")

passed = failed = 0


def chk(cond, label, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS {label}")
    else:
        failed += 1
        print(f"FAIL {label} :: {detail}")


MINT_A = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
CCAT = P8B.CCAT_MINT

# ------------------------------------------------------------------------------
# 1. Wiring, CMD_SHAPE, help, redirect, watch_bot USAGE
# ------------------------------------------------------------------------------
chk(bool(bot.CMD_SHAPE.match(f"/early {MINT_A}")), "CMD_SHAPE matches /early <CA>")
chk(bool(bot.CMD_SHAPE.match("/early $CCAT")), "CMD_SHAPE matches /early $CCAT")
chk("early" in features.NET_CMDS and "early" in features.TOOL_CMDS, "features has early command")
chk("brandwatch" not in features.NET_CMDS and "impersonation" not in features.NET_CMDS, "brandwatch is NOT a public group command")
chk("/early" in WB.USAGE, "watch_bot.USAGE lists /early")

with open(os.path.join(HERE, "config.json"), encoding="utf-8") as fh:
    cfg = json.load(fh)
chk("/early" in cfg["text"]["help"] and "/early" in cfg["text"]["scan_redirect"], "config.json help & scan_redirect include /early")


# ------------------------------------------------------------------------------
# 2. Impersonation Watch (T1-B)
# ------------------------------------------------------------------------------
chk(IW.is_official_domain("costcocat.com") and IW.is_official_domain("www.costcocat.com") and IW.is_official_domain("pay.costcocat.com") and IW.is_official_domain("sub.costcocat.com"), "official costcocat.com domains allowed")
chk(not IW.is_official_domain("costc0cat.com"), "lookalike costc0cat.com is not official")

for bad_dom in ["costc0cat.com", "costcocat-claim.xyz", "airdrop-costcocat.io", "costcopussycat-sol.com", "ccat-airdrop.app", "costcocatt.com"]:
    susp, risk, reason = IW.score_lookalike(bad_dom)
    chk(susp and risk in ("HIGH", "MEDIUM"), f"score_lookalike flags {bad_dom}", f"{susp}/{risk}/{reason}")

for ok_dom in ["costcocat.com", "www.costcocat.com", "example.com", "solana.com", "costco.com"]:
    susp, _, _ = IW.score_lookalike(ok_dom)
    chk(not susp, f"score_lookalike ignores {ok_dom}")

with tempfile.TemporaryDirectory() as tdir:
    idb = os.path.join(tdir, "imp.db")
    iphish = os.path.join(tdir, "phish.json")
    with open(iphish, "w", encoding="utf-8") as fh:
        json.dump({"domains": ["costcocat-claim.xyz", "unrelated-evil.com"]}, fh)

    def mock_crt(pat):
        if "costcocat" in pat:
            return [{"name_value": "costcocat.com\ncostcocat-airdrop.io", "not_before": "2026-12-19T10:00:00"}], True
        return [], True

    def mock_dns(dom):
        return dom == "costc0cat.xyz"

    r1 = IW.run_impersonation_check(
        db_path=idb,
        crtsh_fetcher=mock_crt,
        phish_path=iphish,
        dns_checker=mock_dns,
        dns_candidates=["costc0cat.xyz", "costcocat-sol.top"],
        now_ts=1797728400.0,
    )
    new_doms = {x["domain"] for x in r1["new_findings"]}
    chk(r1["ok"] and r1["new_count"] == 3 and new_doms == {"costcocat-airdrop.io", "costcocat-claim.xyz", "costc0cat.xyz"}, "run 1 finds all 3 new lookalikes across crt.sh + phish + dns", str(new_doms))
    chk("costcocat.com" not in new_doms, "official costcocat.com excluded from findings")

    # Run 2: same data -> 0 NEW findings (ledger deduplication!)
    r2 = IW.run_impersonation_check(
        db_path=idb,
        crtsh_fetcher=mock_crt,
        phish_path=iphish,
        dns_checker=mock_dns,
        dns_candidates=["costc0cat.xyz", "costcocat-sol.top"],
        now_ts=1797732000.0,
    )
    chk(r2["ok"] and r2["new_count"] == 0 and r2["total_seen"] == 3, "run 2 dedupes already-seen domains")

    fs = IW.first_seen_domain("costcocat-airdrop.io", db_path=idb)
    chk(fs is not None and fs["source"] == "crt.sh", "first_seen_domain returns ledger row")

    # Custom allowlist entry suppresses domain
    IW.add_allowlist("costcocat-partner.io", note="partner", db_path=idb)
    al = IW.load_allowlist(idb)
    chk(not IW.score_lookalike("costcocat-partner.io", allowlist=al)[0], "custom allowlist suppresses domain")

    # Format report checks
    rep1 = IW.format_impersonation_report(r1)
    chk("🔴" in rep1 and "costcocat-claim.xyz" in rep1 and "PT" in r1["checked_at"], "impersonation report shows new findings + PT stamp")
    chk(not BANNED.search(rep1), "impersonation report has zero banned words", rep1)

    # Zero sources succeeded -> ok: False, never green
    r_fail = IW.run_impersonation_check(
        db_path=idb,
        crtsh_fetcher=lambda pat: ([], False),
        phish_path=os.path.join(tdir, "missing.json"),
        dns_candidates=[],
    )
    rep_fail = IW.format_impersonation_report(r_fail)
    chk(r_fail["ok"] is False and "🟢" not in rep_fail and "🟡" in rep_fail, "impersonation 0 sources -> ok: False & never green")

    # CLI list test
    p_ls = subprocess.run([sys.executable, os.path.join(HERE, "impersonation_watch.py"), "list", "--db", idb], capture_output=True, text=True, timeout=20)
    chk(p_ls.returncode == 0 and "costcocat-airdrop.io" in p_ls.stdout, "CLI impersonation_watch.py list exits 0")


# ------------------------------------------------------------------------------
# 3. /early <CA or ticker> (T2-B / T3-D)
# ------------------------------------------------------------------------------
orig_dex = P8B._fetch_dex_solana
orig_rc = ST.rugcheck
orig_local_eb = P8B._lookup_local_early_buys
orig_rpc_eb = P8B._discover_rpc_early_buyers

def _clear_early_cache(mint):
    if os.path.exists(ST.CACHE_PATH):
        try:
            with open(ST.CACHE_PATH, encoding="utf-8") as fh:
                c = json.load(fh)
            c.pop(f"early:{mint}", None)
            with open(ST.CACHE_PATH, "w", encoding="utf-8") as fh:
                json.dump(c, fh)
        except Exception:
            pass

try:
    P8B._fetch_dex_solana = lambda m: {"baseToken": {"symbol": "EARL", "name": "RugPull Scam Launch"}, "marketCap": 120000, "liquidity": {"usd": 22000}}
    ST.rugcheck = lambda m: {"creator": "Creator111111111111111111111111111111111111", "knownAccounts": {}, "markets": []}

    # Make 20 synthetic buyers
    buyers_20 = [{"wallet": f"Buyer{i:02d}" + "1" * 37, "bought_raw": 1000, "src": "rpc"} for i in range(20)]
    P8B._lookup_local_early_buys = lambda m, state_db_path=None, limit=60: []
    P8B._discover_rpc_early_buyers = lambda m, ex, dl: (buyers_20, True, None)

    # 3a. Most exited (16 exited, 2 trimmed, 2 holding -> 80% exited)
    def bal_most_exited(owner, m, dl):
        idx = int(owner[5:7])
        if idx < 2: return 1000     # holding
        if idx < 4: return 400      # trimmed
        return 0                    # exited

    info_ex = P8B._early_info_uncached(MINT_A, balance_fn=bal_most_exited)
    txt_ex = P8B.format_early_report(info_ex)
    chk(info_ex["ok"] and info_ex["verdict_level"] == "exited" and info_ex["exited_pct"] == 80.0, "/early most-exited verdict accurate")
    chk("checked 20 of 20" in txt_ex and "Plain English:" in txt_ex and "Technical Details" in txt_ex, "/early coverage + layout")
    chk(not BANNED.search(txt_ex), "/early report has zero banned words", txt_ex)
    chk("PT" in info_ex["checked_at"], "/early timestamp is PT")

    # 3b. Mixed (10 exited, 4 trimmed, 6 holding -> 50% exited)
    def bal_mixed(owner, m, dl):
        idx = int(owner[5:7])
        if idx < 6: return 950
        if idx < 10: return 300
        return 0
    info_mx = P8B._early_info_uncached(MINT_A, balance_fn=bal_mixed)
    chk(info_mx["verdict_level"] == "mixed", "/early mixed verdict")

    # 3c. Mostly holding (3 exited, 2 trimmed, 15 holding -> 15% exited)
    def bal_holding(owner, m, dl):
        idx = int(owner[5:7])
        if idx < 15: return 1000
        if idx < 17: return 500
        return 0
    info_hd = P8B._early_info_uncached(MINT_A, balance_fn=bal_holding)
    txt_hd = P8B.format_early_report(info_hd)
    chk(info_hd["verdict_level"] == "holding" and "🟢" in txt_hd, "/early mostly-holding verdict is green")

    # 3d. Small sample (only 3 checked of 20 -> NEVER green, SMALL SAMPLE)
    def bal_small(owner, m, dl):
        idx = int(owner[5:7])
        return 1000 if idx < 3 else None
    info_sm = P8B._early_info_uncached(MINT_A, balance_fn=bal_small)
    txt_sm = P8B.format_early_report(info_sm)
    chk(info_sm["verdict_level"] == "partial" and "checked 3 of 20" in txt_sm and "🟢 Verdict" not in txt_sm, "/early small sample reports partial coverage and avoids green")

    # 3e. Zero checked -> ok: False, NOT cached in ST.cached, never green
    fail_mint = "11111111111111111111111111111112"
    _clear_early_cache(fail_mint)
    orig_unc = P8B._early_info_uncached
    P8B._early_info_uncached = lambda m, state_db_path=None, balance_fn=None: orig_unc(m, state_db_path=state_db_path, balance_fn=lambda o, mm, dl: None)
    try:
        info_fail = P8B.early_info(fail_mint)
    finally:
        P8B._early_info_uncached = orig_unc
    txt_fail = P8B.format_early_report(info_fail)
    chk(info_fail.get("ok") is False and "🟢" not in txt_fail, "/early 0 checked -> ok: False & never green")
    with open(ST.CACHE_PATH, encoding="utf-8") as fh:
        cache_now = json.load(fh)
    chk(f"early:{fail_mint}" not in cache_now, "/early failed result NOT cached in ST.cached")

    # 3f. Official $CCAT protection
    info_cc = P8B._early_info_uncached(CCAT, balance_fn=bal_most_exited)
    chk(info_cc["verdict_level"] == "official" and info_cc["verdict_label"] == "OFFICIAL $CCAT", "/early protects official $CCAT")

    # 3g. Local state.db early_buys real SQLite lookup
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        tmp_eb = tf.name
    try:
        con = sqlite3.connect(tmp_eb)
        con.execute("CREATE TABLE early_buys (wallet TEXT, pool TEXT, mint TEXT, tx TEXT, delay_s REAL, usd REAL, ts REAL)")
        con.execute("INSERT INTO early_buys VALUES (?, 'P1', ?, 'tx1', 1.2, 50.0, 1797000001)", (MINT_A, CCAT))
        con.commit()
        con.close()
        got = orig_local_eb(CCAT, state_db_path=tmp_eb)
        chk(len(got) == 1 and got[0]["wallet"] == MINT_A, "local state.db early_buys lookup works")
    finally:
        if os.path.exists(tmp_eb): os.remove(tmp_eb)

    # 3h. 1200x675 Early Buyers dot PNG card render
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
        epng = tf.name
    try:
        C8B.render_early_card(info_ex, epng)
        im = Image.open(epng)
        chk(im.size == (1200, 675) and os.path.getsize(epng) > 10000, "render_early_card outputs valid 1200x675 PNG")
    finally:
        if os.path.exists(epng): os.remove(epng)

finally:
    P8B._fetch_dex_solana = orig_dex
    ST.rugcheck = orig_rc
    P8B._lookup_local_early_buys = orig_local_eb
    P8B._discover_rpc_early_buyers = orig_rpc_eb


# ------------------------------------------------------------------------------
# 4. Private DM integration (/early + admin-only /brandwatch)
# ------------------------------------------------------------------------------
dm_sent = []
dm_photos = []


class DummyBot:
    DRY_RUN = True

    def admin_ids(self):
        return {1001}

    def send(self, text, why="", **kw):
        dm_sent.append((why, text))
        return {"ok": True, "result": {"message_id": 60}}

    def send_photos(self, paths, why="", caption="", **kw):
        dm_photos.append((why, caption, [os.path.exists(p) for p in paths]))
        return {"ok": True, "result": {"message_id": 61}}

    def log(self, *a, **kw):
        pass

    def redact(self, s):
        return str(s)


orig_rate_ok = WB._rate_ok
orig_st_early = ST.early_full
orig_st_bw = ST.brandwatch_reply
WB._rate_ok = lambda uid, sec=5: True
try:
    long_txt = "👀 Early Buyers · $LONG\n" + ("Early buyer detail line. " * 50)
    ST.early_full = lambda arg, res=None: (long_txt, {
        "ok": True, "ca": MINT_A, "chain": "solana", "symbol": "LONG", "name": "Long",
        "discovered_count": 20, "checked_count": 20, "holding_count": 4, "trimmed_count": 2, "exited_count": 14,
        "holding_pct": 20.0, "trimmed_pct": 10.0, "exited_pct": 70.0, "median_remaining_pct": 0.0,
        "dots": ["holding"] * 4 + ["trimmed"] * 2 + ["exited"] * 14,
        "mc_usd": 50000, "liq_usd": 10000, "verdict_level": "exited", "verdict_label": "MOST EARLY BUYERS EXITED",
        "plain": "Most early buyers left.", "checked_at": "Dec 19, 2026 · 7:05 PM PT",
    })
    ST.brandwatch_reply = lambda db_path=None: "🛡️ Costco Cat Impersonation Watch (Private Admin Review)\n🟢 Status: No new lookalikes"

    dbot = DummyBot()
    # Non-admin denied /brandwatch
    ok_d = WB.handle_private(dbot, {"chat": {"id": 9999, "type": "private"}, "from": {"id": 9999}, "text": "/brandwatch"})
    chk(ok_d and any("admin-only" in t for _, t in dm_sent), "DM /brandwatch denies non-admin")

    # Admin allowed /brandwatch
    dm_sent.clear()
    ok_a = WB.handle_private(dbot, {"chat": {"id": 1001, "type": "private"}, "from": {"id": 1001}, "text": "/brandwatch"})
    chk(ok_a and any("Impersonation Watch" in t for _, t in dm_sent), "DM /brandwatch works for admin")

    # DM /early (>1024 chars -> card with <=1024 caption + follow-up text)
    dm_sent.clear(); dm_photos.clear()
    ok_e = WB.handle_private(dbot, {"chat": {"id": 9999, "type": "private"}, "from": {"id": 9999}, "text": f"/early {MINT_A}"})
    chk(ok_e and len(dm_photos) == 1 and len(dm_photos[0][1]) <= 1024 and len(dm_sent) == 1, "DM /early sends PNG card (<=1024 caption) + follow-up text")

    wb_src = inspect.getsource(WB.handle_private)
    chk("safety_tools.early_full(rest, features.resolve)" in wb_src, "watch_bot passes features.resolve to /early")
finally:
    WB._rate_ok = orig_rate_ok
    ST.early_full = orig_st_early
    ST.brandwatch_reply = orig_st_bw


print(f"\nSUMMARY: {passed}/{passed + failed} passed, FAILS: {failed}")
sys.exit(0 if failed == 0 else 1)
