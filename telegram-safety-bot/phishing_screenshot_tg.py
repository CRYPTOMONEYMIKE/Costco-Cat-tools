#!/usr/bin/env python3
"""Phishing Screenshot Checker for the Costco Cat Telegram bot (Dec 28 2026).

Lowest friction:
- Private DM with the bot: ANY photo (or image sent as a file) is checked automatically. No command needed.
  /scamcheck or /sc in the DM shows how to use it.
- Group: reply to a photo with /scamcheck (alias /sc), or send a photo whose caption contains /scamcheck or /sc.
  /scamcheck <pasted text> with no photo keeps the older pasted-message checker, unchanged.
- /tools menu button shows how to use it.

The bot replies with No known scam signs found / Suspicious / Likely Scam and plain-English reasons.
Read-only: links inside screenshots are never opened. The downloaded image goes to a private temp dir and is
deleted right after OCR, also on errors. OCR text is never logged. Rate limited per user.
Config: config.json -> "phishing_screenshot": {"mode": "off|admins|public", "user_cooldown_seconds": 15,
"user_hourly_limit": 20}. Read on each use, no restart.
"""
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
PSC_DIR = os.environ.get("PSC_DIR") or "/workspace/tools/phishing-screenshot-checker"
if PSC_DIR not in sys.path:
    sys.path.insert(0, PSC_DIR)

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 15, "user_hourly_limit": 20}
COMMANDS = ("scamcheck", "sc")
MENU_BUTTON = {"text": "\U0001F50E\U0001F6E1\uFE0F Phishing Screenshot Check (send a screenshot)",
               "callback_data": "psc:how"}
MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_CONCURRENT = 2
MAX_WAITING = 4              # review M9: at most 2 running + 4 waiting jobs; more -> "busy" right away
DOWNLOAD_DEADLINE_S = 45     # review M9: whole-download deadline (the socket timeout is per read)
MAX_USERS_TRACKED = 5000
USAGE_COOLDOWN_S = 60        # review L6: bare /sc how-to replies per user
SYNC = False                 # tests set True to run inline
DOWNLOADER = None            # tests replace the Telegram download
CHECKER = None               # tests replace the OCR + analysis
TMP_ROOT = os.environ.get("PSC_TMP") or None   # default: system temp
IMAGE_MIMES = ("image/jpeg", "image/png", "image/webp", "image/bmp", "image/tiff")
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff")

_cool = {}
_hour = {}
_warned = {}                 # uid -> monotonic time of the last "hourly limit" warning
_usage = {}                  # uid -> monotonic time of the last bare /sc how-to reply
_lock = threading.Lock()
_slots = threading.BoundedSemaphore(MAX_CONCURRENT)
_jobs = [0]                  # running + waiting jobs

CMD_RE = re.compile(r"(?i)^/(scamcheck|sc)(?:@(\w+))?\s*$")
CAPTION_CMD_RE = re.compile(r"(?i)(?:^|\s)/(scamcheck|sc)(?:@(\w+))?(?=\s|$)")


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("phishing_screenshot") or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("phishing_screenshot config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def _allowed(B, user_msg_from, sender_chat=None):
    m = mode()
    if m == "public":
        return True
    if m == "admins":
        try:
            return bool(B.is_privileged({"from": user_msg_from or {}, "sender_chat": sender_chat}))
        except Exception:  # noqa: BLE001
            return False
    return False


def _evict(now):
    """review L6: only forget users whose limits have fully expired (last use over an hour ago)."""
    for k in [k for k, t in _cool.items() if now - t >= 3600]:
        _cool.pop(k, None)
        _hour.pop(k, None)
    for d in (_warned, _usage):
        for k in [k for k, t in d.items() if now - t >= 3600]:
            d.pop(k, None)


def _rate_limited(uid):
    """Per-user cooldown plus an hourly cap (monotonic clock). Returns a short reason or None."""
    c = cfg()
    now = time.monotonic()
    with _lock:
        last = _cool.get(uid)
        if last is not None and now - last < float(c.get("user_cooldown_seconds", 15)):
            return "cooldown"
        hits = [t for t in _hour.get(uid, []) if now - t < 3600]
        if len(hits) >= int(c.get("user_hourly_limit", 20)):
            _hour[uid] = hits
            return "hourly"
        if uid not in _cool and len(_cool) >= MAX_USERS_TRACKED:
            _evict(now)
            if len(_cool) >= MAX_USERS_TRACKED:
                return "busy"   # refuse new users rather than resetting anyone's active limit
        hits.append(now)
        _hour[uid] = hits
        _cool[uid] = now
    return None


def _usage_ok(uid):
    """review L6: the bare /sc how-to reply is sent at most once a minute per user."""
    now = time.monotonic()
    with _lock:
        last = _usage.get(uid)
        if last is not None and now - last < USAGE_COOLDOWN_S:
            return False
        if len(_usage) >= MAX_USERS_TRACKED:
            _evict(now)
        _usage[uid] = now
    return True


def image_of(msg):
    """Return (file_id, file_size) if the message carries a photo or an image file, else None."""
    if not isinstance(msg, dict):
        return None
    photos = msg.get("photo") or []
    if photos:
        best = max(photos, key=lambda p: int(p.get("file_size") or 0) or int(p.get("width") or 0) * int(p.get("height") or 0))
        return best.get("file_id"), int(best.get("file_size") or 0)
    doc = msg.get("document") or {}
    if doc:
        mime = str(doc.get("mime_type") or "").lower()
        name = str(doc.get("file_name") or "").lower()
        if mime in IMAGE_MIMES or (not mime and name.endswith(IMAGE_EXT)) or (mime == "application/octet-stream" and name.endswith(IMAGE_EXT)):
            return doc.get("file_id"), int(doc.get("file_size") or 0)
    return None


def _download(B, file_id, dest_dir):
    """Download one Telegram file into dest_dir. Returns the local path. Never logs the token or URL."""
    if DOWNLOADER is not None:
        return DOWNLOADER(file_id, dest_dir)
    res = B.api("getFile", file_id=file_id)
    if not res.get("ok"):
        raise RuntimeError("getFile failed")
    info = res.get("result") or {}
    fp = str(info.get("file_path") or "")
    if not fp or fp.startswith("/") or ".." in fp or "://" in fp:
        raise RuntimeError("bad file path")
    if int(info.get("file_size") or 0) > MAX_IMAGE_BYTES:
        raise RuntimeError("too large")
    token = getattr(B, "TOKEN", "") or os.environ.get("TELEGRAM_BOT_TOKEN", "")
    url = "https://api.telegram.org/file/bot%s/%s" % (token, fp)
    ext = os.path.splitext(fp)[1].lower()
    path = os.path.join(dest_dir, "img" + (ext if ext in IMAGE_EXT else ".jpg"))
    deadline = time.monotonic() + DOWNLOAD_DEADLINE_S
    with requests.get(url, stream=True, timeout=(10, 30)) as r:
        r.raise_for_status()
        size = 0
        with open(path, "wb") as fh:
            for chunk in r.iter_content(64 * 1024):
                if time.monotonic() > deadline:
                    raise RuntimeError("download too slow")
                size += len(chunk)
                if size > MAX_IMAGE_BYTES:
                    raise RuntimeError("too large")
                fh.write(chunk)
    return path


def _check_file(path, extra_text):
    if CHECKER is not None:
        return CHECKER(path, extra_text)
    from psc import analyze
    return analyze.check_image(path, extra_text, delete_after_ocr=True)   # review L7: picture deleted right after OCR


def _texts():
    from psc.analyze import DISCLAIMER, ICON
    return DISCLAIMER, ICON


def usage_text():
    d, icon = _texts()
    return (icon + " Phishing Screenshot Checker (free)\n\n"
            "\U0001F4F8 Got a weird DM, link, \"airdrop\", wallet popup or \"support\" message?\n\n"
            "\U0001F4AC In a private chat with me: just send the screenshot. No command needed! \u2728\n"
            "\U0001F465 In the group: reply to the photo with /scamcheck (or /sc), or send the photo with "
            "/scamcheck in the caption.\n\n"
            "I reply with \U0001F7E2 No known scam signs found, \U0001F7E1 Suspicious or \U0001F534 Likely Scam and "
            "the reasons, and I never open the links. \U0001F512\n"
            "\u26A0\uFE0F No checker catches every trick, so \"no known scam signs\" never means safe.\n"
            "\U0001F510 Never share your seed phrase or private key with anyone.\n"
            "\U0001F4DD /scamcheck <pasted message> still checks pasted text.\n\n" + d)


def _sweep_old_tmp():
    """Remove leftover temp dirs from crashes (older than 1 hour)."""
    root = TMP_ROOT or tempfile.gettempdir()
    try:
        for name in os.listdir(root):
            if name.startswith(("psc_img_", "psc_ocr_")):   # review L7: old OCR temp files from before the fix
                p = os.path.join(root, name)
                if time.time() - os.path.getmtime(p) > 3600:
                    if os.path.isdir(p):
                        shutil.rmtree(p, ignore_errors=True)
                    else:
                        try:
                            os.remove(p)
                        except OSError:
                            pass
    except OSError:
        pass


def process_image(B, file_id, size, extra_text=""):
    """Download, OCR, analyze, and ALWAYS delete the image. Returns reply text."""
    d, icon = _texts()
    if size and size > MAX_IMAGE_BYTES:
        return icon + " That image is too big for me to check. Send a normal screenshot. \U0001F4F8\n\n" + d
    _sweep_old_tmp()
    tmp = tempfile.mkdtemp(prefix="psc_img_", dir=TMP_ROOT)
    try:
        if not _slots.acquire(timeout=60):
            return icon + " I'm checking other screenshots right now. Please try again in a minute. \u23F3\n\n" + d
        try:
            path = _download(B, file_id, tmp)
            text, _verdict = _check_file(path, extra_text)
            return text
        finally:
            _slots.release()
    except Exception as e:  # noqa: BLE001
        B.log("phishing_screenshot_error", error=B.redact(type(e).__name__))
        return icon + " I couldn't check that image. Try a clearer screenshot or paste the link. \U0001F615\n\n" + d
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _caption_for_us(B, caption):
    """review L5: "/scamcheck@OtherBot" in a caption is for another bot. Act only on a bare or @ThisBot command."""
    me = str(getattr(B, "BOT_USER", "")).lower()
    return any(not m.group(2) or m.group(2).lower() == me for m in CAPTION_CMD_RE.finditer(str(caption or "")))


def _caption_extra(msg):
    cap = str(msg.get("caption") or "")
    return CAPTION_CMD_RE.sub(" ", cap).strip()[:500]


def _work(B, img_msg, reply_to, thread, chat_id, extra):
    fid, size = image_of(img_msg)
    text = process_image(B, fid, size, extra)
    kw = {"reply_to": reply_to, "thread": thread}
    if chat_id is not None:
        kw["chat_id"] = chat_id
    try:
        B.send(text, "phishing_screenshot:result", **kw)
    except Exception as e:  # noqa: BLE001
        B.log("phishing_screenshot_send_error", error=B.redact(type(e).__name__))


def _job(B, img_msg, reply_to, thread, chat_id, extra):
    try:
        _work(B, img_msg, reply_to, thread, chat_id, extra)
    finally:
        with _lock:
            _jobs[0] -= 1


def _start(B, img_msg, reply_to, thread, chat_id, extra, uid):
    """review M9: bounded jobs. When full, reply "busy" right away instead of piling up threads."""
    with _lock:
        full = _jobs[0] >= MAX_CONCURRENT + MAX_WAITING
        if not full:
            _jobs[0] += 1
    if full:
        d, icon = _texts()
        kw = {"reply_to": reply_to, "thread": thread}
        if chat_id is not None:
            kw["chat_id"] = chat_id
        B.log("phishing_screenshot_busy")
        B.send(icon + " I'm checking a lot of screenshots right now. Please try again in a minute. \u23F3\n\n" + d,
               "phishing_screenshot:busy", **kw)
        return False
    if SYNC:
        _job(B, img_msg, reply_to, thread, chat_id, extra)
        return True
    try:
        threading.Thread(target=_job, args=(B, img_msg, reply_to, thread, chat_id, extra), daemon=True).start()
    except Exception as e:  # noqa: BLE001
        with _lock:
            _jobs[0] -= 1
        B.log("phishing_screenshot_error", error=B.redact(type(e).__name__))
        return False
    return True


def _too_fast(B, uid, reply_to, thread, chat_id, privileged):
    if privileged:
        return False
    why = _rate_limited(uid)
    if not why:
        return False
    B.log("phishing_screenshot_rate_limited", reason=why)
    if why == "hourly":
        with _lock:   # review L6: one hourly-limit warning per user per hour
            now = time.monotonic()
            if now - _warned.get(uid, -1e9) < 3600:
                return True
            _warned[uid] = now
        d, icon = _texts()
        kw = {"reply_to": reply_to, "thread": thread}
        if chat_id is not None:
            kw["chat_id"] = chat_id
        B.send(icon + " You've checked a lot of screenshots this hour. Please try again later. \u23F3\n\n" + d,
               "phishing_screenshot:hourly", **kw)
    return True


def handle_private(B, msg):
    """DM with the bot. Returns True if handled."""
    if mode() == "off":
        return False
    frm = msg.get("from") or {}
    if frm.get("is_bot"):
        return False
    chat_id = (msg.get("chat") or {}).get("id")
    uid = frm.get("id") or 0
    img = image_of(msg)
    text = str(msg.get("text") or "").strip()
    if img:
        if not _allowed(B, frm):
            return False
        if _too_fast(B, uid, None, None, chat_id, False):
            return True
        _start(B, msg, msg.get("message_id"), None, chat_id, _caption_extra(msg), uid)
        B.log("phishing_screenshot_check", where="private")
        return True
    m = CMD_RE.match(text)
    if m and (not m.group(2) or m.group(2).lower() == str(getattr(B, "BOT_USER", "")).lower()):
        if not _allowed(B, frm):
            return False
        rt = msg.get("reply_to_message") or {}
        rimg = image_of(rt)
        if rimg:
            if not _too_fast(B, uid, msg.get("message_id"), None, chat_id, False):
                _start(B, rt, msg.get("message_id"), None, chat_id, "", uid)
            return True
        if _usage_ok(uid):
            B.send(usage_text(), "private:/scamcheck", chat_id=chat_id)
        return True
    return False


def handle_group(B, msg, edited=False):
    """Group message. Returns True if it was a screenshot check (so nothing else handles it)."""
    if mode() == "off" or edited:
        return False
    frm = msg.get("from") or {}
    uid = frm.get("id") or 0
    priv = False
    try:
        priv = bool(B.is_privileged(msg))
    except Exception:  # noqa: BLE001
        priv = False
    thread = B.msg_thread(msg)
    img = image_of(msg)
    if img and _caption_for_us(B, msg.get("caption")):
        if not (mode() == "public" or (mode() == "admins" and priv)):
            return False
        if not _too_fast(B, uid, msg.get("message_id"), thread, None, priv):
            _start(B, msg, msg.get("message_id"), thread, None, _caption_extra(msg), uid)
        B.log("phishing_screenshot_check", where="group_caption")
        return True
    text = str(msg.get("text") or "").strip()
    m = CMD_RE.match(text)
    if m and (not m.group(2) or m.group(2).lower() == str(getattr(B, "BOT_USER", "")).lower()):
        rt = msg.get("reply_to_message") or {}
        rimg = image_of(rt)
        if rimg:
            if not (mode() == "public" or (mode() == "admins" and priv)):
                return False
            if not _too_fast(B, uid, msg.get("message_id"), thread, None, priv):
                _start(B, rt, msg.get("message_id"), thread, None, "", uid)
            B.log("phishing_screenshot_check", where="group_reply")
            return True
        if m.group(1).lower() == "sc":
            # bare /sc with no photo: show how to use it (only when the tool is on)
            if not (mode() == "public" or (mode() == "admins" and priv)):
                return False
            if priv or _usage_ok(uid):
                B.send(usage_text(), "command:/sc", reply_to=msg.get("message_id"), thread=thread)
            return True
    return False


def on_menu_callback(B, cb):
    """Tap on the /tools 'Phishing Screenshot Check' button: show how to use it."""
    try:
        B.act("answerCallbackQuery", "phishing_screenshot_menu_ack", callback_query_id=cb.get("id"),
              text="Send me a screenshot in a private chat, or reply /scamcheck to a photo")
    except Exception:  # noqa: BLE001
        sys.stderr.write("phishing_screenshot: could not answer menu tap\n")
    frm = cb.get("from") or {}
    if not (mode() == "public" or _allowed(B, frm)):
        return False
    uid = frm.get("id") or 0
    if _rate_limited("menu:%s" % uid) == "cooldown":
        return True
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    thread = B.msg_thread(msg) if msg else None
    kw = {"reply_to": msg.get("message_id"), "thread": thread}
    if chat.get("type") == "private" and chat.get("id") is not None:
        kw = {"chat_id": chat.get("id")}
    B.send(usage_text(), "command:/scamcheck:menu", **kw)
    return True
