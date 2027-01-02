#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Copy-Trader Wallet Audit (refuses if already patched).
Usage: patch_bot.py <telegram_dir>"""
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
if "copy_audit_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import bubble_xray_tg        # Dec 25 2026: /bubblexray /bubbles Holder Bubble Map & Bundle X-Ray (config "bubble_xray" mode); a failure here must never stop the bot''',
     '''try:
    import copy_audit_tg       # Dec 25 2026: /copyaudit /whaleaudit Copy-Trader Wallet Audit (config "copy_audit" mode); a failure here must never stop the bot
except Exception:
    copy_audit_tg = None
try:
    import bubble_xray_tg        # Dec 25 2026: /bubblexray /bubbles Holder Bubble Map & Bundle X-Ray (config "bubble_xray" mode); a failure here must never stop the bot'''),
    ('''    # /bubblexray and /bubbles (Holder Bubble Map & Bundle X-Ray, Dec 25 2026): members paste a PUBLIC token mint or a
''',
     '''    # /copyaudit and /whaleaudit (Copy-Trader Wallet Audit, Dec 25 2026): members paste a PUBLIC wallet address or a
    # Solscan / explorer wallet link on purpose to audit a copy-trader wallet, so address/link moderation is skipped and the
    # command handler answers with the verdict. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if COPYAUDIT_CMD_RE.match(text.strip()):
        return None, None
    # /bubblexray and /bubbles (Holder Bubble Map & Bundle X-Ray, Dec 25 2026): members paste a PUBLIC token mint or a
'''),
    ('''BUBBLEXRAY_CMD_RE = re.compile(r"(?i)^/(?:bubblexray|bubbles)(?:@\\w+)?(?:\\s|$)")
''',
     '''BUBBLEXRAY_CMD_RE = re.compile(r"(?i)^/(?:bubblexray|bubbles)(?:@\\w+)?(?:\\s|$)")
COPYAUDIT_CMD_RE = re.compile(r"(?i)^/(?:copyaudit|whaleaudit)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if bubble_xray_tg is not None and bubble_xray_tg.handles(cmd):   # Dec 25 2026: /bubblexray /bubbles (False while mode is off = unknown command)
''',
     '''    if copy_audit_tg is not None and copy_audit_tg.handles(cmd):   # Dec 25 2026: /copyaudit /whaleaudit (False while mode is off = unknown command)
        try:
            handled = copy_audit_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("copy_audit_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if bubble_xray_tg is not None and bubble_xray_tg.handles(cmd):   # Dec 25 2026: /bubblexray /bubbles (False while mode is off = unknown command)
'''),
    ('''    if bubble_xray_tg is not None:   # Dec 25 2026: /bubblexray pasted secrets are never stored verbatim
''',
     '''    if copy_audit_tg is not None:   # Dec 25 2026: /copyaudit pasted secrets are never stored verbatim
        try:
            _ca = copy_audit_tg.redact_for_log(text)
            if _ca is not None:
                text = _ca
        except Exception as e:
            sys.stderr.write("copy_audit log redaction failed: %s\\n" % type(e).__name__)
    if bubble_xray_tg is not None:   # Dec 25 2026: /bubblexray pasted secrets are never stored verbatim
'''),
    ('''        if bubble_xray_tg is not None and str(_cb.get("data") or "").startswith("bubblexray:"):   # Dec 25 2026: /tools menu -> Bubble X-Ray how-to
''',
     '''        if copy_audit_tg is not None and str(_cb.get("data") or "").startswith("copyaudit:"):   # Dec 25 2026: /tools menu -> Copy-Trader Wallet Audit how-to
            try:
                copy_audit_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("copy_audit_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if bubble_xray_tg is not None and str(_cb.get("data") or "").startswith("bubblexray:"):   # Dec 25 2026: /tools menu -> Bubble X-Ray how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "copyaudit_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def copyaudit_on():
    """Show the Copy-Trader Wallet Audit entry only while copy_audit.mode is public (read live from config.json)."""
    try:
        import copy_audit_tg
        return copy_audit_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if launchradar_on():
        import launch_radar_tg
        rows.append([dict(launch_radar_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if launchradar_on():
        import launch_radar_tg
        rows.append([dict(launch_radar_tg.MENU_BUTTON)])
    if copyaudit_on():
        import copy_audit_tg
        rows.append([dict(copy_audit_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "copy_audit" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20,
               "_note": "Copy-Trader Wallet Audit (/copyaudit, alias /whaleaudit, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only audit of a public Solana wallet: is the headline PnL real and copyable, or a trap (one lucky trade, transferred-in tokens sold as fake profit, first-block snipes), with a copy-delay replay. Uses public Solana RPC and DexScreener data. Accepts wallet, Solscan/explorer wallet links, demo trap|lottery|dump|swing, optional window 7d|30d|90d|all and delay 1b|2b|5s|15s. Edit live, no restart. See copy_audit_tg.py. /copytrap stays the Phase 14A Copy-Trader Trap Check."}
    add = json.dumps({"copy_audit": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
