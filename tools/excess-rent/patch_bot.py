#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Excess Rent Finder (refuses if already patched).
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
if "excess_rent_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import red_flag_wall_tg  # Dec 25 2026: /redflagwall /flagwall Red Flag Wall (config "red_flag_wall" mode); a failure here must never stop the bot''',
     '''try:
    import excess_rent_tg  # Dec 25 2026: /excessrent /rentexcess Excess Rent Finder (config "excess_rent" mode); a failure here must never stop the bot
except Exception:
    excess_rent_tg = None
try:
    import red_flag_wall_tg  # Dec 25 2026: /redflagwall /flagwall Red Flag Wall (config "red_flag_wall" mode); a failure here must never stop the bot'''),
    ('''    # /redflagwall and /flagwall (Red Flag Wall, Dec 25 2026): members search case studies and may paste a secret or link by mistake,
''',
     '''    # /excessrent and /rentexcess (Excess Rent Finder, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if EXCESSRENT_CMD_RE.match(text.strip()):
        return None, None
    # /redflagwall and /flagwall (Red Flag Wall, Dec 25 2026): members search case studies and may paste a secret or link by mistake,
'''),
    ('''RFW_CMD_RE = re.compile(r"(?i)^/(?:redflagwall|flagwall)(?:@\\w+)?(?:\\s|$)")
''',
     '''RFW_CMD_RE = re.compile(r"(?i)^/(?:redflagwall|flagwall)(?:@\\w+)?(?:\\s|$)")
EXCESSRENT_CMD_RE = re.compile(r"(?i)^/(?:excessrent|rentexcess)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if red_flag_wall_tg is not None and red_flag_wall_tg.handles(cmd):   # Dec 25 2026: /redflagwall /flagwall (False while mode is off = unknown command)
''',
     '''    if excess_rent_tg is not None and excess_rent_tg.handles(cmd):   # Dec 25 2026: /excessrent /rentexcess (False while mode is off = unknown command)
        try:
            handled = excess_rent_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("excess_rent_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if red_flag_wall_tg is not None and red_flag_wall_tg.handles(cmd):   # Dec 25 2026: /redflagwall /flagwall (False while mode is off = unknown command)
'''),
    ('''    if red_flag_wall_tg is not None:   # Dec 25 2026: /redflagwall pasted secrets are never stored verbatim
''',
     '''    if excess_rent_tg is not None:   # Dec 25 2026: /excessrent pasted secrets are never stored verbatim
        try:
            _xr = excess_rent_tg.redact_for_log(text)
            if _xr is not None:
                text = _xr
        except Exception as e:
            sys.stderr.write("excess_rent log redaction failed: %s\\n" % type(e).__name__)
    if red_flag_wall_tg is not None:   # Dec 25 2026: /redflagwall pasted secrets are never stored verbatim
'''),
    ('''        if red_flag_wall_tg is not None and str(_cb.get("data") or "").startswith("rfw:"):   # Dec 25 2026: /tools menu + wall buttons -> Red Flag Wall
''',
     '''        if excess_rent_tg is not None and str(_cb.get("data") or "").startswith("excessrent:"):   # Dec 25 2026: /tools menu button -> Excess Rent Finder
            try:
                excess_rent_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("excess_rent_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if red_flag_wall_tg is not None and str(_cb.get("data") or "").startswith("rfw:"):   # Dec 25 2026: /tools menu + wall buttons -> Red Flag Wall
'''),
])

menu = TG + "/free_tools_menu.py"
if "excessrent_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def excessrent_on():
    """Show the Excess Rent Finder entry only while excess_rent.mode is public (read live from config.json)."""
    try:
        import excess_rent_tg
        return excess_rent_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if rfw_on():
        import red_flag_wall_tg
        rows.append([dict(red_flag_wall_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if rfw_on():
        import red_flag_wall_tg
        rows.append([dict(red_flag_wall_tg.MENU_BUTTON)])
    if excessrent_on():
        import excess_rent_tg
        rows.append([dict(excess_rent_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "excess_rent" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20,
               "_note": "Excess Rent Finder (/excessrent, alias /rentexcess, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only scan of a PUBLIC Solana wallet for SOL stuck above the new lower rent-exempt minimum (SIMD-0437) in SPL Token and Token-2022 accounts, split into held accounts (withdrawable without closing) and empty accounts (full closeable deposit shown separately). Also checks 'claim excess SOL' / rent-refund links (STOP / CAUTION / OFFICIAL). Demos: demo whale | demo held | demo scamlink. Edit live, no restart. See excess_rent_tg.py."}
    add = json.dumps({"excess_rent": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
