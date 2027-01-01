#!/usr/bin/env python3
from pathlib import Path

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"price_targets_tg"' not in s:
    if '"address_book_tg"' not in s:
        raise SystemExit("tool modules anchor missing")
    s = s.replace('"address_book_tg"', '"address_book_tg", "price_targets_tg"', 1)
    anchor = '"address_book_tg": ("addressbook",),'
    if anchor not in s:
        raise SystemExit("known command anchor missing")
    s = s.replace(anchor, anchor + '\n    "price_targets_tg": ("pricetarget",),', 1)
    if '"addressbook") and rest' not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace('"addressbook") and rest', '"addressbook", "pricetarget") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "price_targets_tg" not in ms:
    anchor = 'sys.stderr.write("address book menu failed: %s\\n" % type(e).__name__)\n'
    add = '''    try:   # Dec 30 2026: Price Targets, admins-only button while its mode is admins
        import price_targets_tg
        if price_targets_tg.mode() in ("admins", "public"):
            rows.append([dict(price_targets_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("price targets menu failed: %s\\n" % type(e).__name__)
'''
    if anchor not in ms:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_price_targets():
    """While price_targets is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import price_targets_tg
        if price_targets_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    if "def _hide_admins_only_address_book():" not in ms:
        raise SystemExit("hide anchor missing")
    ms = ms.replace("def _hide_admins_only_address_book():", hide + "def _hide_admins_only_address_book():", 1)
    filt = '''    if _hide_admins_only_address_book():
        flat = [b for b in flat if b.get("callback_data") != "addressbook:open"]
'''
    if filt not in ms:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_price_targets():
        flat = [b for b in flat if b.get("callback_data") != "pricetarget:open"]
''', 1)
    if '"addressbook"' not in ms:
        raise SystemExit("category anchor missing")
    ms = ms.replace('"addressbook"', '"addressbook", "pricetarget"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "pricetarget:open" not in ts:
    anchor = "        import address_book_tg as _AB\n"
    add = '''        # Price Targets (Dec 30 2026): hidden in the shared group menu while admins-only
        import price_targets_tg as _PT
        if _PT.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "pricetarget:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"price_targets"' not in cs:
    needle = '"address_book":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"price_targets": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "Price Targets (/pricetarget [add|remove|clear], + /tools button). off = ignored; admins = group admins only; public = everyone. Saves target prices per user and compares them with live CoinGecko prices when asked. Does not send alerts. See price_targets_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
