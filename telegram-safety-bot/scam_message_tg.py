#!/usr/bin/env python3
"""/scammsg Scam Message Check for the Costco Cat group (Dec 30 2026).

A member pastes a suspicious DM, comment or offer after the command. The tool looks for common
crypto scam patterns and explains each warning in plain words. It does not open links and does not
say a person is a scammer. It says which warning signs are in the text.
/scammsg <paste the message>
Private chat only. In the group the bot only replies with a button that opens the private chat, because
pasting scam wording in the group can get a member removed.
Fully offline: no network calls, stores no member data.
Seed phrases and private keys are refused, deleted when possible, and never echoed or logged.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "scam_message": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys
import threading
import time

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "scammsg"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("scammsg",)
MENU_BUTTON = {"text": "\U0001F6A8 Scam Message Check", "callback_data": "scammsg:open"}
ICON = "\U0001F6A8"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
MAX_CHARS = 3500

USAGE = (
    ICON + " Scam Message Check\n\n"
    "Paste the suspicious message after the command.\n"
    "Example: /scammsg Support here, validate your wallet to claim your reward\n\n"
    "Use this ONLY in a private chat with the bot. Pasting scam wording in the group can get you removed.\n"
    "Never paste a seed phrase or private key.\n\n" + NFA
)

# (label, explanation, patterns)
RULES = [
    ("Asks for a seed phrase or private key",
     "No real support team, wallet or exchange needs your seed phrase or private key. Anyone who asks for it can take the wallet.",
     [r"seed phrase", r"recovery phrase", r"secret phrase", r"private key", r"mnemonic", r"\b12[- ]word", r"\b24[- ]word",
      # Fix check v3 L3: "don't share your seed, DM it to me" (bare "seed" / "12 words")
      r"\b(?:your|the|ur) seeds?\b(?! round)", r"\bseed words\b", r"\b(?:12|24|twelve|twenty[- ]four) words\b"]),
    ("Asks you to connect or validate a wallet",
     "A page that asks you to connect, validate, sync or verify a wallet is a common way to get you to sign a drain.",
     [r"connect (your )?wallet", r"validate (your )?wallet", r"sync (your )?wallet", r"verify (your )?wallet", r"wallet validation", r"rectify (your )?wallet"]),
    ("Promises a reward, airdrop or giveaway",
     "Unexpected rewards and giveaways are often bait. A real airdrop does not ask you to pay a fee or share a key.",
     [r"airdrop", r"giveaway", r"you (have )?won", r"claim (your )?(reward|prize|tokens)", r"free (sol|eth|btc|tokens|crypto)"]),
    ("Asks you to send crypto to get more back",
     "Sending crypto to receive a larger amount back is a common scam. The money you send does not come back.",
     [r"send .{0,40}(to receive|and receive|and get)", r"double your", r"we will send you back", r"pay .{0,20}fee to (claim|unlock|withdraw)"]),
    ("Pretends to be support",
     "Scammers often say they are wallet support, exchange support or an admin. Real support does not DM first and ask you to connect a wallet.",
     [r"support team", r"wallet support", r"customer support", r"help desk", r"admin(istrator)? here", r"official support"]),
    ("Creates urgency",
     "A short deadline is used to rush you before you check. Slow down and do not click.",
     [r"within \d+ ?(minutes|hours)", r"account (will be )?(suspended|locked|closed)", r"last chance", r"act now", r"expires? (today|soon)", r"urgent"]),
    ("Asks you to install software or share your screen",
     "Remote-access apps and screen sharing can let someone see or control your wallet.",
     [r"anydesk", r"teamviewer", r"screen ?share", r"remote access", r"install (this|the) (app|software)"]),
    ("Promises guaranteed profit",
     "No one can guarantee crypto profit. Guaranteed returns are a warning sign.",
     [r"guaranteed (profit|returns?|income)", r"risk[- ]free", r"\d+% (daily|weekly) (profit|return)"]),
    ("Asks for a fee to unlock funds",
     "A fee to unlock, release or withdraw money you were promised is a common follow-up scam.",
     [r"(unlock|release|withdrawal|tax) fee", r"pay .{0,30}(unlock|release|withdraw)"]),
]


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("scam_message") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("scam_message config read failed: %s\n" % type(e).__name__)
    for key, (lo, hi) in LIMITS.items():
        v = c.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        try:
            ok = ok and math.isfinite(v)
        except OverflowError:
            ok = False
        c[key] = DEFAULTS[key] if not ok else min(hi, max(lo, float(v)))
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return USAGE


def redact_for_log(text):
    s = str(text or "")
    m = re.match(r"^\s*/scammsg(?:@\w+)?(?:\s+(.*))?$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/scammsg [message not logged]"


def mod_input_ok(rest):
    return False


# Common scam-link shapes: full links, Telegram links (t.me/...), bare domains on many TLDs, and any
# "word.word/..." with a path. Review batch 1 LOW: t.me and .site/.online/.me/.gg/.co/.pro were missed.
_TLDS = ("com|net|org|xyz|io|app|live|top|click|site|online|me|gg|co|pro|info|biz|link|shop|store|club|fun|icu|cfd|"
         "sbs|bond|vip|cc|to|ly|finance|exchange|network|digital|space|website|tech|world|one|lol|mom|monster|quest|"
         "rest|lat|buzz|support|help|claims?|gift|win|pw|tk|ml|ga|cf|gq|us|uk|ca|de|fr|in|ai|dev|cloud|page|money")
_LINK_RES = (
    re.compile(r"https?://[^\s]+"),
    re.compile(r"\b(?:t\.me|telegram\.me|telegram\.dog)/[^\s]*"),
    re.compile(r"\b(?:[a-z0-9-]+\.)+(?:%s)\b" % _TLDS),
    re.compile(r"\b[a-z0-9-]+\.[a-z]{2,24}/[^\s]*"),
)


def _find_links(low):
    out = []
    for rx in _LINK_RES:
        out += rx.findall(low)
    return out


# Negated seed-phrase wording ("I am not asking for your seed phrase") is not an ask. Review batch 1 LOW.
# Fix check L3: only CLEAR negative statements count ("not asking for", "never share", "don't share", "never send"...).
# A negative followed by another verb ("don't hesitate send", "do not wait send", "why don't you send") is still a request.
_NEG_BEFORE = re.compile(
    r"(?:\bnot asking (?:for|you for)|\bnever ask(?:ing)? (?:for|you for)|\b(?:never|don't|dont|do not|won't|wont|will not)"
    r"\s+(?:share|send|give|tell|reveal|disclose|type|enter|post|provide)(?:\s+(?:out|anyone|anybody))?"
    r"|\bno one (?:will|would|should) (?:ever )?ask (?:for|you for)|\bnobody (?:will|would|should) (?:ever )?ask (?:for|you for))"
    r"(?:\s+(?:me|us|anyone|anybody|your|the|my|our|a|an|them|him|her|it|to))*\s*$")


# Fix check v3 L3: a negated mention followed by a redirect or exception is still an ask, e.g.
# "Don't share your seed phrase in the group, DM it to me", "..., send it privately to support",
# "..., only with our admin", "Don't send your 12 words to anyone but me".
_REDIRECT_AFTER = re.compile(
    r"\b(?:dm|pm)\b"
    r"|\b(?:direct|private)[- ]message\b"
    r"|\b(?:send|give|share|forward|message|text|tell)\s+(?:it|them|that|this|me|us)\b"
    r"|\bto (?:me|us)\b"
    r"|\bprivately\b"
    r"|\bexcept\b"
    r"|\bunless\b"
    r"|\banyone but\b"
    r"|\bbut (?:me|us)\b"
    r"|\bonly (?:with|to|send|share|give|dm|pm)\b"
    r"|\binbox (?:me|us)\b")
# ...unless the redirect itself is negated: "not even to me", "never DM it to anyone".
_REDIRECT_NEGATED = re.compile(
    r"(?:\bnot even|\bnever|\bdon't|\bdont|\bdo not|\bno one|\bnobody|\bnot)\s+(?:\w+\s+){0,2}$")


def _redirect_after(low, start):
    for m in _REDIRECT_AFTER.finditer(low, start):
        if _REDIRECT_NEGATED.search(low[max(0, m.start() - 30):m.start()]):
            continue
        return True
    return False


def _negated(low, start):
    before = low[max(0, start - 60):start]
    m = _NEG_BEFORE.search(before)
    if not m:
        return False
    # "why don't you ..." is a suggestion, not a warning
    if re.search(r"\bwhy\s+(?:don't|dont|do not)\b", before):
        return False
    if _redirect_after(low, start):
        return False
    return True


def find_warnings(text):
    low = text.lower()
    hits = []
    for label, why, pats in RULES:
        for p in pats:
            found = False
            for mm in re.finditer(p, low):
                # a negated seed-phrase mention ("not asking for your seed phrase") is not an ask
                if label.startswith("Asks for a seed phrase") and _negated(low, mm.start()):
                    continue
                found = True
                break
            if found:
                hits.append((label, why))
                break
    links = _find_links(low)
    if links:
        hits.append(("Contains a link",
                     "Do not open a link from an unexpected message. Check the address yourself, and never connect a wallet from it."))
    return hits


def answer(rest):
    text = str(rest or "").strip()
    if not text:
        return USAGE
    if len(text) > MAX_CHARS:
        return ICON + " That message is too long. Please paste a shorter part, under %s characters.\n\n%s" % (MAX_CHARS, NFA)
    hits = find_warnings(text)
    lines = [ICON + " Scam Message Check", ""]
    if not hits:
        lines += [
            "I did not find the common warning signs I look for.",
            "That does not mean the message is safe. Scams change wording. Do not share a seed phrase, do not connect a wallet from a message, and do not send crypto to get more back.",
        ]
    else:
        lines.append("Warning signs found: %s" % len(hits))
        lines.append("")
        for i, (label, why) in enumerate(hits, 1):
            lines.append("%d. %s" % (i, label))
            lines.append(why)
            lines.append("")
        lines.append("This is a check of the wording, not proof about the person who sent it.")
    lines += ["", "The pasted message is not repeated here.", "This is not advice.", "", NFA]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("scam_message_error", error=type(e).__name__)
        text = ICON + " I couldn't check that message right now. Please try again in a few minutes.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/scammsg")


def _bip39_words():
    try:
        from pscan.bip39_english import BIP39_ENGLISH as wl
        return wl
    except Exception:  # noqa: BLE001
        try:
            if "/workspace/tools/portfolio-scan" not in sys.path:
                sys.path.insert(0, "/workspace/tools/portfolio-scan")
            from pscan.bip39_english import BIP39_ENGLISH as wl
            return wl
        except Exception:  # noqa: BLE001
            return None


def _bip39_ratio_secret(s):
    """Seed-phrase check by BIP39 wordlist ratio (review batch 1 HIGH 1). A seed phrase is (almost) all BIP39 words:
    - 12+ words in total, at least 90% of them BIP39 words, or
    - a run of 12+ BIP39 words inside a longer message, or
    - any 12-word window inside a longer message with at least 11 BIP39 words (one typo).
    Ordinary sentences score well under 0.7 and are checked normally."""
    wl = _bip39_words()
    if not wl:
        return False   # no wordlist: key shapes are still caught by dm_secret_guard; never a plain word count
    words = re.findall(r"[a-z]+", s.lower())
    if len(words) < 12:
        return False
    flags = [w in wl for w in words]
    if sum(flags) / len(flags) >= 0.9:
        return True
    run = 0
    for f in flags:
        run = run + 1 if f else 0
        if run >= 12:
            return True
    for k in range(0, len(flags) - 11):
        if sum(flags[k:k + 12]) >= 11:
            return True
    return False


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("scam_message strict secret check failed: %s\n" % type(e).__name__)
    # Review batch 1 HIGH 1: never fall back to GB.is_secret (guided_base has none) or a plain "12+ words" count.
    return _bip39_ratio_secret(s)


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "scam_message_secret_paste")
    B.log("scam_message_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Paste only the suspicious message, never your seed phrase.",
            private, "scam_message_secret_warning")
    return True


BOT_USERNAME = "CostcopussycatCCAT_bot"


def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


def _delete_group_msg(B, msg):
    try:
        return bool(GB.delete(B, msg, False, "scam_message_group_redirect"))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("scam_message group delete failed: %s\n" % type(e).__name__)
        return False


def _alert_admins_delete_failed(B, msg):
    """Fix check L1: privately tell admins a group /scammsg with links or scam wording could not be deleted.
    Never posts in the group and never bans the member."""
    try:
        ids = B.admin_ids() if hasattr(B, "admin_ids") else []
        for aid in list(ids)[:10]:
            B.act("sendMessage", "scam_message_delete_failed_admin", chat_id=int(aid),
                  text="\u26a0\ufe0f Scam Message Check: I could not delete a group /scammsg message (message %s) "
                       "that has links or scam wording. Please check the group and delete it if needed."
                       % msg.get("message_id"))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("scam_message admin alert failed: %s\n" % type(e).__name__)


GROUP_REDIRECT_LIMIT = 3          # fix check M2: at most this many redirect replies per group per window
GROUP_REDIRECT_WINDOW = 30.0
_GROUP_HITS = {}
_GROUP_LOCK = threading.Lock()


def _group_limit_ok(chat_id):
    now = time.monotonic()
    with _GROUP_LOCK:
        hits = [t for t in _GROUP_HITS.get(chat_id, []) if now - t < GROUP_REDIRECT_WINDOW]
        ok = len(hits) < GROUP_REDIRECT_LIMIT
        if ok:
            hits.append(now)
        _GROUP_HITS[chat_id] = hits
        if len(_GROUP_HITS) > 2000:
            _GROUP_HITS.clear()
    return ok


def group_redirect(B, msg):
    # remove the pasted scam wording from the group (it is never analysed here)
    deleted_ok = _delete_group_msg(B, msg)
    if not deleted_ok:
        # Fix check L1: retry once; if it still fails and the text has links or scam wording, tell admins privately.
        deleted_ok = _delete_group_msg(B, msg)
    if not deleted_ok:
        B.log("scam_message_group_delete_failed", message_id=msg.get("message_id"))
        try:
            risky = bool(find_warnings(str(msg.get("text") or "")))
        except Exception:  # noqa: BLE001
            risky = True
        if risky:
            _alert_admins_delete_failed(B, msg)
    # Fix check M2: always delete the member's message, but only send the redirect reply when the member is not
    # in their per-user cooldown and the group has had fewer than GROUP_REDIRECT_LIMIT replies in the window.
    uid = (msg.get('from') or {}).get('id')
    chat_id = (msg.get('chat') or {}).get('id')
    if not COOL.hit('g:%s' % uid, float(cfg().get('user_cooldown_seconds', 10))) and _group_limit_ok(chat_id):
        markup = {"inline_keyboard": [[{"text": ICON + " Open Scam Message Check", "url": deep_link()}]]}
        GB.send(B, msg, ICON + " Scam Message Check works ONLY in a private chat with me. "
                "Pasting scam wording in the group can get you removed. Tap below, then paste the message there.",
                False, "command:/scammsg:group", markup=markup)
    return True


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    if not private:
        # Review batch 1 HIGH 2: private-chat only. In the group, only a button to the private chat; never analyse.
        return group_redirect(B, msg)
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
        if not COOL.hit("c:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "scam_message_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Scam Message Check is busy right now. Please try again in a minute.", private,
                "scam_message_busy")
    return True
