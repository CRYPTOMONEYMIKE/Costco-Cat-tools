#!/usr/bin/env python3
from pathlib import Path

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"my_coins_tg"' not in s:
    if '"price_targets_tg"' not in s:
        raise SystemExit("tool modules anchor missing")
    s = s.replace('"price_targets_tg"', '"price_targets_tg", "my_coins_tg"', 1)
    anchor = '"price_targets_tg": ("pricetarget",),'
    if anchor not in s:
        raise SystemExit("known command anchor missing")
    s = s.replace(anchor, anchor + '\n    "my_coins_tg": ("mycoins",),', 1)
    if '"pricetarget") and rest' not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace('"pricetarget") and rest', '"pricetarget", "mycoins") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "my_coins_tg" not in ms:
    anchor = 'sys.stderr.write("price targets menu failed: %s\\n" % type(e).__name__)\n'
    add = '''    try:   # Dec 30 2026: My Coins, admins-only button while its mode is admins
        import my_coins_tg
        if my_coins_tg.mode() in ("admins", "public"):
            rows.append([dict(my_coins_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("my coins menu failed: %s\\n" % type(e).__name__)
'''
    if anchor not in ms:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_my_coins():
    """While my_coins is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import my_coins_tg
        if my_coins_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    if "def _hide_admins_only_price_targets():" not in ms:
        raise SystemExit("hide anchor missing")
    ms = ms.replace("def _hide_admins_only_price_targets():", hide + "def _hide_admins_only_price_targets():", 1)
    filt = '''    if _hide_admins_only_price_targets():
        flat = [b for b in flat if b.get("callback_data") != "pricetarget:open"]
'''
    if filt not in ms:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_my_coins():
        flat = [b for b in flat if b.get("callback_data") != "mycoins:open"]
''', 1)
    if '"pricetarget"' not in ms:
        raise SystemExit("category anchor missing")
    ms = ms.replace('"pricetarget"', '"pricetarget", "mycoins"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "mycoins:open" not in ts:
    anchor = "        import price_targets_tg as _PT\n"
    add = '''        # My Coins (Dec 30 2026): hidden in the shared group menu while admins-only
        import my_coins_tg as _MC
        if _MC.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "mycoins:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"my_coins"' not in cs:
    needle = '"price_targets":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"my_coins": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "My Coins (/mycoins [add|remove|clear], + /tools button). off = ignored; admins = group admins only; public = everyone. Saves a coin list per user and shows live CoinGecko price and 24-hour change when asked. Does not send alerts. See my_coins_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
