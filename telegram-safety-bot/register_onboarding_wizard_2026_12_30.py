#!/usr/bin/env python3
"""Register the New Member Onboarding Wizard (Dec 30 2026). Idempotent. Run ONLY under flock .deploy.lock."""
import re
from pathlib import Path

D = Path("/workspace/telegram")


def must(cond, what):
    if not cond:
        raise SystemExit("anchor missing: " + what)


# 1. guided_tools.py
g = D / "guided_tools.py"
s = g.read_text(encoding="utf-8")
if '"onboarding_wizard_tg"' not in s:
    lines = s.split("\n")
    idx = [i for i, ln in enumerate(lines) if ln.startswith("TOOL_MODULES = (")]
    must(len(idx) == 1, "TOOL_MODULES line")
    ln = lines[idx[0]]
    close = ln.index('")') + 1
    lines[idx[0]] = ln[:close] + ', "onboarding_wizard_tg"' + ln[close:]
    s = "\n".join(lines)
    must("KNOWN_COMMANDS = {\n" in s, "KNOWN_COMMANDS")
    s = s.replace("KNOWN_COMMANDS = {\n", 'KNOWN_COMMANDS = {\n    "onboarding_wizard_tg": ("newhere", "onboard"),   # Dec 30 2026: New Member Onboarding Wizard\n', 1)
    gate = 'getattr(t, "KEY", "") in ("protocolhealth", '
    must(s.count(gate) == 1, "secret gate")
    s = s.replace(gate, 'getattr(t, "KEY", "") in ("protocolhealth", "newhere", ', 1)
    g.write_text(s, encoding="utf-8")
    print("guided updated")
else:
    print("guided already")

# 2. free_tools_menu.py
menu = D / "free_tools_menu.py"
ms = menu.read_text(encoding="utf-8")
if "onboarding_wizard_tg" not in ms:
    anchor = "    try:   # Dec 29 2026: guided tools, one button each (no extra menu text)\n"
    must(ms.count(anchor) == 1, "menu guided anchor")
    add = '''    try:   # Dec 30 2026: New Member Onboarding Wizard, admins-only button while its mode is admins
        import onboarding_wizard_tg
        if onboarding_wizard_tg.mode() == "admins":
            rows.append([dict(onboarding_wizard_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("onboarding wizard menu failed: %s\\n" % type(e).__name__)
'''
    ms = ms.replace(anchor, add + anchor, 1)
    hide = '''def _hide_admins_only_onboarding_wizard():
    """While the onboarding wizard is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import onboarding_wizard_tg
        if onboarding_wizard_tg.mode() != "admins":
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
    ms = ms.replace(filt, filt + '''    if _hide_admins_only_onboarding_wizard():
        flat = [b for b in flat if b.get("callback_data") != "newhere:open"]
''', 1)
    cat = '"rfw", "cryptoacademy")'
    must(ms.count(cat) == 1, "learn category")
    ms = ms.replace(cat, '"rfw", "cryptoacademy", "newhere")', 1)
    menu.write_text(ms, encoding="utf-8")
    print("menu updated")
else:
    print("menu already")

# 3. test_free_tools_menu.py
tm = D / "test_free_tools_menu.py"
ts = tm.read_text(encoding="utf-8")
if "newhere:open" not in ts:
    anchor = "        # Crypto Safety Academy (Dec 30 2026): hidden in the shared group menu while admins-only\n"
    must(ts.count(anchor) == 1, "test menu anchor")
    add = '''        # New Member Onboarding Wizard (Dec 30 2026): hidden in the shared group menu while admins-only
        import onboarding_wizard_tg as _ONB
        if _ONB.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "newhere:open"]
'''
    tm.write_text(ts.replace(anchor, add + anchor, 1), encoding="utf-8")
    print("test menu updated")
else:
    print("test menu already")

# 4. config.json
cfg = D / "config.json"
cs = cfg.read_text(encoding="utf-8")
if '"onboarding_wizard"' not in cs:
    needle = '"crypto_academy":'
    must(cs.count(needle) == 1, "config anchor")
    cs = cs.replace(needle, '"onboarding_wizard": {"mode": "admins", "_note": "New Member Onboarding Wizard (/newhere, alias /onboard, /start newhere, + /tools button for admins in DM while admins-only). off = ignored; admins = group admins only; public = everyone (also adds a New here? Start button to the group welcome). 6 guided steps in DM with Back/Skip/Next, checkpoint quizzes on steps 2 and 4, progress per user id only in data/onboarding_progress.json. CA comes from contract_address. Offline. See onboarding_wizard_tg.py."},\n  ' + needle, 1)
    import json
    json.loads(cs)
    cfg.write_text(cs, encoding="utf-8")
    print("config updated")
else:
    print("config already")

# 5. bot.py welcome: "New here? Start" button, only while the wizard is public
b = D / "bot.py"
bs = b.read_text(encoding="utf-8")
if "onboarding_wizard_tg" not in bs:
    old = '    res = send(text, "welcome")\n'
    must(bs.count(old) == 1, "welcome send")
    new = '''    _wmk = None
    try:   # Dec 30 2026: "New here? Start" button, only while the onboarding wizard is public
        import onboarding_wizard_tg
        _wmk = onboarding_wizard_tg.welcome_markup()
    except Exception as e:
        log("onboarding_welcome_error", error=type(e).__name__)
    res = send(text, "welcome", reply_markup=_wmk)
'''
    bs = bs.replace(old, new, 1)
    compile(bs, "bot.py", "exec")
    b.write_text(bs, encoding="utf-8")
    print("bot updated")
else:
    print("bot already")
_ = re
