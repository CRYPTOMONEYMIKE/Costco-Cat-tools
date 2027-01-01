#!/usr/bin/env python3
from pathlib import Path

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"savings_goal_tg"' not in s:
    if '"rebalance_tg"' not in s:
        raise SystemExit("tool modules anchor missing")
    s = s.replace('"rebalance_tg"', '"rebalance_tg", "savings_goal_tg"', 1)
    anchor = '"rebalance_tg": ("rebalance",),'
    if anchor not in s:
        raise SystemExit("known command anchor missing")
    s = s.replace(anchor, anchor + '\n    "savings_goal_tg": ("savingsgoal",),', 1)
    if '"rebalance") and rest' not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace('"rebalance") and rest', '"rebalance", "savingsgoal") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "savings_goal_tg" not in ms:
    anchor = 'sys.stderr.write("rebalance menu failed: %s\\n" % type(e).__name__)\n'
    add = '''    try:   # Dec 30 2026: Savings Goal, admins-only button while its mode is admins
        import savings_goal_tg
        if savings_goal_tg.mode() in ("admins", "public"):
            rows.append([dict(savings_goal_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("savingsgoal menu failed: %s\\n" % type(e).__name__)
'''
    if ms.count(anchor) != 1:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_savingsgoal():
    """While savingsgoal is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import savings_goal_tg
        if savings_goal_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    if "def _hide_admins_only_rebalance():" not in ms:
        raise SystemExit("hide anchor missing")
    ms = ms.replace("def _hide_admins_only_rebalance():", hide + "def _hide_admins_only_rebalance():", 1)
    filt = '''    if _hide_admins_only_rebalance():
        flat = [b for b in flat if b.get("callback_data") != "rebalance:open"]
'''
    if ms.count(filt) != 1:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_savingsgoal():
        flat = [b for b in flat if b.get("callback_data") != "savingsgoal:open"]
''', 1)
    if ms.count('"rebalance"') != 1:
        raise SystemExit("category anchor not unique")
    ms = ms.replace('"rebalance"', '"rebalance", "savingsgoal"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "savingsgoal:open" not in ts:
    anchor = "        import rebalance_tg as _RB\n"
    add = '''        # Savings Goal (Dec 30 2026): hidden in the shared group menu while admins-only
        import savings_goal_tg as _SG
        if _SG.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "savingsgoal:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"savingsgoal"' not in cs:
    needle = '"rebalance":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"savingsgoal": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "Savings Goal (/savingsgoal [set|clear], + /tools button). off = ignored; admins = group admins only; public = everyone. Saves one dollar goal per user and compares it with the coins saved in /myholdings at live CoinGecko prices. Does not trade. See savings_goal_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
