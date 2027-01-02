#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Sell Pressure Check (refuses if already patched).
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
if "sell_pressure_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import grad_check_tg  # Dec 25 2026: /gradcheck /aftergrad Graduation Health Check (config "grad_check" mode); a failure here must never stop the bot''',
     '''try:
    import sell_pressure_tg  # Dec 26 2026: /sellpressure /bigsells Sell Pressure Check (config "sell_pressure" mode); a failure here must never stop the bot
except Exception:
    sell_pressure_tg = None
try:
    import grad_check_tg  # Dec 25 2026: /gradcheck /aftergrad Graduation Health Check (config "grad_check" mode); a failure here must never stop the bot'''),
    ('''    # /gradcheck and /aftergrad (Graduation Health Check, Dec 25 2026): members paste a token mint, pool address or link
''',
     '''    # /sellpressure and /bigsells (Sell Pressure Check, Dec 26 2026): members paste a token mint, pool address or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if SELL_PRESSURE_CMD_RE.match(text.strip()):
        return None, None
    # /gradcheck and /aftergrad (Graduation Health Check, Dec 25 2026): members paste a token mint, pool address or link
'''),
    ('''GRAD_CHECK_CMD_RE = re.compile(r"(?i)^/(?:gradcheck|aftergrad)(?:@\\w+)?(?:\\s|$)")
''',
     '''GRAD_CHECK_CMD_RE = re.compile(r"(?i)^/(?:gradcheck|aftergrad)(?:@\\w+)?(?:\\s|$)")
SELL_PRESSURE_CMD_RE = re.compile(r"(?i)^/(?:sellpressure|bigsells)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if grad_check_tg is not None and grad_check_tg.handles(cmd):   # Dec 25 2026: /gradcheck /aftergrad (False while mode is off = unknown command)
''',
     '''    if sell_pressure_tg is not None and sell_pressure_tg.handles(cmd):   # Dec 26 2026: /sellpressure /bigsells (False while mode is off = unknown command)
        try:
            handled = sell_pressure_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("sell_pressure_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if grad_check_tg is not None and grad_check_tg.handles(cmd):   # Dec 25 2026: /gradcheck /aftergrad (False while mode is off = unknown command)
'''),
    ('''    if grad_check_tg is not None:   # Dec 25 2026: /gradcheck pasted secrets are never stored verbatim
''',
     '''    if sell_pressure_tg is not None:   # Dec 26 2026: /sellpressure pasted secrets are never stored verbatim
        try:
            _sp = sell_pressure_tg.redact_for_log(text)
            if _sp is not None:
                text = _sp
        except Exception as e:
            sys.stderr.write("sell_pressure log redaction failed: %s\\n" % type(e).__name__)
    if grad_check_tg is not None:   # Dec 25 2026: /gradcheck pasted secrets are never stored verbatim
'''),
    ('''        if grad_check_tg is not None and str(_cb.get("data") or "").startswith("gradcheck:"):   # Dec 25 2026: /tools menu button -> Graduation Health Check
''',
     '''        if sell_pressure_tg is not None and str(_cb.get("data") or "").startswith("sellpressure:"):   # Dec 26 2026: /tools menu button -> Sell Pressure Check
            try:
                sell_pressure_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("sell_pressure_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if grad_check_tg is not None and str(_cb.get("data") or "").startswith("gradcheck:"):   # Dec 25 2026: /tools menu button -> Graduation Health Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "sellpressure_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def gradcheck_on():
''',
     '''def sellpressure_on():
    """Show the Sell Pressure Check entry only while sell_pressure.mode is public (read live from config.json)."""
    try:
        import sell_pressure_tg
        return sell_pressure_tg.is_on()
    except Exception:
        return False


def gradcheck_on():
'''),
    ('''    if gradcheck_on():
        import grad_check_tg
        rows.append([dict(grad_check_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if gradcheck_on():
        import grad_check_tg
        rows.append([dict(grad_check_tg.MENU_BUTTON)])
    if sellpressure_on():
        import sell_pressure_tg
        rows.append([dict(sell_pressure_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "sell_pressure" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Sell Pressure Check (/sellpressure, alias /bigsells, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address or DexScreener / Solscan / Pump.fun / Birdeye link, reads the most recent trades of the coin's main pool (GeckoTerminal, up to 300) and shows buys vs sells over the last 15 minutes, the last hour and the whole trade window, the biggest sells, and whether the dev, current top holders (pools excluded) or one wallet selling over and over are dumping. Bots / market makers are labelled and not counted as holders dumping; trades split across pools are grouped by transaction; Jupiter 1h buy vs sell volume is a cross-check. Verdict: BUYERS IN CHARGE / SELLING PICKING UP / BIG WALLETS DUMPING / TOO FEW TRADES / COULD NOT CHECK. Demos: demo buyers | demo mixed | demo dev-dump | demo thin. Information only, NFA. Edit live, no restart. See sell_pressure_tg.py."}
    add = json.dumps({"sell_pressure": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
