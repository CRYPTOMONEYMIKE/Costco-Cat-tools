#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Red Flag Wall (refuses if already patched).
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
if "red_flag_wall_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import rug_proof_sim_tg  # Dec 25 2026: /rugsim /rugproof Rug-Proof Simulator (config "rug_proof_sim" mode); a failure here must never stop the bot''',
     '''try:
    import red_flag_wall_tg  # Dec 25 2026: /redflagwall /flagwall Red Flag Wall (config "red_flag_wall" mode); a failure here must never stop the bot
except Exception:
    red_flag_wall_tg = None
try:
    import rug_proof_sim_tg  # Dec 25 2026: /rugsim /rugproof Rug-Proof Simulator (config "rug_proof_sim" mode); a failure here must never stop the bot'''),
    ('''    # /rugsim and /rugproof (Rug-Proof Simulator, Dec 25 2026): members play a practice game and may paste a secret by mistake,
''',
     '''    # /redflagwall and /flagwall (Red Flag Wall, Dec 25 2026): members search case studies and may paste a secret or link by mistake,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if RFW_CMD_RE.match(text.strip()):
        return None, None
    # /rugsim and /rugproof (Rug-Proof Simulator, Dec 25 2026): members play a practice game and may paste a secret by mistake,
'''),
    ('''RUGSIM_CMD_RE = re.compile(r"(?i)^/(?:rugsim|rugproof)(?:@\\w+)?(?:\\s|$)")
''',
     '''RUGSIM_CMD_RE = re.compile(r"(?i)^/(?:rugsim|rugproof)(?:@\\w+)?(?:\\s|$)")
RFW_CMD_RE = re.compile(r"(?i)^/(?:redflagwall|flagwall)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if rug_proof_sim_tg is not None and rug_proof_sim_tg.handles(cmd):   # Dec 25 2026: /rugsim /rugproof (False while mode is off = unknown command)
''',
     '''    if red_flag_wall_tg is not None and red_flag_wall_tg.handles(cmd):   # Dec 25 2026: /redflagwall /flagwall (False while mode is off = unknown command)
        try:
            handled = red_flag_wall_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("red_flag_wall_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if rug_proof_sim_tg is not None and rug_proof_sim_tg.handles(cmd):   # Dec 25 2026: /rugsim /rugproof (False while mode is off = unknown command)
'''),
    ('''    if rug_proof_sim_tg is not None:   # Dec 25 2026: /rugsim pasted secrets are never stored verbatim
''',
     '''    if red_flag_wall_tg is not None:   # Dec 25 2026: /redflagwall pasted secrets are never stored verbatim
        try:
            _rfw = red_flag_wall_tg.redact_for_log(text)
            if _rfw is not None:
                text = _rfw
        except Exception as e:
            sys.stderr.write("red_flag_wall log redaction failed: %s\\n" % type(e).__name__)
    if rug_proof_sim_tg is not None:   # Dec 25 2026: /rugsim pasted secrets are never stored verbatim
'''),
    ('''        if rug_proof_sim_tg is not None and str(_cb.get("data") or "").startswith("rugsim:"):   # Dec 25 2026: /tools menu + game buttons -> Rug-Proof Simulator
''',
     '''        if red_flag_wall_tg is not None and str(_cb.get("data") or "").startswith("rfw:"):   # Dec 25 2026: /tools menu + wall buttons -> Red Flag Wall
            try:
                red_flag_wall_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("red_flag_wall_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if rug_proof_sim_tg is not None and str(_cb.get("data") or "").startswith("rugsim:"):   # Dec 25 2026: /tools menu + game buttons -> Rug-Proof Simulator
'''),
])

menu = TG + "/free_tools_menu.py"
if "rfw_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def rfw_on():
    """Show the Red Flag Wall entry only while red_flag_wall.mode is public (read live from config.json)."""
    try:
        import red_flag_wall_tg
        return red_flag_wall_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if rugsim_on():
        import rug_proof_sim_tg
        rows.append([dict(rug_proof_sim_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if rugsim_on():
        import rug_proof_sim_tg
        rows.append([dict(rug_proof_sim_tg.MENU_BUTTON)])
    if rfw_on():
        import red_flag_wall_tg
        rows.append([dict(red_flag_wall_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "red_flag_wall" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 3,
               "_note": "Red Flag Wall (/redflagwall, alias /flagwall, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Searchable archive of fictionalized rug-pull & scam case studies with category/severity filters, timelines, 15-second checklists, share summaries and 1200x675 PNG receipt cards. Sub-commands: <words>, <number>, case|checklist|share|card <number or id>, cat <category>, sev <severity>, all, help. No network calls. Edit live, no restart. See red_flag_wall_tg.py."}
    add = json.dumps({"red_flag_wall": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
