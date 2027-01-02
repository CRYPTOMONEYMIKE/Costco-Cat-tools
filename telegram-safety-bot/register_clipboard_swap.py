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

edit("guided_tools.py", '"sim_swap_tg")', '"sim_swap_tg", "clipboard_swap_tg")')
edit("guided_tools.py", '    "sim_swap_tg": ("simswap",),\n',
     '    "sim_swap_tg": ("simswap",),\n    "clipboard_swap_tg": ("clipboard",),\n')
edit("guided_tools.py", '"simswap") and rest', '"simswap", "clipboard") and rest')

btn = '        sys.stderr.write("sim swap menu failed: %s\\n" % type(e).__name__)\n'
edit("free_tools_menu.py", btn, btn +
     '    try:   # Dec 30 2026: Clipboard Swap Warning, admins-only button while its mode is admins\n'
     '        import clipboard_swap_tg\n'
     '        if clipboard_swap_tg.mode() == "admins":\n'
     '            rows.append([dict(clipboard_swap_tg.MENU_BUTTON)])\n'
     '    except Exception as e:\n'
     '        import sys\n'
     '        sys.stderr.write("clipboard swap menu failed: %s\\n" % type(e).__name__)\n')

hide_fn = '''def _hide_admins_only_sim_swap():
    """While sim_swap is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import sim_swap_tg
        if sim_swap_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))
'''
edit("free_tools_menu.py", hide_fn, hide_fn + '''
def _hide_admins_only_clipboard_swap():
    """While clipboard_swap is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import clipboard_swap_tg
        if clipboard_swap_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))
''')

hide_call = '''    if _hide_admins_only_sim_swap():
        flat = [b for b in flat if b.get("callback_data") != "simswap:open"]
'''
edit("free_tools_menu.py", hide_call, hide_call + '''    if _hide_admins_only_clipboard_swap():
        flat = [b for b in flat if b.get("callback_data") != "clipboard:open"]
''')

test_anchor = '''        # SIM Swap Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import sim_swap_tg as _SS
        if _SS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "simswap:open"]
'''
edit("test_free_tools_menu.py", test_anchor, test_anchor + '''        # Clipboard Swap Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import clipboard_swap_tg as _CS
        if _CS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "clipboard:open"]
''')

cfg = L / "config.json"
raw = cfg.read_text(encoding="utf-8")
if '"clipboard_swap"' in raw:
    print("config already has clipboard_swap")
else:
    data = json.loads(raw)
    if list(data)[-1] != "sim_swap":
        raise SystemExit("last key " + list(data)[-1])
    body = raw.rstrip()[:-1].rstrip()
    new = body + ''',
  "clipboard_swap": {
    "mode": "admins",
    "user_cooldown_seconds": 10,
    "_note": "Clipboard Swap Warning (/clipboard [signs|protect|happened], + /tools button). off = ignored; admins = group admins only; public = everyone. Beginner warning about clipboard address swaps. Offline, stores no member data. See clipboard_swap_tg.py."
  }
}
'''
    parsed = json.loads(new)
    if parsed["clipboard_swap"]["mode"] != "admins" or "sim_swap" not in parsed:
        raise SystemExit("config check failed")
    cfg.write_text(new, encoding="utf-8")
    print("config inserted")
