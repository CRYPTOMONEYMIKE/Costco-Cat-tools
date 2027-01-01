#!/usr/bin/env python3
"""Patch /workspace/telegram bot.py, free_tools_menu.py and config.json for Rent Reclaim (refuses if already patched)."""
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
if "rent_reclaim_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import crypto_first_aid_tg   # Dec 25 2026: /firstaid /hacked Crypto First-Aid (config "crypto_first_aid" mode); a failure here must never stop the bot''',
     '''try:
    import rent_reclaim_tg       # Dec 25 2026: /rentreclaim /reclaim Rent Reclaim (config "rent_reclaim" mode); a failure here must never stop the bot
except Exception:
    rent_reclaim_tg = None
try:
    import crypto_first_aid_tg   # Dec 25 2026: /firstaid /hacked Crypto First-Aid (config "crypto_first_aid" mode); a failure here must never stop the bot'''),
    ('''    # /firstaid and /hacked (Crypto First-Aid, Dec 25 2026): an offline emergency checklist; it needs no pasted data.
''',
     '''    # /rentreclaim and /reclaim (Rent Reclaim, Dec 25 2026): members paste a PUBLIC Solana wallet on purpose to count
    # empty token accounts and locked rent. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it) instead of address moderation acting.
    if RENTRECLAIM_CMD_RE.match(text.strip()):
        return None, None
    # /firstaid and /hacked (Crypto First-Aid, Dec 25 2026): an offline emergency checklist; it needs no pasted data.
'''),
    (r'''FIRSTAID_CMD_RE = re.compile(r"(?i)^/(?:firstaid|hacked)(?:@\w+)?(?:\s|$)")
''',
     r'''FIRSTAID_CMD_RE = re.compile(r"(?i)^/(?:firstaid|hacked)(?:@\w+)?(?:\s|$)")
RENTRECLAIM_CMD_RE = re.compile(r"(?i)^/(?:rentreclaim|reclaim)(?:@\w+)?(?:\s|$)")
'''),
    ('''    if crypto_first_aid_tg is not None and crypto_first_aid_tg.handles(cmd):   # Dec 25 2026: /firstaid /hacked (False while mode is off = unknown command)
''',
     '''    if rent_reclaim_tg is not None and rent_reclaim_tg.handles(cmd):   # Dec 25 2026: /rentreclaim /reclaim (False while mode is off = unknown command)
        try:
            handled = rent_reclaim_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("rent_reclaim_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if crypto_first_aid_tg is not None and crypto_first_aid_tg.handles(cmd):   # Dec 25 2026: /firstaid /hacked (False while mode is off = unknown command)
'''),
    ('''    if crypto_first_aid_tg is not None:   # Dec 25 2026: /firstaid pasted secrets are never stored verbatim
''',
     '''    if rent_reclaim_tg is not None:   # Dec 25 2026: /rentreclaim pasted secrets are never stored verbatim
        try:
            _rr = rent_reclaim_tg.redact_for_log(text)
            if _rr is not None:
                text = _rr
        except Exception as e:
            sys.stderr.write("rent_reclaim log redaction failed: %s\\n" % type(e).__name__)
    if crypto_first_aid_tg is not None:   # Dec 25 2026: /firstaid pasted secrets are never stored verbatim
'''),
    ('''        if crypto_first_aid_tg is not None and str(_cb.get("data") or "").startswith("firstaid:"):   # Dec 25 2026: /tools menu + quick-pick buttons -> Crypto First-Aid
''',
     '''        if rent_reclaim_tg is not None and str(_cb.get("data") or "").startswith("rentreclaim:"):   # Dec 25 2026: /tools menu -> Rent Reclaim how-to
            try:
                rent_reclaim_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("rent_reclaim_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if crypto_first_aid_tg is not None and str(_cb.get("data") or "").startswith("firstaid:"):   # Dec 25 2026: /tools menu + quick-pick buttons -> Crypto First-Aid
'''),
])

menu = TG + "/free_tools_menu.py"
if "rentreclaim_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def rentreclaim_on():
    """Show the Rent Reclaim entry only while rent_reclaim.mode is public (read live from config.json)."""
    try:
        import rent_reclaim_tg
        return rent_reclaim_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if firstaid_on():
        import crypto_first_aid_tg
        rows.append([dict(crypto_first_aid_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if firstaid_on():
        import crypto_first_aid_tg
        rows.append([dict(crypto_first_aid_tg.MENU_BUTTON)])
    if rentreclaim_on():
        import rent_reclaim_tg
        rows.append([dict(rent_reclaim_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "rent_reclaim" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20,
               "_note": "Rent Reclaim (/rentreclaim, alias /reclaim, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only scan of a PUBLIC wallet for empty token accounts and locked rent, plus fake reclaim-link check. Edit live, no restart. See rent_reclaim_tg.py. /rent is not an alias (existing web tool shortcut)."}
    add = json.dumps({"rent_reclaim": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
