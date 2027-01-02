#!/usr/bin/env python3
"""Patch /workspace/telegram bot.py, free_tools_menu.py and config.json for Fee Meter (idempotent-safe: refuses if already patched)."""
import json
import sys

TG = sys.argv[1] if len(sys.argv) > 1 else "/workspace/telegram"


def patch(path, pairs):
    s = open(path, encoding="utf-8").read()
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            raise SystemExit("patch anchor mismatch in %s: %r (%d)" % (path, old[:80], n))
        s = s.replace(old, new)
    open(path, "w", encoding="utf-8").write(s)


bot = TG + "/bot.py"
if "fee_meter_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import xcheck                # Dec 24 2026: /xcheck @handle X CA Receipt Vault''',
     '''try:
    import fee_meter_tg          # Dec 25 2026: /feemeter Fee Meter in chat (config "fee_meter" mode); a failure here must never stop the bot
except Exception:
    fee_meter_tg = None
try:
    import xcheck                # Dec 24 2026: /xcheck @handle X CA Receipt Vault'''),
    ('''    if SANDWICHCHECK_CMD_RE.match(text.strip()):
        return None, None
''',
     '''    if SANDWICHCHECK_CMD_RE.match(text.strip()):
        return None, None
    # /feemeter (Fee Meter in chat, Dec 25 2026): a fee calculator that only needs plain numbers. If someone pastes a
    # secret by mistake, the command handler refuses it (and deletes it) instead of moderation acting.
    if fee_meter_tg is not None and FEEMETER_CMD_RE.match(text.strip()) and fee_meter_tg.mode() != "off":
        return None, None
'''),
    ('''SANDWICHCHECK_CMD_RE = re.compile(r"(?i)^/(?:sandwichcheck|mevcheck)(?:@\w+)?(?:\s|$)")
''',
     '''SANDWICHCHECK_CMD_RE = re.compile(r"(?i)^/(?:sandwichcheck|mevcheck)(?:@\w+)?(?:\s|$)")
FEEMETER_CMD_RE = re.compile(r"(?i)^/feemeter(?:@\w+)?(?:\s|$)")
'''),
    ('''    if free_tools_menu is not None and free_tools_menu.handles(cmd):   # Dec 23 2026: /tools free web tools menu + /xray /audit /rent /size /feemeter /academy
''',
     '''    if cmd == "feemeter" and fee_meter_tg is not None:   # Dec 25 2026: /feemeter Fee Meter in chat (False while mode is off = old web-link shortcut below)
        try:
            handled = fee_meter_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("fee_meter_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if free_tools_menu is not None and free_tools_menu.handles(cmd):   # Dec 23 2026: /tools free web tools menu + /xray /audit /rent /size /feemeter /academy
'''),
    ('''    if sandwich_check_tg is not None:   # Dec 25 2026: /sandwichcheck pasted secrets are never stored verbatim
''',
     '''    if fee_meter_tg is not None:   # Dec 25 2026: /feemeter pasted secrets are never stored verbatim
        try:
            _fm = fee_meter_tg.redact_for_log(text)
            if _fm is not None:
                text = _fm
        except Exception as e:
            sys.stderr.write("fee_meter log redaction failed: %s\n" % type(e).__name__)
    if sandwich_check_tg is not None:   # Dec 25 2026: /sandwichcheck pasted secrets are never stored verbatim
'''),
    ('''        if sandwich_check_tg is not None and str(_cb.get("data") or "").startswith("sandwichcheck:"):   # Dec 25 2026: /tools menu -> Sandwich Check how-to
''',
     '''        if fee_meter_tg is not None and str(_cb.get("data") or "").startswith("feemeter:"):   # Dec 25 2026: /tools menu -> Fee Meter how-to
            try:
                fee_meter_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("fee_meter_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if sandwich_check_tg is not None and str(_cb.get("data") or "").startswith("sandwichcheck:"):   # Dec 25 2026: /tools menu -> Sandwich Check how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "feemeter_chat_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def feemeter_chat_on():
    """Show the in-chat Fee Meter entry only while fee_meter.mode is public (read live from config.json)."""
    try:
        import fee_meter_tg
        return fee_meter_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if sandwichcheck_on():
        import sandwich_check_tg
        rows.append([dict(sandwich_check_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if sandwichcheck_on():
        import sandwich_check_tg
        rows.append([dict(sandwich_check_tg.MENU_BUTTON)])
    if feemeter_chat_on():
        import fee_meter_tg
        rows.append([dict(fee_meter_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "fee_meter" not in json.loads(raw):
    # Text insertion before the final closing brace keeps every existing byte of config.json unchanged.
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 10,
               "_note": "Fee Meter in chat (/feemeter + /tools button 'Fee Meter in chat'). off = /feemeter falls back to the old web-link shortcut; admins = in chat for group admins only; public = everyone. Edit live, no restart. See fee_meter_tg.py. /fees stays the gas / creator fee command."}
    add = json.dumps({"fee_meter": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
