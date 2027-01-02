#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Launch Radar (refuses if already patched).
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
if "launch_radar_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import bubble_xray_tg        # Dec 25 2026: /bubblexray /bubbles Holder Bubble Map & Bundle X-Ray (config "bubble_xray" mode); a failure here must never stop the bot''',
     '''try:
    import launch_radar_tg       # Dec 25 2026: /launchradar /firstradar Launch Radar (config "launch_radar" mode); a failure here must never stop the bot
except Exception:
    launch_radar_tg = None
try:
    import bubble_xray_tg        # Dec 25 2026: /bubblexray /bubbles Holder Bubble Map & Bundle X-Ray (config "bubble_xray" mode); a failure here must never stop the bot'''),
    ('''    # /bubblexray and /bubbles (Holder Bubble Map & Bundle X-Ray, Dec 25 2026): members paste a PUBLIC token mint or a
''',
     '''    # /launchradar and /firstradar (Launch Radar, Dec 25 2026): members paste a PUBLIC token mint or a
    # Solscan / DexScreener link on purpose to score a launch, so address/link moderation is skipped and the
    # command handler answers with the verdict. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if LAUNCHRADAR_CMD_RE.match(text.strip()):
        return None, None
    # /bubblexray and /bubbles (Holder Bubble Map & Bundle X-Ray, Dec 25 2026): members paste a PUBLIC token mint or a
'''),
    ('''BUBBLEXRAY_CMD_RE = re.compile(r"(?i)^/(?:bubblexray|bubbles)(?:@\\w+)?(?:\\s|$)")
''',
     '''BUBBLEXRAY_CMD_RE = re.compile(r"(?i)^/(?:bubblexray|bubbles)(?:@\\w+)?(?:\\s|$)")
LAUNCHRADAR_CMD_RE = re.compile(r"(?i)^/(?:launchradar|firstradar)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if bubble_xray_tg is not None and bubble_xray_tg.handles(cmd):   # Dec 25 2026: /bubblexray /bubbles (False while mode is off = unknown command)
''',
     '''    if launch_radar_tg is not None and launch_radar_tg.handles(cmd):   # Dec 25 2026: /launchradar /firstradar (False while mode is off = unknown command)
        try:
            handled = launch_radar_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("launch_radar_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if bubble_xray_tg is not None and bubble_xray_tg.handles(cmd):   # Dec 25 2026: /bubblexray /bubbles (False while mode is off = unknown command)
'''),
    ('''    if bubble_xray_tg is not None:   # Dec 25 2026: /bubblexray pasted secrets are never stored verbatim
''',
     '''    if launch_radar_tg is not None:   # Dec 25 2026: /launchradar pasted secrets are never stored verbatim
        try:
            _lr = launch_radar_tg.redact_for_log(text)
            if _lr is not None:
                text = _lr
        except Exception as e:
            sys.stderr.write("launch_radar log redaction failed: %s\\n" % type(e).__name__)
    if bubble_xray_tg is not None:   # Dec 25 2026: /bubblexray pasted secrets are never stored verbatim
'''),
    ('''        if bubble_xray_tg is not None and str(_cb.get("data") or "").startswith("bubblexray:"):   # Dec 25 2026: /tools menu -> Bubble X-Ray how-to
''',
     '''        if launch_radar_tg is not None and str(_cb.get("data") or "").startswith("launchradar:"):   # Dec 25 2026: /tools menu -> Launch Radar how-to
            try:
                launch_radar_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("launch_radar_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if bubble_xray_tg is not None and str(_cb.get("data") or "").startswith("bubblexray:"):   # Dec 25 2026: /tools menu -> Bubble X-Ray how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "launchradar_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def launchradar_on():
    """Show the Launch Radar entry only while launch_radar.mode is public (read live from config.json)."""
    try:
        import launch_radar_tg
        return launch_radar_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if bubblexray_on():
        import bubble_xray_tg
        rows.append([dict(bubble_xray_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if bubblexray_on():
        import bubble_xray_tg
        rows.append([dict(bubble_xray_tg.MENU_BUTTON)])
    if launchradar_on():
        import launch_radar_tg
        rows.append([dict(launch_radar_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "launch_radar" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20,
               "_note": "Launch Radar (/launchradar, alias /firstradar, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only first-5-minutes launch Safety Score (0-100, 7 checks) using public DexScreener data. Accepts mint, Solscan/DexScreener links, demo healthy|thin|high. Edit live, no restart. See launch_radar_tg.py. /launchcheck stays the Daily Launch Check list."}
    add = json.dumps({"launch_radar": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
