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

edit("guided_tools.py", '"romance_scam_tg")', '"romance_scam_tg", "task_scam_tg")')
edit("guided_tools.py", '    "romance_scam_tg": ("romancescam",),\n',
     '    "romance_scam_tg": ("romancescam",),\n    "task_scam_tg": ("taskscam",),\n')
edit("guided_tools.py", '"romancescam") and rest', '"romancescam", "taskscam") and rest')

btn = '        sys.stderr.write("romance scam menu failed: %s\\n" % type(e).__name__)\n'
edit("free_tools_menu.py", btn, btn +
     '    try:   # Dec 30 2026: Task Scam Warning, admins-only button while its mode is admins\n'
     '        import task_scam_tg\n'
     '        if task_scam_tg.mode() == "admins":\n'
     '            rows.append([dict(task_scam_tg.MENU_BUTTON)])\n'
     '    except Exception as e:\n'
     '        import sys\n'
     '        sys.stderr.write("task scam menu failed: %s\\n" % type(e).__name__)\n')

hide_fn = '''def _hide_admins_only_romance_scam():
    """While romance_scam is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import romance_scam_tg
        if romance_scam_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))
'''
edit("free_tools_menu.py", hide_fn, hide_fn + '''
def _hide_admins_only_task_scam():
    """While task_scam is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import task_scam_tg
        if task_scam_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))
''')

hide_call = '''    if _hide_admins_only_romance_scam():
        flat = [b for b in flat if b.get("callback_data") != "romancescam:open"]
'''
edit("free_tools_menu.py", hide_call, hide_call + '''    if _hide_admins_only_task_scam():
        flat = [b for b in flat if b.get("callback_data") != "taskscam:open"]
''')

test_anchor = '''        # Romance Scam Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import romance_scam_tg as _RS
        if _RS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "romancescam:open"]
'''
edit("test_free_tools_menu.py", test_anchor, test_anchor + '''        # Task Scam Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import task_scam_tg as _TS
        if _TS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "taskscam:open"]
''')

cfg = L / "config.json"
raw = cfg.read_text(encoding="utf-8")
if '"task_scam"' in raw:
    print("config already has task_scam")
else:
    data = json.loads(raw)
    if list(data)[-1] != "romance_scam":
        raise SystemExit("last key " + list(data)[-1])
    body = raw.rstrip()[:-1].rstrip()
    new = body + ''',
  "task_scam": {
    "mode": "admins",
    "user_cooldown_seconds": 10,
    "_note": "Task Scam Warning (/taskscam [signs|protect|happened], + /tools button). off = ignored; admins = group admins only; public = everyone. Beginner warning about fake jobs that ask for a crypto deposit. Offline, stores no member data. See task_scam_tg.py."
  }
}
'''
    parsed = json.loads(new)
    if parsed["task_scam"]["mode"] != "admins" or "romance_scam" not in parsed:
        raise SystemExit("config check failed")
    cfg.write_text(new, encoding="utf-8")
    print("config inserted")
