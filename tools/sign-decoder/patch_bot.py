#!/usr/bin/env python3
"""Patch /workspace/telegram bot.py, free_tools_menu.py and config.json for Sign Decoder (refuses if already patched)."""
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
if "sign_decoder_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import wallet_radar_tg       # Dec 25 2026: /walletradar /delegates Wallet Radar (config "wallet_radar" mode); a failure here must never stop the bot''',
     '''try:
    import sign_decoder_tg       # Dec 25 2026: /signdecoder /decode Sign Decoder (config "sign_decoder" mode); a failure here must never stop the bot
except Exception:
    sign_decoder_tg = None
try:
    import wallet_radar_tg       # Dec 25 2026: /walletradar /delegates Wallet Radar (config "wallet_radar" mode); a failure here must never stop the bot'''),
    ('''    if WALLETRADAR_CMD_RE.match(text.strip()):
        return None, None
''',
     '''    if WALLETRADAR_CMD_RE.match(text.strip()):
        return None, None
    # /signdecoder and /decode (Sign Decoder, Dec 25 2026): members paste a Solana transaction or signature on purpose
    # to see what it does before signing. If someone pastes a secret by mistake, the command handler refuses it (and
    # deletes it) instead of moderation acting.
    if SIGNDECODER_CMD_RE.match(text.strip()):
        return None, None
'''),
    (r'''WALLETRADAR_CMD_RE = re.compile(r"(?i)^/(?:walletradar|delegates)(?:@\w+)?(?:\s|$)")
''',
     r'''WALLETRADAR_CMD_RE = re.compile(r"(?i)^/(?:walletradar|delegates)(?:@\w+)?(?:\s|$)")
SIGNDECODER_CMD_RE = re.compile(r"(?i)^/(?:signdecoder|decode)(?:@\w+)?(?:\s|$)")
'''),
    ('''    if wallet_radar_tg is not None and wallet_radar_tg.handles(cmd):   # Dec 25 2026: /walletradar /delegates (False while mode is off = unknown command)
''',
     '''    if sign_decoder_tg is not None and sign_decoder_tg.handles(cmd):   # Dec 25 2026: /signdecoder /decode (False while mode is off = unknown command)
        try:
            handled = sign_decoder_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("sign_decoder_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if wallet_radar_tg is not None and wallet_radar_tg.handles(cmd):   # Dec 25 2026: /walletradar /delegates (False while mode is off = unknown command)
'''),
    ('''    if wallet_radar_tg is not None:   # Dec 25 2026: /walletradar pasted secrets are never stored verbatim
''',
     '''    if sign_decoder_tg is not None:   # Dec 25 2026: /signdecoder pasted secrets are never stored verbatim
        try:
            _sd = sign_decoder_tg.redact_for_log(text)
            if _sd is not None:
                text = _sd
        except Exception as e:
            sys.stderr.write("sign_decoder log redaction failed: %s\\n" % type(e).__name__)
    if wallet_radar_tg is not None:   # Dec 25 2026: /walletradar pasted secrets are never stored verbatim
'''),
    ('''        if wallet_radar_tg is not None and str(_cb.get("data") or "").startswith("walletradar:"):   # Dec 25 2026: /tools menu -> Wallet Radar how-to
''',
     '''        if sign_decoder_tg is not None and str(_cb.get("data") or "").startswith("signdecoder:"):   # Dec 25 2026: /tools menu -> Sign Decoder how-to
            try:
                sign_decoder_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("sign_decoder_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if wallet_radar_tg is not None and str(_cb.get("data") or "").startswith("walletradar:"):   # Dec 25 2026: /tools menu -> Wallet Radar how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "signdecoder_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def signdecoder_on():
    """Show the Sign Decoder entry only while sign_decoder.mode is public (read live from config.json)."""
    try:
        import sign_decoder_tg
        return sign_decoder_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if walletradar_on():
        import wallet_radar_tg
        rows.append([dict(wallet_radar_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if walletradar_on():
        import wallet_radar_tg
        rows.append([dict(wallet_radar_tg.MENU_BUTTON)])
    if signdecoder_on():
        import sign_decoder_tg
        rows.append([dict(sign_decoder_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "sign_decoder" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20, "simulate": True,
               "_note": "Sign Decoder (/signdecoder, alias /decode, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. simulate = read-only simulateTransaction for pasted raw transactions (never signs or sends). Edit live, no restart. See sign_decoder_tg.py. /presign stays the older Phase 11B decoder."}
    add = json.dumps({"sign_decoder": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
