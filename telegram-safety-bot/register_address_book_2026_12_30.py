#!/usr/bin/env python3
from pathlib import Path

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"address_book_tg"' not in s:
    if '"buy_journal_tg"' not in s:
        raise SystemExit("tool modules anchor missing")
    s = s.replace('"buy_journal_tg"', '"buy_journal_tg", "address_book_tg"', 1)
    if '"buy_journal_tg": ("buyjournal",),' not in s:
        raise SystemExit("known command anchor missing")
    s = s.replace('"buy_journal_tg": ("buyjournal",),', '"buy_journal_tg": ("buyjournal",),\n    "address_book_tg": ("addressbook",),', 1)
    if '"buyjournal") and rest' not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace('"buyjournal") and rest', '"buyjournal", "addressbook") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "address_book_tg" not in ms:
    anchor = 'sys.stderr.write("buy journal menu failed: %s\\n" % type(e).__name__)\n'
    add = '''    try:   # Dec 30 2026: Address Book, admins-only button while its mode is admins
        import address_book_tg
        if address_book_tg.mode() in ("admins", "public"):
            rows.append([dict(address_book_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("address book menu failed: %s\\n" % type(e).__name__)
'''
    if anchor not in ms:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_address_book():
    """While address_book is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import address_book_tg
        if address_book_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    ms = ms.replace("def _hide_admins_only_buy_journal():", hide + "def _hide_admins_only_buy_journal():", 1)
    filt = '''    if _hide_admins_only_buy_journal():
        flat = [b for b in flat if b.get("callback_data") != "buyjournal:open"]
'''
    if filt not in ms:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_address_book():
        flat = [b for b in flat if b.get("callback_data") != "addressbook:open"]
''', 1)
    if '"buyjournal"' not in ms:
        raise SystemExit("category anchor missing")
    ms = ms.replace('"buyjournal"', '"buyjournal", "addressbook"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "addressbook:open" not in ts:
    anchor = "        import buy_journal_tg as _BJ\n"
    add = '''        # Address Book (Dec 30 2026): hidden in the shared group menu while admins-only
        import address_book_tg as _AB
        if _AB.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "addressbook:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"address_book"' not in cs:
    needle = '"buy_journal":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"address_book": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "Address Book (/addressbook [add|show|remove|clear], + /tools button). off = ignored; admins = group admins only; public = everyone. Saves labeled public addresses per user and checks address format. See address_book_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
