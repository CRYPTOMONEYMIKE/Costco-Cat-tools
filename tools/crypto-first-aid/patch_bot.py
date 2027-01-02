#!/usr/bin/env python3
"""Patch /workspace/telegram bot.py, free_tools_menu.py and config.json for Crypto First-Aid (refuses if already patched)."""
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
if "crypto_first_aid_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import sign_decoder_tg       # Dec 25 2026: /signdecoder /decode Sign Decoder (config "sign_decoder" mode); a failure here must never stop the bot''',
     '''try:
    import crypto_first_aid_tg   # Dec 25 2026: /firstaid /hacked Crypto First-Aid (config "crypto_first_aid" mode); a failure here must never stop the bot
except Exception:
    crypto_first_aid_tg = None
try:
    import sign_decoder_tg       # Dec 25 2026: /signdecoder /decode Sign Decoder (config "sign_decoder" mode); a failure here must never stop the bot'''),
    ('''    # /signdecoder and /decode (Sign Decoder, Dec 25 2026): members paste a Solana transaction or signature on purpose
''',
     '''    # /firstaid and /hacked (Crypto First-Aid, Dec 25 2026): an offline emergency checklist; it needs no pasted data.
    # If a panicked member pastes a secret by mistake, the command handler refuses it (and deletes it) instead of
    # moderation acting.
    if FIRSTAID_CMD_RE.match(text.strip()):
        return None, None
    # /signdecoder and /decode (Sign Decoder, Dec 25 2026): members paste a Solana transaction or signature on purpose
'''),
    (r'''SIGNDECODER_CMD_RE = re.compile(r"(?i)^/(?:signdecoder|decode)(?:@\w+)?(?:\s|$)")
''',
     r'''SIGNDECODER_CMD_RE = re.compile(r"(?i)^/(?:signdecoder|decode)(?:@\w+)?(?:\s|$)")
FIRSTAID_CMD_RE = re.compile(r"(?i)^/(?:firstaid|hacked)(?:@\w+)?(?:\s|$)")
'''),
    ('''    if sign_decoder_tg is not None and sign_decoder_tg.handles(cmd):   # Dec 25 2026: /signdecoder /decode (False while mode is off = unknown command)
''',
     '''    if crypto_first_aid_tg is not None and crypto_first_aid_tg.handles(cmd):   # Dec 25 2026: /firstaid /hacked (False while mode is off = unknown command)
        try:
            handled = crypto_first_aid_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("crypto_first_aid_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if sign_decoder_tg is not None and sign_decoder_tg.handles(cmd):   # Dec 25 2026: /signdecoder /decode (False while mode is off = unknown command)
'''),
    ('''    if sign_decoder_tg is not None:   # Dec 25 2026: /signdecoder pasted secrets are never stored verbatim
''',
     '''    if crypto_first_aid_tg is not None:   # Dec 25 2026: /firstaid pasted secrets are never stored verbatim
        try:
            _cfa = crypto_first_aid_tg.redact_for_log(text)
            if _cfa is not None:
                text = _cfa
        except Exception as e:
            sys.stderr.write("crypto_first_aid log redaction failed: %s\\n" % type(e).__name__)
    if sign_decoder_tg is not None:   # Dec 25 2026: /signdecoder pasted secrets are never stored verbatim
'''),
    ('''        if sign_decoder_tg is not None and str(_cb.get("data") or "").startswith("signdecoder:"):   # Dec 25 2026: /tools menu -> Sign Decoder how-to
''',
     '''        if crypto_first_aid_tg is not None and str(_cb.get("data") or "").startswith("firstaid:"):   # Dec 25 2026: /tools menu + quick-pick buttons -> Crypto First-Aid
            try:
                crypto_first_aid_tg.on_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("crypto_first_aid_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if sign_decoder_tg is not None and str(_cb.get("data") or "").startswith("signdecoder:"):   # Dec 25 2026: /tools menu -> Sign Decoder how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "firstaid_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def firstaid_on():
    """Show the Crypto First-Aid entry only while crypto_first_aid.mode is public (read live from config.json)."""
    try:
        import crypto_first_aid_tg
        return crypto_first_aid_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if signdecoder_on():
        import sign_decoder_tg
        rows.append([dict(sign_decoder_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if signdecoder_on():
        import sign_decoder_tg
        rows.append([dict(sign_decoder_tg.MENU_BUTTON)])
    if firstaid_on():
        import crypto_first_aid_tg
        rows.append([dict(crypto_first_aid_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "crypto_first_aid" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 10,
               "_note": "Crypto First-Aid (/firstaid, alias /hacked, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Offline emergency triage checklist, no network calls. Edit live, no restart. See crypto_first_aid_tg.py. /drainer is not an alias (moderation scam phrase)."}
    add = json.dumps({"crypto_first_aid": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
