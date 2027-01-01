#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Real Pool / Side-Pool Check (refuses if already patched).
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
if "pair_check_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import sell_pressure_tg  # Dec 26 2026: /sellpressure /bigsells Sell Pressure Check (config "sell_pressure" mode); a failure here must never stop the bot''',
     '''try:
    import pair_check_tg  # Dec 26 2026: /paircheck /sidepools Real Pool / Side-Pool Check (config "pair_check" mode); a failure here must never stop the bot
except Exception:
    pair_check_tg = None
try:
    import sell_pressure_tg  # Dec 26 2026: /sellpressure /bigsells Sell Pressure Check (config "sell_pressure" mode); a failure here must never stop the bot'''),
    ('''    # /sellpressure and /bigsells (Sell Pressure Check, Dec 26 2026): members paste a token mint, pool address or link
''',
     '''    # /paircheck and /sidepools (Real Pool / Side-Pool Check, Dec 26 2026): members paste a token mint, pool address or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if PAIR_CHECK_CMD_RE.match(text.strip()):
        return None, None
    # /sellpressure and /bigsells (Sell Pressure Check, Dec 26 2026): members paste a token mint, pool address or link
'''),
    ('''SELL_PRESSURE_CMD_RE = re.compile(r"(?i)^/(?:sellpressure|bigsells)(?:@\\w+)?(?:\\s|$)")
''',
     '''SELL_PRESSURE_CMD_RE = re.compile(r"(?i)^/(?:sellpressure|bigsells)(?:@\\w+)?(?:\\s|$)")
PAIR_CHECK_CMD_RE = re.compile(r"(?i)^/(?:paircheck|sidepools)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if sell_pressure_tg is not None and sell_pressure_tg.handles(cmd):   # Dec 26 2026: /sellpressure /bigsells (False while mode is off = unknown command)
''',
     '''    if pair_check_tg is not None and pair_check_tg.handles(cmd):   # Dec 26 2026: /paircheck /sidepools (False while mode is off = unknown command)
        try:
            handled = pair_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("pair_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if sell_pressure_tg is not None and sell_pressure_tg.handles(cmd):   # Dec 26 2026: /sellpressure /bigsells (False while mode is off = unknown command)
'''),
    ('''    if sell_pressure_tg is not None:   # Dec 26 2026: /sellpressure pasted secrets are never stored verbatim
''',
     '''    if pair_check_tg is not None:   # Dec 26 2026: /paircheck pasted secrets are never stored verbatim
        try:
            _pc = pair_check_tg.redact_for_log(text)
            if _pc is not None:
                text = _pc
        except Exception as e:
            sys.stderr.write("pair_check log redaction failed: %s\\n" % type(e).__name__)
    if sell_pressure_tg is not None:   # Dec 26 2026: /sellpressure pasted secrets are never stored verbatim
'''),
    ('''        if sell_pressure_tg is not None and str(_cb.get("data") or "").startswith("sellpressure:"):   # Dec 26 2026: /tools menu button -> Sell Pressure Check
''',
     '''        if pair_check_tg is not None and str(_cb.get("data") or "").startswith("paircheck:"):   # Dec 26 2026: /tools menu button -> Real Pool / Side-Pool Check
            try:
                pair_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("pair_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if sell_pressure_tg is not None and str(_cb.get("data") or "").startswith("sellpressure:"):   # Dec 26 2026: /tools menu button -> Sell Pressure Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "paircheck_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def sellpressure_on():
''',
     '''def paircheck_on():
    """Show the Real Pool / Side-Pool Check entry only while pair_check.mode is public (read live from config.json)."""
    try:
        import pair_check_tg
        return pair_check_tg.is_on()
    except Exception:
        return False


def sellpressure_on():
'''),
    ('''    if sellpressure_on():
        import sell_pressure_tg
        rows.append([dict(sell_pressure_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if sellpressure_on():
        import sell_pressure_tg
        rows.append([dict(sell_pressure_tg.MENU_BUTTON)])
    if paircheck_on():
        import pair_check_tg
        rows.append([dict(pair_check_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "pair_check" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Real Pool / Side-Pool Check (/paircheck, alias /sidepools, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address or DexScreener / Solscan / Pump.fun / Birdeye link, lists the pools, names the real main pool, and warns when a pasted pool is a side pool or a pool where this coin is only the quote token. Verdict: ONE CLEAR MAIN POOL / SEVERAL POOLS / LINK POINTS AT A SIDE OR QUOTE POOL / PRICES DIFFER A LOT BETWEEN POOLS / COULD NOT CHECK. Demos: demo single | demo multi | demo quote-side | demo pair-link-sidepool. Information only, NFA. Edit live, no restart. See pair_check_tg.py."}
    add = json.dumps({"pair_check": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
