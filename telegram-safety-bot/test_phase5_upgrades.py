#!/usr/bin/env python3
"""Phase 5 Costco Cat Telegram Bot Upgrades test suite (Dec 19 2026).

Tests:
  1. /scan <CA>: 0-100 scoring, 13yo-first layout + Technical Breakdown, Safety Lab link,
     banned-word filter, anti-shill exemption, group + DM routing, and live read-only checks on $CCAT & $BONK.
  2. Watch Bot v2: /watchwallet, /unwatchwallet, 4-wallet cap, detect_wallet(),
     custom thresholds (/watch flags + /watchset + bounds), /watchdigest on|off + 9 AM PT scheduler,
     inline tap buttons (Unwatch, Run /check, Run /bundle) + callback_query routing & ownership guard.
  3. Red Flags review queue auto-feed: >=50% liq drop & mint/freeze authority change -> JSONL + 24h dedup.
  4. /help & /tools updates + banned-word sweep on all outputs.

All tests use temporary SQLite & JSONL paths and DRY_RUN=1 — never touches live DB or Telegram.
"""
import json, os, re, sys, tempfile, time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bot, features, safety_tools, watch_bot as W

CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
WALLET1 = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
WALLET2 = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"
WALLET3 = "5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1"
WALLET4 = "HN7cABqLq46Es1jh92dQQisAq662SmxELLLsHHe4YWrH"
WALLET5 = "vines1vzrYbzLMRdu58ou5XTby4qAqVRLmqo36NKPTg"

PASSED = 0
FAILED = 0
OUTPUTS = []

def chk(name, cond, detail=""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
        print(f"PASS {name}")
    else:
        FAILED += 1
        print(f"FAIL {name}" + (f" :: {detail}" if detail else ""))

# Isolate DB & Red Flags queue into temp dir
TMP = tempfile.TemporaryDirectory()
W.DB_PATH = os.path.join(TMP.name, "watch_test.sqlite")
W.RED_FLAGS_QUEUE_PATH = os.path.join(TMP.name, "red_flags_test_queue.jsonl")
features.SYNC = True

# Capture outgoing bot.act calls without network
SENT = []
_orig_act = bot.act
def _fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "result": {"message_id": len(SENT)}}
bot.act = _fake_act

def clear_sent():
    SENT.clear()

def last_text():
    for s in reversed(SENT):
        if s["method"] == "sendMessage":
            t = s["params"].get("text", "")
            OUTPUTS.append(t)
            return t
    return ""

def pmsg(text, uid=900001):
    return {"update_id": 1, "message": {
        "message_id": 10, "date": int(time.time()),
        "chat": {"id": uid, "type": "private"},
        "from": {"id": uid, "is_bot": False, "first_name": "Tester"},
        "text": text,
    }}

def gmsg(text, uid=900001, thread_id=None):
    m = {
        "message_id": 20, "date": int(time.time()),
        "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
        "from": {"id": uid, "is_bot": False, "first_name": "Tester"},
        "text": text,
    }
    if thread_id is not None:
        m["message_thread_id"] = thread_id
    return {"update_id": 2, "message": m}

def run_upd(upd):
    clear_sent()
    W._cool.clear()
    features._tool_cool.clear()
    st = {"offset": 0, "cooldowns": {}, "last_welcome": {}}
    bot.process(st, upd)
    return list(SENT)

# ================= 1. /scan <CA> unit & scoring tests =================
clean_data = {
    "mint": CCAT, "elapsed": 1.2,
    "dev": {"rc_ok": True, "jup_ok": True, "creator": WALLET1, "symbol": "CCAT", "total_launches_est": 0, "earlier_dead": 0, "creator_history_flag": False},
    "twins": {"sym": "CCAT", "name": "Costco Cat", "by_ca": CCAT, "res": {"toks": {CCAT: {"mint": CCAT}}, "ccat": True}},
    "traps": {"gp_ok": True, "rpc_ok": True, "is2022": False, "traps": [], "notes": []},
    "bundle": {"rc_ok": True, "jup_ok": True, "launch_checked": True, "early_buyers": [], "early_pct": 0.0, "early_biggest": None},
}
sc_clean = safety_tools.scan_score(clean_data)
chk("/scan clean coin scores 100/100", sc_clean["score"] == 100 and sc_clean["band_icon"] == "🟢", str(sc_clean))

risky_data = {
    "mint": WALLET2, "elapsed": 1.5,
    "dev": {"rc_ok": True, "jup_ok": True, "creator": WALLET1, "symbol": "CCAT", "total_launches_est": 80, "earlier_dead": 10, "creator_history_flag": True},
    "twins": {"sym": "CCAT", "name": "Costco Cat", "by_ca": WALLET2, "res": {"toks": {CCAT: {"mint": CCAT}, WALLET2: {"mint": WALLET2}}, "ccat": True}},
    "traps": {"gp_ok": True, "rpc_ok": True, "is2022": True, "traps": [("high", "Freeze authority is ON"), ("high", "Permanent delegate active")], "notes": []},
    "bundle": {"rc_ok": True, "jup_ok": True, "launch_checked": True, "early_buyers": [{"owner": WALLET1, "got_pct": 40.0}], "early_pct": 45.0, "early_biggest": {"got_pct": 40.0}},
}
sc_risky = safety_tools.scan_score(risky_data)
chk("/scan risky fake-$CCAT coin scores <= 10/100 (Extreme Risk)", sc_risky["score"] <= 10 and sc_risky["band_icon"] == "🔴", str(sc_risky))

rep_clean = safety_tools.format_scan_report(clean_data, sc_clean, safety_lab_url="https://lab.costcocat.com")
OUTPUTS.append(rep_clean)
chk("/scan layout has Plain-English Take BEFORE Technical Breakdown",
    rep_clean.index("Plain-English Take") < rep_clean.index("Technical Breakdown"))
chk("/scan includes custom safety_lab_url link", f"https://lab.costcocat.com/?tool=scan&q={CCAT}" in rep_clean)
chk("/scan includes >2 natural emojis", sum(1 for e in ("🛡️", "🐾", "📊", "💬", "🔎", "🕵️", "👯", "🧪", "📦", "🔗") if e in rep_clean) >= 6)

rep_risky = safety_tools.format_scan_report(risky_data, sc_risky)
OUTPUTS.append(rep_risky)
chk("/scan risky report defaults to config safety_lab_url", "https://www.costcocat.com/?tool=scan&q=" in rep_risky)

# Anti-shill CMD_SHAPE exemptions
for cmdline in (
    f"/scan {CCAT}",
    f"/watchwallet {WALLET1} dev",
    f"/unwatchwallet 1",
    "/watchset 1 liq=20 price=25",
    "/watchdigest on",
):
    chk(f"CMD_SHAPE exempts {cmdline.split()[0]}", bool(bot.CMD_SHAPE.match(cmdline)), cmdline)

# Group & DM /scan routing (mock scan_info for speed)
_orig_scan_info = safety_tools.scan_info
safety_tools.scan_info = lambda m: clean_data
run_upd(gmsg(f"/scan {CCAT}", uid=900001))
chk("/scan works in group (any topic)", "Full Safety Report" in last_text() and "100/100" in last_text())
run_upd(pmsg(f"/scan {CCAT}", uid=900001))
chk("/scan works in private DM", "Full Safety Report" in last_text() and "100/100" in last_text())
safety_tools.scan_info = _orig_scan_info

# ================= 2. Watch Bot v2: custom thresholds, wallet watch, digest, inline buttons =================
# Mock market, rugcheck, and wallet RPC for deterministic unit tests
_orig_snapshot = W.snapshot
_orig_fetch_market = W.fetch_market
_orig_fetch_rc = W.fetch_rugcheck
_orig_fetch_wallet = W.fetch_wallet_snapshot

W.snapshot = lambda ca: ({"price": 1.0, "liq": 100000.0, "symbol": "TEST", "found": True}, {"ok": True, "mint_auth": "", "freeze_auth": "", "risks": [], "symbol": "TEST"})
W.fetch_market = lambda mints: {m: {"price": 1.0, "liq": 100000.0, "symbol": "TEST", "found": True} for m in mints}
W.fetch_rugcheck = lambda ca: {"ok": True, "mint_auth": "", "freeze_auth": "", "risks": [], "symbol": "TEST"}
W.fetch_wallet_snapshot = lambda addr: {"ok": True, "sol": 10.0, "latest_sig": "sig1", "tokens": {CCAT: 1000.0}}

# Custom threshold parsing & bounds
lp, pp, lbl, err = W.parse_thresholds("mycoin liq=20% price=25%")
chk("parse_thresholds parses liq & price & label", lp == 20.0 and pp == 25.0 and lbl == "mycoin" and err is None)
_, _, _, err_lo = W.parse_thresholds("liq=5%")
_, _, _, err_hi = W.parse_thresholds("price=95%")
chk("parse_thresholds rejects out-of-bounds (<10% or >90%)", err_lo is not None and err_hi is not None)

# /watch with custom thresholds
A, B = 910001, 910002
run_upd(pmsg(f"/watch {CCAT} MainBag liq=15% price=20%", A))
chk("/watch with custom thresholds confirms liq -15% & price ±20%", "liquidity -15%" in last_text() and "price ±20%" in last_text())
ws = W.list_watches(A)
chk("custom thresholds stored in SQLite", len(ws) == 1 and ws[0]["liq_drop_pct"] == 15.0 and ws[0]["price_swing_pct"] == 20.0)

# detect() respects custom 15% liq drop (normally 30% wouldn't fire!)
ev_custom, _ = W.detect(ws[0], {"price": 1.0, "liq": 82000.0, "found": True}, {"ok": True, "mint_auth": "", "freeze_auth": "", "risks": []})
chk("detect() triggers at custom 15% liq drop (18% drop)", any(k == "liq_drop" for k, _ in ev_custom))

# /watchset updates thresholds
run_upd(pmsg("/watchset 1 liq=40 price=50", A))
chk("/watchset updates thresholds cleanly", "liquidity drop -40%" in last_text() and "price swing ±50%" in last_text())
ws = W.list_watches(A)
chk("/watchset persisted in SQLite", ws[0]["liq_drop_pct"] == 40.0 and ws[0]["price_swing_pct"] == 50.0)

# /watchwallet & 4-wallet cap & /unwatchwallet
for idx, wa in enumerate((WALLET1, WALLET2, WALLET3, WALLET4), 1):
    run_upd(pmsg(f"/watchwallet {wa} dev{idx}", A))
    chk(f"/watchwallet #{idx} succeeds", "Watching wallet" in last_text())
run_upd(pmsg(f"/watchwallet {WALLET5} dev5", A))
chk("/watchwallet enforces 4-wallet cap", "full (4 wallets)" in last_text())

# detect_wallet() detects SOL drop + token sell
wrow = W.list_wallet_watches(A)[0]
wev, wupd = W.detect_wallet(wrow, {"ok": True, "sol": 8.0, "latest_sig": "sig2", "tokens": {CCAT: 400.0}})
chk("detect_wallet detects SOL transfer out & token sell",
    any(k == "sol_out" for k, _ in wev) and any(k.startswith("tok_sell:") for k, _ in wev), str(wev))
wtxt = W.wallet_alert_text(wrow, wev, {"sol": 8.0, "tokens": {CCAT: 400.0}})
OUTPUTS.append(wtxt)
chk("wallet_alert_text formats cleanly", "Wallet Watch alert" in wtxt and "SOL sent/moved out" in wtxt)

# /watchlist shows both tokens and wallets
run_upd(pmsg("/watchlist", A))
wl_txt = last_text()
chk("/watchlist shows both watched tokens and watched wallets", "watched tokens" in wl_txt and "watched wallets" in wl_txt)

# /unwatchwallet # and all
run_upd(pmsg("/unwatchwallet 1", A))
chk("/unwatchwallet 1 removes 1 wallet", len(W.list_wallet_watches(A)) == 3)
run_upd(pmsg("/unwatchwallet all", A))
chk("/unwatchwallet all clears wallets", len(W.list_wallet_watches(A)) == 0)

# /watchdigest on|off + 9 AM PT scheduler
run_upd(pmsg("/watchdigest on", A))
chk("/watchdigest on enables daily summary", "now ON" in last_text() and W.user_row(A)["digest_on"] == 1)

# Build timestamp for 8:30 AM PT (should NOT send) and 9:05 AM PT (SHOULD send once)
lt = time.localtime()
ts_830 = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 8, 30, 0, lt.tm_wday, lt.tm_yday, lt.tm_isdst))
ts_905 = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 9, 5, 0, lt.tm_wday, lt.tm_yday, lt.tm_isdst))
clear_sent()
d_early = W.run_daily_digests(bot, now_ts=ts_830, dry=False)
chk("daily digest does not fire before 9:00 AM PT", len(d_early) == 0)
clear_sent()
d_on = W.run_daily_digests(bot, now_ts=ts_905, dry=False)
chk("daily digest fires at 9:05 AM PT", len(d_on) == 1 and "Daily Watch Summary" in d_on[0][1])
OUTPUTS.append(d_on[0][1])
clear_sent()
d_again = W.run_daily_digests(bot, now_ts=ts_905 + 300, dry=False)
chk("daily digest fires at most once per PT day", len(d_again) == 0)

run_upd(pmsg("/watchdigest off", A))
chk("/watchdigest off disables daily summary", "now OFF" in last_text() and W.user_row(A)["digest_on"] == 0)

# Inline keyboard structure & callback_data <= 64 bytes
wid = W.list_watches(A)[0]["id"]
kb = W.alert_keyboard(wid, CCAT)
btns = kb["inline_keyboard"][0]
chk("alert_keyboard has 3 tap buttons (Unwatch, Run /check, Run /bundle) all <=64 bytes",
    len(btns) == 3 and all(len(b["callback_data"].encode()) <= 64 for b in btns))
chk("bot.py allowed_updates includes callback_query",
    '"callback_query"' in open(os.path.join(HERE, "bot.py"), encoding="utf-8").read())

# callback_query routing: ownership guard + Run /check + Run /bundle + Unwatch
_orig_check_reply = features.check_reply
_orig_bundle_reply = safety_tools.bundle_reply
features.check_reply = lambda arg: ("🔍 Mock check reply for " + arg, arg, True)
safety_tools.bundle_reply = lambda arg, res=None: "📦 Mock bundle reply for " + arg

def cq_upd(uid, data):
    return {"update_id": 99, "callback_query": {
        "id": "cq_123", "from": {"id": uid, "is_bot": False},
        "message": {"message_id": 50, "chat": {"id": uid, "type": "private"}},
        "data": data,
    }}

# User B cannot unwatch User A's watch
run_upd(cq_upd(B, f"wb:unwatch:{wid}"))
chk("callback ownership guard blocks other user from unwatching", len(W.list_watches(A)) == 1)

# User A taps Run /check
s_chk = run_upd(cq_upd(A, f"wb:check:{CCAT}"))
chk("callback wb:check answers callback & sends /check reply in DM",
    any(x["method"] == "answerCallbackQuery" for x in s_chk) and "Mock check reply" in last_text())

# User A taps Run /bundle
s_bnd = run_upd(cq_upd(A, f"wb:bundle:{CCAT}"))
chk("callback wb:bundle answers callback & sends /bundle reply in DM",
    any(x["method"] == "answerCallbackQuery" for x in s_bnd) and "Mock bundle reply" in last_text())

# User A taps Unwatch
s_unw = run_upd(cq_upd(A, f"wb:unwatch:{wid}"))
chk("callback wb:unwatch removes watch and confirms in DM",
    len(W.list_watches(A)) == 0 and "Stopped watching" in last_text())

features.check_reply = _orig_check_reply
safety_tools.bundle_reply = _orig_bundle_reply

# ================= 3. Red Flags review queue auto-feed + 24h dedup =================
# Add fresh watch, simulate severe 60% liq drop + mint authority turned on
run_upd(pmsg(f"/watch {BONK} TestRF", A))
W.fetch_market = lambda mints: {m: {"price": 0.4, "liq": 40000.0, "symbol": "BONK", "found": True} for m in mints}
W.fetch_rugcheck = lambda ca: {"ok": True, "mint_auth": WALLET1, "freeze_auth": "", "risks": [("Low Liquidity", "danger")], "symbol": "BONK"}

clear_sent()
alerts = W.run_cycle(bot, dry=False)
chk("run_cycle sends DM with inline_keyboard reply_markup",
    len(alerts) == 1 and any(x["method"] == "sendMessage" and "reply_markup" in x["params"] for x in SENT))
chk("run_cycle never posts to public group chat",
    all(x["params"].get("chat_id") != bot.CHAT_ID for x in SENT if x["method"] == "sendMessage"))

chk("Red Flags queue JSONL file created", os.path.exists(W.RED_FLAGS_QUEUE_PATH))
with open(W.RED_FLAGS_QUEUE_PATH, encoding="utf-8") as fh:
    q_lines = [json.loads(line) for line in fh if line.strip()]
chk("Red Flags queue record has severe_liq_drop + mint_auth_changed + receipts",
    len(q_lines) == 1 and "severe_liq_drop" in q_lines[0]["triggers"] and "mint_auth_changed" in q_lines[0]["triggers"]
    and q_lines[0]["before"]["liq_usd"] == 100000.0 and q_lines[0]["after"]["liq_usd"] == 40000.0
    and q_lines[0]["status"] == "pending_review", str(q_lines))

# Run another trigger on the same CA within 24h -> must dedup!
rec_dup = W.maybe_queue_red_flag(W.list_watches(A)[0], {"liq": 10000.0, "found": True}, {"ok": True, "mint_auth": WALLET2, "freeze_auth": "", "risks": []}, [("mint_auth", "changed")], dry=False)
chk("Red Flags queue 24h per-CA dedup blocks duplicate entry", rec_dup is None)

# Minor 35% drop does NOT queue into Red Flags
w_minor = {"mint": WALLET3, "base_liq": 100000.0, "last_liq": 100000.0, "last_mint_auth": "", "last_freeze_auth": ""}
trigs_minor, _ = W.check_red_flag_triggers(w_minor, {"liq": 65000.0, "found": True}, {"ok": True}, [("liq_drop", "35%")])
chk("35% liq drop does NOT trigger Red Flags queue (requires >=50%)", len(trigs_minor) == 0)

# Clean up watches -> 0 API calls when empty
run_upd(pmsg("/unwatch all", A))
api_called = [0]
W.fetch_market = lambda m: (api_called.__setitem__(0, api_called[0] + 1) or {})
W.fetch_wallet_snapshot = lambda w: (api_called.__setitem__(0, api_called[0] + 1) or {"ok": False})
W.run_cycle(bot, dry=True)
chk("run_cycle makes 0 API calls when both token & wallet lists are empty", api_called[0] == 0)

# Restore live functions
W.snapshot = _orig_snapshot
W.fetch_market = _orig_fetch_market
W.fetch_rugcheck = _orig_fetch_rc
W.fetch_wallet_snapshot = _orig_fetch_wallet

# ================= 4. /help & /tools + banned-word sweep =================
run_upd(gmsg("/help", A))
help_txt = last_text()
chk("/help includes /scan, /watchwallet, /watchset, /watchdigest",
    all(k in help_txt for k in ("/scan", "/watchwallet", "/watchset", "/watchdigest", "/unwatchwallet")))

run_upd(gmsg("/tools", A))
tools_txt = last_text()
chk("/tools includes /scan, /watchwallet, /watchset, /watchdigest",
    all(k in tools_txt for k in ("/scan", "/watchwallet", "/watchset", "/watchdigest")))

OUTPUTS.append(W.USAGE)
OUTPUTS.append(safety_tools.scan_usage())
for b in btns:
    OUTPUTS.append(b["text"])
for b in W.wallet_alert_keyboard(1, WALLET1)["inline_keyboard"][0]:
    OUTPUTS.append(b["text"])

bad = [o for o in OUTPUTS if W.BANNED.search(re.sub(r"(?i)rugcheck\.xyz/tokens/\w+", "", o).replace("RugCheck", "").replace("/learn rug", ""))]
chk(f"banned-word filter clean across all {len(OUTPUTS)} Phase 5 outputs & buttons", not bad, str(bad[:2]))

# ================= 5. Live read-only /scan checks on $CCAT & $BONK =================
if "--fast" not in sys.argv:
    live_ccat = safety_tools.scan_reply(CCAT, features.resolve)
    chk("live /scan $CCAT returns 0-100 report with Technical Breakdown",
        "Safety Score:" in live_ccat and "Technical Breakdown" in live_ccat and CCAT in live_ccat)
    chk("live /scan $CCAT passes banned-word check",
        not W.BANNED.search(re.sub(r"(?i)rugcheck\.xyz/tokens/\w+", "", live_ccat).replace("RugCheck", "")))

    live_bonk = safety_tools.scan_reply(BONK, features.resolve)
    chk("live /scan $BONK returns 0-100 report with Technical Breakdown",
        "Safety Score:" in live_bonk and "Technical Breakdown" in live_bonk and BONK in live_bonk)
    chk("live /scan $BONK passes banned-word check",
        not W.BANNED.search(re.sub(r"(?i)rugcheck\.xyz/tokens/\w+", "", live_bonk).replace("RugCheck", "")))

bot.act = _orig_act
TMP.cleanup()

print(f"\n{PASSED}/{PASSED + FAILED} passed; FAILS: {FAILED}")
sys.exit(1 if FAILED else 0)
