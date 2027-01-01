#!/usr/bin/env python3
from pathlib import Path

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"buy_journal_tg"' not in s:
    if '"my_holdings_tg")' not in s:
        raise SystemExit("tool modules anchor missing")
    s = s.replace('"my_holdings_tg")', '"my_holdings_tg", "buy_journal_tg")', 1)
    if '"my_holdings_tg": ("myholdings",),' not in s:
        raise SystemExit("known command anchor missing")
    s = s.replace('"my_holdings_tg": ("myholdings",),', '"my_holdings_tg": ("myholdings",),\n    "buy_journal_tg": ("buyjournal",),', 1)
    if '"myholdings") and rest' not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace('"myholdings") and rest', '"myholdings", "buyjournal") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "buy_journal_tg" not in ms:
    anchor = 'sys.stderr.write("my holdings menu failed: %s\\n" % type(e).__name__)\n'
    add = '''    try:   # Dec 30 2026: Buy Journal, admins-only button while its mode is admins
        import buy_journal_tg
        if buy_journal_tg.mode() in ("admins", "public"):
            rows.append([dict(buy_journal_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("buy journal menu failed: %s\\n" % type(e).__name__)
'''
    if anchor not in ms:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_buy_journal():
    """While buy_journal is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import buy_journal_tg
        if buy_journal_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    ms = ms.replace("def _hide_admins_only_my_holdings():", hide + "def _hide_admins_only_my_holdings():", 1)
    filt = '''    if _hide_admins_only_my_holdings():
        flat = [b for b in flat if b.get("callback_data") != "myholdings:open"]
'''
    if filt not in ms:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_buy_journal():
        flat = [b for b in flat if b.get("callback_data") != "buyjournal:open"]
''', 1)
    if '"myholdings"' not in ms:
        raise SystemExit("category anchor missing")
    ms = ms.replace('"myholdings"', '"myholdings", "buyjournal"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "buyjournal:open" not in ts:
    anchor = "        import my_holdings_tg as _MH\n"
    add = '''        # Buy Journal (Dec 30 2026): hidden in the shared group menu while admins-only
        import buy_journal_tg as _BJ
        if _BJ.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "buyjournal:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"buy_journal"' not in cs:
    needle = '"my_holdings":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"buy_journal": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "Buy Journal (/buyjournal [add|remove|clear], + /tools button). off = ignored; admins = group admins only; public = everyone. Saves buys per user and compares average buy price with live CoinGecko price. See buy_journal_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
