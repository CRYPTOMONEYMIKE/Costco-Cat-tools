#!/usr/bin/env python3
from pathlib import Path

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"sell_journal_tg"' not in s:
    if '"coin_convert_tg"' not in s:
        raise SystemExit("tool modules anchor missing")
    s = s.replace('"coin_convert_tg"', '"coin_convert_tg", "sell_journal_tg"', 1)
    anchor = '"coin_convert_tg": ("coinconvert",),'
    if anchor not in s:
        raise SystemExit("known command anchor missing")
    s = s.replace(anchor, anchor + '\n    "sell_journal_tg": ("selljournal",),', 1)
    if '"coinconvert") and rest' not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace('"coinconvert") and rest', '"coinconvert", "selljournal") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "sell_journal_tg" not in ms:
    anchor = 'sys.stderr.write("coinconvert menu failed: %s\\n" % type(e).__name__)\n'
    add = '''    try:   # Dec 30 2026: Sell Journal, admins-only button while its mode is admins
        import sell_journal_tg
        if sell_journal_tg.mode() in ("admins", "public"):
            rows.append([dict(sell_journal_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("selljournal menu failed: %s\\n" % type(e).__name__)
'''
    if ms.count(anchor) != 1:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_selljournal():
    """While selljournal is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import sell_journal_tg
        if sell_journal_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    if "def _hide_admins_only_coinconvert():" not in ms:
        raise SystemExit("hide anchor missing")
    ms = ms.replace("def _hide_admins_only_coinconvert():", hide + "def _hide_admins_only_coinconvert():", 1)
    filt = '''    if _hide_admins_only_coinconvert():
        flat = [b for b in flat if b.get("callback_data") != "coinconvert:open"]
'''
    if ms.count(filt) != 1:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_selljournal():
        flat = [b for b in flat if b.get("callback_data") != "selljournal:open"]
''', 1)
    if ms.count('"coinconvert"') != 1:
        raise SystemExit("category anchor not unique")
    ms = ms.replace('"coinconvert"', '"coinconvert", "selljournal"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "selljournal:open" not in ts:
    anchor = "        import coin_convert_tg as _CC\n"
    add = '''        # Sell Journal (Dec 30 2026): hidden in the shared group menu while admins-only
        import sell_journal_tg as _SJ
        if _SJ.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "selljournal:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"sell_journal"' not in cs:
    needle = '"coinconvert":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"sell_journal": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "Sell Journal (/selljournal [add|remove|clear], + /tools button). off = ignored; admins = group admins only; public = everyone. Saves up to 30 sells per user and compares sale proceeds with the live CoinGecko price. Does not trade. See sell_journal_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
