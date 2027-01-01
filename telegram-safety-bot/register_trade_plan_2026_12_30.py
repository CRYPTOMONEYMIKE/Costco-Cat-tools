#!/usr/bin/env python3
from pathlib import Path

g = Path("/workspace/telegram/guided_tools.py")
s = g.read_text(encoding="utf-8")
if '"trade_plan_tg"' not in s:
    if '"sell_journal_tg"' not in s:
        raise SystemExit("tool modules anchor missing")
    s = s.replace('"sell_journal_tg"', '"sell_journal_tg", "trade_plan_tg"', 1)
    anchor = '"sell_journal_tg": ("selljournal",),'
    if anchor not in s:
        raise SystemExit("known command anchor missing")
    s = s.replace(anchor, anchor + '\n    "trade_plan_tg": ("tradeplan",),', 1)
    if '"selljournal") and rest' not in s:
        raise SystemExit("secret gate anchor missing")
    s = s.replace('"selljournal") and rest', '"selljournal", "tradeplan") and rest', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

menu = Path("/workspace/telegram/free_tools_menu.py")
ms = menu.read_text(encoding="utf-8")
if "trade_plan_tg" not in ms:
    anchor = 'sys.stderr.write("selljournal menu failed: %s\\n" % type(e).__name__)\n'
    add = '''    try:   # Dec 30 2026: Trade Plan, admins-only button while its mode is admins
        import trade_plan_tg
        if trade_plan_tg.mode() in ("admins", "public"):
            rows.append([dict(trade_plan_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("tradeplan menu failed: %s\\n" % type(e).__name__)
'''
    if ms.count(anchor) != 1:
        raise SystemExit("menu anchor missing")
    ms = ms.replace(anchor, anchor + add, 1)
    hide = '''
def _hide_admins_only_tradeplan():
    """While tradeplan is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import trade_plan_tg
        if trade_plan_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

'''
    if "def _hide_admins_only_selljournal():" not in ms:
        raise SystemExit("hide anchor missing")
    ms = ms.replace("def _hide_admins_only_selljournal():", hide + "def _hide_admins_only_selljournal():", 1)
    filt = '''    if _hide_admins_only_selljournal():
        flat = [b for b in flat if b.get("callback_data") != "selljournal:open"]
'''
    if ms.count(filt) != 1:
        raise SystemExit("filter anchor missing")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_tradeplan():
        flat = [b for b in flat if b.get("callback_data") != "tradeplan:open"]
''', 1)
    if ms.count('"selljournal"') != 1:
        raise SystemExit("category anchor not unique")
    ms = ms.replace('"selljournal"', '"selljournal", "tradeplan"', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

tm = Path("/workspace/telegram/test_free_tools_menu.py")
ts = tm.read_text(encoding="utf-8")
if "tradeplan:open" not in ts:
    anchor = "        import sell_journal_tg as _SJ\n"
    add = '''        # Trade Plan (Dec 30 2026): hidden in the shared group menu while admins-only
        import trade_plan_tg as _TP
        if _TP.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "tradeplan:open"]
'''
    if anchor not in ts:
        raise SystemExit("test menu anchor missing")
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

cfg = Path("/workspace/telegram/config.json")
cs = cfg.read_text(encoding="utf-8")
if '"trade_plan"' not in cs:
    needle = '"sell_journal":'
    if needle not in cs:
        raise SystemExit("config anchor missing")
    cs = cs.replace(needle, '"trade_plan": {"mode": "admins", "user_cooldown_seconds": 10, "_note": "Trade Plan (/tradeplan [set|remove|clear], + /tools button). off = ignored; admins = group admins only; public = everyone. Saves entry, stop, and target prices per user and compares them with the live CoinGecko price when asked. Does not trade or send alerts. See trade_plan_tg.py."},\n  ' + needle, 1)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
