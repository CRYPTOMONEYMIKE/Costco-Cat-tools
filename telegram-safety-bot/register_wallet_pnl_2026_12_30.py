#!/usr/bin/env python3
"""Register the Wallet Profit & Loss Tracker (Dec 30 2026). Idempotent. Usage: register_wallet_pnl_2026_12_30.py <dir>"""
import json
import sys
from pathlib import Path

D = Path(sys.argv[1] if len(sys.argv) > 1 else "/workspace/telegram")


def must(cond, what):
    if not cond:
        raise SystemExit("anchor missing: " + what)


# 1. guided_tools.py
g = D / "guided_tools.py"
s = g.read_text(encoding="utf-8")
if '"wallet_pnl_tg"' not in s:
    lines = s.split("\n")
    idx = [i for i, ln in enumerate(lines) if ln.startswith("TOOL_MODULES = (")]
    must(len(idx) == 1, "TOOL_MODULES line")
    ln = lines[idx[0]]
    close = ln.index('")') + 1
    lines[idx[0]] = ln[:close] + ', "wallet_pnl_tg"' + ln[close:]
    s = "\n".join(lines)
    must("KNOWN_COMMANDS = {\n" in s, "KNOWN_COMMANDS")
    s = s.replace("KNOWN_COMMANDS = {\n", 'KNOWN_COMMANDS = {\n    "wallet_pnl_tg": ("walletpnl", "walletprofit"),   # Dec 30 2026: Wallet Profit & Loss Tracker\n', 1)
    gate = 'getattr(t, "KEY", "") in ("protocolhealth", '
    must(s.count(gate) == 1, "secret gate")
    s = s.replace(gate, 'getattr(t, "KEY", "") in ("protocolhealth", "walletpnl", ', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

# 2. free_tools_menu.py
menu = D / "free_tools_menu.py"
ms = menu.read_text(encoding="utf-8")
if "wallet_pnl_tg" not in ms:
    anchor = "    try:   # Dec 29 2026: guided tools, one button each (no extra menu text)\n"
    must(ms.count(anchor) == 1, "menu guided anchor")
    add = '''    try:   # Dec 30 2026: Wallet Profit & Loss Tracker, admins-only button while its mode is admins
        import wallet_pnl_tg
        if wallet_pnl_tg.mode() == "admins":
            rows.append([dict(wallet_pnl_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("wallet pnl menu failed: %s\\n" % type(e).__name__)
'''
    ms = ms.replace(anchor, add + anchor, 1)
    hide = '''def _hide_admins_only_wallet_pnl():
    """While Wallet Profit & Loss is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import wallet_pnl_tg
        if wallet_pnl_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


'''
    must(ms.count("def grouped(viewer=None):") == 1, "grouped def")
    ms = ms.replace("def grouped(viewer=None):", hide + "def grouped(viewer=None):", 1)
    filt = '''    if _hide_admins_only_onboarding_wizard():
        flat = [b for b in flat if b.get("callback_data") != "newhere:open"]
'''
    must(ms.count(filt) == 1, "menu filter")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_wallet_pnl():
        flat = [b for b in flat if b.get("callback_data") != "walletpnl:open"]
''', 1)
    import re
    m = re.search(r'\("wallet", "[^"]*",\n\s*\((.*?)\),\n', ms, re.S) or re.search(r'\("wallet", "[^"]*",\n\s*\((.*?)\)\),', ms, re.S)
    must(m is not None, "wallet category")
    seg = m.group(0)
    must(seg.rstrip().endswith(")),"), "wallet category end")
    new_seg = seg.rstrip()[:-3] + ', "walletpnl")),' + "\n"
    ms = ms.replace(seg, new_seg, 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

# 3. test_free_tools_menu.py
tm = D / "test_free_tools_menu.py"
ts = tm.read_text(encoding="utf-8")
if "walletpnl:open" not in ts:
    anchor = "        # New Member Onboarding Wizard (Dec 30 2026): hidden in the shared group menu while admins-only\n"
    must(ts.count(anchor) == 1, "test menu anchor")
    add = '''        # Wallet Profit & Loss Tracker (Dec 30 2026): hidden in the shared group menu while admins-only
        import wallet_pnl_tg as _WPNL
        if _WPNL.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "walletpnl:open"]
'''
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

# 4. config.json
cfg = D / "config.json"
cs = cfg.read_text(encoding="utf-8")
if '"wallet_pnl"' not in cs:
    needle = '"onboarding_wizard":'
    must(cs.count(needle) == 1, "config anchor")
    cs = cs.replace(needle, '"wallet_pnl": {"mode": "admins", "user_cooldown_seconds": 15, "max_transactions": 90, "_note": "Wallet Profit & Loss Tracker (/walletpnl, alias /walletprofit, /start walletpnl, + /tools button for admins in DM while admins-only). off = ignored; admins = group admins only; public = everyone. Paste a PUBLIC Solana wallet in DM: per-coin average-cost P&L, realized/unrealized, $CCAT section, trade history. Group use only replies with a button to the private chat. Nothing written to disk; results cached in memory per user id. Read-only public Solana RPC + GeckoTerminal/Jupiter prices. See wallet_pnl_tg.py."},\n  ' + needle, 1)
    json.loads(cs)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
