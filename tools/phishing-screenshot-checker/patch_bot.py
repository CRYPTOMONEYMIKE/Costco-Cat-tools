#!/usr/bin/env python3
"""Patch bot.py and free_tools_menu.py for the Phishing Screenshot Checker (refuses if already patched).
Usage: patch_bot.py <telegram_dir>   (the directory is required; nothing defaults to the live bot)

Dec 29 2026 (review L10): both files are patched in memory and compile-checked first; only then are they
written (temp file + os.replace), so a failed anchor never leaves half the change applied.
Dec 29 2026 (review H1): the group hook runs AFTER moderation, so "/sc" in a caption can't skip moderation."""
import os
import sys

if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
    raise SystemExit("usage: patch_bot.py <telegram_dir>")
TG = sys.argv[1]


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def patch(path, pairs):
    s = _read(path)
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            raise SystemExit("patch anchor mismatch in %s: %r (%d)" % (path, old[:80], n))
        s = s.replace(old, new)
    compile(s, path, "exec")
    return s


def write_all(files):
    tmps = []
    try:
        for path, text in files:
            tmp = path + ".psc_tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(text)
            tmps.append((tmp, path))
        for tmp, path in tmps:
            os.replace(tmp, path)
    finally:
        for tmp, _path in tmps:
            if os.path.exists(tmp):
                os.remove(tmp)


bot = TG + "/bot.py"
if "phishing_screenshot_tg" in _read(bot):
    raise SystemExit("bot.py already patched")
new_bot = patch(bot, [
    ('''try:
    import spl_drain_tg  # Dec 27 2026: /detox /spldetox SPL Approval & Drain Checker (config "spl_drain" mode); a failure here must never stop the bot
''',
     '''try:
    import phishing_screenshot_tg  # Dec 28 2026: Phishing Screenshot Checker (DM photo auto-check, group reply /scamcheck or /sc, caption /scamcheck; config "phishing_screenshot" mode); a failure here must never stop the bot
except Exception:
    phishing_screenshot_tg = None
try:
    import spl_drain_tg  # Dec 27 2026: /detox /spldetox SPL Approval & Drain Checker (config "spl_drain" mode); a failure here must never stop the bot
'''),
    ('''        if spl_drain_tg is not None and str(_cb.get("data") or "").startswith("detox:"):   # Dec 27 2026: /tools menu button -> SPL Approval & Drain Checker
''',
     '''        if phishing_screenshot_tg is not None and str(_cb.get("data") or "").startswith("psc:"):   # Dec 28 2026: /tools menu button -> Phishing Screenshot Checker
            try:
                phishing_screenshot_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("phishing_screenshot_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if spl_drain_tg is not None and str(_cb.get("data") or "").startswith("detox:"):   # Dec 27 2026: /tools menu button -> SPL Approval & Drain Checker
'''),
    ('''        if chat.get("type") == "private":
            if watch_bot is not None and "message" in upd:   # #7 Watch Bot: /watch, /unwatch, /watchlist, /start, /help in DM
''',
     '''        if chat.get("type") == "private":
            if phishing_screenshot_tg is not None and "message" in upd:   # Dec 28 2026: Phishing Screenshot Checker: any photo DM'd to the bot is checked
                try:
                    if phishing_screenshot_tg.handle_private(sys.modules[__name__], msg):
                        return
                except Exception as e:
                    log("phishing_screenshot_error", error=redact(f"{type(e).__name__}: {e}"))
            if watch_bot is not None and "message" in upd:   # #7 Watch Bot: /watch, /unwatch, /watchlist, /start, /help in DM
'''),
    ('''    priv = is_privileged(msg)
    outcome = None
    if not priv:
        outcome = moderate(msg)
    if not outcome and "message" in upd:
        if handle_command(st, msg):
''',
     '''    priv = is_privileged(msg)
    outcome = None
    if not priv:
        outcome = moderate(msg)   # Dec 29 2026 (review H1): moderation runs once, BEFORE any tool handler, so "/sc" in a caption can't skip it
    if not outcome and phishing_screenshot_tg is not None:   # Dec 28 2026: Phishing Screenshot Checker (group): photo caption with /scamcheck or /sc, reply /scamcheck or /sc to a photo
        try:
            if phishing_screenshot_tg.handle_group(sys.modules[__name__], msg, edited="edited_message" in upd):
                record_recent(msg, priv, "command:screenshot_check")
                return
        except Exception as e:
            log("phishing_screenshot_error", error=redact(f"{type(e).__name__}: {e}"))
    if not outcome and "message" in upd:
        if handle_command(st, msg):
'''),
])

menu = TG + "/free_tools_menu.py"
if "phishing_screenshot_tg" in _read(menu):
    raise SystemExit("free_tools_menu.py already patched")
new_menu = patch(menu, [
    ('''def detox_on():
''',
     '''def screenshot_check_on():
    """Show the Phishing Screenshot Checker entry only while phishing_screenshot.mode is public (read live from config.json)."""
    try:
        import phishing_screenshot_tg
        return phishing_screenshot_tg.is_on()
    except Exception:
        return False


def detox_on():
'''),
    ('''    if detox_on():
        import spl_drain_tg
        rows.append([dict(spl_drain_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if detox_on():
        import spl_drain_tg
        rows.append([dict(spl_drain_tg.MENU_BUTTON)])
    if screenshot_check_on():
        import phishing_screenshot_tg
        rows.append([dict(phishing_screenshot_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])
write_all([(bot, new_bot), (menu, new_menu)])
print("patched")
