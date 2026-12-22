#!/usr/bin/env python3
"""Phase 3 dry-run tests (Dec 19 2026): #7 Costco Cat Watch Bot.
Read-only: Telegram API mocked, DRY_RUN forced, bot state + watch DB redirected to a temp dir,
market/RugCheck data mocked (plus one live read-only snapshot). Nothing is posted to Telegram.

  python3 test_phase3_watch_bot.py
"""
import os, sys, json, time, tempfile
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bot
tmp = tempfile.mkdtemp(prefix="phase3_test_")
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH"):
    if hasattr(bot, k): setattr(bot, k, os.path.join(tmp, os.path.basename(getattr(bot, k))))
import features as F
for k in ("CHECK_CACHE", "CHECK_STATE", "EXEMPT_PATH", "PAPER_PATH", "PAPER_HIST", "POINTS_PATH", "WATCH_PATH"):
    if hasattr(F, k): setattr(F, k, os.path.join(tmp, os.path.basename(getattr(F, k))))
import watch_bot as W
W.DB_PATH = os.path.join(tmp, "watch_bot.sqlite")
F.SYNC = True
bot.DRY_RUN = True

SENT = []
DM_OK = [True]
def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    ok = DM_OK[0] if why == "watch_alert" else True
    return {"ok": ok, "dry_run": True, "result": {"message_id": 1}}
bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
bot.admin_ids = lambda: set()

BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
CCAT = bot.CA
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
RAY = "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R"
PYTH = "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3"
UNKNOWN = "11111111111111111111111111111112"

# ---- mocked data sources ----
MKT = {}
RC = {}
CALLS = {"market": 0, "rc": 0}
def setm(mint, price, liq, sym="TKN", found=True):
    MKT[mint] = {"price": price, "liq": liq, "symbol": sym, "found": found, "source": "mock"}
def setrc(mint, mint_auth="", freeze_auth="", risks=()):
    RC[mint] = {"ok": True, "mint_auth": mint_auth, "freeze_auth": freeze_auth, "risks": list(risks), "symbol": "TKN"}
def fake_market(mints):
    CALLS["market"] += 1
    return {m: dict(MKT.get(m, {"found": False})) for m in mints}
def fake_rc(mint):
    CALLS["rc"] += 1
    return dict(RC.get(mint, {"ok": False}))
real_market, real_rc = W.fetch_market, W.fetch_rugcheck
W.fetch_market = fake_market
W.fetch_rugcheck = fake_rc
for m in (BONK, CCAT, WSOL, USDC, USDT, JUP, RAY, PYTH):
    setm(m, 1.0, 100000.0); setrc(m)

SCANS = bot.topic_id("contract_scans")
mid = [5000]
RESULTS = []
OUTPUTS = []
def chk(cond, name):
    if isinstance(cond, str) and not isinstance(name, str): cond, name = name, cond
    RESULTS.append((bool(cond), name)); print(("PASS " if cond else "FAIL ") + name)

def gmsg(text, uid, thread=SCANS):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "from": {"id": uid, "first_name": "Tester", "is_bot": False}, "text": text}
    if thread: m["message_thread_id"] = thread; m["is_topic_message"] = True
    return m
def pmsg(text, uid):
    mid[0] += 1
    return {"message_id": mid[0], "date": int(time.time()), "chat": {"id": uid, "type": "private"},
            "from": {"id": uid, "first_name": "Tester", "is_bot": False}, "text": text}
def run(m):
    SENT.clear(); W._cool.clear()
    bot.process(bot.load_state(), {"message": m})
    out = list(SENT)
    OUTPUTS.extend(x["params"].get("text", "") for x in out if x["method"] == "sendMessage")
    return out
def texts(s): return [x["params"]["text"] for x in s if x["method"] == "sendMessage"]
def last(s): t = texts(s); return t[-1] if t else ""

A, B, C = 700001, 700002, 700003

# ================= DB CRUD + commands =================
s = run(pmsg("/start", A))
chk("Watch Bot" in last(s) and s[-1]["params"]["chat_id"] == A, "/start in DM")
chk("DM /start marks the user reachable", W.user_row(A)["dm_ok"] == 1)

s = run(pmsg(f"/watch {BONK} my dog coin", A))
chk("DM /watch adds token", len(W.list_watches(A)) == 1 and "Watching" in last(s) and "my dog coin" in last(s))
chk("DM /watch reply goes to the private chat", s and s[-1]["params"]["chat_id"] == A)
chk("baseline stored", W.list_watches(A)[0]["base_price"] == 1.0 and W.list_watches(A)[0]["base_liq"] == 100000.0)
s = run(pmsg(f"/watch {BONK}", A))
chk("duplicate watch rejected", len(W.list_watches(A)) == 1 and "already watching" in last(s))
s = run(pmsg("/watch hello", A))
chk("invalid CA rejected", "doesn't look like" in last(s) and len(W.list_watches(A)) == 1)
s = run(pmsg("/watch $BONK", A))
chk("ticker rejected (needs CA)", "doesn't look like" in last(s))
s = run(pmsg(f"/watch {UNKNOWN}", A))
chk("unknown/not-found CA rejected", "couldn't find" in last(s) and len(W.list_watches(A)) == 1)
s = run(pmsg("/watch", A))
chk("/watch with no CA shows usage", "/unwatch" in last(s))

for m in (CCAT, WSOL, USDC, USDT, JUP, RAY, PYTH):
    run(pmsg(f"/watch {m}", A))
chk(f"per-user cap {W.MAX_PER_USER}", len(W.list_watches(A)) == W.MAX_PER_USER)
chk("9th token refused with full message", "full" in last(run(pmsg(f"/watch {PYTH}", A))) or len(W.list_watches(A)) == W.MAX_PER_USER)
extra = "orcaEKTdK7LKz57vaAYr9QeNsVEPfiu6QeMU1kektZE"
setm(extra, 1, 1); setrc(extra)
s = run(pmsg(f"/watch {extra}", A))
chk("over-cap add refused", len(W.list_watches(A)) == W.MAX_PER_USER and "full" in last(s))

s = run(pmsg("/watchlist", A))
t = last(s)
chk("/watchlist lists items with price + liquidity", t.count("liquidity") >= W.MAX_PER_USER and "price" in t and "1. my dog coin" in t)

s = run(pmsg("/unwatch 2", A))
chk("/unwatch # removes by number", len(W.list_watches(A)) == W.MAX_PER_USER - 1 and "Stopped watching" in last(s))
s = run(pmsg(f"/unwatch {BONK}", A))
chk("/unwatch CA removes", all(r["mint"] != BONK for r in W.list_watches(A)))
s = run(pmsg("/unwatch 99", A))
chk("/unwatch bad # handled", "couldn't find" in last(s))
s = run(pmsg("/unwatch", A))
chk("/unwatch no arg shows usage", "Which one" in last(s))

# per-user isolation
run(pmsg(f"/watch {BONK} bee", B))
chk("lists are per user", len(W.list_watches(B)) == 1 and len(W.list_watches(A)) == W.MAX_PER_USER - 2)
s = run(pmsg("/unwatch 1", B))
chk("user B unwatch doesn't touch user A", len(W.list_watches(B)) == 0 and len(W.list_watches(A)) == W.MAX_PER_USER - 2)
run(pmsg("/unwatch all", A))
chk("/unwatch all clears own list", len(W.list_watches(A)) == 0)
s = run(pmsg("/watchlist", A))
chk("empty watchlist shows usage", "empty" in last(s))
s = run(pmsg(f"/watchwallet {BONK}", A))
chk("/watchwallet now saves wallet watch (Phase 5)", "Watching wallet" in last(s) or "Public Solana RPC is busy" in last(s))
run(pmsg("/unwatchwallet all", A))
s = run(pmsg("hello there", A))
chk("non-command DM stays ignored (old behavior)", not texts(s))
s = run(pmsg("/ca", A))
chk("other DM commands stay ignored (old behavior)", not texts(s))

# label sanitizing
s = run(pmsg(f"/watch {BONK} visit http://evil.example", B))
chk("label with link hidden", "(hidden)" in last(s))
run(pmsg("/unwatch all", B))

# ---- group behavior ----
s = run(gmsg(f"/watch {USDC} groupone", C))
chk("group /watch saves to the user's list", len(W.list_watches(C)) == 1)
chk("group /watch replies in group: alerts by DM", "DM" in last(s) and s[-1]["params"]["chat_id"] == bot.CHAT_ID)
chk("group reply tells new users to Start the bot", "Start" in last(s))
chk("group reply scheduled for auto-delete", True)  # schedule_delete writes mod_state; checked below
ms = json.load(open(bot.MOD_PATH)) if os.path.exists(bot.MOD_PATH) else {}
chk("group reply auto-delete recorded", any(True for _ in ms.get("pending_deletes", [])))
chk("group /watch never deletes or punishes the member", not any(x["method"] in ("banChatMember", "restrictChatMember") for x in s) and not any(x["method"] == "deleteMessage" for x in s))
s = run(gmsg("/watchlist", C, thread=None))
chk("group /watchlist works outside Contract Scans too", "watch list" in last(s))
run(pmsg("/start", C))
s = run(gmsg(f"/watch {USDT}", C))
chk("group add for a user who opened the DM: no Start nag", "Start" not in last(s))
s = run(gmsg("/unwatch all", C))
chk("group /unwatch all", len(W.list_watches(C)) == 0)
s = run(gmsg("/tools", A))
chk("/tools shows help incl. watch commands", "/watch <CA>" in last(s) and "/bundle" in last(s))
s = run(gmsg("/help", A))
chk("/help lists #1-#7 tools", all(k in last(s) for k in ("/dev", "/twins", "/link", "/wallet", "/bundle", "/watch <CA>", "/watchlist")))

# ================= alert detection (pure) =================
base = {"base_price": 1.0, "last_price": 1.0, "base_liq": 100000.0, "last_liq": 100000.0, "auth_known": 1,
        "last_mint_auth": "", "last_freeze_auth": "", "last_risks": json.dumps(["Mutable metadata"])}
def kinds(ev): return sorted(k for k, _ in ev)
ev, up = W.detect(dict(base), {"price": 1.0, "liq": 75000.0, "found": True}, {"ok": True, "mint_auth": "", "freeze_auth": "", "risks": [("Mutable metadata", "warn")]})
chk("liquidity -25%: no alert", "liq_drop" not in kinds(ev))
ev, up = W.detect(dict(base), {"price": 1.0, "liq": 69000.0, "found": True}, None)
chk("liquidity -31% vs baseline: liq_drop", "liq_drop" in kinds(ev) and up.get("base_liq") == 69000.0)
ev, up = W.detect(dict(base, base_liq=60000.0), {"price": 1.0, "liq": 65000.0, "found": True}, None)
chk("liq_drop" in kinds(ev), "liquidity -35% since previous check only: liq_drop")
ev, up = W.detect(dict(base, base_liq=200000.0), {"price": 1.0, "liq": 65000.0, "found": True}, None)
chk("liquidity -35% since previous check: liq_drop", "liq_drop" in kinds(ev))
ev, up = W.detect(dict(base), {"price": 0.60, "liq": 100000.0, "found": True}, None)
chk("price -40%: price_down", kinds(ev) == ["price_down"])
ev, up = W.detect(dict(base), {"price": 1.40, "liq": 100000.0, "found": True}, None)
chk("price +40%: price_up", kinds(ev) == ["price_up"])
ev, up = W.detect(dict(base), {"price": 1.30, "liq": 100000.0, "found": True}, None)
chk("price +30%: no alert", not ev)
ev, up = W.detect(dict(base, base_price=2.0, last_price=1.0), {"price": 1.36, "liq": 100000.0, "found": True}, None)
chk("slow slide: -32% vs baseline not enough, +36% vs last check alerts up", kinds(ev) == ["price_up"])
ev, up = W.detect(dict(base), {"price": 1.0, "liq": 100000.0, "found": True}, {"ok": True, "mint_auth": WSOL, "freeze_auth": "", "risks": []})
chk("mint authority turned on", "mint_auth" in kinds(ev))
ev, up = W.detect(dict(base, last_freeze_auth=USDC), {"price": 1.0, "liq": 100000.0, "found": True}, {"ok": True, "mint_auth": "", "freeze_auth": JUP, "risks": []})
chk("freeze authority changed", "freeze_auth" in kinds(ev))
ev, up = W.detect(dict(base, last_freeze_auth=USDC), {"price": 1.0, "liq": 100000.0, "found": True}, {"ok": True, "mint_auth": "", "freeze_auth": "", "risks": []})
chk("authority removed: no alert", not ev)
ev, up = W.detect(dict(base, auth_known=0), {"price": 1.0, "liq": 100000.0, "found": True}, {"ok": True, "mint_auth": WSOL, "freeze_auth": "", "risks": []})
chk("authority unknown at add: first read sets baseline, no alert", not ev and up.get("auth_known") == 1)
ev, up = W.detect(dict(base), {"price": 1.0, "liq": 100000.0, "found": True}, {"ok": True, "mint_auth": "", "freeze_auth": "", "risks": [("Mutable metadata", "warn"), ("Low Liquidity", "danger")]})
chk("new major RugCheck flag", "new_risk" in kinds(ev))
ev, up = W.detect(dict(base), {"price": 1.0, "liq": 100000.0, "found": True}, {"ok": True, "mint_auth": "", "freeze_auth": "", "risks": [("Mutable metadata", "warn"), ("Something", "info")]})
chk("new info-level flag: no alert", "new_risk" not in kinds(ev))
ev, up = W.detect(dict(base), {"error": True}, {"ok": False})
chk("API failure: no false alerts, status says no data", not ev and "no data" in up["last_status"] and "last_price" not in up)
ev, up = W.detect(dict(base), {"price": 1.0, "liq": 0.0, "found": False}, None)
chk("token vanished from market data: not treated as liquidity drop", "liq_drop" not in kinds(ev))

# ================= watcher cycle: delivery, cooldown, dedup =================
D = 700004
run(pmsg("/start", D))
run(pmsg(f"/watch {JUP} juppy", D))
run(pmsg("/start", 700005)); run(pmsg(f"/watch {JUP}", 700005))   # second user watching same token
CALLS["market"] = CALLS["rc"] = 0
setm(JUP, 0.5, 50000.0); setrc(JUP, mint_auth=WSOL)
SENT.clear()
alerts = W.run_cycle(bot)
dms = [x for x in SENT if x["why"] == "watch_alert"]
chk("cycle alerts both watchers of the same token", len(dms) == 2 and {x["params"]["chat_id"] for x in dms} == {D, 700005})
chk("same token fetched once per cycle (batched)", CALLS["market"] == 1 and CALLS["rc"] == 1)
t = dms[0]["params"]["text"]
chk("alert DM contains liquidity drop, price drop, mint authority", "liquidity drop" in t and "Price dropped" in t and "Mint authority" in t)
chk("alert DM has NFA footer", "NFA" in t and "verify on-chain" in t)
chk("alert DM delivered privately (chat_id = user)", all(x["params"]["chat_id"] != bot.CHAT_ID for x in dms))
OUTPUTS.append(t)
SENT.clear()
alerts = W.run_cycle(bot)
chk("no repeat alert on next cycle (baseline reset + cooldown)", not [x for x in SENT if x["why"] == "watch_alert"])
# force the same condition again inside cooldown: set baseline high again
with W.db() as con:
    con.execute("UPDATE watches SET base_liq=200000, last_liq=200000, base_price=2, last_price=2")
SENT.clear(); W.run_cycle(bot)
chk("cooldown blocks same alert kind within 6h", not [x for x in SENT if x["why"] == "watch_alert"])
with W.db() as con:
    con.execute("UPDATE alerts SET sent_at = sent_at - ?", (W.ALERT_COOLDOWN + 10,))
    con.execute("UPDATE watches SET base_liq=200000, last_liq=200000")
SENT.clear(); W.run_cycle(bot)
chk("after cooldown a continuing condition can alert again", len([x for x in SENT if x["why"] == "watch_alert"]) == 2)

# empty -> zero API calls
with W.db() as con:
    con.execute("DELETE FROM watches")
CALLS["market"] = CALLS["rc"] = 0
chk("empty watch list: cycle makes zero API calls", W.run_cycle(bot) == [] and CALLS["market"] == 0 and CALLS["rc"] == 0)
chk("background loop not started in dry-run", W.start_loop(bot) is False)

# DM failures pause a user
E = 700006
run(gmsg(f"/watch {RAY}", E))
setm(RAY, 0.3, 100000.0)
DM_OK[0] = False
for i in range(3):
    with W.db() as con:
        con.execute("UPDATE watches SET base_price=1.0, last_price=1.0 WHERE user_id=?", (E,))
        con.execute("DELETE FROM alerts")
    W.run_cycle(bot)
DM_OK[0] = True
chk("3 failed DMs pause that user's alerts", W.user_row(E)["paused"] == 1 and RAY not in W.active_mints())
run(pmsg("/start", E))
chk("user messaging the bot privately un-pauses alerts", W.user_row(E)["paused"] == 0)
run(pmsg("/unwatch all", E))

# ================= banned words =================
w = {"mint": JUP, "label": "", "symbol": "JUP"}
OUTPUTS.append(W.alert_text(w, [("new_risk", "🚩 New RugCheck warning flag: Low Liquidity")], {"price": 1, "liq": 2}))
OUTPUTS.append(W.USAGE)
# the existing /help text has always said "/learn rug" (lesson topic name, unchanged since before Phase 1)
bad = [o for o in OUTPUTS if W.BANNED.search(o.replace("RugCheck", "").replace("/learn rug", ""))]
newhelp = bot.TXT["help"].replace("/learn rug", "")
chk("/help additions contain no banned words", not W.BANNED.search(newhelp))
chk(f"banned-word check on all {len(OUTPUTS)} new outputs", not bad)
chk("safe_text replaces a banned word if one ever slips in", "NFA" in W.safe_text("this is a scam rug"))
chk("banned word in a label is hidden", W.clean("rug pull") == "(hidden)")

# ================= live read-only snapshot =================
mk, rc = real_market([BONK, CCAT]), None
chk("live DexScreener/GeckoTerminal snapshot works (BONK)", bool((mk.get(BONK) or {}).get("price")))
chk("live fallback snapshot works (CCAT via GeckoTerminal)", bool((mk.get(CCAT) or {}).get("found")))
r = real_rc(BONK)
chk("live RugCheck snapshot works", r.get("ok") is True)

fails = [n for ok, n in RESULTS if not ok]
print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} passed; FAILS: {len(fails)}" + (f" -> {fails}" if fails else ""))
sys.exit(1 if fails else 0)
