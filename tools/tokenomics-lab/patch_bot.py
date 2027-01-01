#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Tokenomics Lab (refuses if already patched).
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
if "tokenomics_lab_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import poison_radar_tg  # Dec 25 2026: /poisonradar /addrcheck Poison Radar (config "poison_radar" mode); a failure here must never stop the bot''',
     '''try:
    import tokenomics_lab_tg  # Dec 25 2026: /tokenomics /fdvlab Tokenomics Lab (config "tokenomics_lab" mode); a failure here must never stop the bot
except Exception:
    tokenomics_lab_tg = None
try:
    import poison_radar_tg  # Dec 25 2026: /poisonradar /addrcheck Poison Radar (config "poison_radar" mode); a failure here must never stop the bot'''),
    ('''    # /poisonradar and /addrcheck (Poison Radar, Dec 25 2026): members paste a PUBLIC wallet address, an explorer account link or two
''',
     '''    # /tokenomics and /fdvlab (Tokenomics Lab, Dec 25 2026): members type token numbers (or paste a PUBLIC mint or link by mistake),
    # so address/link moderation is skipped and the command handler answers.
    # If someone pastes a secret by mistake, the command handler refuses it (and deletes it).
    if TOKENOMICS_CMD_RE.match(text.strip()):
        return None, None
    # /poisonradar and /addrcheck (Poison Radar, Dec 25 2026): members paste a PUBLIC wallet address, an explorer account link or two
'''),
    ('''POISONRADAR_CMD_RE = re.compile(r"(?i)^/(?:poisonradar|addrcheck)(?:@\\w+)?(?:\\s|$)")
''',
     '''POISONRADAR_CMD_RE = re.compile(r"(?i)^/(?:poisonradar|addrcheck)(?:@\\w+)?(?:\\s|$)")
TOKENOMICS_CMD_RE = re.compile(r"(?i)^/(?:tokenomics|fdvlab)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if poison_radar_tg is not None and poison_radar_tg.handles(cmd):   # Dec 25 2026: /poisonradar /addrcheck (False while mode is off = unknown command)
''',
     '''    if tokenomics_lab_tg is not None and tokenomics_lab_tg.handles(cmd):   # Dec 25 2026: /tokenomics /fdvlab (False while mode is off = unknown command)
        try:
            handled = tokenomics_lab_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("tokenomics_lab_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if poison_radar_tg is not None and poison_radar_tg.handles(cmd):   # Dec 25 2026: /poisonradar /addrcheck (False while mode is off = unknown command)
'''),
    ('''    if poison_radar_tg is not None:   # Dec 25 2026: /poisonradar pasted secrets are never stored verbatim
''',
     '''    if tokenomics_lab_tg is not None:   # Dec 25 2026: /tokenomics pasted secrets are never stored verbatim
        try:
            _tl = tokenomics_lab_tg.redact_for_log(text)
            if _tl is not None:
                text = _tl
        except Exception as e:
            sys.stderr.write("tokenomics_lab log redaction failed: %s\\n" % type(e).__name__)
    if poison_radar_tg is not None:   # Dec 25 2026: /poisonradar pasted secrets are never stored verbatim
'''),
    ('''        if poison_radar_tg is not None and str(_cb.get("data") or "").startswith("poisonradar:"):   # Dec 25 2026: /tools menu -> Poison Radar how-to
''',
     '''        if tokenomics_lab_tg is not None and str(_cb.get("data") or "").startswith("tokenomics:"):   # Dec 25 2026: /tools menu -> Tokenomics Lab how-to
            try:
                tokenomics_lab_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("tokenomics_lab_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if poison_radar_tg is not None and str(_cb.get("data") or "").startswith("poisonradar:"):   # Dec 25 2026: /tools menu -> Poison Radar how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "tokenomics_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def tokenomics_on():
    """Show the Tokenomics Lab entry only while tokenomics_lab.mode is public (read live from config.json)."""
    try:
        import tokenomics_lab_tg
        return tokenomics_lab_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if poisonradar_on():
        import poison_radar_tg
        rows.append([dict(poison_radar_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if poisonradar_on():
        import poison_radar_tg
        rows.append([dict(poison_radar_tg.MENU_BUTTON)])
    if tokenomics_on():
        import tokenomics_lab_tg
        rows.append([dict(tokenomics_lab_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "tokenomics_lab" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20,
               "_note": "Tokenomics Lab (/tokenomics, alias /fdvlab, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Offline simulator: FDV vs market cap, constant-product slippage and 12-month unlock dilution from numbers you type. Demos: demo healthy|lowfloat|thin|insider|custom. No network calls. Edit live, no restart. See tokenomics_lab_tg.py."}
    add = json.dumps({"tokenomics_lab": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
