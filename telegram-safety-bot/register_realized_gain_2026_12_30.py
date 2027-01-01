#!/usr/bin/env python3
from pathlib import Path

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"realized_gain_tg"' not in s:
    if '"coin_notes_tg"' not in s:
        raise SystemExit("tool modules anchor missing")
    s = s.replace('"coin_notes_tg"', '"coin_notes_tg", "realized_gain_tg"', 1)
    anchor = '"coin_notes_tg": ("coinnotes",),'
    if anchor not in s:
        raise SystemExit("known command anchor missing")
    s = s.replace(anchor, anchor + '\n    "realized_gain_tg": ("realizedgain",),', 1)
    if '"coinnotes") and rest' not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace('"coinnotes") and rest', '"coinnotes", "realizedgain") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "realized_gain_tg" not in ms:
    anchor = 'sys.stderr.write("coinnotes menu failed: %s\\n" % type(e).__name__)\n'
    add = '''    try:   # Dec 30 2026: Realized Gain, admins-only button while its mode is admins
        import realized_gain_tg
        if realized_gain_tg.mode() in ("admins", "public"):
            rows.append([dict(realized_gain_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("realizedgain menu failed: %s\\n" % type(e).__name__)
'''
    if ms.count(anchor) != 1:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_realizedgain():
    """While realizedgain is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import realized_gain_tg
        if realized_gain_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    if "def _hide_admins_only_coinnotes():" not in ms:
        raise SystemExit("hide anchor missing")
    ms = ms.replace("def _hide_admins_only_coinnotes():", hide + "def _hide_admins_only_coinnotes():", 1)
    filt = '''    if _hide_admins_only_coinnotes():
        flat = [b for b in flat if b.get("callback_data") != "coinnotes:open"]
'''
    if ms.count(filt) != 1:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_realizedgain():
        flat = [b for b in flat if b.get("callback_data") != "realizedgain:open"]
''', 1)
    if ms.count('"coinnotes"') != 1:
        raise SystemExit("category anchor not unique")
    ms = ms.replace('"coinnotes"', '"coinnotes", "realizedgain"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "realizedgain:open" not in ts:
    anchor = "        import coin_notes_tg as _CN\n"
    add = '''        # Realized Gain (Dec 30 2026): hidden in the shared group menu while admins-only
        import realized_gain_tg as _RG
        if _RG.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "realizedgain:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"realizedgain"' not in cs:
    needle = '"sell_journal":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"realizedgain": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "Realized Gain (/realizedgain, + /tools button). off = ignored; admins = group admins only; public = everyone. Estimates gain or loss on saved sells using the average cost of buys saved in /buyjournal. Does not change either journal. See realized_gain_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
