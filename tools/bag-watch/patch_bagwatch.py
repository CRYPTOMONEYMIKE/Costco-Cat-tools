#!/usr/bin/env python3
"""Wire Bag Watch into bot.py, free_tools_menu.py and watch_bot.py. Re-reads each file right before editing,
checks every anchor appears exactly once, writes atomically, and refuses if already patched.
Usage: patch_bagwatch.py <telegram_dir>"""
raise SystemExit("patch_bagwatch.py is DISABLED (Dec 29 2026, Kepler #2 review #13): it writes a bot.py that cannot "
                 "start and misses the callback wiring. Bag Watch is already wired into the live bot; deploy changes by "
                 "copying bag_watch_tg.py (see README 'Deploy'). Never run this on the live bot.")

import os
import sys

TG = sys.argv[1] if len(sys.argv) > 1 else "/workspace/telegram"


def patch(name, pairs, marker="bag_watch_tg"):
    path = os.path.join(TG, name)
    with open(path, encoding="utf-8") as f:
        s = f.read()                      # fresh read immediately before edit
    if marker in s:
        raise SystemExit("%s already patched" % name)
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            raise SystemExit("anchor mismatch in %s: %r (%d)" % (name, old[:90], n))
        s = s.replace(old, new)
    tmp = path + ".bagwatch.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(s)
    os.chmod(tmp, os.stat(path).st_mode & 0o777)
    os.replace(tmp, path)
    print("patched", name)


patch("bot.py", [
    ('''try:
    import phishing_screenshot_tg  # Dec 28 2026:''',
     '''try:
    import bag_watch_tg  # Dec 29 2026: /bagwatch Bag Watch holder perk (DM public wallet, private rug-sign alerts; config "bag_watch" mode); a failure here must never stop the bot
except Exception:
    bag_watch_tg = None
try:
    import phishing_screenshot_tg  # Dec 28 2026:'''),
    ('''    if spl_drain_tg is not None and spl_drain_tg.handles(cmd):   # Dec 27 2026: /detox /spldetox (False while mode is off = unknown command)
''',
     '''    if bag_watch_tg is not None and bag_watch_tg.handles(cmd):   # Dec 29 2026: /bagwatch in the group points to the DM
        try:
            handled = bag_watch_tg.handle_group(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("bag_watch_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if spl_drain_tg is not None and spl_drain_tg.handles(cmd):   # Dec 27 2026: /detox /spldetox (False while mode is off = unknown command)
'''),
    ('''            if phishing_screenshot_tg is not None and "message" in upd:   # Dec 28 2026: Phishing Screenshot Checker: any photo DM'd to the bot is checked
''',
     '''            if bag_watch_tg is not None and "message" in upd:   # Dec 29 2026: Bag Watch DM: /bagwatch, /start bagwatch, pasted public address after the prompt
                try:
                    if bag_watch_tg.handle_private(sys.modules[__name__], msg):
                        return
                except Exception as e:
                    log("bag_watch_error", error=redact(f"{type(e).__name__}: {e}"))
                    return
            if phishing_screenshot_tg is not None and "message" in upd:   # Dec 28 2026: Phishing Screenshot Checker: any photo DM'd to the bot is checked
'''),
    ('''    if spl_drain_tg is not None:   # Dec 27 2026: /detox pasted secrets are never stored verbatim
''',
     '''    if bag_watch_tg is not None:   # Dec 29 2026: /bagwatch pasted secrets are never stored verbatim
        try:
            _bw = bag_watch_tg.redact_for_log(text)
            if _bw is not None:
                text = _bw
        except Exception as e:
            sys.stderr.write("bag_watch log redaction failed: %s\n" % type(e).__name__)
    if spl_drain_tg is not None:   # Dec 27 2026: /detox pasted secrets are never stored verbatim
'''),
])

patch("free_tools_menu.py", [
    ('''def screenshot_check_on():
''',
     '''def bagwatch_on():
    """Show the Bag Watch button only while bag_watch.mode is public (read live from config.json)."""
    try:
        import bag_watch_tg
        return bag_watch_tg.is_on()
    except Exception:
        return False


def screenshot_check_on():
'''),
    ('''    if screenshot_check_on():
        import phishing_screenshot_tg
        rows.append([dict(phishing_screenshot_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if screenshot_check_on():
        import phishing_screenshot_tg
        rows.append([dict(phishing_screenshot_tg.MENU_BUTTON)])
    if bagwatch_on():
        import bag_watch_tg
        rows.append([dict(bag_watch_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

patch("watch_bot.py", [
    ('''        except Exception as e:
            try: b.log("watch_loop_error", error=b.redact(f"{type(e).__name__}: {e}"))
            except Exception: pass
        for _ in range(IDLE_POLL):
''',
     '''        except Exception as e:
            try: b.log("watch_loop_error", error=b.redact(f"{type(e).__name__}: {e}"))
            except Exception: pass
        try:                                   # Dec 29 2026: Bag Watch rides this loop (own 4-minute timer, no-op while off)
            import bag_watch_tg
            bag_watch_tg.maybe_cycle(b)
        except Exception as e:
            try: b.log("bag_watch_loop_error", error=b.redact(f"{type(e).__name__}: {e}"))
            except Exception: pass
        for _ in range(IDLE_POLL):
'''),
])
