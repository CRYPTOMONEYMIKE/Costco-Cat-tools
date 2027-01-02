#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for the Holder Entry Map (refuses if already patched).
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
if "entry_map_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import pnl_helper_tg  # Dec 25 2026: /taxpnl /costbasis Year-End PnL Helper (config "pnl_helper" mode); a failure here must never stop the bot''',
     '''try:
    import entry_map_tg  # Dec 25 2026: /entrymap /holderentry Holder Entry Map (config "entry_map" mode); a failure here must never stop the bot
except Exception:
    entry_map_tg = None
try:
    import pnl_helper_tg  # Dec 25 2026: /taxpnl /costbasis Year-End PnL Helper (config "pnl_helper" mode); a failure here must never stop the bot'''),
    ('''    # /taxpnl and /costbasis (Year-End PnL Helper, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
''',
     '''    # /entrymap and /holderentry (Holder Entry Map, Dec 25 2026): members paste a token mint or a link on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if ENTRYMAP_CMD_RE.match(text.strip()):
        return None, None
    # /taxpnl and /costbasis (Year-End PnL Helper, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
'''),
    ('''TAXPNL_CMD_RE = re.compile(r"(?i)^/(?:taxpnl|costbasis)(?:@\\w+)?(?:\\s|$)")
''',
     '''TAXPNL_CMD_RE = re.compile(r"(?i)^/(?:taxpnl|costbasis)(?:@\\w+)?(?:\\s|$)")
ENTRYMAP_CMD_RE = re.compile(r"(?i)^/(?:entrymap|holderentry)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if pnl_helper_tg is not None and pnl_helper_tg.handles(cmd):   # Dec 25 2026: /taxpnl /costbasis (False while mode is off = unknown command)
''',
     '''    if entry_map_tg is not None and entry_map_tg.handles(cmd):   # Dec 25 2026: /entrymap /holderentry (False while mode is off = unknown command)
        try:
            handled = entry_map_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("entry_map_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if pnl_helper_tg is not None and pnl_helper_tg.handles(cmd):   # Dec 25 2026: /taxpnl /costbasis (False while mode is off = unknown command)
'''),
    ('''    if pnl_helper_tg is not None:   # Dec 25 2026: /taxpnl pasted secrets are never stored verbatim
''',
     '''    if entry_map_tg is not None:   # Dec 25 2026: /entrymap pasted secrets are never stored verbatim
        try:
            _em = entry_map_tg.redact_for_log(text)
            if _em is not None:
                text = _em
        except Exception as e:
            sys.stderr.write("entry_map log redaction failed: %s\\n" % type(e).__name__)
    if pnl_helper_tg is not None:   # Dec 25 2026: /taxpnl pasted secrets are never stored verbatim
'''),
    ('''        if pnl_helper_tg is not None and str(_cb.get("data") or "").startswith("taxpnl:"):   # Dec 25 2026: /tools menu button -> Year-End PnL Helper
''',
     '''        if entry_map_tg is not None and str(_cb.get("data") or "").startswith("entrymap:"):   # Dec 25 2026: /tools menu button -> Holder Entry Map
            try:
                entry_map_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("entry_map_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if pnl_helper_tg is not None and str(_cb.get("data") or "").startswith("taxpnl:"):   # Dec 25 2026: /tools menu button -> Year-End PnL Helper
'''),
])

menu = TG + "/free_tools_menu.py"
if "entrymap_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def taxpnl_on():
''',
     '''def entrymap_on():
    """Show the Holder Entry Map entry only while entry_map.mode is public (read live from config.json)."""
    try:
        import entry_map_tg
        return entry_map_tg.is_on()
    except Exception:
        return False


def taxpnl_on():
'''),
    ('''    if taxpnl_on():
        import pnl_helper_tg
        rows.append([dict(pnl_helper_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if taxpnl_on():
        import pnl_helper_tg
        rows.append([dict(pnl_helper_tg.MENU_BUTTON)])
    if entrymap_on():
        import entry_map_tg
        rows.append([dict(entry_map_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "entry_map" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Holder Entry Map (/entrymap, alias /holderentry, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint or a Solscan / DexScreener / Pump.fun / Birdeye link, lists the top holders, leaves out pools, lockers, burns, program vaults and the dev wallet, and estimates when each big holder got in (launch wave, early, mid-run, late), whether they are in profit or underwater when the first buy price can be read, and sell-overhang risk from early holders. Demos: demo sniperheavy | demo organic | demo underwater. NFA. Edit live, no restart. See entry_map_tg.py."}
    add = json.dumps({"entry_map": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
