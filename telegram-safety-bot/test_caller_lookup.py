"""Caller lookup tests. Telegram mocked (nothing is sent), state in a temp dir, bot never touched.
   python3 test_caller_lookup.py            gating/limits/queue/quiet/cache logic (cache seeded with a stub result)
   python3 test_caller_lookup.py --live     also runs 3 real handles end-to-end (real posts files + real market data)"""
import os, sys, time, json, tempfile, shutil
os.environ["DRY_RUN"] = "1"
import bot, caller_lookup as CL
tmp = tempfile.mkdtemp()
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH"):
    setattr(bot, k, os.path.join(tmp, os.path.basename(getattr(bot, k))))
real_cfg = json.load(open(CL.CFG_PATH))
tcfg = os.path.join(tmp, "config.json"); CL.CFG_PATH = tcfg
def setcfg(**kw):
    c = dict(real_cfg); c["caller_lookup"] = kw; json.dump(c, open(tcfg, "w"))
for n in ("DIR", "QUEUE", "USAGE", "BUDGET", "SYMCACHE", "LOGF"):
    v = getattr(CL, n); setattr(CL, n, os.path.join(tmp, "caller") if n == "DIR" else os.path.join(tmp, "caller", os.path.basename(v)))
os.makedirs(os.path.join(tmp, "caller", "cache"))
SENT = []
bot.send = lambda text, why, reply_to=None, thread=None: SENT.append((why, reply_to, thread, text)) or {"ok": True}
bot.api = lambda m, **p: {"ok": True, "result": [{"user": {"id": 1}}]}
T = bot.topic_id("caller_receipts"); assert T == 2980, T
ADMIN, MEMBER, MEMBER2 = 1, 42, 43
mid = [1000]
def msg(text, uid, thread=T):
    mid[0] += 1
    d = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"}, "from": {"id": uid, "first_name": "Bob", "username": f"u{uid}"}, "text": text}
    if thread: d["is_topic_message"] = True; d["message_thread_id"] = thread
    return {"update_id": mid[0], "message": d}
def send(text, uid, thread=T):
    SENT.clear(); st = {"offset": 0, "cooldowns": {}}
    bot.process(st, msg(text, uid, thread)); return list(SENT)
fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if not cond else "")); cond or fails.append(name)
CL.in_quiet = lambda ts=None: False
stub = {"handle": "StubCaller", "text": "STUB RESULT\n\n" + CL.DISCLAIMER, "fetched_at": time.time(), "history_days": 14, "calls": [], "coverage": {}}

setcfg(mode="off")
check("mode off: member silent", send("/caller StubCaller", MEMBER) == [])
check("mode off: admin silent", send("/caller StubCaller", ADMIN) == [])
setcfg(mode="admins")
check("admins mode: member silent", send("/caller StubCaller", MEMBER) == [])
r = send("/caller StubCaller", ADMIN, thread=2171); check("admin in other topic -> redirect", len(r) == 1 and "Caller Receipts" in r[0][3] and r[0][0].endswith("redirect"), r)
r = send("/caller", ADMIN); check("no handle -> usage", len(r) == 1 and "Usage" in r[0][3], r)
CL._cool.clear(); r = send("/caller not a handle!!!!!!!!!!!!!!!!", ADMIN); check("bad handle -> usage", len(r) == 1 and "Usage" in r[0][3], r)
r = send("/caller @StubCaller", ADMIN); check("admin request -> queued ack, in thread", len(r) == 1 and r[0][0].endswith("queued") and r[0][2] == T, r)
check("queue has 1", len(CL.read_queue()) == 1)
SENT.clear(); CL.tick(bot); check("tick: no result yet -> nothing sent", SENT == [])
CL.jsave(CL.cache_path("StubCaller"), stub)
SENT.clear(); CL.tick(bot); check("tick: result posted as reply in topic", len(SENT) == 1 and SENT[0][2] == T and SENT[0][1] and "STUB RESULT" in SENT[0][3], SENT)
SENT.clear(); CL.tick(bot); check("tick: not posted twice", SENT == [])
r = send("/caller StubCaller", ADMIN); check("cache hit replies at once", len(r) == 1 and r[0][0].endswith("cached"), r)
# public mode: member limits
setcfg(mode="public")
r = send("/caller StubCaller", MEMBER); check("public: member 1st request served (cache)", len(r) == 1 and r[0][0].endswith("cached"), r)
r = send("/caller StubCaller", MEMBER); check("public: member 2nd same day -> limit msg", len(r) == 1 and r[0][0].endswith("limit"), r)
r = send("/caller Other", MEMBER2); check("public: other member queued", len(r) == 1 and r[0][0].endswith("queued"), r)
r = send("/caller StubCaller", ADMIN); check("admin exempt from limit", len(r) == 1, r)
# quiet hours
CL.in_quiet = lambda ts=None: True
r = send("/caller SomeoneNew", 44); check("quiet hours: queued with 6 AM notice", len(r) == 1 and "after 6 AM PT" in r[0][3], r)
CL.jsave(CL.cache_path("SomeoneNew"), dict(stub, handle="SomeoneNew", text="NEW RESULT"))
SENT.clear(); CL.tick(bot); check("quiet hours: nothing posted", SENT == [])
r = send("/caller StubCaller", 45); check("quiet hours: even cache hit is queued", len(r) == 1 and r[0][0].endswith("queued"), r)
CL.in_quiet = lambda ts=None: False
SENT.clear(); CL.tick(bot); check("after 6 AM: queued results posted", len(SENT) == 2, [s[3][:30] for s in SENT])
# queue full
setcfg(mode="public", max_queue=1)
CL.in_quiet = lambda ts=None: False
send("/caller Q1", 50); r = send("/caller Q2", 51); check("queue full message, usage not consumed", len(r) == 1 and r[0][0].endswith("queuefull") and CL.usage_used(51) == 0, r)
# holder tier switch (off by default)
setcfg(mode="public", tiers={"holder": {"enabled": True, "user_ids": [777]}})
check("holder tier: gets 30d + 3/day when enabled", CL.tier_for(777) == "holder" and CL.tier_cfg("holder")["history_days"] == 30 and CL.tier_for(42) == "free")
setcfg(mode="public"); check("holder tier off by default", CL.tier_for(777) == "free")
# expiry refunds usage
setcfg(mode="public", request_timeout_hours=0.0001, max_queue=25)
send("/caller NeverFetched", 60); time.sleep(1); SENT.clear(); CL.tick(bot)
check("stale request expires + refund", any("NeverFetched" in x[3] and "didn't count" in x[3] for x in SENT) and CL.usage_used(60) == 0, SENT)
# unit: parse + classify
check("parse @handle", CL.parse_handle("@Foo_1") == "Foo_1" and CL.parse_handle("@Foo_1 extra") is None and CL.parse_handle("x.com/Foo/status/1") == "Foo" and CL.parse_handle("a b") is None and CL.parse_handle("!!") is None)
check("classify: exit/bear not a call", CL.classify_post({"text": "sold all my $SOL here"})[1] == "bearish_or_exit")
check("classify: buy cashtag is a call", CL.classify_post({"text": "Been buying $INJ here"})[0] == [("tick", "INJ")])
check("classify: retweet skipped", CL.classify_post({"text": "x", "referenced_tweets": [{"type": "retweeted"}]})[1] == "retweet")
check("classify: equities excluded", CL.classify_post({"text": "buying $NVDA calls"})[1] == "no_token")

if "--live" in sys.argv:
    print("\n=== LIVE end-to-end (real posts files, real CoinGecko/GeckoTerminal/DexScreener data) ===")
    setcfg(mode="admins")
    CL.in_quiet = lambda ts=None: False
    P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "caller/posts")
    for h in ("CryptoGodJohn", "CryptoWizardd", "Dev_Call11"):
        r = send(f"/caller @{h}", ADMIN); print("request ->", r[0][3])
    for h, trunc in (("CryptoGodJohn", False), ("CryptoWizardd", False), ("Dev_Call11", True)):
        CL.cli(["ingest", h, os.path.join(P, f"P_{h}.json")] + (["--truncated"] if trunc else []))
    SENT.clear(); CL.tick(bot)
    print("\n##### FREE tier (14 days): tick posted", len(SENT), "replies; topics:", {s[2] for s in SENT})
    for s in SENT: print("\n----- reply to message", s[1], "in thread", s[2], "[" + s[0] + "]\n" + s[3])
    print("\n##### HOLDER tier preview (30 days, tier switched on for one test user)")
    setcfg(mode="admins", tiers={"holder": {"enabled": True, "user_ids": [ADMIN]}})
    r = send("/caller CryptoGodJohn", ADMIN); print("request ->", r[0][3] if r else r)
    CL.cli(["ingest", "CryptoGodJohn", os.path.join(P, "P_CryptoGodJohn.json")])
    SENT.clear(); CL.tick(bot)
    print("\n[holder tick replies:", len(SENT), "]")
print("\nFAILS:", fails or "none"); shutil.rmtree(tmp, ignore_errors=True); sys.exit(1 if fails else 0)
