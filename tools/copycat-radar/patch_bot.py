#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Copycat Radar (refuses if already patched).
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
if "copycat_radar_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import link_xray_tg          # Dec 25 2026: /linkxray /checklink Link X-Ray (config "link_xray" mode); a failure here must never stop the bot''',
     '''try:
    import copycat_radar_tg      # Dec 25 2026: /copycat /copycatradar Copycat & Serial-Rugger Radar (config "copycat_radar" mode); a failure here must never stop the bot
except Exception:
    copycat_radar_tg = None
try:
    import link_xray_tg          # Dec 25 2026: /linkxray /checklink Link X-Ray (config "link_xray" mode); a failure here must never stop the bot'''),
    ('''    # /linkxray and /checklink (Link X-Ray, Dec 25 2026): members paste a suspicious link on purpose to see phishing
''',
     '''    # /copycat and /copycatradar (Copycat & Serial-Rugger Radar, Dec 25 2026): members paste a PUBLIC token mint or a
    # Solscan / DexScreener link on purpose to look for lookalike clones, so address/link moderation is skipped and the
    # command handler answers with the verdict. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if COPYCAT_CMD_RE.match(text.strip()):
        return None, None
    # /linkxray and /checklink (Link X-Ray, Dec 25 2026): members paste a suspicious link on purpose to see phishing
'''),
    ('''LINKXRAY_CMD_RE = re.compile(r"(?i)^/(?:linkxray|checklink)(?:@\\w+)?(?:\\s|$)")
''',
     '''LINKXRAY_CMD_RE = re.compile(r"(?i)^/(?:linkxray|checklink)(?:@\\w+)?(?:\\s|$)")
COPYCAT_CMD_RE = re.compile(r"(?i)^/(?:copycat|copycatradar)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if link_xray_tg is not None and link_xray_tg.handles(cmd):   # Dec 25 2026: /linkxray /checklink (False while mode is off = unknown command)
''',
     '''    if copycat_radar_tg is not None and copycat_radar_tg.handles(cmd):   # Dec 25 2026: /copycat /copycatradar (False while mode is off = unknown command)
        try:
            handled = copycat_radar_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("copycat_radar_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if link_xray_tg is not None and link_xray_tg.handles(cmd):   # Dec 25 2026: /linkxray /checklink (False while mode is off = unknown command)
'''),
    ('''    if link_xray_tg is not None:   # Dec 25 2026: /linkxray pasted secrets are never stored verbatim
''',
     '''    if copycat_radar_tg is not None:   # Dec 25 2026: /copycat pasted secrets are never stored verbatim
        try:
            _cc = copycat_radar_tg.redact_for_log(text)
            if _cc is not None:
                text = _cc
        except Exception as e:
            sys.stderr.write("copycat_radar log redaction failed: %s\\n" % type(e).__name__)
    if link_xray_tg is not None:   # Dec 25 2026: /linkxray pasted secrets are never stored verbatim
'''),
    ('''        if link_xray_tg is not None and str(_cb.get("data") or "").startswith("linkxray:"):   # Dec 25 2026: /tools menu -> Link X-Ray how-to
''',
     '''        if copycat_radar_tg is not None and str(_cb.get("data") or "").startswith("copycat:"):   # Dec 25 2026: /tools menu -> Copycat Radar how-to
            try:
                copycat_radar_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("copycat_radar_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if link_xray_tg is not None and str(_cb.get("data") or "").startswith("linkxray:"):   # Dec 25 2026: /tools menu -> Link X-Ray how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "copycat_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def copycat_on():
    """Show the Copycat Radar entry only while copycat_radar.mode is public (read live from config.json)."""
    try:
        import copycat_radar_tg
        return copycat_radar_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if linkxray_on():
        import link_xray_tg
        rows.append([dict(link_xray_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if linkxray_on():
        import link_xray_tg
        rows.append([dict(link_xray_tg.MENU_BUTTON)])
    if copycat_on():
        import copycat_radar_tg
        rows.append([dict(copycat_radar_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "copycat_radar" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20,
               "_note": "Copycat & Serial-Rugger Radar (/copycat, alias /copycatradar, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only lookalike clone and serial-creator check using public DexScreener and RugCheck data. Accepts ticker, mint, Solscan/DexScreener links, demo bonk|serial|usdc. Edit live, no restart. See copycat_radar_tg.py. /twins stays the older lookalike check."}
    add = json.dumps({"copycat_radar": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
