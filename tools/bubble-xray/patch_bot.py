#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Bubble X-Ray (refuses if already patched).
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
if "bubble_xray_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import copycat_radar_tg      # Dec 25 2026: /copycat /copycatradar Copycat & Serial-Rugger Radar (config "copycat_radar" mode); a failure here must never stop the bot''',
     '''try:
    import bubble_xray_tg        # Dec 25 2026: /bubblexray /bubbles Holder Bubble Map & Bundle X-Ray (config "bubble_xray" mode); a failure here must never stop the bot
except Exception:
    bubble_xray_tg = None
try:
    import copycat_radar_tg      # Dec 25 2026: /copycat /copycatradar Copycat & Serial-Rugger Radar (config "copycat_radar" mode); a failure here must never stop the bot'''),
    ('''    # /copycat and /copycatradar (Copycat & Serial-Rugger Radar, Dec 25 2026): members paste a PUBLIC token mint or a
''',
     '''    # /bubblexray and /bubbles (Holder Bubble Map & Bundle X-Ray, Dec 25 2026): members paste a PUBLIC token mint or a
    # Solscan / DexScreener link on purpose to map holder clusters, so address/link moderation is skipped and the
    # command handler answers with the verdict. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if BUBBLEXRAY_CMD_RE.match(text.strip()):
        return None, None
    # /copycat and /copycatradar (Copycat & Serial-Rugger Radar, Dec 25 2026): members paste a PUBLIC token mint or a
'''),
    ('''COPYCAT_CMD_RE = re.compile(r"(?i)^/(?:copycat|copycatradar)(?:@\\w+)?(?:\\s|$)")
''',
     '''COPYCAT_CMD_RE = re.compile(r"(?i)^/(?:copycat|copycatradar)(?:@\\w+)?(?:\\s|$)")
BUBBLEXRAY_CMD_RE = re.compile(r"(?i)^/(?:bubblexray|bubbles)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if copycat_radar_tg is not None and copycat_radar_tg.handles(cmd):   # Dec 25 2026: /copycat /copycatradar (False while mode is off = unknown command)
''',
     '''    if bubble_xray_tg is not None and bubble_xray_tg.handles(cmd):   # Dec 25 2026: /bubblexray /bubbles (False while mode is off = unknown command)
        try:
            handled = bubble_xray_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("bubble_xray_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if copycat_radar_tg is not None and copycat_radar_tg.handles(cmd):   # Dec 25 2026: /copycat /copycatradar (False while mode is off = unknown command)
'''),
    ('''    if copycat_radar_tg is not None:   # Dec 25 2026: /copycat pasted secrets are never stored verbatim
''',
     '''    if bubble_xray_tg is not None:   # Dec 25 2026: /bubblexray pasted secrets are never stored verbatim
        try:
            _bx = bubble_xray_tg.redact_for_log(text)
            if _bx is not None:
                text = _bx
        except Exception as e:
            sys.stderr.write("bubble_xray log redaction failed: %s\\n" % type(e).__name__)
    if copycat_radar_tg is not None:   # Dec 25 2026: /copycat pasted secrets are never stored verbatim
'''),
    ('''        if copycat_radar_tg is not None and str(_cb.get("data") or "").startswith("copycat:"):   # Dec 25 2026: /tools menu -> Copycat Radar how-to
''',
     '''        if bubble_xray_tg is not None and str(_cb.get("data") or "").startswith("bubblexray:"):   # Dec 25 2026: /tools menu -> Bubble X-Ray how-to
            try:
                bubble_xray_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("bubble_xray_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if copycat_radar_tg is not None and str(_cb.get("data") or "").startswith("copycat:"):   # Dec 25 2026: /tools menu -> Copycat Radar how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "bubblexray_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def bubblexray_on():
    """Show the Bubble X-Ray entry only while bubble_xray.mode is public (read live from config.json)."""
    try:
        import bubble_xray_tg
        return bubble_xray_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if copycat_on():
        import copycat_radar_tg
        rows.append([dict(copycat_radar_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if copycat_on():
        import copycat_radar_tg
        rows.append([dict(copycat_radar_tg.MENU_BUTTON)])
    if bubblexray_on():
        import bubble_xray_tg
        rows.append([dict(bubble_xray_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "bubble_xray" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20,
               "_note": "Holder Bubble Map & Bundle X-Ray (/bubblexray, alias /bubbles, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only holder bubble map and linked-cluster (bundle) check using public RugCheck and DexScreener data. Accepts mint, Solscan/DexScreener/Bubblemaps links, demo bundle|jup|usdc. Edit live, no restart. See bubble_xray_tg.py. /bundle stays the older bundle check."}
    add = json.dumps({"bubble_xray": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
