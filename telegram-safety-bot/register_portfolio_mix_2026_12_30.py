#!/usr/bin/env python3
from pathlib import Path

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"portfolio_mix_tg"' not in s:
    if s.count('"my_coins_tg"') < 1:
        raise SystemExit("tool modules anchor missing")
    s = s.replace('"my_coins_tg"', '"my_coins_tg", "portfolio_mix_tg"', 1)
    anchor = '"my_coins_tg": ("mycoins",),'
    if anchor not in s:
        raise SystemExit("known command anchor missing")
    s = s.replace(anchor, anchor + '\n    "portfolio_mix_tg": ("portfoliomix",),', 1)
    if '"mycoins") and rest' not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace('"mycoins") and rest', '"mycoins", "portfoliomix") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "portfolio_mix_tg" not in ms:
    anchor = 'sys.stderr.write("my coins menu failed: %s\\n" % type(e).__name__)\n'
    add = '''    try:   # Dec 30 2026: Portfolio Mix, admins-only button while its mode is admins
        import portfolio_mix_tg
        if portfolio_mix_tg.mode() in ("admins", "public"):
            rows.append([dict(portfolio_mix_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("portfolio mix menu failed: %s\\n" % type(e).__name__)
'''
    if ms.count(anchor) != 1:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_portfolio_mix():
    """While portfolio_mix is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import portfolio_mix_tg
        if portfolio_mix_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    if "def _hide_admins_only_my_coins():" not in ms:
        raise SystemExit("hide anchor missing")
    ms = ms.replace("def _hide_admins_only_my_coins():", hide + "def _hide_admins_only_my_coins():", 1)
    filt = '''    if _hide_admins_only_my_coins():
        flat = [b for b in flat if b.get("callback_data") != "mycoins:open"]
'''
    if filt not in ms:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_portfolio_mix():
        flat = [b for b in flat if b.get("callback_data") != "portfoliomix:open"]
''', 1)
    if ms.count('"mycoins"') != 1:
        raise SystemExit("category anchor not unique")
    ms = ms.replace('"mycoins"', '"mycoins", "portfoliomix"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "portfoliomix:open" not in ts:
    anchor = "        import my_coins_tg as _MC\n"
    add = '''        # Portfolio Mix (Dec 30 2026): hidden in the shared group menu while admins-only
        import portfolio_mix_tg as _PM
        if _PM.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "portfoliomix:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"portfolio_mix"' not in cs:
    needle = '"my_coins":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"portfolio_mix": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "Portfolio Mix (/portfoliomix, + /tools button). off = ignored; admins = group admins only; public = everyone. Reads the coins saved with /myholdings and shows each coin share of the total live CoinGecko value. Does not change saved holdings. See portfolio_mix_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
