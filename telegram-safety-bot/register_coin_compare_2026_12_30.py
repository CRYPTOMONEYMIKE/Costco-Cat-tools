#!/usr/bin/env python3
from pathlib import Path

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"coin_compare_tg"' not in s:
    if '"trade_plan_tg"' not in s:
        raise SystemExit("tool modules anchor missing")
    s = s.replace('"trade_plan_tg"', '"trade_plan_tg", "coin_compare_tg"', 1)
    anchor = '"trade_plan_tg": ("tradeplan",),'
    if anchor not in s:
        raise SystemExit("known command anchor missing")
    s = s.replace(anchor, anchor + '\n    "coin_compare_tg": ("coincompare",),', 1)
    if '"tradeplan") and rest' not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace('"tradeplan") and rest', '"tradeplan", "coincompare") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "coin_compare_tg" not in ms:
    anchor = 'sys.stderr.write("tradeplan menu failed: %s\\n" % type(e).__name__)\n'
    add = '''    try:   # Dec 30 2026: Coin Compare, admins-only button while its mode is admins
        import coin_compare_tg
        if coin_compare_tg.mode() in ("admins", "public"):
            rows.append([dict(coin_compare_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("coincompare menu failed: %s\\n" % type(e).__name__)
'''
    if ms.count(anchor) != 1:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_coincompare():
    """While coincompare is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import coin_compare_tg
        if coin_compare_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    if "def _hide_admins_only_tradeplan():" not in ms:
        raise SystemExit("hide anchor missing")
    ms = ms.replace("def _hide_admins_only_tradeplan():", hide + "def _hide_admins_only_tradeplan():", 1)
    filt = '''    if _hide_admins_only_tradeplan():
        flat = [b for b in flat if b.get("callback_data") != "tradeplan:open"]
'''
    if ms.count(filt) != 1:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_coincompare():
        flat = [b for b in flat if b.get("callback_data") != "coincompare:open"]
''', 1)
    if ms.count('"tradeplan"') != 1:
        raise SystemExit("category anchor not unique")
    ms = ms.replace('"tradeplan"', '"tradeplan", "coincompare"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "coincompare:open" not in ts:
    anchor = "        import trade_plan_tg as _TP\n"
    add = '''        # Coin Compare (Dec 30 2026): hidden in the shared group menu while admins-only
        import coin_compare_tg as _CP
        if _CP.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "coincompare:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"coincompare"' not in cs:
    needle = '"sell_journal":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"coincompare": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "Coin Compare (/coincompare <coin> <coin>, + /tools button). off = ignored; admins = group admins only; public = everyone. Compares two coins side by side with live CoinGecko price, 24-hour change, market cap, and volume. Stores nothing. See coin_compare_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
