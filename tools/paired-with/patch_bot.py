#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Paired-With Check (refuses if already patched).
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
if "paired_with_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import handed_out_tg  # Dec 26 2026: /handedout /devside Handed-Out Supply Check (config "handed_out" mode); a failure here must never stop the bot''',
     '''try:
    import paired_with_tg  # Dec 26 2026: /pairedwith /quotepair Paired-With Check (config "paired_with" mode); a failure here must never stop the bot
except Exception:
    paired_with_tg = None
try:
    import handed_out_tg  # Dec 26 2026: /handedout /devside Handed-Out Supply Check (config "handed_out" mode); a failure here must never stop the bot'''),
    ('''    # /handedout and /devside (Handed-Out Supply Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
''',
     '''    # /pairedwith and /quotepair (Paired-With Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if PAIRED_WITH_CMD_RE.match(text.strip()):
        return None, None
    # /handedout and /devside (Handed-Out Supply Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
'''),
    ('''HANDED_OUT_CMD_RE = re.compile(r"(?i)^/(?:handedout|devside)(?:@\\w+)?(?:\\s|$)")
''',
     '''HANDED_OUT_CMD_RE = re.compile(r"(?i)^/(?:handedout|devside)(?:@\\w+)?(?:\\s|$)")
PAIRED_WITH_CMD_RE = re.compile(r"(?i)^/(?:pairedwith|quotepair)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if handed_out_tg is not None and handed_out_tg.handles(cmd):   # Dec 26 2026: /handedout /devside (False while mode is off = unknown command)
''',
     '''    if paired_with_tg is not None and paired_with_tg.handles(cmd):   # Dec 26 2026: /pairedwith /quotepair (False while mode is off = unknown command)
        try:
            handled = paired_with_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("paired_with_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if handed_out_tg is not None and handed_out_tg.handles(cmd):   # Dec 26 2026: /handedout /devside (False while mode is off = unknown command)
'''),
    ('''    if handed_out_tg is not None:   # Dec 26 2026: /handedout pasted secrets are never stored verbatim
''',
     '''    if paired_with_tg is not None:   # Dec 26 2026: /pairedwith pasted secrets are never stored verbatim
        try:
            _pw = paired_with_tg.redact_for_log(text)
            if _pw is not None:
                text = _pw
        except Exception as e:
            sys.stderr.write("paired_with log redaction failed: %s\\n" % type(e).__name__)
    if handed_out_tg is not None:   # Dec 26 2026: /handedout pasted secrets are never stored verbatim
'''),
    ('''        if handed_out_tg is not None and str(_cb.get("data") or "").startswith("handedout:"):   # Dec 26 2026: /tools menu button -> Handed-Out Supply Check
''',
     '''        if paired_with_tg is not None and str(_cb.get("data") or "").startswith("pairedwith:"):   # Dec 26 2026: /tools menu button -> Paired-With Check
            try:
                paired_with_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("paired_with_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if handed_out_tg is not None and str(_cb.get("data") or "").startswith("handedout:"):   # Dec 26 2026: /tools menu button -> Handed-Out Supply Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "pairedwith_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def handedout_on():
''',
     '''def pairedwith_on():
    """Show the Paired-With Check entry only while paired_with.mode is public (read live from config.json)."""
    try:
        import paired_with_tg
        return paired_with_tg.is_on()
    except Exception:
        return False


def handedout_on():
'''),
    ('''    if handedout_on():
        import handed_out_tg
        rows.append([dict(handed_out_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if handedout_on():
        import handed_out_tg
        rows.append([dict(handed_out_tg.MENU_BUTTON)])
    if pairedwith_on():
        import paired_with_tg
        rows.append([dict(paired_with_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "paired_with" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Paired-With Check (/pairedwith, alias /quotepair, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address, $TICKER or DexScreener / Solscan / Pump.fun / Birdeye link, finds the pools where this coin is the main token, shows which token the main pool is paired with (SOL, USDC or something else), checks that paired token (Jupiter verified tags, liquidity, holders, RugCheck), shows the liquidity share, shows what a Jupiter test sell pays first, and lists side pools paired with other tokens above 10% of liquidity. Verdict: PAIRED WITH SOL / USDC / PAIRED WITH ANOTHER TOKEN / PAIRED WITH A RISKY TOKEN / COULD NOT CHECK. Demos: demo sol | demo usdc | demo major-quote | demo risky-quote | demo mixed. Information only, NFA. Edit live, no restart. See paired_with_tg.py."}
    add = json.dumps({"paired_with": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
