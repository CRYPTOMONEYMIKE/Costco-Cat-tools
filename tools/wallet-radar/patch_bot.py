#!/usr/bin/env python3
"""Patch /workspace/telegram bot.py, free_tools_menu.py and config.json for Wallet Radar (refuses if already patched)."""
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
if "wallet_radar_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import xcheck                # Dec 24 2026: /xcheck @handle X CA Receipt Vault''',
     '''try:
    import wallet_radar_tg       # Dec 25 2026: /walletradar /delegates Wallet Radar (config "wallet_radar" mode); a failure here must never stop the bot
except Exception:
    wallet_radar_tg = None
try:
    import xcheck                # Dec 24 2026: /xcheck @handle X CA Receipt Vault'''),
    ('''    if fee_meter_tg is not None and FEEMETER_CMD_RE.match(text.strip()) and fee_meter_tg.mode() != "off":
        return None, None
''',
     '''    if fee_meter_tg is not None and FEEMETER_CMD_RE.match(text.strip()) and fee_meter_tg.mode() != "off":
        return None, None
    # /walletradar and /delegates (Wallet Radar, Dec 25 2026): members paste a PUBLIC Solana or 0x EVM wallet on purpose
    # to check delegates and approvals. If someone pastes a secret by mistake, the command handler refuses it (and
    # deletes it) instead of address moderation acting.
    if WALLETRADAR_CMD_RE.match(text.strip()):
        return None, None
'''),
    (r'''FEEMETER_CMD_RE = re.compile(r"(?i)^/feemeter(?:@\w+)?(?:\s|$)")
''',
     r'''FEEMETER_CMD_RE = re.compile(r"(?i)^/feemeter(?:@\w+)?(?:\s|$)")
WALLETRADAR_CMD_RE = re.compile(r"(?i)^/(?:walletradar|delegates)(?:@\w+)?(?:\s|$)")
'''),
    ('''    if sandwich_check_tg is not None and sandwich_check_tg.handles(cmd):   # Dec 25 2026: /sandwichcheck /mevcheck (False while mode is off = unknown command)
''',
     '''    if wallet_radar_tg is not None and wallet_radar_tg.handles(cmd):   # Dec 25 2026: /walletradar /delegates (False while mode is off = unknown command)
        try:
            handled = wallet_radar_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("wallet_radar_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if sandwich_check_tg is not None and sandwich_check_tg.handles(cmd):   # Dec 25 2026: /sandwichcheck /mevcheck (False while mode is off = unknown command)
'''),
    ('''    if fee_meter_tg is not None:   # Dec 25 2026: /feemeter pasted secrets are never stored verbatim
''',
     '''    if wallet_radar_tg is not None:   # Dec 25 2026: /walletradar pasted secrets are never stored verbatim
        try:
            _wr = wallet_radar_tg.redact_for_log(text)
            if _wr is not None:
                text = _wr
        except Exception as e:
            sys.stderr.write("wallet_radar log redaction failed: %s\\n" % type(e).__name__)
    if fee_meter_tg is not None:   # Dec 25 2026: /feemeter pasted secrets are never stored verbatim
'''),
    ('''        if fee_meter_tg is not None and str(_cb.get("data") or "").startswith("feemeter:"):   # Dec 25 2026: /tools menu -> Fee Meter how-to
''',
     '''        if wallet_radar_tg is not None and str(_cb.get("data") or "").startswith("walletradar:"):   # Dec 25 2026: /tools menu -> Wallet Radar how-to
            try:
                wallet_radar_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("wallet_radar_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if fee_meter_tg is not None and str(_cb.get("data") or "").startswith("feemeter:"):   # Dec 25 2026: /tools menu -> Fee Meter how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "walletradar_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def walletradar_on():
    """Show the Wallet Radar entry only while wallet_radar.mode is public (read live from config.json)."""
    try:
        import wallet_radar_tg
        return wallet_radar_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if feemeter_chat_on():
        import fee_meter_tg
        rows.append([dict(fee_meter_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if feemeter_chat_on():
        import fee_meter_tg
        rows.append([dict(fee_meter_tg.MENU_BUTTON)])
    if walletradar_on():
        import wallet_radar_tg
        rows.append([dict(wallet_radar_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "wallet_radar" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20,
               "_note": "Wallet Radar (/walletradar, alias /delegates, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Edit live, no restart. See wallet_radar_tg.py. /approvals stays the older EVM approval viewer."}
    add = json.dumps({"wallet_radar": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
