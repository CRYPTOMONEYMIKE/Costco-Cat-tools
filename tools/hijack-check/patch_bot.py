#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for the Token-Account Hijack Check (refuses if already patched).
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
if "hijack_check_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import sweeper_check_tg  # Dec 25 2026: /sweepcheck /solsweep Sweeper-Bot Detector (config "sweeper_check" mode); a failure here must never stop the bot''',
     '''try:
    import hijack_check_tg  # Dec 25 2026: /hijackcheck /tokentakeover Token-Account Hijack Check (config "hijack_check" mode); a failure here must never stop the bot
except Exception:
    hijack_check_tg = None
try:
    import sweeper_check_tg  # Dec 25 2026: /sweepcheck /solsweep Sweeper-Bot Detector (config "sweeper_check" mode); a failure here must never stop the bot'''),
    ('''    # /sweepcheck and /solsweep (Sweeper-Bot Detector, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
''',
     '''    # /hijackcheck and /tokentakeover (Token-Account Hijack Check, Dec 25 2026): members paste a PUBLIC wallet or a link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if HIJACK_CMD_RE.match(text.strip()):
        return None, None
    # /sweepcheck and /solsweep (Sweeper-Bot Detector, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
'''),
    ('''SWEEPER_CMD_RE = re.compile(r"(?i)^/(?:sweepcheck|solsweep)(?:@\\w+)?(?:\\s|$)")
''',
     '''SWEEPER_CMD_RE = re.compile(r"(?i)^/(?:sweepcheck|solsweep)(?:@\\w+)?(?:\\s|$)")
HIJACK_CMD_RE = re.compile(r"(?i)^/(?:hijackcheck|tokentakeover)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if sweeper_check_tg is not None and sweeper_check_tg.handles(cmd):   # Dec 25 2026: /sweepcheck /solsweep (False while mode is off = unknown command)
''',
     '''    if hijack_check_tg is not None and hijack_check_tg.handles(cmd):   # Dec 25 2026: /hijackcheck /tokentakeover (False while mode is off = unknown command)
        try:
            handled = hijack_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("hijack_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if sweeper_check_tg is not None and sweeper_check_tg.handles(cmd):   # Dec 25 2026: /sweepcheck /solsweep (False while mode is off = unknown command)
'''),
    ('''    if sweeper_check_tg is not None:   # Dec 25 2026: /sweepcheck pasted secrets are never stored verbatim
''',
     '''    if hijack_check_tg is not None:   # Dec 25 2026: /hijackcheck pasted secrets are never stored verbatim
        try:
            _hc = hijack_check_tg.redact_for_log(text)
            if _hc is not None:
                text = _hc
        except Exception as e:
            sys.stderr.write("hijack_check log redaction failed: %s\\n" % type(e).__name__)
    if sweeper_check_tg is not None:   # Dec 25 2026: /sweepcheck pasted secrets are never stored verbatim
'''),
    ('''        if sweeper_check_tg is not None and str(_cb.get("data") or "").startswith("sweepcheck:"):   # Dec 25 2026: /tools menu button -> Sweeper-Bot Detector
''',
     '''        if hijack_check_tg is not None and str(_cb.get("data") or "").startswith("hijackcheck:"):   # Dec 25 2026: /tools menu button -> Token-Account Hijack Check
            try:
                hijack_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("hijack_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if sweeper_check_tg is not None and str(_cb.get("data") or "").startswith("sweepcheck:"):   # Dec 25 2026: /tools menu button -> Sweeper-Bot Detector
'''),
])

menu = TG + "/free_tools_menu.py"
if "hijackcheck_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def sweepcheck_on():
''',
     '''def hijackcheck_on():
    """Show the Token-Account Hijack Check entry only while hijack_check.mode is public (read live from config.json)."""
    try:
        import hijack_check_tg
        return hijack_check_tg.is_on()
    except Exception:
        return False


def sweepcheck_on():
'''),
    ('''    if sweepcheck_on():
        import sweeper_check_tg
        rows.append([dict(sweeper_check_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if sweepcheck_on():
        import sweeper_check_tg
        rows.append([dict(sweeper_check_tg.MENU_BUTTON)])
    if hijackcheck_on():
        import hijack_check_tg
        rows.append([dict(hijack_check_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "hijack_check" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Token-Account Hijack Check (/hijackcheck, alias /tokentakeover, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a PUBLIC Solana wallet or a Solscan / Solana Explorer account link, checks whether the wallet's token accounts or the wallet itself were handed to someone else (SetAuthority AccountOwner away from the wallet, System Assign on the wallet, accounts closed or moved after such a change, delegates). Verdict: HIJACKED / CHECK THIS / NO HIJACK SIGNS / COULD NOT CHECK. Demos: demo hijacked | demo watch | demo clean. NFA. Edit live, no restart. See hijack_check_tg.py."}
    add = json.dumps({"hijack_check": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
