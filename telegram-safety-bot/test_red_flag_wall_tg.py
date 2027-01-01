#!/usr/bin/env python3
"""Offline checks for /redflagwall /flagwall (Red Flag Wall) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files. Nothing is posted. Run from the telegram dir under test."""
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
RFW = os.environ.get("RED_FLAG_WALL_DIR") or "/workspace/tools/red-flag-wall"
sys.path.insert(0, RFW)
tmp = tempfile.mkdtemp(prefix="rfw_tg_test_")
os.environ["RED_FLAG_WALL_STATE"] = os.path.join(tmp, "red_flag_wall_views.json")

import bot  # noqa: E402
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH", "TOPICS_PATH"):
    if hasattr(bot, k):
        src = getattr(bot, k)
        setattr(bot, k, os.path.join(tmp, os.path.basename(src)))
        if k == "TOPICS_PATH" and os.path.exists(src):
            shutil.copy(src, getattr(bot, k))
import features as F  # noqa: E402
for k in ("CHECK_CACHE", "CHECK_STATE", "EXEMPT_PATH", "PAPER_PATH", "PAPER_HIST", "POINTS_PATH", "WATCH_PATH"):
    if hasattr(F, k):
        setattr(F, k, os.path.join(tmp, os.path.basename(getattr(F, k))))
F.SYNC = True
bot.DRY_RUN = True
import red_flag_wall_tg as G  # noqa: E402
from rfw import render as R  # noqa: E402
from rfw.base58 import encode_base58  # noqa: E402
from rfw.data import CASE_STUDIES  # noqa: E402
from rfw.share import format_share_summary  # noqa: E402

G.SYNC = True
G.STATE_PATH = os.environ["RED_FLAG_WALL_STATE"]
MODE = {"mode": "public", "user_cooldown_seconds": 3}
G.cfg = lambda: dict(MODE)
SENT, LOGS, NET, PHOTOS = [], [], [], []


def _no_net(*a, **k):
    NET.append(a[:1])
    raise OSError("network disabled in test")


socket.create_connection = _no_net
socket.socket.connect = _no_net

PHRASE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
PHRASE24 = " ".join(["abandon"] * 23 + ["art"])
HEX_KEY = "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"
JSON_KEY = "[" + ",".join(["7"] * 64) + "]"
B58_KEY = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
SOL_KEY = encode_base58(bytes((i * 5 + 1) % 256 for i in range(64)))
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
_orig_photos = bot.send_photos


def spy_photos(images, why, caption=None, thread=None, reply_to=None, chat_id=None):
    for p in images:
        with open(p, "rb") as f:
            data = f.read()
        PHOTOS.append((data[:8], caption, thread, len(data)))
    return _orig_photos(images, why, caption=caption, thread=thread, reply_to=reply_to, chat_id=chat_id)


bot.send_photos = spy_photos
_orig_log = bot.log


def spy_log(action, **kw):
    LOGS.append((action, kw))
    return _orig_log(action, **kw)


bot.log = spy_log
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}
mid = [700]
uid = [887000]


def gmsg(text, user, thread=None):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "from": {"id": user, "first_name": "Tester", "is_bot": False}, "text": text}
    if thread:
        m["message_thread_id"] = thread
        m["is_topic_message"] = True
    return m


fails = []
checks = [0]


def chk(name, cond, detail=""):
    checks[0] += 1
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  %s" % (detail,)))
    if not cond:
        fails.append(name)


def run(text, user=None, thread=None):
    if user is None:
        uid[0] += 1
        user = uid[0]
    SENT.clear()
    G._cool.clear()
    bot.process(bot.load_state(), {"message": gmsg(text, user, thread)})
    return list(SENT)


cb_id = [0]


def tap(user, data, thread=55):
    cb_id[0] += 1
    SENT.clear()
    G._cool.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                                      "data": data, "message": gmsg("/tools", user, thread)}})
    return list(SENT)


def sends(sent):
    return [c for c in sent if c["method"] == "sendMessage" and str(c["why"]).startswith("command:/")]


def reply(sent):
    s = sends(sent)
    return s[-1]["params"] if s else {}


def any_text(sent):
    return " | ".join(c["params"].get("text", "") for c in sent if c["method"] == "sendMessage")


def buttons(p):
    return [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]


def acks(sent):
    return [c["params"] for c in sent if c["method"] == "answerCallbackQuery"]


def u16(s):
    return len(s.encode("utf-16-le")) // 2


def label_safe(t):
    return "https://" not in t and "http://" not in t and not re.search(r"@[A-Za-z0-9_]", t)


chk("bot imported red_flag_wall_tg", getattr(bot, "red_flag_wall_tg", None) is not None)

p = reply(run("/redflagwall", thread=55))
t = p.get("text", "")
chk("/redflagwall -> wall", "Red Flag Wall" in t and "Showing 10 of 10" in t, t[:300])
chk("/redflagwall lists case numbers 1-5 on page 1", [b["text"] for b in buttons(p)][:5] == ["1", "2", "3", "4", "5"],
    buttons(p))
chk("/redflagwall has Next page", any(b["callback_data"] == "rfw:p:1" for b in buttons(p)), buttons(p))
chk("/redflagwall has category + severity filters",
    all(any(b["callback_data"] == c for b in buttons(p)) for c in
        ["rfw:c:0", "rfw:c:1", "rfw:c:2", "rfw:c:3", "rfw:c:4", "rfw:c:5", "rfw:c:6", "rfw:s:0", "rfw:s:1", "rfw:s:3"]))
chk("buttons under 64 bytes", all(len(b["callback_data"].encode()) <= 64 for b in buttons(p)))
chk("/redflagwall label-safe", label_safe(t), t)
chk("/redflagwall under 4096", len(t) < 4096, len(t))
chk("/redflagwall replies in same topic", p.get("message_thread_id") == 55, p)
chk("/redflagwall replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/redflagwall disables link previews", (p.get("link_preview_options") or {}).get("is_disabled") is True, p)
chk("/redflagwall@bot -> wall", "Red Flag Wall" in reply(run("/redflagwall@CostcopussycatCCAT_bot")).get("text", ""))
chk("/flagwall alias -> wall", "Red Flag Wall" in reply(run("/flagwall")).get("text", ""))
chk("/REDFLAGWALL uppercase -> wall", "Red Flag Wall" in reply(run("/REDFLAGWALL")).get("text", ""))
chk("/redflagwall help -> usage", "Commands:" in reply(run("/redflagwall help")).get("text", ""))

import rug_proof_sim_tg as RPS  # noqa: E402
RPS.SYNC = True
t = any_text(run("/rugsim"))
chk("/rugsim still Rug-Proof Sim", "bootcamp" in t, t[:200])
t = any_text(run("/tokenomics demo thin"))
chk("/tokenomics still Tokenomics Lab", "Thin-LP" in t, t[:200])

# search
u = 770001
t = reply(run("/redflagwall freeze authority", user=u)).get("text", "")
chk("search freeze authority finds Freeze-Authority case", "Freeze-Authority" in t and 'search "freeze authority"' in t, t[:600])
chk("search saved for user", G.get_view(u)["query"] == "freeze authority", G.get_view(u))
t = reply(run("/redflagwall", user=u)).get("text", "")
chk("bare /redflagwall shows last search", 'search "freeze authority"' in t, t[:400])
t = reply(run("/redflagwall zzzz-not-a-pattern", user=u)).get("text", "")
chk("nonsense search -> no matches message", "No case studies match" in t and "Showing 0 of 10" in t, t[:500])
t = reply(run("/redflagwall <freeze>", user=u)).get("text", "")
chk("markup in search sanitized", "Freeze-Authority" in t and 'search "freeze"' in t and "<freeze>" not in t, t[:500])
t = reply(run("/redflagwall all", user=u)).get("text", "")
chk("/redflagwall all clears", "Showing 10 of 10" in t and "Filters: none" in t, t[:400])

# filters by text
t = reply(run("/redflagwall cat honeypots", user=u)).get("text", "")
chk("cat honeypots", "category Honeypots" in t and "Showing 2 of 10" in t, t[:400])
t = reply(run("/redflagwall sev medium", user=u)).get("text", "")
chk("sev medium keeps category", "severity Medium" in t and "category Honeypots" in t and "Showing 1 of 10" in t, t[:400])
t = reply(run("/redflagwall cat nope", user=u)).get("text", "")
chk("unknown category -> pick one", "Pick one:" in t, t[:200])
run("/redflagwall all", user=u)

# open cases
for arg, idx in (("3", 2), ("#7", 6), ("case 2", 1), ("case serial-ruggers", 1), ("freeze-authority-honeypots", 6),
                 ("open 10", 9)):
    t = reply(run("/redflagwall " + arg)).get("text", "")
    chk("open %s -> %s" % (arg, CASE_STUDIES[idx]["title"]),
        CASE_STUDIES[idx]["title"] in t and "How This Rug Worked" in t and "How to Spot It in 15 Seconds" in t
        and "EDUCATIONAL CASE STUDY" in t, t[:300])
for arg in ("11", "0", "case missing-case", "checklist 42"):
    t = reply(run("/redflagwall " + arg)).get("text", "")
    chk("bad case %s -> not found" % arg, "No case matches" in t, t[:200])
p = reply(run("/redflagwall 1"))
kb = buttons(p)
chk("case buttons: checklist, share, card, back, next",
    [b["callback_data"] for b in kb] == ["rfw:k:1", "rfw:t:1", "rfw:r:1", "rfw:b", "rfw:o:2"], kb)
chk("case text under 4096 and label-safe", len(p.get("text", "")) < 4096 and label_safe(p.get("text", "")))
t = reply(run("/redflagwall checklist 7")).get("text", "")
chk("checklist 7", "15-second checklist" in t and CASE_STUDIES[6]["spotChecks"][0] in t, t[:300])
t = reply(run("/redflagwall share 4")).get("text", "")
chk("share 4 equals web share summary (label-safe)", t == R.share_text(CASE_STUDIES[3])
    and "Top red flags:" in t and "costcocat" in t and label_safe(t), t[:300])
chk("share summary matches web text apart from label-safety", R.label_safe(format_share_summary(CASE_STUDIES[3])) == t)

PHOTOS.clear()
sent = run("/redflagwall card 5", thread=55)
chk("card 5 sends PNG photo", PHOTOS and PHOTOS[-1][0] == b"\x89PNG\r\n\x1a\n", PHOTOS[-1:] or [c["method"] for c in sent])
chk("card caption is share summary", PHOTOS and PHOTOS[-1][1] == R.share_text(CASE_STUDIES[4]), PHOTOS[-1][1:2])
chk("card in same topic", PHOTOS and PHOTOS[-1][2] == 55, PHOTOS[-1:])
sent = run("/flagwall png serial-ruggers")
chk("/flagwall png <id> sends card", len(PHOTOS) >= 2 and PHOTOS[-1][1] == R.share_text(CASE_STUDIES[1]), PHOTOS[-1][1:2])

# buttons
u = 770010
run("/redflagwall all", user=u)
sent = tap(u, "rfw:p:1")
p = reply(sent)
chk("Next page -> cases 6-10", [b["text"] for b in buttons(p)][:5] == ["6", "7", "8", "9", "10"]
    and "page 2/2" in p.get("text", ""), buttons(p))
chk("page tap answered", acks(sent))
chk("page reply in same topic", p.get("message_thread_id") == 55, p)
sent = tap(u, "rfw:o:8")
p = reply(sent)
chk("case button 8 opens case 8", CASE_STUDIES[7]["title"] in p.get("text", "") and "How This Rug Worked" in p.get("text", ""))
chk("checklist button", "15-second checklist" in reply(tap(u, "rfw:k:8")).get("text", ""))
chk("share button", reply(tap(u, "rfw:t:8")).get("text", "") == R.share_text(CASE_STUDIES[7]))
PHOTOS.clear()
tap(u, "rfw:r:8")
chk("receipt card button sends PNG", PHOTOS and PHOTOS[-1][0] == b"\x89PNG\r\n\x1a\n", PHOTOS)
t = reply(tap(u, "rfw:b")).get("text", "")
chk("back to wall keeps page 2", "page 2/2" in t, t[:400])
tap(u, "rfw:c:6")
chk("category button Honeypots", G.get_view(u)["category"] == "Honeypots", G.get_view(u))
tap(u, "rfw:s:3")
v = G.get_view(u)
chk("severity button Medium", v["severity"] == "Medium" and v["category"] == "Honeypots", v)
t = reply(tap(u, "rfw:x")).get("text", "")
chk("clear button", "Showing 10 of 10" in t and G.get_view(u)["query"] == "", t[:300])
chk("help button", "Commands:" in reply(tap(u, "rfw:h")).get("text", ""))
sent = tap(u, "rfw:o:99")
chk("bad case button refused", any("not on the wall" in (a.get("text") or "") for a in acks(sent)), acks(sent))
sent = tap(u, "rfw:zz")
chk("unknown rfw callback ignored", not reply(sent))
sent = tap(779401, "rfw:menu")
t = reply(sent).get("text", "")
chk("menu tap -> wall", "Red Flag Wall" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", acks(sent))
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))

# message sizes
for i in range(len(CASE_STUDIES)):
    chk("case %d fits Telegram limit" % (i + 1), len(R.case_text(CASE_STUDIES[i])) < 4096)
for q in ("", "solana", "zzz"):
    for pg in (0, 1):
        chk("list %r page %d fits" % (q, pg), len(R.list_text({"query": q, "page": pg})) < 4096)

# secrets
for cmdname in ("redflagwall", "flagwall"):
    for secret, words in ((PHRASE, ["abandon"]), (PHRASE24, ["abandon"]), (HEX_KEY, [HEX_KEY[2:10]]),
                          (JSON_KEY, ["7,7,7"]), (B58_KEY, [B58_KEY[:12]]), (SOL_KEY, [SOL_KEY[:12]]),
                          ("https://solscan.io/account/" + SOL_KEY, [SOL_KEY[:12]]),
                          ("https://solscan.io/account/" + B58_KEY, [B58_KEY[:12]]),
                          ("https://explorer.solana.com/address/" + SOL_KEY, [SOL_KEY[:12]]),
                          ("case " + PHRASE, ["abandon"]),
                          (",".join(PHRASE.split()), ["abandon,abandon"]),
                          ('{"secretKey":[' + ",".join(["9"] * 64) + "]}", ["9,9,9"]),
                          ("xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi", ["xprv9s21"])):
        LOGS.clear()
        sent = run("/%s %s" % (cmdname, secret))
        t = any_text(sent)
        tag = "/%s secret %s" % (cmdname, secret[:14])
        chk(tag + " refused", "seed phrase or private key" in t, t[:200])
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        chk(tag + " refusal not a reply quoting the paste",
            (reply(sent).get("reply_parameters") or {}).get("message_id") is None, reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "rfw_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "restrictChatMember") for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])
chk("secret paste not saved in views", "abandon" not in json.dumps(G._load()))

for pub in ("/redflagwall", "/flagwall freeze", "/redflagwall 3", "/redflagwall card 2", "/redflagwall " + USDC):
    chk("public input kept in recent log: " + pub[:70], bot._recent_safe_text(pub) == pub, bot._recent_safe_text(pub))
chk("Rug-Proof Sim log redaction still works", "abandon" not in bot._recent_safe_text("/rugsim " + PHRASE))
chk("Tokenomics Lab log redaction still works", "abandon" not in bot._recent_safe_text("/tokenomics " + PHRASE))

for c in ("/redflagwall", "/flagwall"):
    for arg in (PHRASE, SOL_KEY, "freeze", USDC):
        m = gmsg(c + " " + arg, 5)
        chk("moderation lets %s %s through" % (c, arg[:12]), bot.classify(m) == (None, None), bot.classify(m))

MODE["mode"] = "off"
t = any_text(run("/redflagwall"))
chk("mode off -> not handled by Red Flag Wall", "Red Flag Wall" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/redflagwall", user=123456))
chk("admins mode -> non-admin not handled", "Red Flag Wall" not in t, t[:200])
t = reply(run("/redflagwall", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "Red Flag Wall" in t, t[:200])
MODE["mode"] = "public"

u = 991100
run("/redflagwall", user=u)
SENT.clear()
bot.process(bot.load_state(), {"message": gmsg("/redflagwall", u)})
chk("per-user cooldown applies", not reply(SENT), any_text(SENT)[:200])

MODE["mode"] = "off"
sent = tap(779402, "rfw:menu")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
sent = tap(779403, "rfw:o:1")
chk("case button ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Red Flag Wall button", any(b.get("callback_data") == "rfw:menu" for b in flat), flat)
chk("/tools Red Flag Wall button label",
    any(b.get("text") == "\U0001F6A9 Red Flag Wall (/redflagwall)" for b in flat), [b.get("text") for b in flat])
for name, data in (("Rug-Proof Sim", "rugsim:menu"), ("Tokenomics Lab", "tokenomics:how"), ("Poison Radar", "poisonradar:how"),
                   ("Safety Hub", "safetyhub:how"), ("Rug Scorecard", "rugscore:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
mt = p.get("text", "")
chk("/tools text has no extra Red Flag Wall line (button only)", "Red Flag Wall" not in mt and "redflagwall" not in mt,
    mt[-400:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
# Dec 31 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; require under Telegram's 4,096 limit with >= 150 spare.
chk("/tools text under 4,096 with >= 150 UTF-16 units spare (was exact 3,889 / 3,916 pin)", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 4096 - 150,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Red Flag Wall button hidden while red_flag_wall is off",
    not any(b.get("callback_data") == "rfw:menu" for b in flat), flat)
MODE["mode"] = "public"

live = json.load(open(os.path.join(HERE, "config.json")))
chk("config red_flag_wall.mode is public", live.get("red_flag_wall", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)
chk("no unexpected network calls", NET == [], NET[:3])

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
