#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for the Sweeper-Bot Detector (refuses if already patched).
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
if "sweeper_check_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import entry_map_tg  # Dec 25 2026: /entrymap /holderentry Holder Entry Map (config "entry_map" mode); a failure here must never stop the bot''',
     '''try:
    import sweeper_check_tg  # Dec 25 2026: /sweepcheck /solsweep Sweeper-Bot Detector (config "sweeper_check" mode); a failure here must never stop the bot
except Exception:
    sweeper_check_tg = None
try:
    import entry_map_tg  # Dec 25 2026: /entrymap /holderentry Holder Entry Map (config "entry_map" mode); a failure here must never stop the bot'''),
    ('''    # /entrymap and /holderentry (Holder Entry Map, Dec 25 2026): members paste a token mint or a link on purpose,
''',
     '''    # /sweepcheck and /solsweep (Sweeper-Bot Detector, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if SWEEPER_CMD_RE.match(text.strip()):
        return None, None
    # /entrymap and /holderentry (Holder Entry Map, Dec 25 2026): members paste a token mint or a link on purpose,
'''),
    ('''ENTRYMAP_CMD_RE = re.compile(r"(?i)^/(?:entrymap|holderentry)(?:@\\w+)?(?:\\s|$)")
''',
     '''ENTRYMAP_CMD_RE = re.compile(r"(?i)^/(?:entrymap|holderentry)(?:@\\w+)?(?:\\s|$)")
SWEEPER_CMD_RE = re.compile(r"(?i)^/(?:sweepcheck|solsweep)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if entry_map_tg is not None and entry_map_tg.handles(cmd):   # Dec 25 2026: /entrymap /holderentry (False while mode is off = unknown command)
''',
     '''    if sweeper_check_tg is not None and sweeper_check_tg.handles(cmd):   # Dec 25 2026: /sweepcheck /solsweep (False while mode is off = unknown command)
        try:
            handled = sweeper_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("sweeper_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if entry_map_tg is not None and entry_map_tg.handles(cmd):   # Dec 25 2026: /entrymap /holderentry (False while mode is off = unknown command)
'''),
    ('''    if entry_map_tg is not None:   # Dec 25 2026: /entrymap pasted secrets are never stored verbatim
''',
     '''    if sweeper_check_tg is not None:   # Dec 25 2026: /sweepcheck pasted secrets are never stored verbatim
        try:
            _sc = sweeper_check_tg.redact_for_log(text)
            if _sc is not None:
                text = _sc
        except Exception as e:
            sys.stderr.write("sweeper_check log redaction failed: %s\\n" % type(e).__name__)
    if entry_map_tg is not None:   # Dec 25 2026: /entrymap pasted secrets are never stored verbatim
'''),
    ('''        if entry_map_tg is not None and str(_cb.get("data") or "").startswith("entrymap:"):   # Dec 25 2026: /tools menu button -> Holder Entry Map
''',
     '''        if sweeper_check_tg is not None and str(_cb.get("data") or "").startswith("sweepcheck:"):   # Dec 25 2026: /tools menu button -> Sweeper-Bot Detector
            try:
                sweeper_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("sweeper_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if entry_map_tg is not None and str(_cb.get("data") or "").startswith("entrymap:"):   # Dec 25 2026: /tools menu button -> Holder Entry Map
'''),
])

menu = TG + "/free_tools_menu.py"
if "sweepcheck_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def entrymap_on():
''',
     '''def sweepcheck_on():
    """Show the Sweeper-Bot Detector entry only while sweeper_check.mode is public (read live from config.json)."""
    try:
        import sweeper_check_tg
        return sweeper_check_tg.is_on()
    except Exception:
        return False


def entrymap_on():
'''),
    ('''    if entrymap_on():
        import entry_map_tg
        rows.append([dict(entry_map_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if entrymap_on():
        import entry_map_tg
        rows.append([dict(entry_map_tg.MENU_BUTTON)])
    if sweepcheck_on():
        import sweeper_check_tg
        rows.append([dict(sweeper_check_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "sweeper_check" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Sweeper-Bot Detector (/sweepcheck, alias /solsweep, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a PUBLIC Solana wallet or a Solscan / Solana Explorer account link, reads recent public transactions and token accounts and looks for sweeper-bot / compromised-wallet signs (SOL swept out within seconds of arriving, repeated draining to the same destination, wallet left near empty, outflows whose fee another wallet paid, token delegates / foreign close authority). Verdict: LIKELY COMPROMISED / WATCH / NO SWEEPER SIGNS. Demos: demo compromised | demo watch | demo clean. /sweeper stays the EVM EIP-7702 check. NFA. Edit live, no restart. See sweeper_check_tg.py."}
    add = json.dumps({"sweeper_check": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
