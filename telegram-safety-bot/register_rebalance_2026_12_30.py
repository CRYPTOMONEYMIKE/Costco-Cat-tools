#!/usr/bin/env python3
from pathlib import Path

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"rebalance_tg"' not in s:
    if '"dca_plan_tg"' not in s:
        raise SystemExit("tool modules anchor missing")
    s = s.replace('"dca_plan_tg"', '"dca_plan_tg", "rebalance_tg"', 1)
    anchor = '"dca_plan_tg": ("dcaplan",),'
    if anchor not in s:
        raise SystemExit("known command anchor missing")
    s = s.replace(anchor, anchor + '\n    "rebalance_tg": ("rebalance",),', 1)
    if '"dcaplan") and rest' not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace('"dcaplan") and rest', '"dcaplan", "rebalance") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "rebalance_tg" not in ms:
    anchor = 'sys.stderr.write("dca planner menu failed: %s\\n" % type(e).__name__)\n'
    add = '''    try:   # Dec 30 2026: Rebalance Check, admins-only button while its mode is admins
        import rebalance_tg
        if rebalance_tg.mode() in ("admins", "public"):
            rows.append([dict(rebalance_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("rebalance menu failed: %s\\n" % type(e).__name__)
'''
    if ms.count(anchor) != 1:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_rebalance():
    """While rebalance is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import rebalance_tg
        if rebalance_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    if "def _hide_admins_only_dca_plan():" not in ms:
        raise SystemExit("hide anchor missing")
    ms = ms.replace("def _hide_admins_only_dca_plan():", hide + "def _hide_admins_only_dca_plan():", 1)
    filt = '''    if _hide_admins_only_dca_plan():
        flat = [b for b in flat if b.get("callback_data") != "dcaplan:open"]
'''
    if ms.count(filt) != 1:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_rebalance():
        flat = [b for b in flat if b.get("callback_data") != "rebalance:open"]
''', 1)
    if ms.count('"dcaplan"') != 1:
        raise SystemExit("category anchor not unique")
    ms = ms.replace('"dcaplan"', '"dcaplan", "rebalance"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "rebalance:open" not in ts:
    anchor = "        import dca_plan_tg as _DP\n"
    add = '''        # Rebalance Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import rebalance_tg as _RB
        if _RB.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "rebalance:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"rebalance"' not in cs:
    needle = '"dca_plan":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"rebalance": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "Rebalance Check (/rebalance [set|remove|clear], + /tools button). off = ignored; admins = group admins only; public = everyone. Saves target percentages per user and compares them with the coins saved in /myholdings at live CoinGecko prices. Does not trade. See rebalance_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
