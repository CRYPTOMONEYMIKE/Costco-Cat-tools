#!/usr/bin/env python3
"""Register Cat Caption Contest (Dec 30 2026). Idempotent, anchor-based (merges with other builders' edits).
Run ONLY under flock /workspace/telegram/.deploy.lock."""
import json
import re
from pathlib import Path

D = Path("/workspace/telegram")


def must(cond, what):
    if not cond:
        raise SystemExit("anchor missing: " + what)


# 1. guided_tools.py
g = D / "guided_tools.py"
s = g.read_text(encoding="utf-8")
if '"caption_contest_tg"' not in s:
    lines = s.split("\n")
    idx = [i for i, ln in enumerate(lines) if ln.startswith("TOOL_MODULES = (")]
    must(len(idx) == 1, "TOOL_MODULES line")
    ln = lines[idx[0]]
    close = ln.index('")') + 1
    lines[idx[0]] = ln[:close] + ', "caption_contest_tg"' + ln[close:]
    s = "\n".join(lines)
    must(s.count("KNOWN_COMMANDS = {\n") == 1, "KNOWN_COMMANDS")
    s = s.replace("KNOWN_COMMANDS = {\n", 'KNOWN_COMMANDS = {\n    "caption_contest_tg": ("caption", "captions", "catcaptions", "captionboard", "captionprompt", "captionreview"),   # Dec 30 2026: Cat Caption Contest\n', 1)
    gate = 'getattr(t, "KEY", "") in ("'
    must(s.count(gate) == 1, "secret gate")
    s = s.replace(gate, gate + 'captions", "', 1)
    compile(s, "guided_tools.py", "exec")
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

# 2. free_tools_menu.py
menu = D / "free_tools_menu.py"
ms = menu.read_text(encoding="utf-8")
if "caption_contest_tg" not in ms:
    anchor = "    try:   # Dec 29 2026: guided tools, one button each (no extra menu text)\n"
    must(ms.count(anchor) == 1, "menu guided anchor")
    add = '''    try:   # Dec 30 2026: Cat Caption Contest, admins-only button while its mode is admins
        import caption_contest_tg
        if caption_contest_tg.mode() == "admins":
            rows.append([dict(caption_contest_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("caption contest menu failed: %s\\n" % type(e).__name__)
'''
    ms = ms.replace(anchor, add + anchor, 1)
    hide = '''def _hide_admins_only_caption_contest():
    """While Cat Caption Contest is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import caption_contest_tg
        if caption_contest_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


'''
    must(ms.count("def grouped(viewer=None):") == 1, "grouped def")
    ms = ms.replace("def grouped(viewer=None):", hide + "def grouped(viewer=None):", 1)
    filt = '''    if _hide_admins_only_crypto_academy():
        flat = [b for b in flat if b.get("callback_data") != "cryptoacademy:open"]
'''
    must(ms.count(filt) == 1, "menu filter")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_caption_contest():
        flat = [b for b in flat if b.get("callback_data") != "captions:open"]
''', 1)
    learn = re.compile(r'^(    \("learn", .*?)\)\),\s*$', re.M)
    found = learn.findall(ms)
    must(len(found) == 1, "learn category")
    ms = learn.sub(lambda m: m.group(1) + ', "captions")),', ms, count=1)
    compile(ms, "free_tools_menu.py", "exec")
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

# 3. test_free_tools_menu.py
tm = D / "test_free_tools_menu.py"
ts = tm.read_text(encoding="utf-8")
if "captions:open" not in ts:
    anchor = "        # Crypto Safety Academy (Dec 30 2026): hidden in the shared group menu while admins-only\n"
    must(ts.count(anchor) == 1, "test menu anchor")
    add = '''        # Cat Caption Contest (Dec 30 2026): hidden in the shared group menu while admins-only
        import caption_contest_tg as _CAP
        if _CAP.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "captions:open"]
'''
    ts = ts.replace(anchor, add + anchor, 1)
    compile(ts, "test_free_tools_menu.py", "exec")
    tm.write_text(ts, encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

# 4. config.json
cfg = D / "config.json"
cs = cfg.read_text(encoding="utf-8")
if '"caption_contest"' not in cs:
    needle = '"crypto_academy":'
    must(cs.count(needle) == 1, "config anchor")
    note = ("Cat Caption Contest (/caption, aliases /captions /catcaptions, /start captions, /captionboard; admins: "
            "/captionprompt <text|reset>, /captionreview; + /tools button for admins in DM while admins-only). off = ignored; "
            "admins = group admins only; public = everyone. Weekly (Mon-Sun Pacific) caption contest in DM: one checked "
            "caption per member, admin approval queue when require_approval is true, one button vote each, standings with "
            "random cat nicknames. User ids only in data/caption_contest.json. Group replies rate-limited: "
            "user_cooldown_seconds, board_user_cooldown_seconds, board_group_cooldown_seconds; entry_cooldown_seconds in DM. "
            "Offline. See caption_contest_tg.py.")
    section = {"mode": "admins", "require_approval": True, "user_cooldown_seconds": 20, "board_user_cooldown_seconds": 120,
               "board_group_cooldown_seconds": 900, "entry_cooldown_seconds": 30, "_note": note}
    cs = cs.replace(needle, '"caption_contest": ' + json.dumps(section) + ',\n  ' + needle, 1)
    json.loads(cs)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
