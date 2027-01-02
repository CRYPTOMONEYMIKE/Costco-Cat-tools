#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for From-the-Peak Check (refuses if already patched).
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
if "from_peak_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import what_address_tg  # Dec 26 2026: /whataddress /addresstype What Is This Address? (config "what_address" mode); a failure here must never stop the bot''',
     '''try:
    import from_peak_tg  # Dec 26 2026: /frompeak /peakcheck From-the-Peak Check (config "from_peak" mode); a failure here must never stop the bot
except Exception:
    from_peak_tg = None
try:
    import what_address_tg  # Dec 26 2026: /whataddress /addresstype What Is This Address? (config "what_address" mode); a failure here must never stop the bot'''),
    ('''    # /whataddress and /addresstype (What Is This Address?, Dec 26 2026): members paste an address, .sol name or link
''',
     '''    # /frompeak and /peakcheck (From-the-Peak Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if FROM_PEAK_CMD_RE.match(text.strip()):
        return None, None
    # /whataddress and /addresstype (What Is This Address?, Dec 26 2026): members paste an address, .sol name or link
'''),
    ('''WHAT_ADDRESS_CMD_RE = re.compile(r"(?i)^/(?:whataddress|addresstype)(?:@\\w+)?(?:\\s|$)")
''',
     '''WHAT_ADDRESS_CMD_RE = re.compile(r"(?i)^/(?:whataddress|addresstype)(?:@\\w+)?(?:\\s|$)")
FROM_PEAK_CMD_RE = re.compile(r"(?i)^/(?:frompeak|peakcheck)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if what_address_tg is not None and what_address_tg.handles(cmd):   # Dec 26 2026: /whataddress /addresstype (False while mode is off = unknown command)
''',
     '''    if from_peak_tg is not None and from_peak_tg.handles(cmd):   # Dec 26 2026: /frompeak /peakcheck (False while mode is off = unknown command)
        try:
            handled = from_peak_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("from_peak_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if what_address_tg is not None and what_address_tg.handles(cmd):   # Dec 26 2026: /whataddress /addresstype (False while mode is off = unknown command)
'''),
    ('''    if what_address_tg is not None:   # Dec 26 2026: /whataddress pasted secrets are never stored verbatim
''',
     '''    if from_peak_tg is not None:   # Dec 26 2026: /frompeak pasted secrets are never stored verbatim
        try:
            _fp = from_peak_tg.redact_for_log(text)
            if _fp is not None:
                text = _fp
        except Exception as e:
            sys.stderr.write("from_peak log redaction failed: %s\\n" % type(e).__name__)
    if what_address_tg is not None:   # Dec 26 2026: /whataddress pasted secrets are never stored verbatim
'''),
    ('''        if what_address_tg is not None and str(_cb.get("data") or "").startswith("whataddress:"):   # Dec 26 2026: /tools menu button -> What Is This Address?
''',
     '''        if from_peak_tg is not None and str(_cb.get("data") or "").startswith("frompeak:"):   # Dec 26 2026: /tools menu button -> From-the-Peak Check
            try:
                from_peak_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("from_peak_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if what_address_tg is not None and str(_cb.get("data") or "").startswith("whataddress:"):   # Dec 26 2026: /tools menu button -> What Is This Address?
'''),
])

menu = TG + "/free_tools_menu.py"
if "frompeak_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def whataddress_on():
''',
     '''def frompeak_on():
    """Show the From-the-Peak Check entry only while from_peak.mode is public (read live from config.json)."""
    try:
        import from_peak_tg
        return from_peak_tg.is_on()
    except Exception:
        return False


def whataddress_on():
'''),
    ('''    if whataddress_on():
        import what_address_tg
        rows.append([dict(what_address_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if whataddress_on():
        import what_address_tg
        rows.append([dict(what_address_tg.MENU_BUTTON)])
    if frompeak_on():
        import from_peak_tg
        rows.append([dict(from_peak_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "from_peak" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "From-the-Peak Check (/frompeak, alias /peakcheck, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address, $TICKER or DexScreener / Solscan / Pump.fun link, finds the coin's peak price (GeckoTerminal USD candles, single-candle spikes >5x both neighbours ignored), when it happened, how far down the price is now, and whether it still trades. Verdict: NEAR ITS PEAK (within 30%) / WELL BELOW ITS PEAK (30-80% down) / COLLAPSED FROM ITS PEAK (more than 80% down; adds 'trading is almost dead' when 24h volume, last trade or liquidity is tiny) / TOO NEW / COULD NOT CHECK. Demos: demo near-peak | demo below | demo collapsed | demo dead | demo spike-ignored | demo too-new. Information only, NFA. Edit live, no restart. See from_peak_tg.py."}
    add = json.dumps({"from_peak": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
