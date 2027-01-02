#!/usr/bin/env python3
"""Guided /tools buttons for the newer Costco Cat tools (Dec 29 2026, v2 after Kepler #2 review).

One small router so each new tool needs no extra bot.py hooks:
- /tools shows one button per public tool (no extra menu text).
- Tapping it opens a private chat (t.me/<bot>?start=<key>); the bot asks for the one thing it needs and the member's next
  message is answered by that tool. The pending prompt lives in dm_waiting.py, shared with Bag Watch, so the most recent
  prompt always gets the next message. /cancel drops it.
- /<command> <input> also works in the group and in DM.
Tool modules in TOOL_MODULES provide: KEY, COMMANDS, MENU_BUTTON, mode(), is_on(), prompt_text(), run(B, msg, rest, private),
redact_for_log(text) (None when the text isn't theirs), optional ACCEPTS_FILES.
"""
import importlib
import re
import sys
import time

import dm_waiting

SD_DIR = "/workspace/tools/same-dev"
if SD_DIR not in sys.path:
    sys.path.insert(0, SD_DIR)

BOT_USERNAME = "CostcopussycatCCAT_bot"
TOOL_MODULES = ("wallet_age_tg", "ape_check_tg", "import_list_tg")
WAIT_SECONDS = 600
RETRY_IMPORT_SECONDS = 60
_mods = {}
_failed = {}
_CMD_RE = re.compile(r"^/([a-zA-Z_]+)(?:@(\w+))?(?![A-Za-z0-9_])(.*)$", re.S)


def _log(B, action, **kw):
    try:
        B.log(action, **kw)
    except Exception:  # noqa: BLE001
        sys.stderr.write("guided_tools: %s\n" % action)


def tools():
    now = time.monotonic()
    out = []
    for name in TOOL_MODULES:
        if name in _mods:
            out.append(_mods[name])
            continue
        if now - _failed.get(name, -1e9) < RETRY_IMPORT_SECONDS:
            continue
        try:
            _mods[name] = importlib.import_module(name)
            out.append(_mods[name])
        except Exception as e:  # noqa: BLE001 - one broken tool must never stop the others or the bot
            _failed[name] = now
            sys.stderr.write("guided_tools: %s failed to load: %s\n" % (name, type(e).__name__))
    return out


def _mode(t):
    """'off' | 'admins' | 'public'. Anything else (a typo in config) counts as off."""
    try:
        m = str(t.mode()).lower()
    except Exception:  # noqa: BLE001
        return "off"
    return m if m in ("admins", "public") else "off"


def _public(t):
    return _mode(t) == "public"


def _allowed(t, B, msg):
    m = _mode(t)
    if m == "public":
        return True
    if m == "admins":
        try:
            return bool(B.is_privileged(msg))
        except Exception:  # noqa: BLE001
            return False
    return False


def deep_link(key):
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, key)


def menu_rows():
    return [[dict(t.MENU_BUTTON)] for t in tools() if _public(t)]


def _by_cmd(cmd):
    for t in tools():
        if cmd in t.COMMANDS and _mode(t) != "off":
            return t
    return None


def _by_key(key):
    for t in tools():
        if key == t.KEY:
            return t
    return None


def handles(cmd):
    return _by_cmd(cmd) is not None


# Explorer links accepted as a tool's single input: exact host -> allowed path prefixes, followed by ONE address.
EXPLORERS = {
    "solscan.io": (("account",), ("token",)),
    "explorer.solana.com": (("address",),),
    "solana.fm": (("address",),),
    "dexscreener.com": (("solana",),),
    "birdeye.so": (("token",),),
    "pump.fun": (("coin",),),
    "gmgn.ai": (("sol", "token"), ("sol", "address")),
}
_QUERY_OK = ("", "cluster=mainnet", "cluster=mainnet-beta", "chain=solana")


_B58_RE = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")   # raw ASCII Base58 only (review #7)
_ARG_RE = re.compile(r"[ \t]+(\S+)[ \t]*")               # whitespace, then exactly one token


def _is_address(tok):
    if not isinstance(tok, str) or not _B58_RE.fullmatch(tok):
        return False
    try:
        from samedev.addresses import is_solana_address
        return bool(is_solana_address(tok))
    except Exception:  # noqa: BLE001
        return False


def _explorer_res():
    out = []
    q = "|".join(re.escape(x) for x in _QUERY_OK if x)
    for host, prefixes in EXPLORERS.items():
        for pre in prefixes:
            out.append(re.compile(r"https://(?:www\.)?%s/%s/([1-9A-HJ-NP-Za-km-z]{32,44})/?(?:\?(?:%s))?" % (
                re.escape(host), "/".join(re.escape(p) for p in pre), q)))
    return out


_EXPLORER_RES = _explorer_res()


def single_input_ok(rest):
    """True only for exactly one public Solana address, or one https explorer link (exact host + path) to one.
    review #7: canonical forms only: raw ASCII Base58, no userinfo / port / empty query or fragment / doubled
    slashes, at most one trailing slash, and whitespace between the command and its argument."""
    m = _ARG_RE.fullmatch(str(rest or ""))
    if not m:
        return False
    tok = m.group(1)
    if not tok.isascii():
        return False
    if _is_address(tok):
        return True
    for rx in _EXPLORER_RES:
        mm = rx.fullmatch(tok)
        if mm and _is_address(mm.group(1)):
            return True
    return False


def moderation_exempt(B, msg):
    """Skip link moderation ONLY for a plain-text group command of a tool that allows it, from a member allowed to
    use that tool, followed by exactly one address or one validated explorer link. Captions, edits, hidden links
    (text_link entities), inline buttons and anything else stay moderated."""
    text = msg.get("text")
    if not text or msg.get("edit_date") or msg.get("reply_markup") or msg.get("caption"):
        return False
    if any(e.get("type") in ("text_link", "text_mention") for e in (msg.get("entities") or []) if isinstance(e, dict)):
        return False
    m = _CMD_RE.match(text.strip())
    if not m or (m.group(2) and m.group(2).lower() != BOT_USERNAME.lower()):
        return False
    t = _by_cmd(m.group(1).lower())
    if t is None or not getattr(t, "MOD_EXEMPT", False) or not _allowed(t, B, msg):
        return False
    return single_input_ok(m.group(3))


def owns_callback(data):
    data = str(data or "")
    return any(data == t.KEY + ":open" for t in tools())


def _secret(text):
    if not text:
        return False
    try:
        from samedev import secret_guard
        return bool(secret_guard.is_secret(str(text)[:20000])) or len(str(text)) > 20000
    except Exception:  # noqa: BLE001 - fail closed on long word lists / key-like blobs
        return len(str(text).split()) >= 12 or len(str(text)) >= 64


def _delete(B, msg, why):
    try:
        if getattr(B, "DRY_RUN", False):
            _log(B, "WOULD_deleteMessage", why=why, message_id=msg.get("message_id"))
            return
        res = B.act("deleteMessage", why, chat_id=(msg.get("chat") or {}).get("id"), message_id=int(msg.get("message_id")))
        if not (res and res.get("ok")):
            _log(B, "guided_delete_failed", why=why)
    except Exception:  # noqa: BLE001
        _log(B, "guided_delete_failed", why=why)


SECRET_TEXT = ("\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never share it with "  # noqa: S105  # nosec B105 - user warning text, not a password
               "anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet.")


def on_menu_callback(B, cb):
    """Button tap: open the private chat with /start <key> (which asks for the input). Fallback: post a one-tap link
    in the same chat the button was in."""
    data = str(cb.get("data") or "")
    t = next((x for x in tools() if data == x.KEY + ":open"), None)
    if t is None or not _allowed(t, B, {"from": cb.get("from") or {}}):
        try:
            B.act("answerCallbackQuery", "guided_menu_off", callback_query_id=cb.get("id"), text="This tool is off right now.")
        except Exception:  # noqa: BLE001
            sys.stderr.write("guided_tools: could not answer tap\n")
        return True
    link = deep_link(t.KEY)
    answered = False
    try:
        res = B.act("answerCallbackQuery", "guided_menu_open:" + t.KEY, callback_query_id=cb.get("id"), url=link)
        answered = bool(res and res.get("ok"))
    except Exception:  # noqa: BLE001
        answered = False
    if not answered:
        try:
            B.act("answerCallbackQuery", "guided_menu_ack:" + t.KEY, callback_query_id=cb.get("id"),
                  text="Tap the link to open it in a private chat")
        except Exception:  # noqa: BLE001
            sys.stderr.write("guided_tools: could not answer tap\n")
        msg = cb.get("message") or {}
        chat_id = (msg.get("chat") or {}).get("id")
        markup = {"inline_keyboard": [[{"text": t.MENU_BUTTON["text"], "url": link}]]}
        B.send("Tap below to open it in a private chat with me. Never share your seed phrase.",
               "command:/%s:menu" % t.COMMANDS[0], reply_to=msg.get("message_id"),
               thread=B.msg_thread(msg) if msg else None, chat_id=chat_id, reply_markup=markup)
    return True


def on_command(B, st, msg, cmd, rest):
    """Group command. Returns False when the tool is off or admins-only for a non-admin (the bot treats it as unknown)."""
    t = _by_cmd(cmd)
    if t is None or not _allowed(t, B, msg):
        return False
    return t.run(B, msg, rest, False)


def _bag_watch(B=None):
    bw = getattr(B, "bag_watch_tg", None) if B is not None else None
    if bw is not None:
        return bw
    try:
        import bag_watch_tg
        return bag_watch_tg
    except Exception:  # noqa: BLE001 - Bag Watch not installed
        return None


def end_prompts(B, uid):
    """review #1/#4/#6: the ONE place a DM prompt ends or is replaced. Clears the guided prompt and Bag Watch's saved
    prompt (memory + database, so it also works after a restart). Returns (had_a_prompt, cleared_ok)."""
    had = dm_waiting.current(uid) is not None
    dm_waiting.clear(uid)
    bw = _bag_watch(B)
    if bw is None or not hasattr(bw, "clear_awaiting"):
        return had, True
    try:
        st = bw.user_state(uid) if hasattr(bw, "user_state") else None
        if st and (st.get("awaiting_until") or 0) > bw.CLOCK():
            had = True
        bw.clear_awaiting(uid)
        return had, True
    except Exception as e:  # noqa: BLE001
        _log(B, "guided_bagwatch_clear_failed", error=type(e).__name__)
        return had, False


def _prompt(B, msg, t, uid, why):
    chat_id = (msg.get("chat") or {}).get("id")
    _had, ok = end_prompts(B, uid)   # a newer prompt replaces Bag Watch's saved one
    if not ok:   # review #6: never leave two tools waiting for the same reply
        B.send("\u26A0\uFE0F Something went wrong opening that tool. Please try again in a minute.", why + ":error", chat_id=chat_id)
        return
    dm_waiting.set_waiting(uid, t.KEY, WAIT_SECONDS)
    B.send(t.prompt_text() + "\n\n(/cancel to stop)", why, chat_id=chat_id)


def _run(B, msg, t, rest, uid):
    """Run a tool for this DM request; a consumed prompt can be restored only during this call (review #5/#11/#12)."""
    try:
        return t.run(B, msg, rest, True)
    finally:
        dm_waiting.end_take(uid)


def handle_private(B, msg):
    """DM handler (runs before Bag Watch). Returns True if a guided tool answered."""
    if (msg.get("chat") or {}).get("type") != "private":
        return False
    frm = msg.get("from") or {}
    uid = frm.get("id") or 0
    if not uid or frm.get("is_bot"):
        return False
    text = (msg.get("text") or msg.get("caption") or "").strip()
    doc = msg.get("document")
    m = _CMD_RE.match(text) if text.startswith("/") else None
    if m:
        if m.group(2) and m.group(2).lower() != BOT_USERNAME.lower():
            return False
        cmd, rest = m.group(1).lower(), (m.group(3) or "").strip()
        dm_waiting.end_take(uid)   # a direct command never restores an older consumed prompt
        bw = _bag_watch(B)
        bw_cmds = tuple(getattr(bw, "COMMANDS", ()) or ())
        if cmd == "start":
            t = _by_key(rest) if rest else None
            if t is None or not _allowed(t, B, msg):
                if rest.split()[:1] != ["bagwatch"]:
                    end_prompts(B, uid)   # plain or other /start ends every pending prompt (review #4)
                else:
                    dm_waiting.clear(uid)
                return False
            _prompt(B, msg, t, uid, "private:/start:" + t.KEY)
            return True
        if cmd == "cancel":
            had, _ok = end_prompts(B, uid)   # review #1: also Bag Watch's saved prompt, also after a restart
            if not had:
                return False
            B.send("\u2705 Cancelled. Tap a tool on /tools any time.", "private:/cancel", chat_id=(msg.get("chat") or {}).get("id"))
            return True
        if cmd in bw_cmds:
            dm_waiting.clear(uid)   # Bag Watch's own commands manage Bag Watch's prompt themselves
            return False
        end_prompts(B, uid)   # review #4: any other command ends every pending prompt
        t = _by_cmd(cmd)
        if t is None or not _allowed(t, B, msg):
            return False
        if not rest and not (doc and getattr(t, "ACCEPTS_FILES", False)):
            _prompt(B, msg, t, uid, "private:/%s" % cmd)
            return True
        _run(B, msg, t, rest, uid)
        return True
    key = dm_waiting.current(uid)
    t = _by_key(key) if key else None
    if t is None:
        return False   # not waiting, or waiting for another tool (Bag Watch)
    if msg.get("photo") or (doc and not getattr(t, "ACCEPTS_FILES", False)) or msg.get("sticker"):
        if _secret(text):
            dm_waiting.clear(uid)
            _delete(B, msg, "guided_secret_caption")
            B.send(SECRET_TEXT, "private:guided:secret", chat_id=(msg.get("chat") or {}).get("id"))
            return True
        return False   # photos and other files go to later handlers (e.g. the phishing checker); expiry unchanged
    if not _allowed(t, B, msg):
        dm_waiting.clear(uid)
        if doc:   # review #3: a file sent after the tool was switched off is not read; say so
            B.send("\u23F8\uFE0F That tool is switched off right now, so I didn't read your file. Never send a key file.",
                   "private:guided:off_file", chat_id=(msg.get("chat") or {}).get("id"))
            return True
        if _secret(text):
            _delete(B, msg, "guided_secret_tool_off")
            B.send(SECRET_TEXT, "private:guided:secret", chat_id=(msg.get("chat") or {}).get("id"))
            return True
        return False
    if not text and not doc:
        return False
    if not dm_waiting.take(uid, t.KEY):
        return False
    _run(B, msg, t, text, uid)
    return True


def redact_for_log(text):
    s = str(text or "")
    for t in tools():
        try:
            r = t.redact_for_log(s)
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("guided_tools: %s redaction failed: %s\n" % (getattr(t, "KEY", "?"), type(e).__name__))
            r = None
        if r is not None and r != s:
            return r
    m = _CMD_RE.match(s.strip())
    if m and any(m.group(1).lower() in t.COMMANDS for t in tools()) and _secret(m.group(3) or ""):
        return "/" + m.group(1) + " [redacted potential secret]"
    return None
