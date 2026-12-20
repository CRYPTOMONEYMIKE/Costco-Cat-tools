#!/usr/bin/env python3
"""Comprehensive test suite for Phase 8 Wave 8A tools:
  1. /hype <CA or ticker> + 1200x675 "Is this hype paid?" PNG card
  2. /socials <CA or ticker> (X account age vs launch, RDAP, HTTPS, 493k blocklist, bare /socials compat)
  3. Safety Track Record (track_record.py SQLite logger, /scan auto-logging, 24h/7d evaluator,
     historical backtest, /trackrecord + 1200x675 Weekly PNG card, CLI evaluate/summary)
  4. Group (bot.py + features.py) & Private DM (watch_bot.py) wiring, CMD_SHAPE, help, captions, banned words.

All network calls are mocked; nothing is posted publicly.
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
import phase8a_tools as P8
import phase8a_cards as C8
import track_record as TR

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


# ------------------------------------------------------------------------------
# 1. CMD_SHAPE, config.json help/redirect, watch_bot USAGE, bare /socials compat
# ------------------------------------------------------------------------------
MINT_A = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
MINT_B = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
CCAT = P8.CCAT_MINT

for cmd_str in [
    f"/hype {MINT_A}",
    "/hype $CCAT",
    f"/socials {MINT_A}",
    "/socials $BONK",
    "/trackrecord",
    "/trackrecord 30d",
]:
    chk(bool(bot.CMD_SHAPE.match(cmd_str)), f"CMD_SHAPE matches {cmd_str}")

chk({"hype", "socials", "trackrecord"}.issubset(features.NET_CMDS), "features.NET_CMDS has Wave 8A cmds")
chk({"hype", "socials", "trackrecord"}.issubset(features.TOOL_CMDS), "features.TOOL_CMDS has Wave 8A cmds")
chk("/hype" in WB.USAGE and "/socials" in WB.USAGE and "/trackrecord" in WB.USAGE, "watch_bot.USAGE lists Wave 8A cmds")

with open(os.path.join(HERE, "config.json"), encoding="utf-8") as fh:
    cfg = json.load(fh)
help_txt = cfg["text"]["help"]
redir_txt = cfg["text"]["scan_redirect"]
chk("/hype" in help_txt and "/socials <CA>" in help_txt and "/trackrecord" in help_txt, "config.json help updated")
chk("/hype" in redir_txt and "/socials" in redir_txt and "/trackrecord" in redir_txt, "config.json scan_redirect updated")

# Bare /socials (no arg) must still serve official Costco Cat links via CMDS["socials"]
orig_bot_send = bot.send
sent_bot = []
bot.send = lambda text, why="", **kw: (sent_bot.append((why, text)), {"ok": True, "result": {"message_id": 1}})[1]
orig_feat_handle = features.handle
feat_calls = []
features.handle = lambda cmd, rest, msg: feat_calls.append((cmd, rest))
try:
    st_state = {"cooldowns": {}}
    msg_bare = {"message_id": 10, "chat": {"id": bot.CHAT_ID}, "from": {"id": 999, "first_name": "Tester"}, "text": "/socials"}
    bot.handle_command(st_state, msg_bare)
    chk(len(feat_calls) == 0 and any(w == "command:/socials" for w, _ in sent_bot), "bare /socials still sends official links")
    sent_bot.clear()
    msg_arg = {"message_id": 11, "chat": {"id": bot.CHAT_ID}, "from": {"id": 999, "first_name": "Tester"}, "text": f"/socials {MINT_A}"}
    bot.handle_command(st_state, msg_arg)
    chk(len(feat_calls) == 1 and feat_calls[0][0] == "socials" and MINT_A in feat_calls[0][1], "/socials <CA> routes to features.handle")
finally:
    bot.send = orig_bot_send
    features.handle = orig_feat_handle


# ------------------------------------------------------------------------------
# 2. /hype — Paid Push, Mixed, Organic, Official $CCAT, Error (not cached), Local DB, Card
# ------------------------------------------------------------------------------
orig_fetch_pairs = P8._fetch_dex_pairs
orig_fetch_orders = P8._fetch_dex_orders
orig_fetch_boosts = P8._fetch_dex_boosts_lists
orig_fetch_jup = P8._fetch_jup_v2
orig_local_org = P8._lookup_local_organic_share


def _clear_cache_keys(prefix):
    if os.path.exists(ST.CACHE_PATH):
        try:
            with open(ST.CACHE_PATH, encoding="utf-8") as fh:
                c = json.load(fh)
            c = {k: v for k, v in c.items() if not k.startswith(prefix)}
            with open(ST.CACHE_PATH, "w", encoding="utf-8") as fh:
                json.dump(c, fh)
        except Exception:
            pass


_clear_cache_keys("hype:")
_clear_cache_keys("socials:")

fail_mint = "11111111111111111111111111111112"

try:
    P8._fetch_dex_pairs = lambda a, c="solana": ({
        "chainId": "solana",
        "baseToken": {"symbol": "PUMPX", "name": "RugPull Scam Coin"},
        "txns": {"h24": {"buys": 300, "sells": 290}},
        "volume": {"h24": 120000},
        "liquidity": {"usd": 15000},
        "marketCap": 85000,
        "boosts": {"active": 500},
    }, "solana", True)
    P8._fetch_dex_orders = lambda ch, a: ({"orders": [{"type": "tokenProfile", "status": "approved"}, {"type": "tokenAd", "status": "approved"}], "boosts": [{"amount": 500}]}, True)
    P8._fetch_dex_boosts_lists = lambda: {"ok": True, "map": {f"solana:{MINT_A.lower()}": {"total_amount": 500, "list": "top"}}}
    P8._fetch_jup_v2 = lambda m: ({"id": m, "symbol": "PUMPX", "organicScore": 24.5, "organicScoreLabel": "low", "holderCount": 210}, True)
    P8._lookup_local_organic_share = lambda m, state_db_path=None: {"organic_share": 0.38, "buys": 50, "sells": 40, "total_usd": 10000, "bot_usd": 6200, "ts": time.time()}

    info_paid = P8._hype_info_uncached(MINT_A)
    txt_paid = P8.format_hype_report(info_paid)
    chk(info_paid["ok"] and info_paid["verdict_level"] == "paid_push", "/hype paid_push verdict")
    chk("PAID PUSH" in txt_paid and "24.5/100" in txt_paid and "500 boost points" in txt_paid, "/hype paid_push report fields")
    chk("Plain English:" in txt_paid and "Technical Details" in txt_paid and "Not financial advice" in txt_paid, "/hype layout + NFA")
    chk(not BANNED.search(txt_paid), "/hype paid_push has zero banned words", txt_paid)
    chk("PT" in info_paid["checked_at"], "/hype timestamp is PT")

    P8._fetch_dex_orders = lambda ch, a: ({"orders": [{"type": "tokenProfile", "status": "approved"}], "boosts": []}, True)
    P8._fetch_dex_pairs = lambda a, c="solana": ({
        "chainId": "solana", "baseToken": {"symbol": "MIX", "name": "Mixed Coin"},
        "txns": {"h24": {"buys": 500, "sells": 300}}, "volume": {"h24": 300000},
        "liquidity": {"usd": 80000}, "marketCap": 500000,
    }, "solana", True)
    P8._fetch_dex_boosts_lists = lambda: {"ok": True, "map": {}}
    P8._fetch_jup_v2 = lambda m: ({"id": m, "symbol": "MIX", "organicScore": 72.0, "organicScoreLabel": "high"}, True)
    P8._lookup_local_organic_share = lambda m, state_db_path=None: None
    info_mix = P8._hype_info_uncached(MINT_A)
    chk(info_mix["verdict_level"] == "mixed", "/hype mixed verdict")

    P8._fetch_dex_orders = lambda ch, a: ({"orders": [], "boosts": []}, True)
    info_org = P8._hype_info_uncached(MINT_B)
    txt_org = P8.format_hype_report(info_org)
    chk(info_org["verdict_level"] == "organic" and "🟢" in txt_org, "/hype mostly organic verdict")
    chk(not BANNED.search(txt_org), "/hype organic zero banned words")

    P8._fetch_dex_orders = lambda ch, a: ({"orders": [{"type": "tokenProfile", "status": "approved"}], "boosts": [{"amount": 900}]}, True)
    P8._fetch_jup_v2 = lambda m: ({"id": m, "symbol": "CCAT", "organicScore": 15.0, "organicScoreLabel": "low"}, True)
    info_ccat = P8._hype_info_uncached(CCAT)
    chk(info_ccat["verdict_level"] == "official" and info_ccat["verdict_label"] == "OFFICIAL $CCAT", "/hype protects official $CCAT")

    P8._fetch_dex_pairs = lambda a, c="solana": (None, "solana", False)
    P8._fetch_dex_orders = lambda ch, a: (None, False)
    P8._fetch_jup_v2 = lambda m: (None, False)
    P8._lookup_local_organic_share = lambda m, state_db_path=None: None
    _clear_cache_keys(f"hype:solana:{fail_mint}")
    info_fail = P8.hype_info(fail_mint)
    txt_fail = P8.format_hype_report(info_fail)
    chk(info_fail.get("ok") is False, "/hype returns ok: False when 0 sources succeed")
    chk("🟢" not in txt_fail and "🟡" in txt_fail, "/hype error never prints green")
    with open(ST.CACHE_PATH, encoding="utf-8") as fh:
        cache_now = json.load(fh)
    chk(f"hype:solana:{fail_mint}" not in cache_now, "/hype failed result is NOT cached in ST.cached")

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        tmp_state = tf.name
    try:
        con = sqlite3.connect(tmp_state)
        con.execute("CREATE TABLE pools (pool TEXT, mint TEXT)")
        con.execute("CREATE TABLE trades_sum (pool TEXT, organic_share REAL, buys INT, sells INT, total_usd REAL, bot_usd REAL, ts REAL)")
        con.execute("INSERT INTO pools VALUES ('Pool1', ?)", (MINT_A,))
        con.execute("INSERT INTO trades_sum VALUES ('Pool1', 0.88, 120, 45, 50000, 6000, 1797000000)")
        con.commit()
        con.close()
        loc = orig_local_org(MINT_A, state_db_path=tmp_state)
        chk(loc is not None and abs(loc["organic_share"] - 0.88) < 1e-6, "local state.db organic_share lookup works")
    finally:
        if os.path.exists(tmp_state): os.remove(tmp_state)

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
        hype_png = tf.name
    try:
        C8.render_hype_card(info_paid, hype_png)
        im = Image.open(hype_png)
        chk(im.size == (1200, 675) and os.path.getsize(hype_png) > 10000, "render_hype_card outputs valid 1200x675 PNG")
    finally:
        if os.path.exists(hype_png): os.remove(hype_png)

finally:
    P8._fetch_dex_pairs = orig_fetch_pairs
    P8._fetch_dex_orders = orig_fetch_orders
    P8._fetch_dex_boosts_lists = orig_fetch_boosts
    P8._fetch_jup_v2 = orig_fetch_jup
    P8._lookup_local_organic_share = orig_local_org


# ------------------------------------------------------------------------------
# 3. /socials — Established, Fresh X vs Launch, Phish Blocklist, oEmbed Fallback, Zero Checks
# ------------------------------------------------------------------------------
orig_rdap = P8._fetch_rdap_registration
orig_ssl = P8._check_website_ssl_and_redirect
orig_xprof = P8._fetch_x_profile
orig_phish = ST.check_local_phish

try:
    now_t = time.time()
    launch_t = now_t - 5 * 86400

    P8._fetch_dex_pairs = lambda a, c="solana": ({
        "chainId": "solana",
        "baseToken": {"symbol": "EST", "name": "Established Coin"},
        "pairCreatedAt": int(launch_t * 1000),
        "info": {
            "websites": [{"url": "https://established-project.io"}],
            "socials": [{"type": "twitter", "url": "https://x.com/establishedproj"}],
        },
    }, "solana", True)
    P8._fetch_jup_v2 = lambda m: ({"id": m, "symbol": "EST"}, True)
    P8._fetch_rdap_registration = lambda d: (now_t - 400 * 86400, None, True)
    P8._check_website_ssl_and_redirect = lambda u: {"https": True, "ssl_ok": True, "final_host": "established-project.io", "redirected": False, "ok": True}
    P8._fetch_x_profile = lambda h: {"ok": True, "source": "fxtwitter", "handle": h, "name": "Est", "joined_ts": now_t - 600 * 86400, "followers": 12500, "following": 120, "tweets": 850, "verified": True, "exists": True}
    ST.check_local_phish = lambda h, b: False

    s_est = P8._socials_info_uncached(MINT_A)
    txt_est = P8.format_socials_report(s_est)
    chk(s_est["verdict_level"] == "clean" and "🟢" in txt_est, "/socials established verdict is green")
    chk("Plain English:" in txt_est and "Technical Details" in txt_est and not BANNED.search(txt_est), "/socials established layout + zero banned words")

    P8._fetch_x_profile = lambda h: {"ok": True, "source": "fxtwitter", "handle": h, "name": "Fresh", "joined_ts": launch_t - 2 * 86400, "followers": 40, "following": 300, "tweets": 4, "verified": False, "exists": True}
    s_fresh = P8._socials_info_uncached(MINT_A)
    txt_fresh = P8.format_socials_report(s_fresh)
    chk(s_fresh["verdict_level"] == "caution" and "2 day(s) before" in txt_fresh, "/socials flags brand-new X account vs launch")

    ST.check_local_phish = lambda h, b: True
    s_phish = P8._socials_info_uncached(MINT_A)
    txt_phish = P8.format_socials_report(s_phish)
    chk(s_phish["verdict_level"] == "high" and "🔴" in txt_phish and "BLOCKLIST HIT" in txt_phish, "/socials flags phishing blocklist hit")
    chk(not BANNED.search(txt_phish), "/socials phishing report has zero banned words")

    ST.check_local_phish = lambda h, b: False
    P8._fetch_x_profile = lambda h: {"ok": True, "source": "oembed", "handle": h, "name": h, "joined_ts": None, "followers": None, "following": None, "tweets": None, "verified": None, "exists": True}
    s_oem = P8._socials_info_uncached(MINT_A)
    txt_oem = P8.format_socials_report(s_oem)
    chk(s_oem["ok"] and "active profile confirmed" in txt_oem, "/socials oEmbed fallback handled cleanly")

    P8._fetch_dex_pairs = lambda a, c="solana": (None, "solana", False)
    P8._fetch_jup_v2 = lambda m: (None, False)
    _clear_cache_keys(f"socials:solana:{fail_mint}")
    s_fail = P8.socials_info(fail_mint)
    txt_sfail = P8.format_socials_report(s_fail)
    chk(s_fail.get("ok") is False and "🟢" not in txt_sfail, "/socials zero checks -> ok: False & never green")
    with open(ST.CACHE_PATH, encoding="utf-8") as fh:
        cache_now = json.load(fh)
    chk(f"socials:solana:{fail_mint}" not in cache_now, "/socials failed result NOT cached")

    s_ccat = P8._socials_info_uncached(CCAT)
    chk(s_ccat["verdict_level"] == "official" and s_ccat["verdict_label"] == "OFFICIAL $CCAT", "/socials protects official $CCAT")

finally:
    P8._fetch_dex_pairs = orig_fetch_pairs
    P8._fetch_jup_v2 = orig_fetch_jup
    P8._fetch_rdap_registration = orig_rdap
    P8._check_website_ssl_and_redirect = orig_ssl
    P8._fetch_x_profile = orig_xprof
    ST.check_local_phish = orig_phish


# ------------------------------------------------------------------------------
# 4. Safety Track Record (SQLite logger, dedupe, /scan hook, evaluator, backtest, CLI, PNG card)
# ------------------------------------------------------------------------------
with tempfile.TemporaryDirectory() as tdir:
    tdb = os.path.join(tdir, "tr.db")
    tnow = 1797728400.0

    id1 = TR.log_verdict(MINT_A, "solana", "TESTA", "Test A", 25, "HIGH RISK", 0.01, 10000, 80000, scanned_at=tnow - 90000, db_path=tdb)
    id2 = TR.log_verdict(MINT_A, "solana", "TESTA", "Test A", 25, "HIGH RISK", 0.01, 10000, 80000, scanned_at=tnow - 89000, db_path=tdb)
    chk(id1 == id2, "track_record dedupes same mint within 6h")

    TR.log_verdict("MintHighHeld1111111111111111111111111111111", "solana", "HIH", "High Held", 35, "HIGH RISK", 0.05, 25000, 200000, scanned_at=tnow - 90000, db_path=tdb)
    TR.log_verdict("MintLowSafe11111111111111111111111111111111", "solana", "SAF", "Safe One", 85, "LOW RISK", 1.00, 300000, 5000000, scanned_at=tnow - 90000, db_path=tdb)
    TR.log_verdict("MintLowMiss11111111111111111111111111111111", "solana", "MIS", "Low Miss", 80, "LOW RISK", 0.20, 50000, 600000, scanned_at=tnow - 610000, db_path=tdb)

    mock_prices = {
        MINT_A: (0.0004, 300.0),
        "MintHighHeld1111111111111111111111111111111": (0.048, 24000.0),
        "MintLowSafe11111111111111111111111111111111": (1.10, 310000.0),
        "MintLowMiss11111111111111111111111111111111": (0.01, 500.0),
    }
    ev = TR.evaluate_outcomes(db_path=tdb, fetcher=lambda m, c: mock_prices[m], now_ts=tnow)
    chk(ev["checked"] == 4 and ev["updated_24h"] == 4 and ev["updated_7d"] == 1 and ev["errors"] == 0, "evaluate_outcomes updates 24h & 7d accurately", str(ev))

    tuni = os.path.join(tdir, "universe.jsonl")
    with open(tuni, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"mint": "M1", "rug": True, "crash90_ts": 123}) + "\n")
        fh.write(json.dumps({"mint": "M2", "rug": False, "crash90_ts": None}) + "\n")
    tsdb = os.path.join(tdir, "state.db")
    con = sqlite3.connect(tsdb)
    con.execute("CREATE TABLE evals (mint TEXT, flagged INT)")
    con.execute("INSERT INTO evals VALUES ('M1', 1), ('M2', 0)")
    con.commit()
    con.close()

    summ = TR.get_track_record_summary(days=7, db_path=tdb, include_backtest=True, universe_path=tuni, state_db_path=tsdb, now_ts=tnow)
    lw = summ["live_window"]
    bt = summ["backtest"]
    chk(lw["total"] == 3 and summ["live_all"]["total"] == 4, "summary separates 7d window vs all-time")
    chk(lw["high_hit_pct"] == 50.0 and lw["low_held_pct"] == 100.0, "summary computes 24h hit/held percentages")
    chk(summ["live_all"]["low_misses"] == 1 and summ["live_all"]["high_held"] == 1, "summary tracks honest misses & high held")
    chk(bt["universe_total"] == 2 and bt["flagged_severe_pct"] == 100.0 and bt["unflagged_severe_pct"] == 0.0, "historical backtest cross-match accurate")

    tr_txt = TR.format_track_record_report(summ)
    chk("Live /scan Verdicts" in tr_txt and "Historical Backtest" in tr_txt, "/trackrecord clearly separates Live vs Backtest")
    chk(not BANNED.search(tr_txt), "/trackrecord text has zero banned words", tr_txt)
    chk("PT" in summ["checked_at"], "/trackrecord timestamp uses PT")

    tr_png = os.path.join(tdir, "tr_card.png")
    C8.render_track_record_card(summ, tr_png)
    im2 = Image.open(tr_png)
    chk(im2.size == (1200, 675) and os.path.getsize(tr_png) > 10000, "render_track_record_card outputs valid 1200x675 PNG")

    # 4d. CLI entry point python3 track_record.py evaluate and summary
    p_ev = subprocess.run([sys.executable, os.path.join(HERE, "track_record.py"), "evaluate", "--db", tdb, "--limit", "5"], capture_output=True, text=True, timeout=30)
    chk(p_ev.returncode == 0 and '"checked": 0' in p_ev.stdout, "CLI track_record.py evaluate exits 0")
    p_sm = subprocess.run([sys.executable, os.path.join(HERE, "track_record.py"), "summary", "--db", tdb, "--days", "7"], capture_output=True, text=True, timeout=30)
    chk(p_sm.returncode == 0 and "Costco Cat Safety Track Record" in p_sm.stdout, "CLI track_record.py summary exits 0")

    src_scan_full = inspect.getsource(ST.scan_full)
    chk("track_record.log_from_scan(data, scored)" in src_scan_full, "safety_tools.scan_full hooks track_record.log_from_scan")
    logged_id = TR.log_from_scan(
        {"mint": "ScanHookMint111111111111111111111111111111", "chain": "solana", "dex": {"baseToken": {"symbol": "HOOK", "name": "Hook Coin"}, "priceUsd": "0.02", "liquidity": {"usd": 20000}, "marketCap": 150000}},
        {"score": 32, "label": "HIGH RISK"},
        db_path=tdb,
    )
    chk(logged_id is not None and logged_id > 0, "log_from_scan writes verdict row cleanly")


# ------------------------------------------------------------------------------
# 5. Group (features.py) & Private DM (watch_bot.py) integration + >1024 caption guard
# ------------------------------------------------------------------------------
dm_sent = []
dm_photos = []


class DummyBot:
    DRY_RUN = True

    def send(self, text, why="", **kw):
        dm_sent.append((why, text))
        return {"ok": True, "result": {"message_id": 50}}

    def send_photos(self, paths, why="", caption="", **kw):
        dm_photos.append((why, caption, [os.path.exists(p) for p in paths]))
        return {"ok": True, "result": {"message_id": 51}}

    def log(self, *a, **kw):
        pass

    def redact(self, s):
        return str(s)


orig_st_hype = ST.hype_full
orig_st_soc = ST.socials_reply
orig_st_tr = ST.trackrecord_full
WB._rate_ok = lambda uid, sec=5: True
try:
    long_txt = "📣 Hype Check · $LONG\n" + ("Detail line about paid boost & organic score. " * 30)
    ST.hype_full = lambda arg, res=None: (long_txt, {
        "ok": True, "ca": MINT_A, "chain": "solana", "symbol": "LONG", "name": "Long Test",
        "verdict_level": "paid_push", "verdict_label": "PAID PUSH", "plain": "Test long caption split.",
        "orders_ok": True, "paid_profile": True, "paid_ads_count": 0, "paid_cto": False, "boosts_total": 100,
        "jup_org_score": 25.0, "jup_org_label": "low", "buys_24h": 10, "sells_24h": 10, "vol_24h": 1000,
        "liq_usd": 5000, "mc_usd": 20000, "checked_at": "Dec 19, 2026 · 7:00 PM PT",
    })
    ST.socials_reply = lambda arg, res=None: "🌐 Socials & Website Check · $TEST\n🟢 Verdict: ESTABLISHED SOCIALS\n\nNot financial advice. DYOR. Not affiliated with Costco."
    ST.trackrecord_full = lambda arg="": (long_txt, {
        "ok": True, "days": 7, "live_window": {"total": 2, "counts": {"HIGH": 1, "MEDIUM": 0, "LOW": 1}, "eval_24h": {"HIGH": 0, "MEDIUM": 0, "LOW": 0}, "crashed_24h": {"HIGH": 0, "MEDIUM": 0, "LOW": 0}, "held_24h": {"HIGH": 0, "MEDIUM": 0, "LOW": 0}, "high_hit_pct": None, "low_held_pct": None, "low_misses": 0, "high_held": 0},
        "live_all": {"total": 2}, "backtest": {"available": False}, "plain": "Test card.", "checked_at": "Dec 19, 2026 · 7:00 PM PT",
    })

    dbot = DummyBot()
    ok_h = WB.handle_private(dbot, {"chat": {"id": 777, "type": "private"}, "from": {"id": 777}, "text": f"/hype {MINT_A}"})
    chk(ok_h and len(dm_photos) == 1 and len(dm_photos[0][1]) <= 1024 and len(dm_sent) == 1, "DM /hype sends PNG card (<=1024 caption) + follow-up text")

    WB._rate_ok = lambda uid, sec=5: True
    dm_sent.clear(); dm_photos.clear()
    ok_s = WB.handle_private(dbot, {"chat": {"id": 777, "type": "private"}, "from": {"id": 777}, "text": f"/socials {MINT_A}"})
    chk(ok_s and len(dm_sent) == 1 and "ESTABLISHED SOCIALS" in dm_sent[0][1], "DM /socials sends report")

    WB._rate_ok = lambda uid, sec=5: True
    dm_sent.clear(); dm_photos.clear()
    ok_t = WB.handle_private(dbot, {"chat": {"id": 777, "type": "private"}, "from": {"id": 777}, "text": "/trackrecord"})
    chk(ok_t and len(dm_photos) == 1 and len(dm_photos[0][1]) <= 1024 and len(dm_sent) == 1, "DM /trackrecord sends PNG card (<=1024 caption) + follow-up text")

    wb_src = inspect.getsource(WB.handle_private)
    chk("safety_tools.hype_full(rest, features.resolve)" in wb_src and "safety_tools.socials_reply(rest, features.resolve)" in wb_src, "watch_bot passes features.resolve to /hype and /socials")
finally:
    ST.hype_full = orig_st_hype
    ST.socials_reply = orig_st_soc
    ST.trackrecord_full = orig_st_tr


print(f"\nSUMMARY: {passed}/{passed + failed} passed, FAILS: {failed}")
sys.exit(0 if failed == 0 else 1)
