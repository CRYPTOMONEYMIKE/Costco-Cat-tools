#!/usr/bin/env python3
"""Offline checks for /rugsim /rugproof (Rug-Proof Simulator) inside bot.py.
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
RPS = os.environ.get("RUG_PROOF_SIM_DIR") or "/workspace/tools/rug-proof-sim"
sys.path.insert(0, RPS)
tmp = tempfile.mkdtemp(prefix="rugsim_tg_test_")
os.environ["RUG_PROOF_SIM_STATE"] = os.path.join(tmp, "rug_proof_sim_sessions.json")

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
import rug_proof_sim_tg as G  # noqa: E402
from rpsim import engine as E  # noqa: E402
from rpsim.base58 import encode_base58  # noqa: E402

G.SYNC = True
G.STATE_PATH = os.environ["RUG_PROOF_SIM_STATE"]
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
            PHOTOS.append((f.read(8), caption, thread, os.path.basename(p)))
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


def sess(user):
    return G.get_session(user)


chk("bot imported rug_proof_sim_tg", getattr(bot, "rug_proof_sim_tg", None) is not None)

p = reply(run("/rugsim", thread=55))
t = p.get("text", "")
chk("/rugsim -> welcome", "Start the 10-mission bootcamp" in t and "Malicious Solana Transaction Simulation" in t, t[:300])
chk("/rugsim welcome has Start button", any(b.get("text", "").endswith("Start Mission 1") for b in buttons(p)), buttons(p))
chk("/rugsim label-safe", label_safe(t), t)
chk("/rugsim replies in same topic", p.get("message_thread_id") == 55, p)
chk("/rugsim replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/rugsim disables link previews", (p.get("link_preview_options") or {}).get("is_disabled") is True, p)
chk("/rugsim@bot -> welcome", "bootcamp" in reply(run("/rugsim@CostcopussycatCCAT_bot")).get("text", ""))
chk("/rugproof alias -> welcome", "bootcamp" in reply(run("/rugproof")).get("text", ""))
chk("/RUGSIM uppercase -> welcome", "bootcamp" in reply(run("/RUGSIM")).get("text", ""))
chk("/rugsim help -> welcome", "bootcamp" in reply(run("/rugsim help")).get("text", ""))
chk("/rugsim blah -> usage", "How to play" in reply(run("/rugsim blah")).get("text", ""))

t = any_text(run("/tokenomics demo thin"))
chk("/tokenomics still Tokenomics Lab", "Thin-LP" in t, t[:200])
t = any_text(run("/poisonradar demo clean"))
chk("/poisonradar still Poison Radar", "Poison Radar" in t, t[:200])

# ---- full game through buttons
u = 770001
run("/rugsim", user=u)
s = sess(u)
start_cb = "rugsim:s:%d:%s" % (u, s["nonce"])
sent = tap(u, start_cb)
p = reply(sent)
t = p.get("text", "")
chk("Start button -> Mission 1", "Mission 1 of 10" in t and "Mission 1: " in t, t[:300])
chk("mission shows A-D buttons", [b["text"] for b in buttons(p)] == ["A", "B", "C", "D"][:len(buttons(p))]
    and 3 <= len(buttons(p)) <= 4, buttons(p))
chk("mission buttons under 64 bytes", all(len(b["callback_data"].encode()) <= 64 for b in buttons(p)), buttons(p))
chk("mission label-safe", label_safe(t), t)
chk("button tap answered", acks(sent), [c["method"] for c in sent])
chk("button reply in same topic", p.get("message_thread_id") == 55, p)

# another player cannot use this player's buttons
other_btn = buttons(p)[0]["callback_data"]
sent = tap(770002, other_btn)
chk("other player tap refused", not reply(sent) and any("another player" in (a.get("text") or "") for a in acks(sent)),
    acks(sent))

plan = [True, False, True, True, False, True, True, True, True, False]
for i, want in enumerate(plan):
    s = sess(u)
    st = s["state"]
    chk("mission %d screen" % (i + 1), st["screen"] == "mission" and E.current_mission(st)["id"] == i + 1,
        (st["screen"], st["queueIndex"]))
    p = reply(tap(u, "rugsim:noop"))  # unknown callback ignored
    m = E.current_mission(st)
    idx = [k for k, c in enumerate(m["choices"]) if bool(c["correct"]) == want][0]
    cbs = ["rugsim:c:%d:%s:%s" % (u, s["nonce"], c["id"]) for c in m["choices"]]
    sent = tap(u, cbs[idx])
    t = reply(sent).get("text", "")
    chk("answer mission %d -> feedback" % (i + 1), ("Safe choice" if want else "Dangerous choice") in t
        and "Pro Rule:" in t, t[:300])
    # double tap on the same answer is ignored
    sent2 = tap(u, cbs[idx])
    chk("double answer tap ignored on mission %d" % (i + 1), not reply(sent2), any_text(sent2)[:200])
    nb = buttons(reply(sent))
    chk("feedback has continue button %d" % (i + 1), len(nb) == 1 and nb[0]["callback_data"].startswith("rugsim:n:"), nb)
    sent = tap(u, nb[0]["callback_data"])
s = sess(u)
chk("after 10 missions -> results", s["state"]["screen"] == "results", s["state"]["screen"])
t = reply(sent).get("text", "")
chk("results show first-try score 7 and Sharp Scout", "First-try Safety Score: 7/10" in t and "Sharp Scout" in t, t)
chk("results list first-try misses", "First-try misses: 2" in t and "Still missed: 2, 5, 10" in t, t)
rb = {b["text"]: b["callback_data"] for b in buttons(reply(sent))}
chk("results buttons", any("Certificate" in k for k in rb) and any("Share" in k for k in rb)
    and any("Retry missed" in k for k in rb) and any("Restart" in k for k in rb), rb)

# stale button from mission 1 (old nonce after restart? same run nonce) -> old choice id not on results screen
sent = tap(u, cbs[0])
chk("answer button on results screen ignored", not reply(sent), any_text(sent)[:200])

# share
share_cb = [v for k, v in rb.items() if "Share" in k][0]
t = reply(tap(u, share_cb)).get("text", "")
chk("share text", t.startswith("Costco Cat Certified Rug-Proof\nScout: Costco Cat Scout\nScore: 7/10\nRank: Sharp Scout"), t)

# name
t = any_text(run("/rugsim name <b>Dock</b> Scout", user=u))
chk("name sanitized", "Badge name set to: Dock Scout" in t, t)
t = reply(run("/rugsim share", user=u)).get("text", "")
chk("share uses new name", "Scout: Dock Scout" in t, t)

# certificate
PHOTOS.clear()
cert_cb = [v for k, v in rb.items() if "Certificate" in k][0]
tap(u, cert_cb)
chk("certificate photo sent", PHOTOS and PHOTOS[-1][0] == b"\x89PNG\r\n\x1a\n", PHOTOS[-1:] )
chk("certificate caption has share text", PHOTOS and "Scout: Dock Scout" in (PHOTOS[-1][1] or ""), PHOTOS[-1:])
chk("certificate in same topic", PHOTOS and PHOTOS[-1][2] == 55, PHOTOS[-1:])
chk("certificate temp file removed", PHOTOS and not os.path.exists(os.path.join(tempfile.gettempdir(), PHOTOS[-1][3])), PHOTOS[-1:])
PHOTOS.clear()
run("/rugsim cert", user=u)
chk("/rugsim cert sends photo", len(PHOTOS) == 1, PHOTOS)

# retry drills
retry_cb = [v for k, v in rb.items() if "Retry missed" in k][0]
sent = tap(u, retry_cb)
t = reply(sent).get("text", "")
chk("retry -> Drill 1 of 3", "Drill 1 of 3" in t and "RETRY DRILL" in t and "Mission 2: " in t, t[:300])
for _drill in range(3):
    s = sess(u)
    st = s["state"]
    m = E.current_mission(st)
    good = [c for c in m["choices"] if c["correct"]][0]
    tap(u, "rugsim:c:%d:%s:%s" % (u, s["nonce"], good["id"]))
    s = sess(u)
    sent = tap(u, "rugsim:n:%d:%s" % (u, s["nonce"]))
t = reply(sent).get("text", "")
s = sess(u)
chk("drills complete -> results", s["state"]["screen"] == "results", s["state"]["screen"])
chk("drill recoveries shown, score unchanged", "Drill recoveries: 3" in t and "First-try Safety Score: 7/10" in t
    and "Every miss was recovered in drills." in t, t)
chk("retry button gone after recovery", not any("Retry" in b["text"] for b in buttons(reply(sent))), buttons(reply(sent)))

# old nonce after restart
old_nonce = sess(u)["nonce"]
restart_cb = [b["callback_data"] for b in buttons(reply(sent)) if "Restart" in b["text"]][0]
sent = tap(u, restart_cb)
chk("restart -> Mission 1", "Mission 1 of 10" in reply(sent).get("text", ""), reply(sent).get("text", "")[:200])
chk("restart changes nonce", sess(u)["nonce"] != old_nonce)
sent = tap(u, "rugsim:n:%d:%s" % (u, old_nonce))
chk("stale button from old run refused", any("expired" in (a.get("text") or "") for a in acks(sent)),
    acks(sent))

# text answers
u2 = 770003
run("/rugsim start", user=u2)
chk("/rugsim start -> mission", sess(u2)["state"]["screen"] == "mission")
t = reply(run("/rugsim a", user=u2)).get("text", "")
chk("/rugsim a answers", "choice" in t and "Pro Rule:" in t, t[:200])
t = reply(run("/rugsim next", user=u2)).get("text", "")
chk("/rugsim next -> mission 2", "Mission 2 of 10" in t, t[:200])
t = reply(run("/rugsim 2", user=u2)).get("text", "")
chk("/rugsim 2 answers by number", "Pro Rule:" in t, t[:200])
t = reply(run("/rugsim d", user=u2)).get("text", "")
chk("answering twice -> note", "Next mission" in t, t[:200])
t = any_text(run("/rugsim cert", user=u2))
chk("cert before finishing -> note", "Finish the bootcamp" in t, t[:200])
t = reply(run("/rugsim", user=u2)).get("text", "")
chk("/rugsim mid-game resumes current screen", "Mission 2 of 10" in t and "bootcamp" not in t, t[:200])

# persistence across reload
G._cache["sessions"] = None
chk("sessions persist on disk", sess(u2) is not None and sess(u2)["state"]["screen"] == "feedback")

# perfect run via text
u3 = 770004
run("/rugsim start", user=u3)
for _ in range(10):
    st = sess(u3)["state"]
    m = E.current_mission(st)
    k = [i for i, c in enumerate(m["choices"]) if c["correct"]][0]
    run("/rugsim " + "abcd"[k], user=u3)
    sent = run("/rugsim next", user=u3)
t = reply(sent).get("text", "")
chk("perfect run -> 10/10 Rug-Proof Legend", "First-try Safety Score: 10/10" in t and "Rug-Proof Legend" in t
    and "Perfect run" in t, t)

# message sizes

# secrets
for cmdname in ("rugsim", "rugproof"):
    for secret, words in ((PHRASE, ["abandon"]), (PHRASE24, ["abandon"]), (HEX_KEY, [HEX_KEY[2:10]]),
                          (JSON_KEY, ["7,7,7"]), (B58_KEY, [B58_KEY[:12]]), (SOL_KEY, [SOL_KEY[:12]]),
                          ("https://solscan.io/account/" + SOL_KEY, [SOL_KEY[:12]]),
                          ("https://solscan.io/account/" + B58_KEY, [B58_KEY[:12]]),
                          ("https://explorer.solana.com/address/" + SOL_KEY, [SOL_KEY[:12]]),
                          ("name " + PHRASE, ["abandon"]),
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
            any(a == "WOULD_deleteMessage" and kw.get("why") == "rugsim_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "restrictChatMember") for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])
chk("secret paste not saved as badge name", "abandon" not in json.dumps(G._load()))

for pub in ("/rugsim", "/rugproof start", "/rugsim name Dock Scout", "/rugsim a", "/rugsim " + USDC):
    chk("public input kept in recent log: " + pub[:70], bot._recent_safe_text(pub) == pub, bot._recent_safe_text(pub))
chk("Tokenomics Lab log redaction still works", "abandon" not in bot._recent_safe_text("/tokenomics " + PHRASE))
chk("Poison Radar log redaction still works", "abandon" not in bot._recent_safe_text("/poisonradar " + PHRASE))

for c in ("/rugsim", "/rugproof"):
    for arg in (PHRASE, SOL_KEY, "name Scout"):
        m = gmsg(c + " " + arg, 5)
        chk("moderation lets %s %s through" % (c, arg[:12]), bot.classify(m) == (None, None), bot.classify(m))

MODE["mode"] = "off"
t = any_text(run("/rugsim"))
chk("mode off -> not handled by Rug-Proof Sim", "bootcamp" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/rugsim", user=123456))
chk("admins mode -> non-admin not handled", "bootcamp" not in t, t[:200])
t = reply(run("/rugsim", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "bootcamp" in t, t[:200])
MODE["mode"] = "public"

u = 991100
run("/rugsim", user=u)
SENT.clear()
bot.process(bot.load_state(), {"message": gmsg("/rugsim", u)})
chk("per-user cooldown applies", not reply(SENT), any_text(SENT)[:200])

sent = tap(779401, "rugsim:menu")
t = reply(sent).get("text", "")
chk("menu tap -> welcome or current screen", "Rug-Proof Simulator" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", acks(sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
MODE["mode"] = "off"
sent = tap(779402, "rugsim:menu")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
sent = tap(u3, "rugsim:n:%d:%s" % (u3, sess(u3)["nonce"]))
chk("game button ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Rug-Proof Sim button", any(b.get("callback_data") == "rugsim:menu" for b in flat), flat)
chk("/tools Rug-Proof Sim button label",
    any(b.get("text") == "\U0001F3AE Rug-Proof Sim (/rugsim)" for b in flat), [b.get("text") for b in flat])
for name, data in (("Tokenomics Lab", "tokenomics:how"), ("Poison Radar", "poisonradar:how"),
                   ("Safety Hub", "safetyhub:how"), ("Rug Scorecard", "rugscore:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
mt = p.get("text", "")
chk("/tools text has no extra Rug-Proof line (button only)", "Rug-Proof" not in mt and "rugsim" not in mt, mt[-400:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
# Dec 31 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; require under Telegram's 4,096 limit with >= 150 spare.
chk("/tools text under 4,096 with >= 150 UTF-16 units spare (was exact 3,889 / 3,916 pin)", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 4096 - 150,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Rug-Proof Sim button hidden while rug_proof_sim is off",
    not any(b.get("callback_data") == "rugsim:menu" for b in flat), flat)
MODE["mode"] = "public"

live = json.load(open(os.path.join(HERE, "config.json")))
chk("config rug_proof_sim.mode is public", live.get("rug_proof_sim", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)
chk("no unexpected network calls", NET == [], NET[:3])

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
