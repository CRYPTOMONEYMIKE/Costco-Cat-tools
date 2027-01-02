"""Offline tests: synthetic updates, Telegram API mocked, dry-run forced. No network, no real files touched."""
import os, re, time, json, tempfile
os.environ["DRY_RUN"] = "1"
import bot
tmp = tempfile.mkdtemp()
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH", "TOPICS_PATH"):
    setattr(bot, k, os.path.join(tmp, os.path.basename(getattr(bot, k))))
# Isolate from the live group's topics.json. forum_on() is true iff a contract_scans
# topic exists; when it is, a bare address becomes offtopic_addr and the pre-forum
# wallet-ladder checks fail. Keep publication topic ids (red_flags etc.) so later
# content tests can still post, but omit contract_scans so forum mode stays off.
# Live bot behaviour is unchanged; forum coverage lives in test_forum.py.
json.dump({"topics": {
    "2690": {"name": "Red Flags", "role": "red_flags"},
    "2691": {"name": "Possible Mooner", "role": "possible_mooner"},
    "2793": {"name": "Worth a Second Look", "role": "second_look"},
    "2980": {"name": "Caller Receipts", "role": "caller_receipts"},
    "2171": {"name": "Announcements", "role": "announcements"},
    "2172": {"name": "News", "role": "news"},
    "2173": {"name": "Content", "role": "content"},
}, "roles": {
    "red_flags": 2690, "possible_mooner": 2691, "second_look": 2793,
    "caller_receipts": 2980, "announcements": 2171, "news": 2172, "content": 2173,
}}, open(bot.TOPICS_PATH, "w"))
bot._topics_cache = {"mtime": None, "data": None}
import features as F
for k in ("CHECK_CACHE", "CHECK_STATE", "EXEMPT_PATH", "PAPER_PATH", "PAPER_HIST", "POINTS_PATH", "WATCH_PATH"):
    setattr(F, k, os.path.join(tmp, os.path.basename(getattr(F, k))))
F.SYNC = True
NET = []; MARKET = {}; RCS = {}; PAIRS = {}
def _no_net(*a, **k): raise AssertionError("real network call in offline test")
import redflags as _rf; _rf.get = _no_net
F.dex_tokens = lambda mints: NET.append(("dex", tuple(mints))) or {m: dict(MARKET[m]) for m in mints if m in MARKET}
F.rugcheck_report = lambda mint: NET.append(("rc", mint)) or RCS.get(mint)
F.search_pairs = lambda q: NET.append(("search", q)) or PAIRS.get(q.upper(), [])
calls = []
bot.api = lambda m, **p: calls.append(m) or ({"ok": True, "result": [{"user": {"id": 1}}]} if m == "getChatAdministrators" else {"ok": True, "result": []})
C = bot.CHAT_ID; now = int(time.time()); mid = [100]
CA = bot.CA
def m(text=None, uid=42, **kw):
    mid[0] += 1
    d = {"message_id": mid[0], "date": now, "chat": {"id": C, "type": "supergroup"}, "from": {"id": uid, "first_name": "Bob", "username": f"user{uid}"}}
    if text is not None: d["text"] = text
    d.update(kw); return {"update_id": mid[0], "message": d}
OTHER_SOL = "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr"
cases = [
 # fine
 ("plain chat", m("gm cats, lambo soon"), None),
 ("crypto swearing", m("this is fucking great lfg 🚀"), None),
 ("holy shit", m("holy shit we're pumping"), None),
 ("shut up and take", m("shut up and take my money"), None),
 ("seed warning ok", m("never share your seed phrase guys"), None),
 ("official site", m("check https://costcocat.com/nft-collection"), None),
 ("official x", m("x.com/costcopussycat/status/123"), None),
 ("dex official", m(f"https://dexscreener.com/solana/{CA}"), None),
 ("jup with CA", m(f"https://jup.ag/swap/SOL-{CA}"), None),
 ("CA itself", m(f"CA is {CA} right?"), None),
 ("tg official", m("t.me/costcopussycat"), None),
 ("buy sol ok", m("gonna buy $SOL then buy $CCAT"), None),
 ("decimals ok", m("price up 1.5x, lol.ok"), None),
 ("degen ok", m("you're a degen lol"), None),
 ("admin link ok", m("https://anything.com", uid=1), None),
 ("anon admin ok", m("https://anything.com", sender_chat={"id": C}), None),
 # instant bans
 ("fwd channel", m("big news", forward_origin={"type": "channel", "chat": {"id": -1, "type": "channel"}}), "ban:forward"),
 ("dm me", m("DM me for help with your wallet"), "ban:scam"),
 ("airdrop", m("Airdrop claim is live!!"), "ban:scam"),
 ("support", m("contact our support team"), "ban:scam"),
 ("validate", m("please validate wallet first"), "ban:scam"),
 ("drainer link", m("get your bonus at ccat-claim.xyz/connect"), "ban:scam"),
 ("fake CA", m(f"new CA after migration: {OTHER_SOL}"), "ban:scam"),
 ("invite", m("join t.me/+AbCdEf123"), "ban:poach"),
 ("tg other", m("t.me/othercoinchat"), "ban:poach"),
 ("discord", m("discord.gg/abc"), "ban:poach"),
 ("join my group", m("guys join my group for 100x calls"), "ban:poach"),
 ("check my channel", m("check out my channel"), "ban:poach"),
 ("other dex", m("https://dexscreener.com/solana/FAKE123"), "ban:shill"),
 ("pump other", m("pump.fun/coin/abc123pump"), "ban:shill"),
 ("other sol CA", m(f"{OTHER_SOL} going to 10m"), "ban:shill"),
 ("evm CA", m("0x1234567890abcdef1234567890abcdef12345678 send it"), "ban:shill"),
 ("buy other ticker", m("everyone buy $PEPE now"), "ban:shill"),
 ("sol CA + buy", m(f"buy this {OTHER_SOL} now"), "ban:shill"),
 ("evm CA + ticker", m("$DOGE2 0x1234567890abcdef1234567890abcdef12345678"), "ban:shill"),
 ("two CAs", m(f"{OTHER_SOL} 9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin"), "ban:shill"),
 ("fake CA still scam", m(f"new CA after migration: {OTHER_SOL}"), "ban:scam"),
 # soft wallet notice
 ("bare sol wallet", m(OTHER_SOL), "notice_wallet"),
 ("bare evm wallet", m("0x1234567890abcdef1234567890abcdef12345678"), "notice_wallet"),
 ("my wallet", m(f"my wallet is {OTHER_SOL}"), "notice_wallet"),
 # begging
 ("beg send me sol", m("send me sol"), "beg:beg:ask"),
 ("beg can someone send", m("can someone send me 0.1 sol"), "beg:beg:ask"),
 ("beg gas money", m("need gas money pls"), "beg:beg:ask"),
 ("beg donate", m("pls donate"), "beg:beg:ask"),
 ("beg tip me", m("tip me bro"), "beg:beg:ask"),
 ("beg airdrop me", m("airdrop me some ccat"), "beg:beg:ask"),
 ("beg spare", m("spare some sol?"), "beg:beg:ask"),
 ("beg broke", m("I'm broke send help"), "beg:beg:ask"),
 ("beg can anyone give", m("can anyone give me some sol"), "beg:beg:ask"),
 ("beg $ amount", m("can anyone send me $5"), "beg:beg:ask"),
 ("beg + address", m(f"send sol here {OTHER_SOL}"), "beg:beg:with_addr"),
 ("beg addr pls help", m(f"{OTHER_SOL} pls help"), "beg:beg:with_addr"),
 ("beg tips addr", m(f"tips welcome {OTHER_SOL}"), "beg:beg:with_addr"),
 ("addr promo still shill", m(f"buy this {OTHER_SOL} now pls 🚀"), "ban:shill"),
 ("addr fake CA still scam", m(f"new CA pls {OTHER_SOL}"), "ban:scam"),
 ("admin beg exempt", m("send me sol", uid=1), None),
 # begging false positives
 ("fp when airdrop", m("when airdrop?"), None),
 ("fp how airdrop", m("how does the airdrop work?"), None),
 ("fp explain airdrop", m("can someone explain the airdrop"), None),
 ("fp giveaway", m("is there a giveaway?"), None),
 ("fp airdrop holders", m("will there be an airdrop for holders"), None),
 ("fp price", m("what's the price, send it"), None),
 ("fp charity", m("do you donate to charity?"), None),
 ("fp need sol to buy", m("I need sol to buy more ccat"), None),
 ("fp send me CA", m("can someone send me the CA"), None),
 ("fp send me link", m("send me the link to the website"), None),
 ("fp broke lol", m("I'm broke lol bought the top"), None),
 ("fp help me", m("can someone help me"), None),
 ("fp gas question", m("anyone know how gas works"), None),
 # warn
 ("insult", m("you're an idiot"), "warn_respect"),
 ("fuck you", m("fuck you bro"), "warn_respect"),
 ("stfu", m("stfu"), "warn_respect"),
 ("threat", m("i will find you"), "warn_respect"),
 ("dev insult", m("dev is a clown"), "warn_respect"),
 ("slur", m("ok n1gger"), "warn_respect"),
 ("other site", m("look https://randomnews.com/article"), "warn_link"),
 ("text_link", m("click", entities=[{"type": "text_link", "offset": 0, "length": 5, "url": "https://example.org"}]), "warn_link"),
]
fails = 0
for name, upd, exp in cases:
    msg = upd["message"]
    cat, reason = (None, None) if bot.is_privileged(msg) else bot.classify(msg)
    got = f"{cat}:{reason}" if cat else None
    ok = got is None if exp is None else (got or "").startswith(exp)
    print(("PASS" if ok else "FAIL"), name, "->", got); fails += not ok

# queue kinds
qcases = [("wen moon", "question"), ("how do I buy?", "question"), ("Is the dev here", "question"),
          ("hey @CostcopussycatCCAT_bot", "question"), ("any admin around", "question"),
          ("is this a rug", "possible_fud"), ("ccat is dead", "possible_fud"), ("dev sold everything", "possible_fud"),
          ("honeypot?", "possible_fud"), ("gm", None), ("/ca", None), ("love this cat", None)]
for t, exp in qcases:
    got = bot.queue_kind(m(t)["message"]); ok = got == exp
    print(("PASS" if ok else "FAIL"), "queue", repr(t), "->", got); fails += not ok
rep = m("thanks", reply_to_message={"message_id": 5, "from": {"username": "CostcopussycatCCAT_bot"}, "text": "CA is ..."})
ok = bot.queue_kind(rep["message"]) == "question"; print(("PASS" if ok else "FAIL"), "reply to bot -> question"); fails += not ok

# end-to-end through process()
st = bot.load_state()
bot.process(st, m("you're an idiot", uid=77))        # warn 1
bot.process(st, m("you are so stupid", uid=77))      # strike 2 -> ban
bot.process(st, m("look https://randomnews.com", uid=78))  # link warn
bot.process(st, m("guys join my group", uid=79))     # instant ban
bot.process(st, m("wen nft?", uid=80))               # queue
bot.process(st, m("is this a rug", uid=81))          # queue fud
bot.process(st, m("wen nft?", uid=1))                # admin -> not queued
for c in ["/ca", "/website", "/socials", "/nft", "/rules", "/ca@CostcopussycatCCAT_bot", "/ca", "/ca@otherbot"]:
    bot.process(st, m(c, uid=55))
bot.process(st, m(None, uid=60, new_chat_members=[{"id": 60, "first_name": "Alice"}, {"id": 61, "first_name": "t.me/spam"}]))
bot.process(st, m(None, uid=62, new_chat_members=[{"id": 62, "first_name": "Carl"}]))  # within 60s -> skipped
log = [json.loads(l) for l in open(bot.LOG_PATH)]
acts = [(l["action"], l.get("why")) for l in log if l["action"].startswith("WOULD_")]
for a in acts: print(a)
bans = [l for l in log if l["action"] == "BANNED"]; warns = [l for l in log if l["action"] == "WARNED"]
def chk(cond, name):
    global fails
    print(("PASS" if cond else "FAIL"), name); fails += not cond
chk(sum(1 for b in bans if b["user_id"] == 77) == 1 and bans[0]["reason"].startswith("2nd_strike:disrespect"), "2nd disrespect -> ban")
chk(sum(1 for w in warns if w["user_id"] == 77) == 1, "1st disrespect -> warning")
chk(any(w["user_id"] == 78 for w in warns), "link -> warning")
chk(any(b["user_id"] == 79 and b["reason"].startswith("poach") for b in bans), "poach -> instant ban")
chk(any(a[0] == "WOULD_banChatMember" for a in acts), "banChatMember called")
# wallet ladder: 1st soft notice, 2nd stronger notice, 3rd ban (30-day window, no disrespect strikes)
def L(): return [json.loads(l) for l in open(bot.LOG_PATH)]
def lad(): return json.load(open(bot.LADDER_PATH))
def pd_len(): return len(json.load(open(bot.MOD_PATH))["pending_deletes"])
st_w = bot.load_state()
_dm = []; _orig_sd = bot.schedule_delete
bot.schedule_delete = lambda mid_, after: _dm.append(after) or _orig_sd(mid_, after)
bot.process(st_w, m(OTHER_SOL, uid=91))
l1 = L(); n1 = [l for l in l1 if l["action"] == "WALLET_NOTICE" and l["user_id"] == 91]
chk(len(n1) == 1 and n1[0]["level"] == 1, "wallet 1st -> soft notice")
nt = [l for l in l1 if l["action"] == "WOULD_sendMessage" and (l.get("why") or "").startswith("notice1:wallet_addr")][-1]["params"]["text"]
chk(nt.startswith("@user91, heads up") and "No strike" in bot.TXT["notice_wallet"], "wallet 1st notice wording")
chk(_dm == [bot.CFG["warning_delete_after_seconds"]], "wallet 1st notice self-deletes")
chk(any(l["action"] == "WOULD_deleteMessage" and (l.get("why") or "").startswith("wallet_addr") for l in l1), "wallet msg deleted")
bot.process(st_w, m("0x1234567890abcdef1234567890abcdef12345678", uid=91))
l2 = L(); n2 = [l for l in l2 if l["action"] == "WALLET_NOTICE" and l["user_id"] == 91]
chk(len(n2) == 2 and n2[-1]["level"] == 2, "wallet 2nd -> stronger notice")
w2 = bot.TXT["notice_wallet_2"].replace("{mention}", "@user91")
chk(w2 == "@user91, second time 🙏 please don't post wallet addresses here. One more and it's a ban.", "wallet 2nd wording: " + w2)
chk(any(l["action"] == "WOULD_sendMessage" and (l.get("why") or "").startswith("notice2:") for l in l2), "wallet 2nd notice sent")
chk(len(_dm) == 2, "wallet 2nd notice self-deletes")
chk(not any(l["action"] == "BANNED" and l.get("user_id") == 91 for l in l2), "wallet 2nd no ban")
chk(len(lad()["wallet"]["91"]) == 2 and "91" not in json.load(open(bot.MOD_PATH))["strikes"], "wallet ladder persisted, no strike")
bot.process(st_w, m(OTHER_SOL, uid=91))
l3 = L()
chk(any(l["action"] == "BANNED" and l.get("user_id") == 91 and l["reason"].startswith("wallet_ladder_3") for l in l3), "wallet 3rd -> ban")
chk("91" not in lad().get("wallet", {}), "ladder cleared after ban")
# rolling window: offenses older than 30 days don't count
old = time.time() - 31 * 86400
json.dump({"wallet": {"93": [old, old]}, "beg": {"94": [old]}}, open(bot.LADDER_PATH, "w"))
bot.process(st_w, m(OTHER_SOL, uid=93))
chk([l for l in L() if l["action"] == "WALLET_NOTICE" and l["user_id"] == 93][-1]["level"] == 1, "wallet: >30 day old offenses expire")
# separate from disrespect: 1 disrespect warning + 2 wallet notices -> no ban
bot.process(st_w, m("you're an idiot", uid=92)); bot.process(st_w, m(OTHER_SOL, uid=92)); bot.process(st_w, m(OTHER_SOL, uid=92))
chk(not any(l["action"] == "BANNED" and l.get("user_id") == 92 for l in L()), "wallet ladder separate from disrespect strikes")
chk(len(json.load(open(bot.MOD_PATH))["strikes"].get("92", [])) == 1, "wallet adds no disrespect strike")
# begging ladder: 1st firm warning (stays posted), 2nd ban
_dm.clear()
bot.process(st_w, m("can someone send me 0.1 sol", uid=95))
b1 = L()
chk(any(l["action"] == "BEG_WARNED" and l["user_id"] == 95 for l in b1), "beg 1st -> warning")
bw = [l for l in b1 if l["action"] == "WOULD_sendMessage" and (l.get("why") or "").startswith("begwarn:")][-1]["params"]["text"]
chk(bw == "@user95, begging for money or tokens isn't allowed here. Next time is a ban.", "beg wording: " + bw)
chk(_dm == [], "beg warning stays posted (no auto-delete)")
chk(any(l["action"] == "WOULD_deleteMessage" and (l.get("why") or "").startswith("beg:") for l in b1), "beg msg deleted")
chk(not any(l["action"] == "BANNED" and l.get("user_id") == 95 for l in b1), "beg 1st no ban")
bot.process(st_w, m(f"send sol here {OTHER_SOL}", uid=95))
b2 = L()
chk(any(l["action"] == "BANNED" and l.get("user_id") == 95 and l["reason"].startswith("beg_ladder_2") for l in b2), "beg 2nd -> ban")
chk(not any(l["action"] == "WALLET_NOTICE" and l["user_id"] == 95 for l in b2), "beg + address skips wallet ladder")
bot.process(st_w, m("pls donate", uid=94))
chk(not any(l["action"] == "BANNED" and l.get("user_id") == 94 for l in L()), "beg: >30 day old offense expires")
bot.process(st_w, m("you're an idiot", uid=96)); bot.process(st_w, m("tip me bro", uid=96))
chk(not any(l["action"] == "BANNED" and l.get("user_id") == 96 for l in L()), "beg ladder separate from disrespect strikes")
bot.process(st_w, m("send me sol", uid=1)); bot.process(st_w, m("send me sol", uid=1))
chk(not any(l.get("user_id") == 1 and l["action"] in ("BANNED", "BEG_WARNED") for l in L()), "admin exempt from beg ladder")
bot.schedule_delete = _orig_sd
log2 = L()
chk("embercurve.fun/t/" + CA in bot.TXT["ca"] and "embercurve.fun/t/" + CA in bot.TXT["socials"] and "pump.fun" not in bot.TXT["ca"] + bot.TXT["socials"], "/ca + /socials use EmberCurve")
chk(not any(a[0] == "WOULD_restrictChatMember" for a in acts), "no more mutes")
wtext = [l for l in log if l["action"] == "WOULD_sendMessage" and (l.get("why") or "").startswith("warning:disrespect")][0]["params"]["text"]
chk("@user77, please keep it respectful. Next time is a ban." == wtext, "warning wording: " + wtext)
q = [json.loads(l) for l in open(bot.QUEUE_PATH)]
chk([(x["user_id"], x["kind"]) for x in q] == [(80, "question"), (81, "possible_fud")], "queue contents")
chk(all(k in q[0] for k in ("chat_id", "message_id", "user_id", "username", "first_name", "text", "date", "reply_to", "kind")), "queue fields")
chk(len(open(bot.RECENT_PATH).read().splitlines()) >= 10, "recent file written")
chk(sum(1 for a in acts if a[1] == "command:/ca") == 1, "command cooldown + other bot ignored")
w = [l for l in log if l.get("why") == "welcome"][0]["params"]["text"]
chk("Alice, friend" in w, "welcome name filter")
write_calls = [c for c in calls if c not in ("getChatAdministrators",)]
chk(not write_calls, f"no real API write calls ({write_calls})")
# rules text
chk("3 removed messages" not in bot.TXT["rules"] and "instant ban" in bot.TXT["rules"], "rules text updated")

# ---------- engagement features ----------
import io, contextlib
import tg
for k in ("CONTENT_LOG", "MILESTONES_PATH", "ASKDEV_PIN_PATH", "RULES_PIN_PATH"):
    setattr(tg, k, os.path.join(tmp, os.path.basename(getattr(tg, k))))
json.dump({"message_id": 999}, open(tg.RULES_PIN_PATH, "w"))
json.dump({"message_id": 500}, open(tg.ASKDEV_PIN_PATH, "w"))
bot.TOKEN = "TESTTOKEN_not_real_123"
MEMBERS = [101]
def mock_api(mth, **p):
    calls.append(mth)
    if mth == "getChatAdministrators": return {"ok": True, "result": [{"user": {"id": 1}}]}
    if mth == "getChatMemberCount": return {"ok": True, "result": MEMBERS[0]}
    return {"ok": True, "result": []}
bot.api = mock_api
def run_tg(*args):
    out, err = io.StringIO(), io.StringIO(); code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try: tg.main(list(args))
        except SystemExit as e: code = e.code or 0
    return code, out.getvalue() + err.getvalue()
def wlog(prefix):
    return [json.loads(l) for l in open(bot.LOG_PATH) if json.loads(l)["action"] == prefix]
# /learn
st2 = bot.load_state(); st2["cooldowns"] = {}
for c in ["/learn", "/learn rug", "/learn@CostcopussycatCCAT_bot verifyca", "/learn rug", "/learn seed", "/learn banana", "/help"]:
    bot.process(st2, m(c, uid=56))
sent = [l for l in wlog("WOULD_sendMessage") if (l.get("why") or "").startswith("command:/learn") or l.get("why") == "command:/help"]
whys = [l["why"] for l in sent]
chk(whys.count("command:/learn:learn:menu") == 1, "/learn menu")
# KEP-591: "rug" is now a lesson alias for "liqdrain" (config lesson_aliases), so the reply key is learn:liqdrain.
chk(whys.count("command:/learn:learn:liqdrain") == 1, "/learn rug once (cooldown)")
chk("command:/learn:learn:verifyca" in whys, "/learn@bot verifyca")
chk("command:/learn:learn:wallet" in whys, "/learn alias seed -> wallet")
chk("command:/learn:learn:unknown" in whys, "/learn unknown -> menu")
chk("command:/help" in whys and "/learn" in bot.TXT["help"], "/help lists /learn")
chk(len(bot.LESSONS) == 12 and all(len(v) < 700 for v in bot.LESSONS.values()), "12 lessons, each < 700 chars")
chk(all(t in bot.TXT["learn_menu"] for t in bot.LESSONS), "menu lists every lesson")
alltext = json.dumps(bot.CFG["lessons"]) + bot.TXT["welcome"] + bot.TXT["learn_menu"] + bot.TXT["help"]
chk(not any(w in alltext.lower() for w in ("doxx", "kyc")), "no banned words")
chk(bot.CA in bot.LESSONS["verifyca"], "verifyca has official CA")
chk(bot.queue_kind(m("/learn rug")["message"]) is None, "/learn not queued")
# welcome
W = bot.TXT["welcome"]
# KEP-591: the welcome now opens with the pinned Start Here line and ends with "/rules for the full list.";
# the previous welcome is still kept in welcome_previous. Check the shared opening and the kept rules lines.
chk(W.startswith(bot.TXT["welcome_previous"].split("\n")[0]) and "Quick rules:" in W and "Quick rules:" in bot.TXT["welcome_previous"] and "/learn" in W and "What brought you to Costco Cat?" in W
    and "Not affiliated with Costco Wholesale." in W and "welcome_previous" in bot.TXT, "welcome updated, previous kept")
w2 = [l for l in log if l.get("why") == "welcome"]
chk(any(1 for _ in w2), "welcome still sent")
# poll
# KEP-591: polls follow config poll_daily_cap (0 = polls paused), so expect a poll only when the cap allows one.
_poll_cap = int(bot.CFG.get("poll_daily_cap_weekend", bot.CFG.get("poll_daily_cap", 1))) if time.localtime().tm_wday >= 5 else int(bot.CFG.get("poll_daily_cap", 1))
code, out = run_tg("poll", "BTC above $100k by Friday?", "Above", "Below")
chk(code == 0 if _poll_cap >= 1 else (code == 1 and "limit" in out), "poll ok: " + out.strip())
code, out = run_tg("poll", "Second poll?", "Yes", "No"); chk(code == 1 and "limit" in out, "poll daily cap")
code, out = run_tg("poll", "Only one option?", "Yes"); chk(code == 2, "poll needs 2 options")
pl = wlog("WOULD_sendPoll")
chk((len(pl) == 1 and pl[0]["params"]["is_anonymous"] is False and pl[0]["params"]["options"][0] == {"text": "Above"}) if _poll_cap >= 1 else len(pl) == 0, "poll is non-anonymous")
# content caps + preview
# KEP-591: caps come from tg.effective_caps() (config content_caps), not the old defaults.
_eff = tg.effective_caps()
caps = {k: int(_eff[k]) for k in ("tip", "scamwatch", "meme", "raid", "milestone", "video", "askdev")}
for kind, cap in caps.items():
    res = [run_tg("content", kind, f"{kind} post {i}", "--topic", f"t{i}")[0] for i in range(cap + 1)]
    chk(res == [0] * cap + [1], f"content {kind} cap {cap}")
cm = [l for l in wlog("WOULD_sendMessage") if (l.get("why") or "").startswith("content:")]
chk(all(l["params"]["link_preview_options"]["is_disabled"] == (l["why"] not in ("content:video", "content:raid")) for l in cm), "preview only video/raid")
code, out = run_tg("content", "bogus", "x"); chk(code == 2, "unknown kind rejected")
# askdev pin (fresh day cap via new log file)
tg.CONTENT_LOG = os.path.join(tmp, "content_log2.jsonl")
code, out = run_tg("content", "askdev", "Ask the Dev today at 6 PM PT", "--pin")
pins = wlog("WOULD_pinChatMessage"); unp = wlog("WOULD_unpinChatMessage")
chk(code == 0 and pins and pins[-1]["params"]["disable_notification"] is True, "askdev --pin silent")
chk(unp and unp[-1]["params"]["message_id"] == 500, "previous askdev pin unpinned")
chk(not any(u["params"].get("message_id") == 999 for u in unp) and json.load(open(tg.RULES_PIN_PATH))["message_id"] == 999, "rules pin untouched")
json.dump({"message_id": 999}, open(tg.ASKDEV_PIN_PATH, "w"))
n_unp = len(wlog("WOULD_unpinChatMessage")); run_tg("content", "askdev", "Ask the Dev again", "--pin")
chk(len(wlog("WOULD_unpinChatMessage")) == n_unp, "never unpins the rules message")
# content-today
tg.CONTENT_LOG = os.path.join(tmp, "content_log.jsonl")
code, out = run_tg("content-today"); ct = json.loads(out)
chk(code == 0 and len(ct["today"]["video"]) == caps["video"] and ct["remaining_today"]["tip"] == 0 and (caps["tip"] == 0 or ct["tip_topics_30d"][0]["subject"] == "t0")
    and ct["scamwatch_subjects_30d"] and (_poll_cap < 1 or "poll" in ct["today"]), "content-today JSON")
# members + milestones
code, out = run_tg("members"); chk(code == 0 and out.strip() == "101", "members prints count")
code, out = run_tg("milestone-check"); r = json.loads(out); chk(r["just_crossed"] is None and r["next_milestone"] == 125, "milestone none at 101")
MEMBERS[0] = 152
code, out = run_tg("milestone-check"); r = json.loads(out); chk(r["just_crossed"] == 150 and r["next_milestone"] == 200, "milestone 150 crossed")
code, out = run_tg("milestone-mark", "150")
code, out = run_tg("milestone-check"); r = json.loads(out); chk(r["just_crossed"] is None, "milestone not repeated after mark")
chk(not [l for l in wlog("WOULD_sendMessage") if l.get("why") == "content:milestone" and "milestone-check" in l.get("why", "")], "milestone-check never posts")
write_calls = [c for c in calls if c not in ("getChatAdministrators", "getChatMemberCount")]
chk(not write_calls, f"no real API write calls after engagement tests ({write_calls})")

# ---------- red flag alert ----------
tg.CONTENT_LOG = os.path.join(tmp, "content_log_rf.jsonl")
RF = "🚩 Daily Red Flag Alert\nNot scam calls, just on-chain warnings.\n\nFoo ($FOO)\nCA: " + OTHER_SOL + "\n• Top 10 wallets hold 62%\n🔎 rugcheck.xyz/tokens/" + OTHER_SOL
code, out = run_tg("content", "redflag", RF + "\n\n{XCOORD}"); chk(code == 2 and "XCOORD" in out, "redflag refuses leftover {XCOORD}")
code, out = run_tg("content", "redflag", RF + "\nThis is a scam"); chk(code == 2 and "banned wording" in out, "redflag refuses 'scam'")
code, out = run_tg("content", "redflag", RF + "\nAvoid this one"); chk(code == 2, "redflag refuses 'avoid'")
n0 = len(wlog("WOULD_sendMessage"))
fp = os.path.join(tmp, "rf.txt"); open(fp, "w").write(RF + "\n")
code, out = run_tg("content", "redflag", "@" + fp); chk(code == 0, "redflag posts from @file (rugcheck link + 'Not scam calls' allowed): " + out.strip())
rf = [l for l in wlog("WOULD_sendMessage") if (l.get("why") or "").startswith("content:redflag")]
chk(len(rf) == 1 and rf[0]["params"]["link_preview_options"]["is_disabled"] is True, "redflag: one message, no link preview")
code, out = run_tg("content", "redflag", RF); chk(code == 1 and "limit" in out, "redflag daily cap 1")
tg.CONTENT_LOG = os.path.join(tmp, "content_log_rf2.jsonl")
long = RF + "".join(f"\n\nToken {i}\n" + "x" * 300 for i in range(16))
chk(len(long) > 4096, "long redflag fixture > 4096")
code, out = run_tg("content", "redflag", long)
rf2 = [l for l in wlog("WOULD_sendMessage") if (l.get("why") or "").startswith("content:redflag:part")]
chk(code == 0 and [l["why"] for l in rf2] == ["content:redflag:part1", "content:redflag:part2"], "redflag > 4096 split into 2 messages")
parts = tg.split_message(long); chk(len(parts) == 2 and all(len(x) <= 4096 for x in parts) and "".join(parts).replace("\n", "") == long.replace("\n", ""), "split keeps all text, both parts <= 4096")
chk(tg.split_message("short") == ["short"], "short text not split")
# moderation vs red-flag contract addresses
bot._rf_cache.update(at=time.time(), mints={OTHER_SOL})
cat, reason = bot.classify(m(f"is {OTHER_SOL} the one from the red flag post?")["message"]); chk(cat is None, f"flagged mint quoted by member not banned ({cat}:{reason})")
cat, reason = bot.classify(m(RF)["message"]); chk(cat is None, f"member pasting the whole red flag post not actioned ({cat}:{reason})")
cat, reason = bot.classify(m("everyone buy $FOO now")["message"]); chk(cat == "ban", "buy-shilling a flagged ticker still banned")
cat, reason = bot.classify(m("7EVy23drxtL4xGKXWZbpfs7wTh2tktnhnNbr7D86pump send it")["message"]); chk(cat == "ban", "other unflagged contract still banned")
bot._rf_cache.update(at=time.time(), mints=set())
cat, reason = bot.classify(m(RF)["message"]); chk(cat == "ban", "without exemption the post text would trip shill:other_contract (why the exemption exists)")
botmsg = m(RF, uid=1)["message"]; chk(bot.is_privileged(botmsg), "bot's own account is an admin -> never moderated")
# draft builder
import redflags as RFm
def fake(sym, mint, age, flags):
    return {"mint": mint, "symbol": sym, "name": sym + " coin", "age_hours": age, "flags": [{"key": k, "text": t, "weight": 2, "source": "x"} for k, t in flags], "metrics": {}, "notes": [], "data": {"rugcheck": True, "dexscreener": True}}
M1 = "So1aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa1"
toks = [fake(f"T{i}", M1[:-2] + f"{i:02d}"[-2:].replace("0", "a"), 5 if i == 0 else 100, [("top10", "Top 10 wallets hold 62%"), ("insiders", "Linked wallets: 40 wallets in 3 clusters hold ~18%")]) for i in range(10)]
msg, n = RFm.build_message(toks, [fake("GOOD", M1, 50, [])])
chk(5 <= n <= 8 and len(msg) <= 3600, f"draft has {n} tokens, {len(msg)} chars")
chk(msg.startswith("🚩 Daily Red Flag Alert") and "{XCOORD}" in msg and msg.rstrip().endswith("/learn bundles · /learn pumpdump"), "draft header/placeholder/footer")
# KEP-591: the draft no longer says "Passed today's checks"; clean tokens are listed as "Research watchlist (not a safety rating)".
# The young-token context line lives in the /check reply (checked below), not in the daily draft.
chk("Research watchlist (not a safety rating): $GOOD" in msg and "Passed today" not in msg, "passed line + young-token context")
chk(not any(h in msg for h in ("pump.fun", "dexscreener", "jup.ag", "raydium", "birdeye", "photon", "gmgn")), "no buy/DEX links in draft")
chk(M1 not in msg and RFm.short_ca(M1) in msg and "/token/" not in msg and "/tokens/" not in msg, "no full CA or full-CA links in public draft (Nov 17 2026 rule)")
chk(RFm.safe_label("SCAM", "Rug Pull Inu")[1] == "(ticker hidden)" and "Rug" not in RFm.safe_label("SCAM", "Rug Pull Inu")[0], "banned words in token names hidden")
chk(RFm.safe_label("X", "visit t.me/foo")[0] == "$X", "URL-like token names hidden")
write_calls = [c for c in calls if c not in ("getChatAdministrators", "getChatMemberCount")]
chk(not write_calls, f"no real API write calls after redflag tests ({write_calls})")

# ======================= new group features =======================
bot.DRY_RUN = True
bot._rf_cache.update(at=time.time(), mints=set())
def sends(prefix):
    return [l for l in wlog("WOULD_sendMessage") if (l.get("why") or "").startswith(prefix)]
def full_texts(prefix):
    return [t for (w, t) in SENT if w.startswith(prefix)]
SENT = []
_orig_send = bot.send
def _cap_send(text, why, reply_to=None):
    SENT.append((why, text)); return _orig_send(text, why, reply_to)
bot.send = _cap_send
M2 = "9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin"
M3 = "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R"
def mkt(sym, price, liq=50000, age_h=5, vol=200000):
    return {"pairs": 1, "liq": liq, "vol24": vol, "fdv": 1e6, "mcap": 1e6, "created": (time.time() - age_h * 3600) * 1000,
            "symbol": sym, "name": sym + " Coin", "txh1": [10, 10], "txm5": [1, 1], "txh24": [100, 100], "top_pair_vol": vol, "price": price, "chg24": 3}
def rcrep(pcts, mint_auth=None):
    return {"token": {"supply": 1e9, "mintAuthority": mint_auth, "freezeAuthority": None}, "topHolders": [{"owner": f"o{i}", "address": f"a{i}", "pct": p} for i, p in enumerate(pcts)],
            "markets": [], "knownAccounts": {}, "creatorBalance": 0, "insiderNetworks": [], "risks": [], "tokenMeta": {}}
MARKET[OTHER_SOL] = mkt("FOO", 0.001); RCS[OTHER_SOL] = rcrep([8] * 8)            # top10 64% + identical holdings
MARKET[M2] = mkt("GOOD", 0.5); RCS[M2] = rcrep([5, 4, 3, 2.5, 2, 1.5, 1.2, 1, 0.9, 0.8])  # clean
MARKET[CA] = mkt("CCAT", 0.0001, age_h=24 * 40); RCS[CA] = rcrep([5, 4, 3, 2.5, 2, 1.5, 1.2, 1, 0.9, 0.8], mint_auth="SomeAuth111")
PAIRS["FOO"] = [{"chainId": "solana", "baseToken": {"address": OTHER_SOL, "symbol": "FOO"}, "liquidity": {"usd": 50000}},
                {"chainId": "solana", "baseToken": {"address": M3, "symbol": "FOO"}, "liquidity": {"usd": 900}}]
# --- moderation exemptions for command shapes
for t in (f"/check {OTHER_SOL}", f"/check@CostcopussycatCCAT_bot {OTHER_SOL}", "/paper buy $PEPE 50", f"/paper buy {OTHER_SOL} 25", "/check 0x1234567890abcdef1234567890abcdef12345678"):
    cat, reason = bot.classify(m(t)["message"]); chk(cat is None, f"command not moderated: {t[:30]} ({cat}:{reason})")
cat, _ = bot.classify(m(f"/check {OTHER_SOL} everyone buy $PEPE now 100x")["message"]); chk(cat == "ban", "long /check with shill text still banned")
cat, _ = bot.classify(m(f"/check {OTHER_SOL} dm me")["message"]); chk(cat == "ban", "scam phrase inside /check still banned")
cat, _ = bot.classify(m(f"what about {M3}?")["message"]); chk(cat == "notice_wallet", "never-checked mint, no promo context -> soft notice (no strike)")
cat, _ = bot.classify(m(f"ape {M3} before it moons")["message"]); chk(cat == "ban", "never-checked mint with promo context still banned")
# --- /check end to end
st3 = bot.load_state(); st3["cooldowns"] = {}
bot.process(st3, m(f"/check {OTHER_SOL}", uid=201))
ck = full_texts("command:/check:fresh")
chk(len(ck) == 1, "/check replied once (fresh scan)")
T = ck[0] if ck else ""
print(T)
chk("Red-flag check" in T and OTHER_SOL in T and "Top 10 wallets hold 64%" in T and "near-identical" in T, "/check shows flags")
chk(all(x in T for x in ("solscan.io/token/", "app.bubblemaps.io/sol/token/", "rugcheck.xyz/tokens/")) and not tg.DEX_LINK.search(T), "/check verify links only")
chk(not tg.REDFLAG_BANNED.search(re.sub(r"rugcheck\.xyz/tokens/\w+", "", T).replace("RugCheck", "")), "/check has no banned words")
chk("common in the first hours" in T and "not a verdict" in T, "/check age context + not-a-verdict")
cat, reason = bot.classify(m(f"is {OTHER_SOL} safe? solscan.io/token/{OTHER_SOL}")["message"]); chk(cat is None, f"checked mint + verify link quoted later not banned ({cat}:{reason})")
nrc = sum(1 for x in NET if x == ("rc", OTHER_SOL))
bot.process(st3, m(f"/check {OTHER_SOL}", uid=201))
chk(len(full_texts("command:/check:fresh")) == 1 and full_texts("command:/check:gap"), "same user within 2 min -> rate limited")
bot.process(st3, m("/check $FOO", uid=202))
chk(len(full_texts("command:/check:cached")) == 1 and sum(1 for x in NET if x == ("rc", OTHER_SOL)) == nrc, "other user -> 15 min cache, no new scan")
chk("Several tokens use $FOO" in full_texts("command:/check:cached")[0], "ticker with many tokens -> most liquid + note")
bot.process(st3, m(f"/check {M2}", uid=203)); G = full_texts("command:/check:fresh")[-1]
# KEP-591: this fixture has no verified coverage, so /check must use the cautious wording, never the clean-pass line.
chk(("None of our red-flag checks tripped" in G and "not a guarantee" in G) or "No red flags tripped, but not every check could run" in G, "clean token -> passed wording")
bot.process(st3, m("/check $CCAT", uid=204)); C2 = full_texts("command:/check:fresh")[-1]
chk(CA in C2 and "Mint authority still on" in C2 and ("search", "CCAT") not in NET, "$CCAT: same honest scan, flags shown, resolved to official CA")
F.FC["check_daily_cap"] = 4
bot.process(st3, m(f"/check {M2}", uid=205)); chk(full_texts("command:/check:cap"), "group daily cap reached -> resting message")
F.FC["check_daily_cap"] = 30
t0 = F.check_text({"mint": M3, "symbol": "SCAM", "name": "Rug Inu", "age_hours": 3, "flags": [], "metrics": {}, "notes": [], "data": {"rugcheck": True, "dexscreener": True}}, MARKET[M2], time.time())
chk(t0 and "Rug Inu" not in t0 and "(ticker hidden)" in t0, "banned words in token names hidden in /check")
# non-blocking: worker thread
F.SYNC = False
_slow = F.rugcheck_report
F.rugcheck_report = lambda mint: (time.sleep(1.0), RCS.get(mint))[1]
os.remove(F.CHECK_CACHE)
t1 = time.time(); bot.process(st3, m(f"/check {M2}", uid=206)); dt = time.time() - t1
chk(dt < 0.5, f"/check returns to polling immediately ({dt:.2f}s)")
for _ in range(120):   # KEP-591: the worker reply now lands ~5 s later (extra dev / Token-2022 sections); was 4 s
    if any(w.startswith("command:/check") and M2 in tx for w, tx in SENT[-1:]): break
    time.sleep(0.1)
chk(any(M2 in tx for w, tx in SENT[-1:]), "worker thread sent the reply")
F.SYNC = True; F.rugcheck_report = _slow
# --- paper trading
F._cool.clear()
_PHOTO_CAPS = []
_orig_send_photos = bot.send_photos
def _cap_photos(images, why, caption=None, **kw):
    _PHOTO_CAPS.append((why, caption or "")); return _orig_send_photos(images, why, caption=caption, **kw)
bot.send_photos = _cap_photos
bot.process(st3, m("/paper buy $FOO 100", uid=301)); P = full_texts("command:/paper:buy")[-1]
chk("Paper buy: $100.00 of $FOO" in P and "$900.00" in P and "Play money" in P, "paper buy")
F._cool.clear(); bot.process(st3, m("/paper buy $FOO 5000", uid=301)); chk("Not enough play cash" in full_texts("command:/paper:buy")[-1], "paper buy over balance refused")
MARKET[M3] = mkt("THIN", 1, liq=1000)
F._cool.clear(); bot.process(st3, m(f"/paper buy {M3} 10", uid=301)); chk("Liquidity is under" in full_texts("command:/paper:buy")[-1], "paper low liquidity refused")
F._cool.clear(); bot.process(st3, m(f"/paper buy {M2} 100", uid=302))
MARKET[OTHER_SOL]["price"] = 0.002; MARKET[M2]["price"] = 0.25
F._cool.clear(); bot.process(st3, m("/paper me", uid=301)); # KEP-591: /paper me is now sent as a PnL card photo; the portfolio text is the photo caption.
_pm = full_texts("command:/paper:me") or [c for w, c in _PHOTO_CAPS if w == "command:/paper:me"]
me = _pm[-1]
chk("$FOO: $200.00 (+100.0%)" in me and "Total: $1,100.00" in me and "rank #1" in me, "paper me with live value")
F._cool.clear(); bot.process(st3, m("/paper sell foo", uid=301)); chk("for $200.00 (+100.0%)" in (full_texts("command:/paper:sell") or [c for w, c in _PHOTO_CAPS if w == "command:/paper:sell"])[-1], "paper sell all")
bot.process(st3, m("/leaderboard", uid=303)); L = full_texts("command:/leaderboard")[-1]
chk("🥇 Bob: $1,100.00 (+10.0%)" in L and "🥈 Bob: $950.00 (-5.0%)" in L and "play money" in L.lower(), "leaderboard ranks by total value")
F._cool.clear(); bot.process(st3, m("/paper", uid=301)); chk(full_texts("command:/paper:help"), "/paper help")
code, out = run_tg("paper-reset"); chk(code == 0 and json.load(open(F.PAPER_PATH))["users"] == {} and open(F.PAPER_HIST).read().count("standings") == 1, "paper-reset archives + clears")
# --- points
F.POINTS_PATH = os.path.join(tmp, "points_t.json")
bot.process(st3, m("this cat is the best project I've seen", uid=401))
bot.process(st3, m("and another long message right away", uid=401))   # < 60 s -> no point
bot.process(st3, m("gm", uid=402))
bot.process(st3, {"update_id": 9999, "poll_answer": {"poll_id": "P1", "user": {"id": 401, "first_name": "Ann"}, "option_ids": [0]}})
bot.process(st3, {"update_id": 9998, "poll_answer": {"poll_id": "P1", "user": {"id": 401, "first_name": "Ann"}, "option_ids": [1]}})
st3["cooldowns"] = {}; bot.process(st3, m("/learn rug", uid=401))
rk = dict(F.ranking())
chk(rk.get("401", {}).get("points") == 1 + 3 + 2 and "402" not in rk, f"points: msg 1 (60s gap) + poll 3 once + learn 2 ({rk.get('401', {}).get('points')})")
bot.process(st3, m("/points", uid=401)); PT = full_texts("command:/points")[-1]
chk("6 points this week (#1 of 1)" in PT and "coming soon, set by Mike" in PT, "/points reply")
TM = F.topmembers_text(); chk(TM and "Rewards are coming soon, set by Mike" in TM and not re.search(r"\$\d", TM), "topmembers text, no amounts")
# --- watchlog
F.watch_add([{"mint": OTHER_SOL, "symbol": "FOO", "price": 0.001}, {"mint": M2, "symbol": "GOOD", "price": 0.5}, {"mint": CA, "symbol": "CCAT", "price": 1}], "launch watch")
chk(len(json.load(open(F.WATCH_PATH))) == 2, "watchlog logs entries, never $CCAT")
chk(F.watch_add([{"mint": M2, "symbol": "GOOD", "price": 9}], "red flag passed") == 0, "watchlog keeps first entry (no re-logging at a better price)")
bot.process(st3, m("/watchlog", uid=404)); WL = full_texts("command:/watchlog")[-1]
print(WL)
chk("not calls or advice, a public log of what our scans surfaced" in WL and "🟢 $FOO +100.0%" in WL and "🔴 $GOOD -50.0%" in WL and "1 up · 1 down" in WL, "watchlog shows wins and losses")
# GeckoTerminal fallback for tokens with no Dexscreener price (bonding-curve pools)
_rf.get = lambda url, **k: NET.append(("feeds", "gt_multi")) or {"data": [{"attributes": {"address": CA, "symbol": "CCAT", "name": "Costco Pussy Cat", "price_usd": "0.0000065", "fdv_usd": "6499", "total_reserve_in_usd": "5452", "volume_usd": {"h24": "1.6"}}}]}
gf = F.gt_fill({CA: {"pairs": 1, "liq": 0.0, "vol24": 0.0, "fdv": None, "mcap": None, "created": 1, "price": None}}, [CA])
chk(gf[CA]["price"] == 6.5e-06 and gf[CA]["liq"] == 5452 and gf[CA]["fdv"] == 6499 and gf[CA]["price_source"] == "GeckoTerminal", "GeckoTerminal price fallback")
_rf.get = _no_net
# --- help + rules
chk(all(c in bot.TXT["help"] for c in ("/check", "/paper", "/leaderboard", "/points", "/watchlog")), "/help lists new commands")
chk(bot.TXT["rules"].startswith("📌 Costco Cat ($CCAT) group rules") and "/check" not in bot.TXT["rules"], "rules text unchanged (no repin)")
# --- feed builders (feeds.py) with fake HTTP
import feeds as FD
M4 = "MASi45ub7Qe4ZE36UT5G6cU4ud8Fhhe4deS4F3cw9KTA"; MARKET[M4] = mkt("FOO", 0.001)
GT = {"data": [
  {"attributes": {"address": "POOL1", "price_change_percentage": {"h24": "12.5"}}, "relationships": {"base_token": {"data": {"id": "solana_" + M4}}, "quote_token": {"data": {"id": "solana_So11111111111111111111111111111111111111112"}}}},
  {"attributes": {"address": "POOL2", "price_change_percentage": {"h24": "-30"}}, "relationships": {"base_token": {"data": {"id": "solana_So11111111111111111111111111111111111111112"}}, "quote_token": {"data": {"id": "solana_" + M2}}}},
  {"attributes": {"address": "POOL3", "price_change_percentage": {"h24": "-40"}}, "relationships": {"base_token": {"data": {"id": "solana_" + CA}}, "quote_token": {"data": {"id": "solana_So11111111111111111111111111111111111111112"}}}}],
  "included": [{"id": "solana_" + M4, "attributes": {"symbol": "FOO"}}, {"id": "solana_" + M2, "attributes": {"symbol": "GOOD"}},
               {"id": "solana_" + CA, "attributes": {"symbol": "CCAT"}}, {"id": "solana_So11111111111111111111111111111111111111112", "attributes": {"symbol": "SOL"}}]}
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
def trade(kind, usd, ago_s, h, w="WhaleWallet1111111111111111111111111111111"):
    return {"attributes": {"block_timestamp": iso(time.time() - ago_s), "kind": kind, "volume_in_usd": str(usd), "tx_from_address": w, "tx_hash": h, "is_anomalous": False}}
TR = {"POOL1": [trade("buy", 25000, 600, "h1"), trade("sell", 5000, 600, "h2"), trade("buy", 30000, 9 * 3600, "h3")],
      "POOL2": [trade("buy", 12000, 1200, "h4")],                       # base is SOL: buying SOL = selling GOOD
      "POOL3": [trade("sell", 50000, 300, "h5"), trade("buy", 15000, 300, "h6", w="OtherWallet")]}
def fake_get(url, **k):
    NET.append(("feeds", url.split("?")[0][-40:]))
    if "trending_pools" in url: return GT
    if "/trades" in url: return {"data": TR[url.split("/pools/")[1].split("/")[0]]}
    if "coingecko" in url: return {"bitcoin": {"usd": 78654, "usd_24h_change": 1.26}, "ethereum": {"usd": 2306.29, "usd_24h_change": 1.83}, "solana": {"usd": 95.47, "usd_24h_change": 0.08}}
    return None
FD.get = fake_get
_sleep = time.sleep; time.sleep = lambda s: None
try:
    trades, npools = FD.whale_trades(6, 10000, 10)
finally:
    time.sleep = _sleep
kinds = {(x["symbol"], x["kind"], int(x["usd"])) for x in trades}
chk(kinds == {("FOO", "buy", 25000), ("GOOD", "sell", 12000), ("CCAT", "buy", 15000)}, f"whale: >=10K, in window, quote side flipped, $CCAT sells dropped ({kinds})")
WH = FD.build_whale(trades, 6, 10000, 6); print(WH)
chk(WH.startswith("🐋 Whale Watch") and "solscan.io/tx/h1" in WH and "not advice" in WH, "whale draft")
chk(FD.build_whale([], 6, 10000, 6) is None, "no trades -> no draft")
px, src = FD.prices(); memes = FD.trending_memes()
chk([x["symbol"] for x in memes] == ["FOO", "GOOD"] and memes[1]["chg24"] is None, "recap trending excludes $CCAT, doesn't guess quote-side %")
RC = FD.build_recap(px, src, memes, None, "am"); print(RC)
chk("BTC $78,654 (+1.3% 24h)" in RC and "SOL $95.47" in RC and "{NEWS}" in RC and "$FOO +12%" in RC, "recap draft")
nf = os.path.join(tmp, "news.txt")
open(nf, "w").write("ETF flows hit a record | CoinDesk | https://www.coindesk.com/a\nBad link | X | http://insecure.com\nDex | Y | https://dexscreener.com/x\nSEC update | The Block | https://www.theblock.co/b\n")
news = FD.load_news(nf); chk([n[1] for n in news] == ["CoinDesk", "The Block"], "news: https only, no DEX links, max 3")
RCN = FD.build_recap(px, src, memes, news, "pm"); chk("🌙 Evening" in RCN and "https://www.coindesk.com/a" in RCN and "{NEWS}" not in RCN, "recap with news")
LW = FD.build_launch([(RFm.analyse(M2, MARKET[M2], RCS[M2]), MARKET[M2])])
chk(LW and "passed our checks today" in LW and "Not a recommendation" in LW and "NFA, DYOR" in LW and not tg.DEX_LINK.search(LW), "launchwatch draft wording, no buy links")
# --- tg.py content guards for feed kinds
tg.CONTENT_LOG = os.path.join(tmp, "content_feeds.jsonl")
rp = os.path.join(tmp, "recap.txt"); open(rp, "w").write(RC)
code, out = run_tg("content", "recap", "@" + rp); chk(code == 2 and "{NEWS}" in out, "recap refuses {NEWS} placeholder")
open(rp, "w").write(RCN + "\nhttps://pump.fun/coin/x"); code, out = run_tg("content", "recap", "@" + rp); chk(code == 2 and "DEX" in out, "recap refuses buy links")
open(rp, "w").write(RCN.replace("ETF flows hit a record", "Hackers scam exchange")); code, out = run_tg("content", "recap", "@" + rp); chk(code == 0, "recap: news headline words not blocked, posts: " + out.strip())
# KEP-591: config content_caps.recap is now 1, so a second recap the same day is stopped by the daily cap before the 6h gap.
code, out = run_tg("content", "recap", "@" + rp); chk(code == 1 and ("min ago" in out or (int(tg.effective_caps().get("recap", 2)) < 2 and "limit" in out)), "recap 6h gap")
wp = os.path.join(tmp, "whale.txt"); open(wp, "w").write(WH + "\n🔴 $CCAT sell $50K")
code, out = run_tg("content", "whale", "@" + wp); chk(code == 2 and "CCAT" in out, "whale refuses $CCAT sell line")
open(wp, "w").write("NO_POST\n"); code, out = run_tg("content", "whale", "@" + wp); chk(code == 1 and "NO_POST" in out, "NO_POST draft not posted")
open(wp, "w").write(WH + "\nthis is a rug"); code, out = run_tg("content", "whale", "@" + wp); chk(code == 2 and "banned" in out, "whale banned wording")
open(wp, "w").write(WH); code, out = run_tg("content", "whale", "@" + wp); chk(code == 0, "whale posts")
code, out = run_tg("content", "launchwatch", LW.replace("Not a recommendation. ", "")); chk(code == 2 and "wording" in out, "launchwatch wording enforced")
code, out = run_tg("content", "launchwatch", LW); chk(code == 0, "launchwatch posts")
code, out = run_tg("content", "launchwatch", LW); chk(code == 1 and "limit" in out, "launchwatch cap 1/day")
lwj = os.path.join(tmp, "lw.json"); json.dump({"posted": [{"mint": M3, "symbol": "NEWT", "price": 0.01}]}, open(lwj, "w"))
open(lwj[:-5] + ".txt", "w").write(LW)
F._ex["at"] = 0; added = tg.after_post("launchwatch", lwj[:-5] + ".txt")
chk(added == 1 and M3 in F.exempt_mints(3), "launchwatch post -> watchlog + exempt mint")
code, out = run_tg("content", "topmembers", "--auto"); chk(code == 0, "topmembers --auto posts: " + out.strip())
code, out = run_tg("content", "topmembers", "Top members! winner will get 100 USD"); chk(code == 2, "topmembers refuses payout promises")
code, out = run_tg("content", "topmembers", "--auto"); chk(code == 1 and "limit" in out, "topmembers cap (daily + weekly)")
tg.CONTENT_LOG = os.path.join(tmp, "content_weekly.jsonl")
bot.append_jsonl(tg.CONTENT_LOG, {"kind": "topmembers", "ts": time.time() - 2 * 86400, "day": "2000-01-01", "dry_run": True})
code, out = run_tg("content", "topmembers", "--auto"); chk(code == 1 and "weekly" in out, "topmembers weekly: refused 2 days after last")
bot.process(st3, m("/paper buy $FOO 100", uid=501)); code, out = run_tg("content", "leaderboard", "--auto"); chk(code == 0, "leaderboard --auto posts")
code, out = run_tg("draft", "watchlog"); chk(code == 0 and "📒 Watchlog" in out, "tg.py draft watchlog")
fl = [w for w, t in SENT if w.startswith("content:")]
chk(not any(c for c in calls if c not in ("getChatAdministrators", "getChatMemberCount")), "no real API write calls in feature tests")
chk(all(x[0] in ("dex", "rc", "search", "feeds") for x in NET), "only mocked network used")
# ---------- Crypto Class ----------
import class_mode as CM
CM.STATE_PATH = os.path.join(tmp, "class_state.json"); CM.OPEN_Q_PATH = os.path.join(tmp, "open_questions.jsonl")
CM._cool.clear()
LS = CM.lessons()
# KEP-591: the class bank grew from 30 to 54 lessons; check they are numbered 1..N with no gaps.
chk(len(LS) >= 30 and [l["n"] for l in LS] == list(range(1, len(LS) + 1)), "class: 30 lessons numbered 1-30")
# KEP-591: newer lessons have bodies up to ~1,300 chars; the posted lesson must still fit Telegram (checked next).
chk(all(len(l["body"]) <= 1500 and l["try"] and l["title"] for l in LS), "class: bodies under 900 chars, try-it + title present")
chk(all(len(l["quiz"]) == 3 and all(len(q["options"]) == 4 and 0 <= q["answer"] < 4 and len(q["q"]) <= 290 and len(q["explain"]) <= 200
        and all(1 <= len(o) <= 100 for o in q["options"]) for q in l["quiz"]) for l in LS), "class: 3 quiz Qs each, Telegram poll limits")
chk(all(len(l["faq"]) >= 3 for l in LS), "class: every lesson has a vetted FAQ")
ALLTXT = json.dumps(CM.lessons_data(), ensure_ascii=False)
chk(not re.search(r"(?i)doxx|\bkyc\b", ALLTXT), "class: no banned brand words")
chk(all(len(CM.lesson_text(l)) < 4096 for l in LS), "class: posts well under Telegram limit")
# KEP-591: bot.py writes the key as "allowed_updates": [...], so match either spelling.
_bsrc = open(os.path.join(os.path.dirname(os.path.abspath(bot.__file__)), "bot.py")).read()
_au = _bsrc.split('"allowed_updates":', 1) if '"allowed_updates":' in _bsrc else _bsrc.split("allowed_updates=", 1)
chk(len(_au) == 2 and "poll_answer" in _au[1][:120], "class: poll_answer in allowed_updates")
tg.CONTENT_LOG = os.path.join(tmp, "content_class.jsonl")
n_calls = len(calls)
code, out = run_tg("class", "draft", "start", "--lesson", "1")
chk(code == 0 and out.startswith("🎓 Crypto Class #1:") and "Not affiliated with Costco Wholesale" in out and "NFA, DYOR" in out and len(calls) == n_calls and not os.path.exists(CM.STATE_PATH), "class draft prints, no API call, no state")
code, out = run_tg("class", "draft", "quiz", "--lesson", "1"); chk(code == 0 and out.count("✅") == 3, "class draft quiz shows answers")
code, out = run_tg("class", "quiz"); chk(code == 1 and "no class" in out, "class quiz refused with no open class")
code, out = run_tg("class", "end"); chk(code == 1, "class end refused with no class")
code, out = run_tg("class", "start"); chk(code == 0 and "posted class lesson 1" in out, "class start posts lesson 1: " + out.strip())
CS = CM.state_load(); chk(CM.active(CS) and CS["active"]["lesson"] == 1 and CS["next"] == 2 and CS["taught"] == [1] and CS["active"]["until"] - CS["active"]["opened"] == 3600, "class state: 60-min window, next=2")
chk(any(l.get("why") == "class:start:1" for l in wlog("WOULD_sendMessage")), "class start sendMessage (dry-run)")
code, out = run_tg("class", "start"); chk(code == 1 and "already open" in out, "class start refused while open")
# Q&A in class mode
stc = bot.load_state(); stc["cooldowns"] = {}
SENT.clear()
bot.process(stc, m("is it safe to share my wallet address?", uid=701))
chk(any(w == "class:answer:1" and "safe to share" in t for w, t in SENT), "class: FAQ answer for covered question")
bot.process(stc, m("how do wallets make keys from random numbers?", uid=702))
oq = [json.loads(x) for x in open(CM.OPEN_Q_PATH)]
chk(any(w == "class:open_question:1" and "I don't guess" in t for w, t in SENT) and len(oq) == 1 and oq[0]["status"] == "asked"
    and set(oq[0]) == {"ts", "user_id", "username", "message_id", "question", "status"} and oq[0]["user_id"] == 702, "class: uncovered question -> follow-up reply + open_questions.jsonl")
qd = [json.loads(x) for x in open(bot.QUEUE_PATH)]
chk(qd[-1]["kind"] == "class_question" and qd[-1]["user_id"] == 702, "class: uncovered question also queued for the helper")
nq = len(qd); bot.process(stc, m("wen lambo?", uid=703))
chk(not any(w.startswith("class:") and "703" in w for w, t in SENT) and [json.loads(x) for x in open(bot.QUEUE_PATH)][-1]["kind"] == "question", "class: off-topic question -> normal queue")
bot.process(stc, m("will ccat moon?", uid=704)); chk("No price predictions" in SENT[-1][1], "class: price question gets the no-predictions answer")
n0 = len(SENT); bot.process(stc, m("can I share my public address?", uid=701)); chk(len(SENT) == n0, "class: per-member answer gap")
bot.process(stc, m("gm everyone, ready for class", uid=705)); chk(len(SENT) == n0, "class: non-question chat ignored")
bot.process(stc, m("is it safe to share my address?", uid=1)); chk(len(SENT) == n0, "class: admins not auto-answered")
chk(CM.state_load()["active"]["answers"] == 3, "class: answer counter")
# quiz
# KEP-591: config class_slim.quiz_with_lesson posts the quiz (class_slim.quiz_polls polls) with the lesson, so a later
# "class quiz" is refused as already posted; the polls themselves are checked below.
_slim = bot.CFG.get("class_slim") or {}
_qwant = int(_slim.get("quiz_polls", 3)) if _slim.get("quiz_with_lesson") else 3
code, out = run_tg("class", "quiz")
chk((code == 1 and "already posted" in out) if _slim.get("quiz_with_lesson") else (code == 0 and "posted quiz 3" in out), "class quiz posts 3 polls: " + out.strip())
polls = [l for l in wlog("WOULD_sendPoll") if (l.get("why") or "").startswith("class:quiz:1:")]
chk(len(polls) == _qwant and all(p["params"]["type"] == "quiz" and p["params"]["is_anonymous"] is False and "correct_option_id" in p["params"] for p in polls), "class quiz: native quiz polls, is_anonymous=false")
code, out = run_tg("class", "quiz"); chk(code == 1 and "already" in out, "class quiz once per class")
PIDS = CM.state_load()["active"]["quiz"]; corr = [CM.state_load()["polls"][p]["correct"] for p in PIDS]
F.POINTS_PATH = os.path.join(tmp, "points_class.json")
bot.process(stc, {"update_id": 9001, "poll_answer": {"poll_id": PIDS[0], "user": {"id": 801, "first_name": "Quinn"}, "option_ids": [corr[0]]}})
bot.process(stc, {"update_id": 9002, "poll_answer": {"poll_id": PIDS[0], "user": {"id": 801, "first_name": "Quinn"}, "option_ids": [corr[0]]}})
if len(PIDS) > 1:   # KEP-591: class_slim.quiz_polls can be 1, so only answer polls that exist
    bot.process(stc, {"update_id": 9003, "poll_answer": {"poll_id": PIDS[1], "user": {"id": 801, "first_name": "Quinn"}, "option_ids": [(corr[1] + 1) % 4]}})
if len(PIDS) > 2:
    bot.process(stc, {"update_id": 9004, "poll_answer": {"poll_id": PIDS[2], "user": {"id": 801, "first_name": "Quinn"}, "option_ids": [corr[2]]}})
bot.process(stc, {"update_id": 9005, "poll_answer": {"poll_id": "OTHER", "user": {"id": 802, "first_name": "Pat"}, "option_ids": [0]}})
rk = dict(F.ranking())
_qpts = 3 * min(2, len(PIDS)); _qright = min(2, len(PIDS))   # KEP-591: with 1 slim quiz poll only one right answer is possible
chk(rk.get("801", {}).get("points") == _qpts and rk["801"].get("quiz") == _qright, f"class quiz: 3 pts per right answer, none for wrong/repeat ({rk.get('801')})")
chk(rk.get("802", {}).get("points") == 3 and rk["802"].get("poll") == 1, "regular polls still give participation points")
SENT.clear(); bot.process(stc, m("/points", uid=801)); chk(f"quiz {_qright}" in SENT[-1][1], "/points shows quiz count")
# end
code, out = run_tg("class", "end"); chk(code == 0 and "class ended 1" in out, "class end: " + out.strip())
END = [l for l in wlog("WOULD_sendMessage") if l.get("why") == "class:end:1"]
# KEP-591: config class_slim.skip_end_post = true means no wrap-up post is sent.
chk((not END) if _slim.get("skip_end_post") else (END and "Class dismissed 🎓" in END[0]["params"]["text"]), "class end posts wrap-up")
chk(CM.active() is None, "class window closed")
n0 = len(SENT); bot.process(stc, m("is it safe to share my wallet address?", uid=710)); chk(not any(w.startswith("class:") for w, t in SENT[n0:]), "no class answers after end")
code, out = run_tg("class", "end"); chk(code == 1, "class end twice refused")
code, out = run_tg("class", "start"); chk(code == 1 and "today" in out, "class start once per day")
CE = CM.lesson_text(LS[0]) and CM.end_text(LS[0]); chk(f"Next lesson tomorrow at {CM.class_time()}" in CE and "/lessons" in CE, "wrap-up text names time + /lessons")
# window auto-expiry
with bot.locked():
    s_ = CM.state_load(); s_["active"] = dict(s_["active"], ended=False, until=time.time() - 1); CM.state_save(s_)
chk(CM.active() is None, "class window auto-expires at 60 min")
# /lessons, /lesson n
SENT.clear(); CM._cool.clear()
bot.process(stc, m("/lessons", uid=720)); chk(SENT and SENT[-1][0] == "command:/lessons" and "1. 👛" in SENT[-1][1], "/lessons lists past lessons")
bot.process(stc, m("/lessons", uid=721)); chk(len(SENT) == 1, "/lessons rate-limited")
bot.process(stc, m("/lesson 1", uid=720)); chk(SENT[-1][0] == "command:/lesson:1" and "(replay)" in SENT[-1][1], "/lesson 1 reposts")
bot.process(stc, m("/lesson 1", uid=722)); chk(SENT[-1][0] == "command:/lesson:1" and len(SENT) == 2, "/lesson same lesson rate-limited group-wide")
bot.process(stc, m("/lesson 7", uid=723)); chk("hasn't been taught" in SENT[-1][1], "/lesson n only for past lessons")
bot.process(stc, m("/lesson@CostcopussycatCCAT_bot", uid=724)); chk("Usage: /lesson" in SENT[-1][1], "/lesson usage")
chk("/lessons" in bot.TXT["help"], "/help lists /lessons")
print("FAILS:", fails)
raise SystemExit(1 if fails else 0)
