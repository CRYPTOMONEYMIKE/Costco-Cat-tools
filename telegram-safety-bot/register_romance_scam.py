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

edit("guided_tools.py", '"fake_app_tg")', '"fake_app_tg", "romance_scam_tg")')
edit("guided_tools.py", '    "fake_app_tg": ("fakeapp",),\n',
     '    "fake_app_tg": ("fakeapp",),\n    "romance_scam_tg": ("romancescam",),\n')
edit("guided_tools.py", '"fakeapp") and rest', '"fakeapp", "romancescam") and rest')

btn = '        sys.stderr.write("fake app menu failed: %s\\n" % type(e).__name__)\n'
edit("free_tools_menu.py", btn, btn +
     '    try:   # Dec 30 2026: Romance Scam Warning, admins-only button while its mode is admins\n'
     '        import romance_scam_tg\n'
     '        if romance_scam_tg.mode() == "admins":\n'
     '            rows.append([dict(romance_scam_tg.MENU_BUTTON)])\n'
     '    except Exception as e:\n'
     '        import sys\n'
     '        sys.stderr.write("romance scam menu failed: %s\\n" % type(e).__name__)\n')

hide_fn = '''def _hide_admins_only_fake_app():
    """While fake_app is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import fake_app_tg
        if fake_app_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))
'''
edit("free_tools_menu.py", hide_fn, hide_fn + '''
def _hide_admins_only_romance_scam():
    """While romance_scam is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import romance_scam_tg
        if romance_scam_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))
''')

hide_call = '''    if _hide_admins_only_fake_app():
        flat = [b for b in flat if b.get("callback_data") != "fakeapp:open"]
'''
edit("free_tools_menu.py", hide_call, hide_call + '''    if _hide_admins_only_romance_scam():
        flat = [b for b in flat if b.get("callback_data") != "romancescam:open"]
''')

test_anchor = '''        # Fake Wallet App Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import fake_app_tg as _FA
        if _FA.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "fakeapp:open"]
'''
edit("test_free_tools_menu.py", test_anchor, test_anchor + '''        # Romance Scam Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import romance_scam_tg as _RS
        if _RS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "romancescam:open"]
''')

cfg = L / "config.json"
raw = cfg.read_text(encoding="utf-8")
if '"romance_scam"' in raw:
    print("config already has romance_scam")
else:
    data = json.loads(raw)
    if list(data)[-1] != "fake_app":
        raise SystemExit("last key " + list(data)[-1])
    body = raw.rstrip()[:-1].rstrip()
    new = body + ''',
  "romance_scam": {
    "mode": "admins",
    "user_cooldown_seconds": 10,
    "_note": "Romance Scam Warning (/romancescam [signs|protect|happened], + /tools button). off = ignored; admins = group admins only; public = everyone. Beginner warning about romance and friendship investment scams. Offline, stores no member data. See romance_scam_tg.py."
  }
}
'''
    parsed = json.loads(new)
    if parsed["romance_scam"]["mode"] != "admins" or "fake_app" not in parsed:
        raise SystemExit("config check failed")
    cfg.write_text(new, encoding="utf-8")
    print("config inserted")
