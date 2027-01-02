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

edit("guided_tools.py", '"task_scam_tg")', '"task_scam_tg", "qr_scam_tg")')
edit("guided_tools.py", '    "task_scam_tg": ("taskscam",),\n',
     '    "task_scam_tg": ("taskscam",),\n    "qr_scam_tg": ("qrscam",),\n')
edit("guided_tools.py", '"taskscam") and rest', '"taskscam", "qrscam") and rest')

btn = '        sys.stderr.write("task scam menu failed: %s\\n" % type(e).__name__)\n'
edit("free_tools_menu.py", btn, btn +
     '    try:   # Dec 30 2026: QR Code Scam Warning, admins-only button while its mode is admins\n'
     '        import qr_scam_tg\n'
     '        if qr_scam_tg.mode() == "admins":\n'
     '            rows.append([dict(qr_scam_tg.MENU_BUTTON)])\n'
     '    except Exception as e:\n'
     '        import sys\n'
     '        sys.stderr.write("qr scam menu failed: %s\\n" % type(e).__name__)\n')

hide_fn = '''def _hide_admins_only_task_scam():
    """While task_scam is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import task_scam_tg
        if task_scam_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))
'''
edit("free_tools_menu.py", hide_fn, hide_fn + '''
def _hide_admins_only_qr_scam():
    """While qr_scam is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import qr_scam_tg
        if qr_scam_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))
''')

hide_call = '''    if _hide_admins_only_task_scam():
        flat = [b for b in flat if b.get("callback_data") != "taskscam:open"]
'''
edit("free_tools_menu.py", hide_call, hide_call + '''    if _hide_admins_only_qr_scam():
        flat = [b for b in flat if b.get("callback_data") != "qrscam:open"]
''')

test_anchor = '''        # Task Scam Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import task_scam_tg as _TS
        if _TS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "taskscam:open"]
'''
edit("test_free_tools_menu.py", test_anchor, test_anchor + '''        # QR Code Scam Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import qr_scam_tg as _QS
        if _QS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "qrscam:open"]
''')

cfg = L / "config.json"
raw = cfg.read_text(encoding="utf-8")
if '"qr_scam"' in raw:
    print("config already has qr_scam")
else:
    data = json.loads(raw)
    if list(data)[-1] != "task_scam":
        raise SystemExit("last key " + list(data)[-1])
    body = raw.rstrip()[:-1].rstrip()
    new = body + ''',
  "qr_scam": {
    "mode": "admins",
    "user_cooldown_seconds": 10,
    "_note": "QR Code Scam Warning (/qrscam [signs|protect|happened], + /tools button). off = ignored; admins = group admins only; public = everyone. Beginner warning about scam QR codes. Offline, stores no member data. See qr_scam_tg.py."
  }
}
'''
    parsed = json.loads(new)
    if parsed["qr_scam"]["mode"] != "admins" or "task_scam" not in parsed:
        raise SystemExit("config check failed")
    cfg.write_text(new, encoding="utf-8")
    print("config inserted")
