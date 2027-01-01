#!/usr/bin/env python3
import json, pathlib
L = pathlib.Path("/workspace/telegram")

def edit(name, anchor, replacement):
    p = L / name
    s = p.read_text(encoding="utf-8")
    if replacement in s and replacement != anchor:
        print(name, "already edited")
        return
    n = s.count(anchor)
    if n != 1:
        raise SystemExit("%s: anchor count %s for %r" % (name, n, anchor))
    p.write_text(s.replace(anchor, replacement, 1), encoding="utf-8")
    print(name, "edited")

edit("guided_tools.py", '"clipboard_swap_tg")', '"clipboard_swap_tg", "fake_app_tg")')
edit("guided_tools.py", '    "clipboard_swap_tg": ("clipboard",),\n',
     '    "clipboard_swap_tg": ("clipboard",),\n    "fake_app_tg": ("fakeapp",),\n')
edit("guided_tools.py", '"clipboard") and rest', '"clipboard", "fakeapp") and rest')

btn = '        sys.stderr.write("clipboard swap menu failed: %s\\n" % type(e).__name__)\n'
edit("free_tools_menu.py", btn, btn +
     '    try:   # Dec 30 2026: Fake Wallet App Warning, admins-only button while its mode is admins\n'
     '        import fake_app_tg\n'
     '        if fake_app_tg.mode() == "admins":\n'
     '            rows.append([dict(fake_app_tg.MENU_BUTTON)])\n'
     '    except Exception as e:\n'
     '        import sys\n'
     '        sys.stderr.write("fake app menu failed: %s\\n" % type(e).__name__)\n')

hide_fn = '''def _hide_admins_only_clipboard_swap():
    """While clipboard_swap is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import clipboard_swap_tg
        if clipboard_swap_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))
'''
edit("free_tools_menu.py", hide_fn, hide_fn + '''
def _hide_admins_only_fake_app():
    """While fake_app is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import fake_app_tg
        if fake_app_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))
''')

hide_call = '''    if _hide_admins_only_clipboard_swap():
        flat = [b for b in flat if b.get("callback_data") != "clipboard:open"]
'''
edit("free_tools_menu.py", hide_call, hide_call + '''    if _hide_admins_only_fake_app():
        flat = [b for b in flat if b.get("callback_data") != "fakeapp:open"]
''')

test_anchor = '''        # Clipboard Swap Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import clipboard_swap_tg as _CS
        if _CS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "clipboard:open"]
'''
edit("test_free_tools_menu.py", test_anchor, test_anchor + '''        # Fake Wallet App Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import fake_app_tg as _FA
        if _FA.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "fakeapp:open"]
''')

cfg = L / "config.json"
raw = cfg.read_text(encoding="utf-8")
if '"fake_app"' in raw:
    print("config already has fake_app")
else:
    data = json.loads(raw)
    if list(data)[-1] != "clipboard_swap":
        raise SystemExit("last key " + list(data)[-1])
    body = raw.rstrip()[:-1].rstrip()
    new = body + ''',
  "fake_app": {
    "mode": "admins",
    "user_cooldown_seconds": 10,
    "_note": "Fake Wallet App Warning (/fakeapp [signs|protect|happened], + /tools button). off = ignored; admins = group admins only; public = everyone. Beginner warning about fake wallet apps and extensions. Offline, stores no member data. See fake_app_tg.py."
  }
}
'''
    parsed = json.loads(new)
    if parsed["fake_app"]["mode"] != "admins" or "clipboard_swap" not in parsed:
        raise SystemExit("config check failed")
    cfg.write_text(new, encoding="utf-8")
    print("config inserted")
