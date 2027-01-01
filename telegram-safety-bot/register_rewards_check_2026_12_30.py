#!/usr/bin/env python3
"""Register $COST Rewards Check (Dec 30 2026). Idempotent, anchor-based (merges with other builders' edits).
Run ONLY under flock /workspace/telegram/.deploy.lock."""
import json
import re
from pathlib import Path

D = Path("/workspace/telegram")


def must(cond, what):
    if not cond:
        raise SystemExit("anchor missing: " + what)


# 1. guided_tools.py
g = D / "guided_tools.py"
s = g.read_text(encoding="utf-8")
if '"rewards_check_tg"' not in s:
    lines = s.split("\n")
    idx = [i for i, ln in enumerate(lines) if ln.startswith("TOOL_MODULES = (")]
    must(len(idx) == 1, "TOOL_MODULES line")
    ln = lines[idx[0]]
    close = ln.index('")') + 1
    lines[idx[0]] = ln[:close] + ', "rewards_check_tg"' + ln[close:]
    s = "\n".join(lines)
    must(s.count("KNOWN_COMMANDS = {\n") == 1, "KNOWN_COMMANDS")
    s = s.replace("KNOWN_COMMANDS = {\n", 'KNOWN_COMMANDS = {\n    "rewards_check_tg": ("rewards", "costrewards", "rewardscheck", "rewardsline"),   # Dec 30 2026: $COST Rewards Check\n', 1)
    gate = 'getattr(t, "KEY", "") in ("'
    must(s.count(gate) == 1, "secret gate")
    s = s.replace(gate, gate + 'rewards", "', 1)
    compile(s, "guided_tools.py", "exec")
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

# 2. free_tools_menu.py
menu = D / "free_tools_menu.py"
ms = menu.read_text(encoding="utf-8")
if "rewards_check_tg" not in ms:
    anchor = "    try:   # Dec 29 2026: guided tools, one button each (no extra menu text)\n"
    must(ms.count(anchor) == 1, "menu guided anchor")
    add = '''    try:   # Dec 30 2026: $COST Rewards Check, admins-only button while its mode is admins
        import rewards_check_tg
        if rewards_check_tg.mode() == "admins":
            rows.append([dict(rewards_check_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("rewards check menu failed: %s\\n" % type(e).__name__)
'''
    ms = ms.replace(anchor, add + anchor, 1)
    hide = '''def _hide_admins_only_rewards_check():
    """While $COST Rewards Check is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import rewards_check_tg
        if rewards_check_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


'''
    must(ms.count("def grouped(viewer=None):") == 1, "grouped def")
    ms = ms.replace("def grouped(viewer=None):", hide + "def grouped(viewer=None):", 1)
    filt = '''    if _hide_admins_only_crypto_academy():
        flat = [b for b in flat if b.get("callback_data") != "cryptoacademy:open"]
'''
    must(ms.count(filt) == 1, "menu filter")
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_rewards_check():
        flat = [b for b in flat if b.get("callback_data") != "rewards:open"]
''', 1)
    wallet_anchor = '    ("wallet", "\\U0001F45B Your Wallet & Bags",\n     ("'
    must(ms.count(wallet_anchor) == 1, "wallet category")
    ms = ms.replace(wallet_anchor, wallet_anchor + 'rewards", "', 1)
    compile(ms, "free_tools_menu.py", "exec")
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

# 3. test_free_tools_menu.py
tm = D / "test_free_tools_menu.py"
ts = tm.read_text(encoding="utf-8")
if "rewards:open" not in ts:
    anchor = "        # Crypto Safety Academy (Dec 30 2026): hidden in the shared group menu while admins-only\n"
    must(ts.count(anchor) == 1, "test menu anchor")
    add = '''        # $COST Rewards Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import rewards_check_tg as _RWD
        if _RWD.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "rewards:open"]
'''
    ts = ts.replace(anchor, add + anchor, 1)
    compile(ts, "test_free_tools_menu.py", "exec")
    tm.write_text(ts, encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

# 4. config.json
cfg = D / "config.json"
cs = cfg.read_text(encoding="utf-8")
if '"rewards_check"' not in cs:
    needle = '"crypto_academy":'
    must(cs.count(needle) == 1, "config anchor")
    note = ("$COST Rewards Check (/rewards, aliases /costrewards /rewardscheck, /start rewards, /rewardsline; + /tools "
            "button for admins in DM while admins-only). off = ignored; admins = group admins only; public = everyone. "
            "Member sends a PUBLIC wallet in DM: in/out of the top-2,000 / 50,000 CCAT rewards line, rank, cushion or "
            "amount needed, estimated payout share; optional line alerts (wallet saved per user id only in "
            "data/rewards_check.json, checked every alert_check_seconds). excluded_wallets = extra wallets left out "
            "(creator comes from RugCheck). Group: DM button only (group_button_cooldown_seconds); /rewardsline posts "
            "group-wide numbers only (line_user_cooldown_seconds, line_group_cooldown_seconds). Public RPC via "
            "holder_rank_tg, no Helius. See rewards_check_tg.py.")
    section = {"mode": "admins", "user_cooldown_seconds": 20, "group_button_cooldown_seconds": 20,
               "line_user_cooldown_seconds": 120, "line_group_cooldown_seconds": 900, "alert_check_seconds": 3600,
               "alert_cooldown_seconds": 43200, "excluded_wallets": [], "_note": note}
    cs = cs.replace(needle, '"rewards_check": ' + json.dumps(section) + ',\n  ' + needle, 1)
    json.loads(cs)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")
