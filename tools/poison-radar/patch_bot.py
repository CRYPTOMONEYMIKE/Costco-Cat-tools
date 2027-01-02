#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Poison Radar (refuses if already patched).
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
if "poison_radar_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import rug_check_scorecard_tg  # Dec 25 2026: /rugscore /ruggrade Rug-Check Scorecard (config "rug_check_scorecard" mode); a failure here must never stop the bot''',
     '''try:
    import poison_radar_tg  # Dec 25 2026: /poisonradar /addrcheck Poison Radar (config "poison_radar" mode); a failure here must never stop the bot
except Exception:
    poison_radar_tg = None
try:
    import rug_check_scorecard_tg  # Dec 25 2026: /rugscore /ruggrade Rug-Check Scorecard (config "rug_check_scorecard" mode); a failure here must never stop the bot'''),
    ('''    # /rugscore and /ruggrade (Rug-Check Scorecard, Dec 25 2026): members paste a PUBLIC token mint or a
''',
     '''    # /poisonradar and /addrcheck (Poison Radar, Dec 25 2026): members paste a PUBLIC wallet address, an explorer account link or two
    # addresses to compare on purpose, so address/link moderation is skipped and the command handler answers.
    # If someone pastes a secret by mistake, the command handler refuses it (and deletes it).
    if POISONRADAR_CMD_RE.match(text.strip()):
        return None, None
    # /rugscore and /ruggrade (Rug-Check Scorecard, Dec 25 2026): members paste a PUBLIC token mint or a
'''),
    ('''RUGSCORE_CMD_RE = re.compile(r"(?i)^/(?:rugscore|ruggrade)(?:@\\w+)?(?:\\s|$)")
''',
     '''RUGSCORE_CMD_RE = re.compile(r"(?i)^/(?:rugscore|ruggrade)(?:@\\w+)?(?:\\s|$)")
POISONRADAR_CMD_RE = re.compile(r"(?i)^/(?:poisonradar|addrcheck)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if rug_check_scorecard_tg is not None and rug_check_scorecard_tg.handles(cmd):   # Dec 25 2026: /rugscore /ruggrade (False while mode is off = unknown command)
''',
     '''    if poison_radar_tg is not None and poison_radar_tg.handles(cmd):   # Dec 25 2026: /poisonradar /addrcheck (False while mode is off = unknown command)
        try:
            handled = poison_radar_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("poison_radar_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if rug_check_scorecard_tg is not None and rug_check_scorecard_tg.handles(cmd):   # Dec 25 2026: /rugscore /ruggrade (False while mode is off = unknown command)
'''),
    ('''    if rug_check_scorecard_tg is not None:   # Dec 25 2026: /rugscore pasted secrets are never stored verbatim
''',
     '''    if poison_radar_tg is not None:   # Dec 25 2026: /poisonradar pasted secrets are never stored verbatim
        try:
            _pr = poison_radar_tg.redact_for_log(text)
            if _pr is not None:
                text = _pr
        except Exception as e:
            sys.stderr.write("poison_radar log redaction failed: %s\\n" % type(e).__name__)
    if rug_check_scorecard_tg is not None:   # Dec 25 2026: /rugscore pasted secrets are never stored verbatim
'''),
    ('''        if rug_check_scorecard_tg is not None and str(_cb.get("data") or "").startswith("rugscore:"):   # Dec 25 2026: /tools menu -> Rug-Check Scorecard how-to
''',
     '''        if poison_radar_tg is not None and str(_cb.get("data") or "").startswith("poisonradar:"):   # Dec 25 2026: /tools menu -> Poison Radar how-to
            try:
                poison_radar_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("poison_radar_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if rug_check_scorecard_tg is not None and str(_cb.get("data") or "").startswith("rugscore:"):   # Dec 25 2026: /tools menu -> Rug-Check Scorecard how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "poisonradar_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def poisonradar_on():
    """Show the Poison Radar entry only while poison_radar.mode is public (read live from config.json)."""
    try:
        import poison_radar_tg
        return poison_radar_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if safetyhub_on():
        import safety_hub_tg
        rows.append([dict(safety_hub_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if safetyhub_on():
        import safety_hub_tg
        rows.append([dict(safety_hub_tg.MENU_BUTTON)])
    if poisonradar_on():
        import poison_radar_tg
        rows.append([dict(poison_radar_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "poison_radar" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20,
               "_note": "Poison Radar (/poisonradar, alias /addrcheck, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only address-poisoning history checker (one public Solana wallet or explorer account link; reads the last 40 public transactions from the public Solana RPC) and offline before-you-paste address diff (two addresses, Solana or EVM). Demos: demo poisoned|dust|clean|solana|evm. The existing /poison command is unchanged. Edit live, no restart. See poison_radar_tg.py."}
    add = json.dumps({"poison_radar": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
