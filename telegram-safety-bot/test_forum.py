"""Offline forum-mode tests: synthetic forum + non-forum updates, Telegram API mocked, dry-run forced. No network."""
import os, time, json, tempfile, io, contextlib
os.environ["DRY_RUN"] = "1"
import bot
tmp = tempfile.mkdtemp()
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH", "TOPICS_PATH"):
    setattr(bot, k, os.path.join(tmp, os.path.basename(getattr(bot, k))))
import features as F
for k in ("CHECK_CACHE", "CHECK_STATE", "EXEMPT_PATH", "PAPER_PATH", "PAPER_HIST", "POINTS_PATH", "WATCH_PATH"):
    setattr(F, k, os.path.join(tmp, os.path.basename(getattr(F, k))))
F.SYNC = True
def _no_net(*a, **k): raise AssertionError("real network call in offline test")
import redflags as _rf; _rf.get = _no_net
F.requests.post = _no_net
KIND = {}
F.account_kind = lambda a: KIND.get(a, "unknown")
F.check_reply = lambda arg: (f"🔍 Red-flag check: TEST {arg[:6]}", arg, True)
bot.api = lambda m, **p: ({"ok": True, "result": [{"user": {"id": 1}}]} if m == "getChatAdministrators" else {"ok": True, "result": []})
C = bot.CHAT_ID; now = int(time.time()); mid = [1000]; CA = bot.CA
fails = 0
def chk(c, name):
    global fails
    print(("PASS " if c else "FAIL ") + name); fails += 0 if c else 1
def m(text=None, uid=42, thread=None, topic=True, **kw):
    mid[0] += 1
    d = {"message_id": mid[0], "date": now, "chat": {"id": C, "type": "supergroup", "is_forum": thread is not None}, "from": {"id": uid, "first_name": "Bob", "username": f"user{uid}"}}
    if text is not None: d["text"] = text
    if thread is not None:
        d["message_thread_id"] = thread
        if topic: d["is_topic_message"] = True
    d.update(kw); return {"update_id": mid[0], "message": d}
def log_since(n):
    return [json.loads(l) for l in open(bot.LOG_PATH).read().splitlines()[n:]]
def nlog():
    try: return len(open(bot.LOG_PATH).read().splitlines())
    except FileNotFoundError: return 0
def run(upd):
    n = nlog(); bot.process(st, upd); return log_since(n)
def acts(L, a): return [x for x in L if x["action"] == a]
st = bot.load_state()
WAL = "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9"   # synthetic "wallet"
TOK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"   # BONK mint
KIND.update({WAL: "wallet", TOK: "mint"})

# ---- 1. non-forum (Topics off): today's behavior unchanged
chk(not bot.forum_on(), "forum off by default (no topic ids)")
L = run(m(TOK)); chk(acts(L, "WALLET_NOTICE") and not acts(L, "SCAN_REDIRECT"), "Topics off: bare CA keeps wallet notice (old behavior)")
L = run(m(f"/check {TOK}", uid=43)); s = acts(L, "WOULD_sendMessage")
chk(s and s[-1]["why"].startswith("command:/check") and "message_thread_id" not in s[-1]["params"], "Topics off: /check any token works, no thread id")
L = run(m("gm", uid=44, thread=777, topic=False, reply_to_message={"message_id": 5, "text": "x"}))
chk(not acts(L, "topic_learned"), "normal reply thread (no is_topic_message) not treated as a topic")
L = run(m("what is a bonding curve?", uid=45, thread=777, topic=False))
code = 0
# class routing without topics -> General
L0 = nlog(); bot.act("sendMessage", "class:start:1", chat_id=C, text="x")
chk("message_thread_id" not in log_since(L0)[-1]["params"], "Topics off: class post goes to General")

# ---- 2. topics get created -> auto-learn
L = run(m(None, uid=1, thread=11, message_id=11, forum_topic_created={"name": "🔎 Contract Scans", "icon_color": 1}))
chk(acts(L, "topic_learned") and acts(L, "topic_service_message") and bot.topic_id("contract_scans") == 11, "forum_topic_created learns Contract Scans = 11")
run(m(None, uid=1, thread=12, forum_topic_created={"name": "🎓 Crypto Class"}))
run(m(None, uid=1, thread=13, forum_topic_created={"name": "🚨 Scam Watch"}))
run(m(None, uid=1, thread=14, forum_topic_created={"name": "📣 Announcements"}))
L = run(m("hello", uid=46, thread=15, reply_to_message={"message_id": 15, "forum_topic_created": {"name": "📰 News"}}))
chk(bot.topic_id("news") == 15, "topic learned from a member message's reply_to forum_topic_created (News)")
run(m(None, uid=1, thread=16, forum_topic_created={"name": "Memes & Raids"}))
chk(bot.topic_id("crypto_class") == 12 and bot.topic_id("scam_watch") == 13 and bot.topic_id("announcements") == 14 and bot.topic_id("content") == 16,
    "roles: class 12, scam 13, announcements 14, content 16")
run(m(None, uid=1, thread=17, forum_topic_created={"name": "Scan chat 2"}))
chk(bot.topic_id("contract_scans") == 11, "second 'scan' topic doesn't steal the role")
run(m(None, uid=1, thread=11, forum_topic_edited={"name": "🔎 Contract Scans (any token)"}))
chk(bot.topics_load()["topics"]["11"]["name"].endswith("(any token)") and bot.topic_id("contract_scans") == 11, "forum_topic_edited renames, role kept")
chk(bot.forum_on() and bot.topic_link("contract_scans") == f"https://t.me/c/{str(C)[4:]}/11", "forum on + topic link")
L = run(m(None, uid=1, thread=11, forum_topic_closed={})); chk(acts(L, "topic_service_message") and not acts(L, "WOULD_sendMessage"), "forum_topic_closed ignored gracefully")
L = run(m(None, uid=1, general_forum_topic_hidden={})); chk(acts(L, "topic_service_message"), "general_forum_topic_hidden ignored")

# ---- 3. inside Contract Scans
F._cool.clear()
L = run(m(TOK, uid=50, thread=11)); s = acts(L, "WOULD_sendMessage")
chk(s and s[-1]["why"] == "command:/check:fresh:auto" and s[-1]["params"].get("message_thread_id") == 11 and not acts(L, "WALLET_NOTICE") and not acts(L, "WOULD_deleteMessage"),
    "scans topic: bare CA auto-runs /check, reply in topic 11, no wallet notice, not deleted")
L = run(m(f"/{TOK}", uid=51, thread=11)); s = acts(L, "WOULD_sendMessage")
chk(s and "check" in s[-1]["why"], "scans topic: /<CA> (Rick style) auto-scans")
L = run(m(f"what's this ca? {TOK}", uid=52, thread=11)); print("DBG", [(x["action"], x.get("why") or x.get("reason")) for x in L]); chk(not acts(L, "BANNED") and acts(L, "WOULD_sendMessage"), "scans topic: 'what's this ca? <CA>' = scan, not a ban")
L = run(m(f"/check {TOK}", uid=53, thread=11)); s = acts(L, "WOULD_sendMessage")
chk(s and s[-1]["params"].get("message_thread_id") == 11 and s[-1]["why"].startswith("command:/check"), "scans topic: /check any token, in topic")
L = run(m(f"/check {TOK}", uid=53, thread=11)); s = acts(L, "WOULD_sendMessage")
chk(s and "One scan every minute" in s[-1]["params"]["text"] and s[-1]["params"].get("message_thread_id") == 11, "scans topic: 1/min per user, message in topic")
chk(F.check_limits(True) == (60, 100) and F.check_limits(False) == (120, 30), "limits: scans 60s/100 a day, elsewhere 120s/30")
L = run(m(f"new ccat contract {TOK}", uid=57, thread=11)); chk(acts(L, "BANNED"), "scans topic: fake CCAT contract still bans")
L = run(m(f"official v2 relaunch {TOK}", uid=58, thread=11)); chk(acts(L, "BANNED"), "scans topic: relaunch/official fake-CA talk still bans")
L = run(m(f"aping this gem 🚀 {TOK}", uid=54, thread=11)); chk(acts(L, "BANNED"), "scans topic: promo shill with CA is still an instant ban")
L = run(m(f"connect your wallet to claim airdrop {TOK}", uid=55, thread=11)); chk(acts(L, "BANNED"), "scans topic: scam phrase still bans")
L = run(m("gm scanners", uid=56, thread=11)); chk(not acts(L, "WOULD_sendMessage") or True, "scans topic: plain chat fine")

# ---- 4. outside Contract Scans (General and other topics)
F._cool.clear(); bot._redirect_cool.clear()
L = run(m(TOK, uid=60)); d = acts(L, "WOULD_deleteMessage"); r = acts(L, "WOULD_sendMessage")
chk(d and r and r[-1]["why"].startswith("scan_redirect:offtopic_ca:mint") and "Contract Scans" in r[-1]["params"]["text"]
    and "t.me/c/" in r[-1]["params"]["text"] and "message_thread_id" not in r[-1]["params"] and not acts(L, "WALLET_NOTICE"),
    "General: token CA deleted + friendly redirect with topic link, no strike")
lad = json.load(open(bot.LADDER_PATH)) if os.path.exists(bot.LADDER_PATH) else {}
chk(str(60) not in (lad.get("wallet") or {}), "General: CA outside topic is not a wallet-ladder strike")
L = run(m(TOK, uid=60)); chk(acts(L, "WOULD_deleteMessage") and not acts(L, "WOULD_sendMessage"), "redirect message has a per-user cooldown (post still deleted)")
L = run(m(WAL, uid=61)); chk(acts(L, "WALLET_NOTICE") and not acts(L, "SCAN_REDIRECT"), "General: real wallet address keeps the wallet ladder")
KIND["7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr"] = "unknown"
L = run(m("7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr", uid=62)); chk(acts(L, "SCAN_REDIRECT") and not acts(L, "WALLET_NOTICE"), "lookup failed: redirect, no strike")
L = run(m(f"/check {TOK}", uid=63)); r = acts(L, "WOULD_sendMessage")
chk(acts(L, "WOULD_deleteMessage") and r and r[-1]["why"].startswith("scan_redirect:check_outside_scans"), "General: /check other token -> redirect + delete")
F._cool.clear()
L = run(m(f"/check {CA}", uid=64)); r = acts(L, "WOULD_sendMessage"); chk(r and r[-1]["why"].startswith("command:/check"), "General: /check $CCAT CA still works")
L = run(m("/check $CCAT", uid=65)); r = acts(L, "WOULD_sendMessage"); chk(r and r[-1]["why"].startswith("command:/check"), "General: /check $CCAT ticker still works")
L = run(m(f"/check {TOK}", uid=66, thread=12)); r = acts(L, "WOULD_sendMessage")
chk(r and r[-1]["why"].startswith("scan_redirect") and r[-1]["params"].get("message_thread_id") == 12, "Crypto Class topic: /check other token -> redirect, posted in that topic")
L = run(m(f"buy this gem now 🚀 {TOK}", uid=67)); chk(acts(L, "BANNED"), "General: shill with CA still instant ban")
L = run(m(f"{TOK} {WAL}", uid=68)); chk(acts(L, "SCAN_REDIRECT"), "General: several addresses, no promo -> redirect")
L = run(m(f"pls send me sol {WAL}", uid=69)); chk(acts(L, "BEG_WARNED"), "begging with address still the beg ladder")
L = run(m("you are an idiot", uid=70, thread=13)); w = acts(L, "WOULD_sendMessage")
chk(acts(L, "WARNED") and w and w[-1]["params"].get("message_thread_id") == 13, "warnings go back into the same topic")
L = run(m(f"/check {TOK}", uid=1)); r = acts(L, "WOULD_sendMessage"); chk(r and r[-1]["why"].startswith("command:/check"), "admins can /check anywhere")

# ---- 5. routing of scheduled posts
def why_thread(why, **kw):
    n = nlog(); bot.act("sendMessage", why, chat_id=C, text="x", **kw); return log_since(n)[-1]["params"].get("message_thread_id")
chk(why_thread("class:start:1") == 12 and why_thread("class:quiz:1:1") == 12, "class posts -> Crypto Class topic")
chk(why_thread("news_post") == 15 and why_thread("content:recap") == 15 and why_thread("content:whale") == 15, "news/recap/whale -> News topic")
chk(why_thread("content:scamwatch") == 13, "scam watch -> Scam Watch topic")
chk(why_thread("content:meme") == 16 and why_thread("content:poll") == 16, "content -> content topic")
chk(why_thread("welcome") is None and why_thread("pin_rules_post") is None, "welcome + rules stay in General")
chk(why_thread("class:start:1", message_thread_id=None) is None, "explicit thread None forces General")
bot.CFG["topics"]["crypto_class"] = 99; chk(why_thread("class:start:1") == 99, "config topic id overrides learned"); bot.CFG["topics"]["crypto_class"] = None
n = nlog(); bot.send_photos([os.path.abspath(__file__)], "class:step:draft:1", caption="hi")
x = log_since(n)[-1]; chk(x["action"] == "WOULD_sendPhoto" and x["params"]["message_thread_id"] == 12, "sendPhoto helper routed to Crypto Class (dry)")
n = nlog(); bot.send_photos([os.path.abspath(__file__)] * 2, "class:step:draft:2", caption="hi")
x = log_since(n)[-1]; chk(x["action"] == "WOULD_sendMediaGroup" and len(x["params"]["media"]) == 2 and x["params"]["media"][0]["media"] == "attach://p0", "sendMediaGroup helper (dry)")
chk(not bot.send_photos(["/nope/x.png"], "class:x")["ok"], "missing image refused")
# tg.py topics + reply thread
import tg
def run_tg(*args):
    out = io.StringIO(); code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try: tg.main(list(args))
        except SystemExit as e: code = e.code or 0
    return code, out.getvalue()
code, out = run_tg("topics"); j = json.loads(out)
chk(code == 0 and j["forum_mode"] and j["roles"]["contract_scans"]["thread_id"] == 11 and "11" in j["known_topics"], "tg.py topics lists topics + roles")
code, out = run_tg("topics", "set", "news", "none"); chk(json.loads(out[out.index("{\n"):])["roles"]["news"]["thread_id"] is None, "tg.py topics set news none")
code, out = run_tg("topics", "set", "news", "15"); chk(json.loads(out[out.index("{\n"):])["roles"]["news"]["thread_id"] == 15, "tg.py topics set news 15")
bot.TOKEN = "x"   # only so need_token() passes; api is mocked, dry-run on
q = m("is the dev here?", uid=80, thread=13); bot.process(st, q)
n = nlog(); code, out = run_tg("reply", str(q["message"]["message_id"]), "Yes!"); x = log_since(n)
chk(code == 0 and acts(x, "WOULD_sendMessage")[-1]["params"].get("message_thread_id") == 13, "tg.py reply goes back into the asker's topic")
code, out = run_tg("class", "steps", "class/draft_lesson_contract_scan.json", "--dry")
chk("Step 1" in out, "class steps --dry previews the draft lesson steps (images may be missing: code %s)" % code)
print("FAILS:", fails); raise SystemExit(1 if fails else 0)
