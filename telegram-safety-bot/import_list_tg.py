#!/usr/bin/env python3
"""/importlist (alias /cielo) Cielo List Mover for the Costco Cat bot (Dec 29 2026). Free for everyone.

Cielo's wallet tracker shuts down Dec 31 2026 (exports open until Jan 20 2027). Members send their exported wallet list
(CSV file or pasted lines) in a DM; the public Solana wallets and their labels are added to Watch Bot (/watchwallet), so
they still get a DM when a tracked wallet moves SOL or sells tokens. /watchlist shows them, /unwatchwallet removes them.
Slots: Watch Bot's normal limit (MAX_WALLETS_PER_USER, 4) so /watchlist and /watchwallet stay consistent; the list is
added in file order until full. EVM wallets are skipped (Solana only). Files are read in memory, never saved.
Anything that looks like a seed phrase or private key (Cielo also offers a private-key export) makes the whole list
refused, the message deleted, and nothing imported. In the group it only points to the DM.
Config: config.json -> "import_list": {"mode": "off|admins|public", "max_file_bytes": 200000, "user_cooldown_seconds": 30}.
"""
import json
import logging
import os
import sys
import time

import dm_waiting
import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
CI_DIR = os.environ.get("CIELO_IMPORT_DIR") or "/workspace/tools/cielo-import"
# P6-L2: in a review bundle the engine sits in ../tools/cielo-import next to telegram/; use it only when the
# deployed /workspace/tools copy is missing, so the live bot keeps using /workspace/tools.
if not os.environ.get("CIELO_IMPORT_DIR") and not os.path.isdir(CI_DIR):
    _bundled = os.path.join(os.path.dirname(HERE), "tools", "cielo-import")
    if os.path.isdir(_bundled):
        CI_DIR = _bundled
if CI_DIR not in sys.path:
    sys.path.insert(0, CI_DIR)
from cieloimport import parse as P  # noqa: E402

KEY = "importlist"
ACCEPTS_FILES = True
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "max_file_bytes": 200000, "user_cooldown_seconds": 30}
MOD_EXEMPT = False  # group use only points to the DM, so nothing is exempt from moderation
COMMANDS = ("importlist", "cielo")
MENU_BUTTON = {"text": "\U0001F4E5 Move My Cielo Wallet List", "callback_data": "importlist:open"}
ICON = "\U0001F4E5"
FOOTER = "\u26A0\uFE0F Public wallet addresses only. Never send a seed phrase or private key."
SYNC = False
DOWNLOADER = None      # tests replace the Telegram file download
WB = None              # tests replace watch_bot
SNAPSHOT_GAP = 0.3
COOL = GB.Cooldown()
logging.getLogger("urllib3").setLevel(logging.WARNING)   # review #7: never log request URLs (they hold the bot token)
JOBS = GB.Jobs(max_running=1, max_waiting=3)
LOG_CMD_RE = GB.cmd_re(COMMANDS)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("import_list") or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("import_list config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def prompt_text():
    return (ICON + " Move your Cielo wallet list here\n\n"
            "Cielo stops tracking on Dec 31 (exports stay open until Jan 20). In Cielo, export your tracked wallets as CSV, "
            "then send me the file here (or paste the addresses, one per line, with a label after each if you like).\n\n"
            "I'll add the Solana wallets to your private Watch Bot list, so you still get a DM when one moves SOL or sells.\n\n"
            "\U0001F6D1 Only export your tracked WALLET LIST. Never export or send a private key.")


def _watch_bot():
    if WB is not None:
        return WB
    import watch_bot
    return watch_bot


def redact_for_log(text):
    """Pasted lists are never logged: the command is kept, the list is replaced."""
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    head = s[:m.end()].strip()
    if P.parse_list(s[m.end():])["secret"]:
        return head + " [redacted potential secret]"
    return head + " [wallet list]"


def _send(B, msg, text, private, why):
    return GB.send(B, msg, text, private, why)


def _delete(B, msg, private):
    GB.delete(B, msg, private, "import_list_secret")


def secret_text():
    return ("\U0001F6D1 STOP. That looks like it has a seed phrase or private key in it. I deleted it if I could and imported "
            "nothing. Never share a key with anyone, not even a bot. If that key was real, move your funds to a new wallet.\n\n"
            "Export only your tracked WALLET LIST from Cielo.")


def _download(B, doc, limit):
    """Read a small text file from Telegram into memory. Never saved to disk, never logs the token or URL."""
    if DOWNLOADER is not None:
        return DOWNLOADER(doc)
    if int(doc.get("file_size") or 0) > limit:
        raise ValueError("too large")
    res = B.api("getFile", file_id=doc.get("file_id"))
    if not res.get("ok"):
        raise RuntimeError("getFile failed")
    fp = str((res.get("result") or {}).get("file_path") or "")
    if not fp or fp.startswith("/") or ".." in fp or "://" in fp:
        raise RuntimeError("bad file path")
    import requests
    token = getattr(B, "TOKEN", "") or os.environ.get("TELEGRAM_BOT_TOKEN", "")
    url = "https://api.telegram.org/file/bot%s/%s" % (token, fp)
    buf = bytearray()
    with requests.get(url, stream=True, timeout=(10, 30)) as r:
        r.raise_for_status()
        for chunk in r.iter_content(32 * 1024):
            buf += chunk
            if len(buf) > limit:
                raise ValueError("too large")
    return decode_bytes(bytes(buf))


def decode_bytes(raw):
    """review #8: Excel often saves UTF-16 with a BOM."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    return raw.decode("utf-8-sig", "replace")


def import_wallets(uid, wallets):
    """Add (addr, label) pairs to Watch Bot in list order. Returns (added, already, skipped_full, failed, cap)."""
    wb = _watch_bot()
    cap = wb.MAX_WALLETS_PER_USER
    added, already, full, failed = [], 0, 0, 0
    for addr, label in wallets:
        have = {r["wallet"] for r in wb.list_wallet_watches(uid)}
        if addr in have:
            already += 1
            continue
        if len(have) >= cap:
            full += 1
            continue
        snap = wb.fetch_wallet_snapshot(addr)
        if not snap.get("ok"):
            failed += 1
            continue
        lab = wb.clean(label, 30) if label else ""
        with wb._lock, wb.db() as con:
            # review #3: count and insert under the same lock, and only count a row that was really inserted
            n = con.execute("SELECT COUNT(*) FROM wallet_watches WHERE user_id=?", (int(uid),)).fetchone()[0]
            if n >= cap:
                full += 1
                continue
            cur = con.execute("""INSERT OR IGNORE INTO wallet_watches(user_id,wallet,label,added_at,last_sig,last_sol,last_tokens,last_checked,last_status)
                           VALUES (?,?,?,?,?,?,?,?,?)""",
                        (int(uid), addr, lab or None, wb.now(), snap.get("latest_sig"), snap.get("sol"),
                         json.dumps(snap.get("tokens") or {}), wb.now(), "added:importlist"))
            if cur.rowcount != 1:
                already += 1
                continue
            con.execute("INSERT OR IGNORE INTO users(user_id) VALUES (?)", (int(uid),))
            # review #4: the member's own pause is left alone (they chose it); DMs reach them again
            con.execute("UPDATE users SET dm_ok=1, dm_fails=0 WHERE user_id=?", (int(uid),))
        added.append((addr, lab))
        if SNAPSHOT_GAP:
            time.sleep(SNAPSHOT_GAP)
    return added, already, full, failed, cap


def summary(res, parsed):
    added, already, full, failed, cap = res
    lines = [ICON + " Cielo list moved: %d wallet%s added to your Watch Bot list." % (len(added), "" if len(added) == 1 else "s"), ""]
    for a, lab in added[:15]:
        lines.append("\u2022 " + (lab + " \u00B7 " if lab else "") + a[:4] + "\u2026" + a[-4:])
    extra = []
    if already:
        extra.append("%d already on your list" % already)
    if full:
        extra.append("%d not added because your list is full (%d wallets max). Remove one with /unwatchwallet, then send the list again" % (full, cap))
    if failed:
        extra.append("%d couldn't be read right now, send them again later" % failed)
    if parsed.get("evm"):
        extra.append("%d EVM wallet%s skipped (Solana only)" % (parsed["evm"], "" if parsed["evm"] == 1 else "s"))
    if parsed.get("dupes"):
        extra.append("%d duplicate line%s skipped" % (parsed["dupes"], "" if parsed["dupes"] == 1 else "s"))
    if extra:
        lines += [""] + ["\u2022 " + x for x in extra]
    lines += ["", "I'll DM you when one of these wallets moves SOL or sells tokens (checked about every 4 minutes). "
              "/watchlist shows them \u00B7 /unwatchwallet removes one.", "", FOOTER]
    return "\n".join(lines)


def _work(B, msg, rest, private):
    uid = (msg.get("from") or {}).get("id") or 0
    c = cfg()
    doc = msg.get("document")
    text = rest or ""
    if doc:
        name = str(doc.get("file_name") or "").lower()
        if not name.endswith((".csv", ".txt", ".tsv")) and str(doc.get("mime_type") or "") not in ("text/csv", "text/plain", "text/tab-separated-values"):
            _send(B, msg, ICON + " Please send the CSV export (a .csv or .txt file), or paste the addresses.", private, "import_list_type")
            return
        try:
            text = _download(B, doc, int(c.get("max_file_bytes", 200000))) + "\n" + (rest or "")
        except ValueError:
            _send(B, msg, ICON + " That file is too big. Send a list of up to a few thousand lines.", private, "import_list_big")
            return
        except Exception as e:  # noqa: BLE001
            B.log("import_list_error", error=B.redact(type(e).__name__))
            _send(B, msg, ICON + " I couldn't read that file. Please try again, or paste the addresses.", private, "import_list_dl")
            return
    parsed = P.parse_list(text)
    if parsed["secret"]:
        _delete(B, msg, private)
        B.log("import_list_secret_refused", private=private)
        _send(B, msg, secret_text(), private, "import_list_secret")
        return
    if parsed["too_big"]:
        _send(B, msg, ICON + " That list is too big. Send up to a few thousand lines.", private, "import_list_big")
        return
    if not parsed["wallets"]:
        more = " (%d EVM wallet%s found, but Watch Bot is Solana only)" % (parsed["evm"], "" if parsed["evm"] == 1 else "s") if parsed["evm"] else ""
        _send(B, msg, ICON + " I didn't find any Solana wallet addresses in that%s. " % more + "Send the Cielo CSV file or paste one address per line.", private, "import_list_empty")
        return
    _send(B, msg, ICON + " Found %d Solana wallet%s. Adding them now, this can take a minute\u2026" % (
        len(parsed["wallets"]), "" if len(parsed["wallets"]) == 1 else "s"), private, "import_list_wait")
    try:
        res = import_wallets(uid, parsed["wallets"])
    except Exception as e:  # noqa: BLE001
        B.log("import_list_error", error=B.redact(type(e).__name__))
        _send(B, msg, ICON + " Something went wrong adding the wallets. Please try again shortly.", private, "import_list_error")
        return
    B.log("import_list_done", user_id=uid, added=len(res[0]), full=res[2], failed=res[3])
    _send(B, msg, summary(res, parsed), private, "import_list_result")


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):   # unknown mode = off
        return False
    if not private:
        text = (msg.get("text") or msg.get("caption") or "") + " " + (rest or "")
        if P.parse_list(text)["secret"]:
            _delete(B, msg, False)
            B.log("import_list_secret_refused", private=False)
            _send(B, msg, secret_text(), False, "import_list_secret")
            return True
        import guided_tools
        markup = {"inline_keyboard": [[{"text": MENU_BUTTON["text"], "url": guided_tools.deep_link(KEY)}]]}
        B.send(ICON + " Moving your Cielo wallet list works in a private chat with me, so your list stays private. Tap below.",
               "command:/importlist", reply_to=msg.get("message_id"), thread=B.msg_thread(msg), reply_markup=markup)
        return True
    uid = (msg.get("from") or {}).get("id") or 0
    # review (Wallet Age #3): pasted secrets are refused BEFORE any cooldown or busy answer
    pasted = (rest or "") + ("\n" + msg["caption"] if msg.get("caption") and msg.get("caption") != rest else "")
    if pasted.strip() and P.parse_list(pasted)["secret"]:
        _delete(B, msg, True)
        B.log("import_list_secret_refused", private=True)
        _send(B, msg, secret_text(), True, "import_list_secret")
        return True
    not_read = " I didn't read your file, please send it again then." if msg.get("document") else ""
    if COOL.hit(uid, float(cfg().get("user_cooldown_seconds", 30))) and not B.is_privileged(msg):
        dm_waiting.restore(uid, KEY)   # review #9: keep the prompt so the member can just resend
        _send(B, msg, ICON + " One import at a time, please. Try again in half a minute." + not_read, True, "import_list_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, True), sync=SYNC):
        dm_waiting.restore(uid, KEY)
        _send(B, msg, ICON + " The importer is busy. Please try again in a minute." + not_read, True, "import_list_busy")
    return True
