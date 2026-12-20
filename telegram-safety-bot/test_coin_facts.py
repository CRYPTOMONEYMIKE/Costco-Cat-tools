"""'Check my coin' (/mycoin) tests. Telegram mocked (nothing is sent), temp state, the live bot is never touched, config.json is never modified (a temp copy is used).
   python3 test_coin_facts.py            gating/limits/redirect/usage/EVM/error-refund logic with the fact-sheet builder stubbed
   python3 test_coin_facts.py --live     also builds one REAL fact sheet through the subprocess (read-only public data) and checks the wording"""
import os, sys, time, json, tempfile
os.environ["DRY_RUN"] = "1"
import bot, coin_facts as CF
tmp = tempfile.mkdtemp()
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH"):
    setattr(bot, k, os.path.join(tmp, os.path.basename(getattr(bot, k))))
real_cfg = json.load(open(CF.CFG_PATH)); tcfg = os.path.join(tmp, "config.json"); CF.CFG_PATH = tcfg
CF.DIR = os.path.join(tmp, "cf"); CF.USAGE = os.path.join(CF.DIR, "usage.json"); CF.LOGF = os.path.join(CF.DIR, "cf.log")
def setcfg(**kw):
    c = dict(real_cfg); c["coin_facts"] = kw; json.dump(c, open(tcfg, "w"))
SENT = []
bot.send = lambda text, why, reply_to=None, thread=None: SENT.append((why, reply_to, thread, text)) or {"ok": True}
bot.api = lambda m, **p: {"ok": True, "result": [{"user": {"id": 1}}]}
T = bot.topic_id("contract_scans"); assert T, T
ADMIN, MEMBER, MEMBER2 = 1, 42, 43
MINT = "BQn2Wz514RzRoMSg32wAa8YZa4xDvNSzh127SmYYpump"
mid = [2000]
def msg(text, uid, thread=T):
    mid[0] += 1
    d = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"}, "from": {"id": uid, "first_name": "Bob", "username": f"bob{uid}"}, "text": text}
    if thread: d["is_topic_message"] = True; d["message_thread_id"] = thread
    return {"update_id": mid[0], "message": d}
def send(text, uid, thread=T, wait=True):
    SENT.clear(); st = {"offset": 0, "cooldowns": {}}
    bot.process(st, msg(text, uid, thread))
    if wait:
        for t in list(__import__("threading").enumerate()):
            if t is not __import__("threading").current_thread() and t.daemon and t.name.startswith("Thread"): t.join(5)
    return list(SENT)
fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra)[:300] if not cond else "")); cond or fails.append(name)
STUB = "STUB FACTS\nNFA"
CF.run_core = lambda mint, timeout: STUB
check("shipped config has the command OFF", real_cfg.get("coin_facts", {}).get("mode") == "off", real_cfg.get("coin_facts"))
check("bot.py hook present", bot.coin_facts is CF)
setcfg(mode="off")
check("mode off: member silent", send(f"/mycoin {MINT}", MEMBER) == [])
check("mode off: admin silent", send(f"/mycoin {MINT}", ADMIN) == [])
check("mode off: a CA with the command is not treated as shilling (no moderation action)", bot.CMD_SHAPE.match(f"/mycoin {MINT}") is not None)
setcfg(mode="admins")
check("admins mode: member silent", send(f"/mycoin {MINT}", MEMBER) == [])
r = send(f"/mycoin {MINT}", ADMIN); check("admins mode: admin served in the scans topic thread", len(r) == 1 and r[0][0] == "command:/mycoin" and r[0][2] == T and r[0][1] and r[0][3] == STUB, r)
r = send(f"/mycoin {MINT}", ADMIN, thread=2171); check("other topic -> redirect to Contract Scans", len(r) == 1 and r[0][0].endswith("redirect") and "Contract Scans" in r[0][3], r)
CF._cool.clear(); r = send("/mycoin", ADMIN); check("no CA -> usage", len(r) == 1 and "Usage" in r[0][3], r)
CF._cool.clear(); r = send("/mycoin 0x" + "ab" * 20, ADMIN); check("EVM address -> Solana only", len(r) == 1 and "Solana coins only" in r[0][3], r)
setcfg(mode="public", per_user_gap_s=0, per_user_daily=2, global_daily_cap=3)
os.remove(CF.USAGE); CF._cool.clear()
r = send(f"/mycoin {MINT}", MEMBER); check("public: member served", len(r) == 1 and r[0][3] == STUB, r)
r = send(f"/mycoin {MINT}", MEMBER); check("public: 2nd served", len(r) == 1 and r[0][3] == STUB, r)
CF._cool.clear(); r = send(f"/mycoin {MINT}", MEMBER); check("public: 3rd -> daily limit msg", len(r) == 1 and r[0][0].endswith("limit"), r)
r = send(f"/mycoin {MINT}", MEMBER2); check("public: other member served (global 3rd)", len(r) == 1 and r[0][3] == STUB, r)
CF._cool.clear(); r = send(f"/mycoin {MINT}", 99); check("global cap -> resting msg", len(r) == 1 and r[0][0].endswith("cap"), r)
CF._cool.clear(); r = send(f"/mycoin {MINT}", ADMIN); check("admin exempt from per-user limit, but global cap still applies", len(r) == 1 and r[0][0].endswith("cap"), r)
# error refund
setcfg(mode="public", per_user_gap_s=0, per_user_daily=1, global_daily_cap=50); CF.run_core = lambda m, t: None; CF._cache.clear()
if os.path.exists(CF.USAGE): os.remove(CF.USAGE)
r = send(f"/mycoin {MINT}", 77); check("fetch failure -> friendly error", len(r) == 1 and r[0][0].endswith("error"), r)
CF.run_core = lambda m, t: STUB; r = send(f"/mycoin {MINT}", 77); check("failed lookup did not use the daily lookup", len(r) == 1 and r[0][3] == STUB, r)
# gap
setcfg(mode="public", per_user_gap_s=300, per_user_daily=5, global_daily_cap=50); CF._cool.clear()
r = send(f"/mycoin {MINT}", 78); r2 = send(f"/mycoin {MINT}", 78); check("gap between lookups enforced", len(r) == 1 and len(r2) == 1 and r2[0][0].endswith("gap"), (r, r2))
# the subprocess env never carries the Telegram token
import subprocess
captured = {}
orig = subprocess.run
def fake_run(*a, **k): captured.update(k.get("env") or {}); raise RuntimeError("stop")
subprocess.run = fake_run; os.environ["TELEGRAM_BOT_TOKEN"] = "SECRET"; os.environ["HELIUS_API_KEY"] = "SECRET2"
orig_core = None
import importlib; importlib.reload(CF); CF.CFG_PATH = tcfg
CF.run_core("x" * 40, 5); subprocess.run = orig
check("subprocess env minimal (no tokens/keys passed on)", captured and "TELEGRAM_BOT_TOKEN" not in captured and "HELIUS_API_KEY" not in captured, captured)
if "--live" in sys.argv:
    CF.run_core = CF.__dict__["run_core"]
    txt = CF.run_core(MINT, 60)
    check("live: fact sheet built", bool(txt) and "Coin facts" in txt, txt)
    check("live: has NFA + not affiliated + links only ours", txt and "NFA" in txt and "not affiliated with Costco" in txt and "costcocat.com" in txt and "t.me/costcopussycat" in txt)
    check("live: no verdict words", txt and not any(w in txt.lower() for w in ("scam", "paid", "safe ", "buy now", "sell now")))
    print(txt)
print("\nFAILED: %s" % fails if fails else "\nALL PASS"); sys.exit(1 if fails else 0)
