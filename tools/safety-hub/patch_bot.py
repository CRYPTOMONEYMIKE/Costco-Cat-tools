#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Safety Hub (refuses if already patched).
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
if "safety_hub_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import rug_check_scorecard_tg  # Dec 25 2026: /rugscore /ruggrade Rug-Check Scorecard (config "rug_check_scorecard" mode); a failure here must never stop the bot''',
     '''try:
    import safety_hub_tg  # Dec 25 2026: /safetyhub /safetycheck Safety Hub (config "safety_hub" mode); a failure here must never stop the bot
except Exception:
    safety_hub_tg = None
try:
    import rug_check_scorecard_tg  # Dec 25 2026: /rugscore /ruggrade Rug-Check Scorecard (config "rug_check_scorecard" mode); a failure here must never stop the bot'''),
    ('''    # /rugscore and /ruggrade (Rug-Check Scorecard, Dec 25 2026): members paste a PUBLIC token mint or a
''',
     '''    # /safetyhub and /safetycheck (Safety Hub, Dec 25 2026): members paste a PUBLIC address, $TICKER or link on purpose
    # to be routed to the right safety check, so address/link moderation is skipped and the command handler answers.
    # If someone pastes a secret by mistake, the command handler refuses it (and deletes it).
    if SAFETYHUB_CMD_RE.match(text.strip()):
        return None, None
    # /rugscore and /ruggrade (Rug-Check Scorecard, Dec 25 2026): members paste a PUBLIC token mint or a
'''),
    ('''RUGSCORE_CMD_RE = re.compile(r"(?i)^/(?:rugscore|ruggrade)(?:@\\w+)?(?:\\s|$)")
''',
     '''RUGSCORE_CMD_RE = re.compile(r"(?i)^/(?:rugscore|ruggrade)(?:@\\w+)?(?:\\s|$)")
SAFETYHUB_CMD_RE = re.compile(r"(?i)^/(?:safetyhub|safetycheck)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if rug_check_scorecard_tg is not None and rug_check_scorecard_tg.handles(cmd):   # Dec 25 2026: /rugscore /ruggrade (False while mode is off = unknown command)
''',
     '''    if safety_hub_tg is not None and safety_hub_tg.handles(cmd):   # Dec 25 2026: /safetyhub /safetycheck (False while mode is off = unknown command)
        try:
            handled = safety_hub_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("safety_hub_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if rug_check_scorecard_tg is not None and rug_check_scorecard_tg.handles(cmd):   # Dec 25 2026: /rugscore /ruggrade (False while mode is off = unknown command)
'''),
    ('''    if rug_check_scorecard_tg is not None:   # Dec 25 2026: /rugscore pasted secrets are never stored verbatim
''',
     '''    if safety_hub_tg is not None:   # Dec 25 2026: /safetyhub pasted secrets are never stored verbatim
        try:
            _sh = safety_hub_tg.redact_for_log(text)
            if _sh is not None:
                text = _sh
        except Exception as e:
            sys.stderr.write("safety_hub log redaction failed: %s\\n" % type(e).__name__)
    if rug_check_scorecard_tg is not None:   # Dec 25 2026: /rugscore pasted secrets are never stored verbatim
'''),
    ('''        if rug_check_scorecard_tg is not None and str(_cb.get("data") or "").startswith("rugscore:"):   # Dec 25 2026: /tools menu -> Rug-Check Scorecard how-to
''',
     '''        if safety_hub_tg is not None and str(_cb.get("data") or "").startswith("safetyhub:"):   # Dec 25 2026: /tools menu -> Safety Hub how-to
            try:
                safety_hub_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("safety_hub_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if rug_check_scorecard_tg is not None and str(_cb.get("data") or "").startswith("rugscore:"):   # Dec 25 2026: /tools menu -> Rug-Check Scorecard how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "safetyhub_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def safetyhub_on():
    """Show the Safety Hub entry only while safety_hub.mode is public (read live from config.json)."""
    try:
        import safety_hub_tg
        return safety_hub_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if rugscore_on():
        import rug_check_scorecard_tg
        rows.append([dict(rug_check_scorecard_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if rugscore_on():
        import rug_check_scorecard_tg
        rows.append([dict(rug_check_scorecard_tg.MENU_BUTTON)])
    if safetyhub_on():
        import safety_hub_tg
        rows.append([dict(safety_hub_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "safety_hub" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20,
               "_note": "Safety Hub (/safetyhub, alias /safetycheck, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only, local-only router: detects a Solana CA, 0x wallet, $TICKER or crypto URL and routes to the matching check (Rug-Check Scorecard, Copycat Radar, Wallet Radar, Link X-Ray); links get a local fake-link inspection. Nothing is fetched. Demos: demo phishing|solana|evm; also tools, checklist. Edit live, no restart. See safety_hub_tg.py."}
    add = json.dumps({"safety_hub": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
