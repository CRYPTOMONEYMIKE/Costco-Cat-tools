#!/usr/bin/env python3
"""Offline checks for the Phishing Screenshot Checker inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files, temp image dir. Nothing is posted or downloaded.
Usage: test_phishing_screenshot_tg.py"""
import glob
import os
import tempfile
os.environ.setdefault("BAG_WATCH_DB", os.path.join(tempfile.mkdtemp(prefix="bwtest_"), "bw.sqlite"))   # never the live DB
import shutil
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="psc_tg_test_")
PSC = os.environ.get("PSC_DIR") or "/workspace/tools/phishing-screenshot-checker"
sys.path.insert(0, PSC)
IMG_TMP = os.path.join(tmp, "imgtmp")
os.makedirs(IMG_TMP)
os.environ["PSC_TMP"] = IMG_TMP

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
import phishing_screenshot_tg as TG  # noqa: E402
import free_tools_menu as M  # noqa: E402

TG.SYNC = True
NEVER_SHARE = "Never share your seed phrase or private key with anyone."
MODE = {"mode": "public", "user_cooldown_seconds": 0, "user_hourly_limit": 20}
TG.cfg = lambda: dict(MODE)
SENT = []
SAMPLES = os.path.join(PSC, "tests", "samples")
FILES = {}


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


def fake_download(file_id, dest_dir):
    src = FILES[file_id]
    if src == "ERROR":
        raise RuntimeError("download failed")
    dst = os.path.join(dest_dir, "img.png")
    shutil.copy(src, dst)
    return dst


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
TG.DOWNLOADER = fake_download
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}
mid = [700]
uid = [996000]


def photo(name):
    fid = "fid_%s_%d" % (name, len(FILES))
    FILES[fid] = os.path.join(SAMPLES, name)
    return [{"file_id": fid + "_s", "width": 90, "height": 60, "file_size": 1000},
            {"file_id": fid, "width": 900, "height": 600, "file_size": 50000}]


def gmsg(user, text=None, caption=None, photo_name=None, reply=None, thread=None, document=None):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "from": {"id": user, "first_name": "Tester", "is_bot": False}}
    if text is not None:
        m["text"] = text
    if caption is not None:
        m["caption"] = caption
    if photo_name:
        m["photo"] = photo(photo_name)
    if document:
        m["document"] = document
    if reply is not None:
        m["reply_to_message"] = reply
    if thread:
        m["message_thread_id"] = thread
        m["is_topic_message"] = True
    return m


def dmsg(user, text=None, caption=None, photo_name=None):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": user, "type": "private"},
         "from": {"id": user, "first_name": "Tester", "is_bot": False}}
    if text is not None:
        m["text"] = text
    if caption is not None:
        m["caption"] = caption
    if photo_name:
        m["photo"] = photo(photo_name)
    return m


fails = []
checks = [0]


def chk(name, cond, detail=""):
    checks[0] += 1
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  %s" % (detail,)))
    if not cond:
        fails.append(name)


def run(m, edited=False):
    SENT.clear()
    bot.process(bot.load_state(), {"edited_message" if edited else "message": m})
    return [s for s in SENT if s["method"] == "sendMessage"]


def new_user():
    uid[0] += 1
    return uid[0]


def texts(sent):
    return "\n".join(str(s["params"].get("text") or "") for s in sent)


chk("module imported by bot", bot.phishing_screenshot_tg is not None)

# ---- DM: any photo is checked automatically
u = new_user()
s = run(dmsg(u, photo_name="scam_support_seed_dm.png"))
chk("DM photo auto-checked", len(s) == 1 and "LIKELY SCAM" in texts(s), texts(s))
chk("DM reply goes to the DM chat", s and s[0]["params"].get("chat_id") == u, s)
chk("DM reply has disclaimer", "Safety aid, not a guarantee. Never share your seed phrase." in texts(s))
chk("pass 5c: scam reply has the never-share line", NEVER_SHARE in texts(s), texts(s))
s = run(dmsg(new_user(), photo_name="safe_friend_chat.png"))
chk("DM safe photo -> No known scam signs found", "NO KNOWN SCAM SIGNS FOUND" in texts(s), texts(s))
chk("pass 5c: lowest result never says Safe", "SAFE?" not in texts(s) and "\U0001F7E2 Safe" not in texts(s), texts(s))
chk("pass 5c: lowest result has the never-share line", NEVER_SHARE in texts(s), texts(s))
s = run(dmsg(new_user(), photo_name="blurry.png"))
chk("DM blurry photo -> couldn't read", "couldn't read" in texts(s).lower(), texts(s))
chk("pass 5c: couldn't-read reply has the never-share line", NEVER_SHARE in texts(s), texts(s))
dm = dmsg(new_user())
fid = "doc1"
FILES[fid] = os.path.join(SAMPLES, "scam_airdrop_claim.png")
dm["document"] = {"file_id": fid, "mime_type": "image/png", "file_name": "shot.png", "file_size": 1000}
s = run(dm)
chk("DM image sent as file checked", "LIKELY SCAM" in texts(s), texts(s))
s = run(dmsg(new_user(), text="/scamcheck"))
chk("DM /scamcheck shows how-to", "just send the screenshot" in texts(s), texts(s))
chk("pass 5c: how-to names the new result and the never-share line",
    "No known scam signs found" in texts(s) and NEVER_SHARE in texts(s), texts(s))
s = run(dmsg(new_user(), text="/start"))
chk("DM /start still handled by Watch Bot (not ours)", "Phishing Screenshot Checker" not in texts(s), texts(s))

# ---- Group
photo_msg = gmsg(new_user(), photo_name="scam_airdrop_claim.png")
s = run(photo_msg)
chk("group photo without command not checked", "Phishing Screenshot Checker" not in texts(s), texts(s))
s = run(gmsg(new_user(), text="/scamcheck", reply=photo_msg))
chk("group reply /scamcheck to photo checked", "LIKELY SCAM" in texts(s), texts(s))
chk("group reply replies to the command", s and s[0]["params"].get("reply_parameters", {}).get("message_id"), s)
s = run(gmsg(new_user(), text="/sc", reply=photo_msg))
chk("group reply /sc to photo checked", "LIKELY SCAM" in texts(s), texts(s))
s = run(gmsg(new_user(), text="/scamcheck@%s" % bot.CFG["bot_username"], reply=photo_msg))
chk("group reply /scamcheck@bot to photo checked", "LIKELY SCAM" in texts(s), texts(s))
safe_photo = gmsg(new_user(), photo_name="safe_official_link.png")
s = run(gmsg(new_user(), text="/sc", reply=safe_photo))
chk("group reply /sc safe photo -> No known scam signs found", "NO KNOWN SCAM SIGNS FOUND" in texts(s), texts(s))
s = run(gmsg(new_user(), caption="/scamcheck", photo_name="scam_nft_approval_popup.png"))
chk("group photo caption /scamcheck checked", "LIKELY SCAM" in texts(s), texts(s))
s = run(gmsg(new_user(), caption="is this real? /sc", photo_name="scam_unicode_lookalike.png"))
chk("group photo caption with /sc checked", "LIKELY SCAM" in texts(s), texts(s))
s = run(gmsg(new_user(), text="/scamcheck"))
chk("group /scamcheck with no photo keeps old pasted-text checker", "Message Check" in texts(s) or "Contract Scans" in texts(s), texts(s))
s = run(gmsg(new_user(), text="/scamcheck hello support please verify"))
chk("group /scamcheck <text> keeps old checker", "Phishing Screenshot Checker" not in texts(s), texts(s))
s = run(gmsg(new_user(), text="/sc"))
chk("group bare /sc shows how-to", "Phishing Screenshot Checker" in texts(s), texts(s))
s = run(gmsg(new_user(), caption="/scamcheck", photo_name="scam_airdrop_claim.png"), edited=True)
chk("edited photo caption not re-checked", "Phishing Screenshot Checker" not in texts(s), texts(s))

# ---- rate limit
MODE["user_cooldown_seconds"] = 60
u = new_user()
s1 = run(dmsg(u, photo_name="safe_friend_chat.png"))
s2 = run(dmsg(u, photo_name="safe_friend_chat.png"))
chk("per-user cooldown blocks second DM photo", len(s1) == 1 and len(s2) == 0, (len(s1), len(s2)))
MODE["user_cooldown_seconds"] = 0
MODE["user_hourly_limit"] = 2
u = new_user()
run(dmsg(u, photo_name="safe_friend_chat.png"))
run(dmsg(u, photo_name="safe_friend_chat.png"))
s3 = run(dmsg(u, photo_name="safe_friend_chat.png"))
chk("hourly limit replies with wait message", "this hour" in texts(s3), texts(s3))
MODE["user_hourly_limit"] = 20

# ---- images deleted
left = glob.glob(os.path.join(IMG_TMP, "psc_img_*"))
chk("no temp image dirs left after checks", not left, left)
FILES["err"] = "ERROR"
dm = dmsg(new_user())
dm["photo"] = [{"file_id": "err", "width": 900, "height": 600, "file_size": 10}]
s = run(dm)
chk("download error -> friendly reply", "couldn't check" in texts(s).lower(), texts(s))
left = glob.glob(os.path.join(IMG_TMP, "psc_img_*"))
chk("no temp image dirs left after error", not left, left)

# ---- modes
MODE["mode"] = "off"
s = run(dmsg(new_user(), photo_name="scam_support_seed_dm.png"))
chk("mode off: DM photo ignored", "Phishing Screenshot Checker" not in texts(s), texts(s))
s = run(gmsg(new_user(), text="/sc", reply=photo_msg))
chk("mode off: group reply /sc not ours", "Phishing Screenshot Checker" not in texts(s), texts(s))
chk("mode off: menu hides button", not M.screenshot_check_on())
MODE["mode"] = "admins"
s = run(dmsg(new_user(), photo_name="scam_support_seed_dm.png"))
chk("mode admins: non-admin DM photo ignored", "Phishing Screenshot Checker" not in texts(s), texts(s))
s = run(gmsg(ADMIN, text="/sc", reply=photo_msg))
chk("mode admins: admin reply checked", "LIKELY SCAM" in texts(s), texts(s))
MODE["mode"] = "public"

# ---- /tools menu
chk("menu shows button when public", M.screenshot_check_on())
kb = M.menu_markup() if hasattr(M, "menu_markup") else None
if kb is None:
    for nm in dir(M):
        if nm.startswith("menu") and callable(getattr(M, nm)):
            try:
                v = getattr(M, nm)()
                if isinstance(v, dict) and "inline_keyboard" in v:
                    kb = v
            except Exception as e:  # menu function needs arguments; skip it
                print("menu lookup skipped %s: %s" % (nm, type(e).__name__))
flat = [b.get("callback_data") for row in (kb or {}).get("inline_keyboard", []) for b in row]
chk("/tools menu has Phishing Screenshot button", "psc:how" in flat, flat)
SENT.clear()
bot.process(bot.load_state(), {"callback_query": {"id": "cb1", "from": {"id": new_user(), "first_name": "T"},
                                                   "data": "psc:how", "message": gmsg(1, text="menu")}})
s = [x for x in SENT if x["method"] == "sendMessage"]
chk("menu tap shows how-to", "Phishing Screenshot Checker" in texts(s), texts(s))

# ---- Dec 29 2026 review H1: moderation runs BEFORE the screenshot checker, exactly once
_real_moderate = bot.moderate
_mod_calls = []


def _spy_moderate(m):
    _mod_calls.append(m.get("message_id"))
    return _real_moderate(m)


bot.moderate = _spy_moderate
SCAM_CAP = "Send 1 SOL and receive 2 SOL back"


def _deleted(mid_):
    return any(x["method"] == "deleteMessage" and x["params"].get("message_id") == mid_ for x in SENT)


for label, cap in (("plain", SCAM_CAP), ("/sc", SCAM_CAP + " /sc"), ("/scamcheck", SCAM_CAP + " /scamcheck"),
                   ("invite /sc", "join t.me/+AbCdEfGhIjK123 /sc")):
    _mod_calls.clear()
    m = gmsg(new_user(), caption=cap, photo_name="scam_airdrop_claim.png")
    s = run(m)
    chk("H1 scam caption [%s] is moderated" % label, _deleted(m["message_id"]), [x["method"] for x in SENT])
    chk("H1 scam caption [%s] not screenshot-checked" % label, "LIKELY SCAM" not in texts(s) and "NO KNOWN SCAM SIGNS" not in texts(s), texts(s))
    chk("H1 moderate() ran exactly once [%s]" % label, _mod_calls == [m["message_id"]], _mod_calls)
_mod_calls.clear()
m = gmsg(new_user(), caption="is this legit? /sc", photo_name="scam_airdrop_claim.png")
s = run(m)
chk("H1 clean caption /sc still checked", "LIKELY SCAM" in texts(s) and not _deleted(m["message_id"]), texts(s))
chk("H1 clean caption moderate() once", _mod_calls == [m["message_id"]], _mod_calls)
MODE["mode"] = "off"
_mod_calls.clear()
m = gmsg(new_user(), caption=SCAM_CAP + " /sc", photo_name="scam_airdrop_claim.png")
s = run(m)
chk("H1 tool OFF: scam caption /sc still moderated", _deleted(m["message_id"]) and _mod_calls == [m["message_id"]], [x["method"] for x in SENT])
MODE["mode"] = "public"
bot.moderate = _real_moderate

# ---- Dec 29 2026 review M9 / L5 / L6
s = run(gmsg(new_user(), caption="/scamcheck@SomeOtherBot", photo_name="scam_airdrop_claim.png"))
chk("L5 caption /scamcheck@OtherBot ignored", "Phishing Screenshot Checker" not in texts(s), texts(s))
s = run(gmsg(new_user(), caption="/sc@%s" % bot.CFG["bot_username"], photo_name="scam_airdrop_claim.png"))
chk("L5 caption /sc@ThisBot checked", "LIKELY SCAM" in texts(s), texts(s))
TG._jobs[0] = TG.MAX_CONCURRENT + TG.MAX_WAITING
s = run(gmsg(new_user(), caption="/sc", photo_name="scam_airdrop_claim.png"))
chk("M9 full queue replies busy right away", "checking a lot of screenshots" in texts(s) and "LIKELY SCAM" not in texts(s), texts(s))
TG._jobs[0] = 0
s = run(gmsg(new_user(), caption="/sc", photo_name="scam_airdrop_claim.png"))
chk("M9 job counter back to 0 after a check", TG._jobs[0] == 0 and "LIKELY SCAM" in texts(s), (TG._jobs[0], texts(s)))
MODE["user_hourly_limit"] = 1
u = new_user()
run(dmsg(u, photo_name="scam_support_seed_dm.png"))
s1 = run(dmsg(u, photo_name="scam_support_seed_dm.png"))
s2 = run(dmsg(u, photo_name="scam_support_seed_dm.png"))
chk("L6 hourly warning sent once", "checked a lot of screenshots" in texts(s1) and not s2, (texts(s1), texts(s2)))
MODE["user_hourly_limit"] = 20
u = new_user()
s1 = run(gmsg(u, text="/sc"))
s2 = run(gmsg(u, text="/sc"))
chk("L6 bare /sc how-to rate-limited", s1 and not s2, (len(s1), len(s2)))

# ---- existing tools still wired
chk("/detox still wired", bot.spl_drain_tg is not None)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED", checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
