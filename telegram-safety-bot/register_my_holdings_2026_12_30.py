#!/usr/bin/env python3
from pathlib import Path

def insert_after(path, anchor, addition):
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    if addition.strip() in s:
        print("already", path)
        return
    if anchor not in s:
        raise SystemExit("anchor missing in " + path + ": " + anchor[:80])
    p.write_text(s.replace(anchor, anchor + addition, 1), encoding="utf-8")
    print("updated", path)

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"my_holdings_tg"' not in s:
    s = s.replace('"token_scanner_tg")', '"token_scanner_tg", "my_holdings_tg")', 1)
    s = s.replace('"qr_scam_tg": ("qrscam",),', '"qr_scam_tg": ("qrscam",),\n    "my_holdings_tg": ("myholdings",),', 1)
    old = '"qrscam", "cryptoacademy") and rest'
    if old not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace(old, '"qrscam", "cryptoacademy", "myholdings") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "my_holdings_tg" not in ms:
    anchor = '''        sys.stderr.write("qr scam menu failed: %s\\n" % type(e).__name__)
'''
    add = '''    try:   # Dec 30 2026: My Holdings, admins-only button while its mode is admins
        import my_holdings_tg
        if my_holdings_tg.mode() in ("admins", "public"):
            rows.append([dict(my_holdings_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("my holdings menu failed: %s\\n" % type(e).__name__)
'''
    if anchor not in ms:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_my_holdings():
    """While my_holdings is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import my_holdings_tg
        if my_holdings_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    ms = ms.replace("def _hide_admins_only_qr_scam():", hide + "def _hide_admins_only_qr_scam():", 1)
    filt = '''    if _hide_admins_only_qr_scam():
        flat = [b for b in flat if b.get("callback_data") != "qrscam:open"]
'''
    if filt not in ms:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_my_holdings():
        flat = [b for b in flat if b.get("callback_data") != "myholdings:open"]
''', 1)
    cat = '"walletcheck"'
    if cat not in ms:
        raise SystemExit("wallet category missing")
    ms = ms.replace(cat, '"walletcheck", "myholdings"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "myholdings:open" not in ts:
    anchor = '''        # QR Code Scam Warning (Dec 30 2026): hidden in the shared group menu while admins-only
'''
    add = '''        # My Holdings (Dec 30 2026): hidden in the shared group menu while admins-only
        import my_holdings_tg as _MH
        if _MH.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "myholdings:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"my_holdings"' not in cs:
    needle = '"qr_scam":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"my_holdings": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "My Holdings (/myholdings [add|remove|clear], + /tools button). off = ignored; admins = group admins only; public = everyone. Saves coin amounts per user and shows live CoinGecko value. See my_holdings_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
