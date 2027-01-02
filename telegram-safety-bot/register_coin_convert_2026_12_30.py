#!/usr/bin/env python3
from pathlib import Path

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"coin_convert_tg"' not in s:
    if '"savings_goal_tg"' not in s:
        raise SystemExit("tool modules anchor missing")
    s = s.replace('"savings_goal_tg"', '"savings_goal_tg", "coin_convert_tg"', 1)
    anchor = '"savings_goal_tg": ("savingsgoal",),'
    if anchor not in s:
        raise SystemExit("known command anchor missing")
    s = s.replace(anchor, anchor + '\n    "coin_convert_tg": ("coinconvert",),', 1)
    if '"savingsgoal") and rest' not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace('"savingsgoal") and rest', '"savingsgoal", "coinconvert") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "coin_convert_tg" not in ms:
    anchor = 'sys.stderr.write("savingsgoal menu failed: %s\\n" % type(e).__name__)\n'
    add = '''    try:   # Dec 30 2026: Coin Converter, admins-only button while its mode is admins
        import coin_convert_tg
        if coin_convert_tg.mode() in ("admins", "public"):
            rows.append([dict(coin_convert_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("coinconvert menu failed: %s\\n" % type(e).__name__)
'''
    if ms.count(anchor) != 1:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_coinconvert():
    """While coinconvert is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import coin_convert_tg
        if coin_convert_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    if "def _hide_admins_only_savingsgoal():" not in ms:
        raise SystemExit("hide anchor missing")
    ms = ms.replace("def _hide_admins_only_savingsgoal():", hide + "def _hide_admins_only_savingsgoal():", 1)
    filt = '''    if _hide_admins_only_savingsgoal():
        flat = [b for b in flat if b.get("callback_data") != "savingsgoal:open"]
'''
    if ms.count(filt) != 1:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_coinconvert():
        flat = [b for b in flat if b.get("callback_data") != "coinconvert:open"]
''', 1)
    if ms.count('"savingsgoal"') != 1:
        raise SystemExit("category anchor not unique")
    ms = ms.replace('"savingsgoal"', '"savingsgoal", "coinconvert"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "coinconvert:open" not in ts:
    anchor = "        import savings_goal_tg as _SG\n"
    add = '''        # Coin Converter (Dec 30 2026): hidden in the shared group menu while admins-only
        import coin_convert_tg as _CC
        if _CC.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "coinconvert:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"coinconvert"' not in cs:
    needle = '"savingsgoal":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"coinconvert": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "Coin Converter (/coinconvert <amount> <from> <to>, + /tools button). off = ignored; admins = group admins only; public = everyone. Converts an amount of one coin into another using live CoinGecko prices. Stores nothing and does not trade. See coin_convert_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
