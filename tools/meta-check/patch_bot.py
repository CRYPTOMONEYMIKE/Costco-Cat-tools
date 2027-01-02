#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Name & Logo Change Check (refuses if already patched).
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
if "meta_check_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import dev_cashout_tg  # Dec 26 2026: /devcashout /devcash Dev Cash-Out Trace (config "dev_cashout" mode); a failure here must never stop the bot''',
     '''try:
    import meta_check_tg  # Dec 26 2026: /metacheck /namechange Name & Logo Change Check (config "meta_check" mode); a failure here must never stop the bot
except Exception:
    meta_check_tg = None
try:
    import dev_cashout_tg  # Dec 26 2026: /devcashout /devcash Dev Cash-Out Trace (config "dev_cashout" mode); a failure here must never stop the bot'''),
    ('''    # /devcashout and /devcash (Dev Cash-Out Trace, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
''',
     '''    # /metacheck and /namechange (Name & Logo Change Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if META_CHECK_CMD_RE.match(text.strip()):
        return None, None
    # /devcashout and /devcash (Dev Cash-Out Trace, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
'''),
    ('''DEV_CASHOUT_CMD_RE = re.compile(r"(?i)^/(?:devcashout|devcash)(?:@\\w+)?(?:\\s|$)")
''',
     '''DEV_CASHOUT_CMD_RE = re.compile(r"(?i)^/(?:devcashout|devcash)(?:@\\w+)?(?:\\s|$)")
META_CHECK_CMD_RE = re.compile(r"(?i)^/(?:metacheck|namechange)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if dev_cashout_tg is not None and dev_cashout_tg.handles(cmd):   # Dec 26 2026: /devcashout /devcash (False while mode is off = unknown command)
''',
     '''    if meta_check_tg is not None and meta_check_tg.handles(cmd):   # Dec 26 2026: /metacheck /namechange (False while mode is off = unknown command)
        try:
            handled = meta_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("meta_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if dev_cashout_tg is not None and dev_cashout_tg.handles(cmd):   # Dec 26 2026: /devcashout /devcash (False while mode is off = unknown command)
'''),
    ('''    if dev_cashout_tg is not None:   # Dec 26 2026: /devcashout pasted secrets are never stored verbatim
''',
     '''    if meta_check_tg is not None:   # Dec 26 2026: /metacheck pasted secrets are never stored verbatim
        try:
            _mc = meta_check_tg.redact_for_log(text)
            if _mc is not None:
                text = _mc
        except Exception as e:
            sys.stderr.write("meta_check log redaction failed: %s\\n" % type(e).__name__)
    if dev_cashout_tg is not None:   # Dec 26 2026: /devcashout pasted secrets are never stored verbatim
'''),
    ('''        if dev_cashout_tg is not None and str(_cb.get("data") or "").startswith("devcashout:"):   # Dec 26 2026: /tools menu button -> Dev Cash-Out Trace
''',
     '''        if meta_check_tg is not None and str(_cb.get("data") or "").startswith("metacheck:"):   # Dec 26 2026: /tools menu button -> Name & Logo Change Check
            try:
                meta_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("meta_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if dev_cashout_tg is not None and str(_cb.get("data") or "").startswith("devcashout:"):   # Dec 26 2026: /tools menu button -> Dev Cash-Out Trace
'''),
])

menu = TG + "/free_tools_menu.py"
if "metacheck_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def devcashout_on():
''',
     '''def metacheck_on():
    """Show the Name & Logo Change Check entry only while meta_check.mode is public (read live from config.json)."""
    try:
        import meta_check_tg
        return meta_check_tg.is_on()
    except Exception:
        return False


def devcashout_on():
'''),
    ('''    if devcashout_on():
        import dev_cashout_tg
        rows.append([dict(dev_cashout_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if devcashout_on():
        import dev_cashout_tg
        rows.append([dict(dev_cashout_tg.MENU_BUTTON)])
    if metacheck_on():
        import meta_check_tg
        rows.append([dict(meta_check_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "meta_check" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Name & Logo Change Check (/metacheck, alias /namechange, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address, $TICKER or DexScreener / Solscan / Pump.fun / Birdeye link, checks whether anyone can still change the coin's name, logo or links (Metaplex update authority + is_mutable, Token-2022 metadata update authority + metadata pointer authority), who controls it (creator or another wallet), whether the metadata was changed recently, and whether listed links are on the local /link scam-site list. Verdict: NAME & LOGO LOCKED / ON-CHAIN NAME LOCKED, BUT THE FILE CAN CHANGE / CAN STILL BE CHANGED / CHANGED RECENTLY / CHANGED AFTER LAUNCH / LINKS LOOK RISKY / NO METADATA FOUND / COULD NOT CHECK. Demos: demo immutable | demo mutable-dev | demo mutable-other | demo token2022-null | demo changed. Information only, NFA. Edit live, no restart. See meta_check_tg.py."}
    add = json.dumps({"meta_check": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
