#!/usr/bin/env python3
from pathlib import Path

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"dca_plan_tg"' not in s:
    if '"portfolio_mix_tg"' not in s:
        raise SystemExit("tool modules anchor missing")
    s = s.replace('"portfolio_mix_tg"', '"portfolio_mix_tg", "dca_plan_tg"', 1)
    anchor = '"portfolio_mix_tg": ("portfoliomix",),'
    if anchor not in s:
        raise SystemExit("known command anchor missing")
    s = s.replace(anchor, anchor + '\n    "dca_plan_tg": ("dcaplan",),', 1)
    if '"portfoliomix") and rest' not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace('"portfoliomix") and rest', '"portfoliomix", "dcaplan") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "dca_plan_tg" not in ms:
    anchor = 'sys.stderr.write("portfolio mix menu failed: %s\\n" % type(e).__name__)\n'
    add = '''    try:   # Dec 30 2026: DCA Planner, admins-only button while its mode is admins
        import dca_plan_tg
        if dca_plan_tg.mode() in ("admins", "public"):
            rows.append([dict(dca_plan_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("dca planner menu failed: %s\\n" % type(e).__name__)
'''
    if ms.count(anchor) != 1:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_dca_plan():
    """While dca_plan is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import dca_plan_tg
        if dca_plan_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    if "def _hide_admins_only_portfolio_mix():" not in ms:
        raise SystemExit("hide anchor missing")
    ms = ms.replace("def _hide_admins_only_portfolio_mix():", hide + "def _hide_admins_only_portfolio_mix():", 1)
    filt = '''    if _hide_admins_only_portfolio_mix():
        flat = [b for b in flat if b.get("callback_data") != "portfoliomix:open"]
'''
    if ms.count(filt) != 1:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_dca_plan():
        flat = [b for b in flat if b.get("callback_data") != "dcaplan:open"]
''', 1)
    if ms.count('"portfoliomix"') != 1:
        raise SystemExit("category anchor not unique")
    ms = ms.replace('"portfoliomix"', '"portfoliomix", "dcaplan"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "dcaplan:open" not in ts:
    anchor = "        import portfolio_mix_tg as _PM\n"
    add = '''        # DCA Planner (Dec 30 2026): hidden in the shared group menu while admins-only
        import dca_plan_tg as _DP
        if _DP.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "dcaplan:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"dca_plan"' not in cs:
    needle = '"portfolio_mix":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"dca_plan": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "DCA Planner (/dcaplan [set|remove|clear], + /tools button). off = ignored; admins = group admins only; public = everyone. Saves recurring-buy plans per user and shows how much coin each buy gets at the live CoinGecko price. Does not place buys or send reminders. See dca_plan_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
