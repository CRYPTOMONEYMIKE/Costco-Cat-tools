#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Big Buyers Check (refuses if already patched).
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
if "big_buyers_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import coin_age_tg  # Dec 26 2026: /coinage /howold Coin Age Check (config "coin_age" mode); a failure here must never stop the bot''',
     '''try:
    import big_buyers_tg  # Dec 26 2026: /bigbuyers /buyercheck Big Buyers Check (config "big_buyers" mode); a failure here must never stop the bot
except Exception:
    big_buyers_tg = None
try:
    import coin_age_tg  # Dec 26 2026: /coinage /howold Coin Age Check (config "coin_age" mode); a failure here must never stop the bot'''),
    ('''    # /coinage and /howold (Coin Age Check, Dec 26 2026): members paste a token mint, pool address,
''',
     '''    # /bigbuyers and /buyercheck (Big Buyers Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if BIG_BUYERS_CMD_RE.match(text.strip()):
        return None, None
    # /coinage and /howold (Coin Age Check, Dec 26 2026): members paste a token mint, pool address,
'''),
    ('''COIN_AGE_CMD_RE = re.compile(r"(?i)^/(?:coinage|howold)(?:@\\w+)?(?:\\s|$)")
''',
     '''COIN_AGE_CMD_RE = re.compile(r"(?i)^/(?:coinage|howold)(?:@\\w+)?(?:\\s|$)")
BIG_BUYERS_CMD_RE = re.compile(r"(?i)^/(?:bigbuyers|buyercheck)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if coin_age_tg is not None and coin_age_tg.handles(cmd):   # Dec 26 2026: /coinage /howold (False while mode is off = unknown command)
''',
     '''    if big_buyers_tg is not None and big_buyers_tg.handles(cmd):   # Dec 26 2026: /bigbuyers /buyercheck (False while mode is off = unknown command)
        try:
            handled = big_buyers_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("big_buyers_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if coin_age_tg is not None and coin_age_tg.handles(cmd):   # Dec 26 2026: /coinage /howold (False while mode is off = unknown command)
'''),
    ('''    if coin_age_tg is not None:   # Dec 26 2026: /coinage pasted secrets are never stored verbatim
''',
     '''    if big_buyers_tg is not None:   # Dec 26 2026: /bigbuyers pasted secrets are never stored verbatim
        try:
            _bb = big_buyers_tg.redact_for_log(text)
            if _bb is not None:
                text = _bb
        except Exception as e:
            sys.stderr.write("big_buyers log redaction failed: %s\\n" % type(e).__name__)
    if coin_age_tg is not None:   # Dec 26 2026: /coinage pasted secrets are never stored verbatim
'''),
    ('''        if coin_age_tg is not None and str(_cb.get("data") or "").startswith("coinage:"):   # Dec 26 2026: /tools menu button -> Coin Age Check
''',
     '''        if big_buyers_tg is not None and str(_cb.get("data") or "").startswith("bigbuyers:"):   # Dec 26 2026: /tools menu button -> Big Buyers Check
            try:
                big_buyers_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("big_buyers_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if coin_age_tg is not None and str(_cb.get("data") or "").startswith("coinage:"):   # Dec 26 2026: /tools menu button -> Coin Age Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "bigbuyers_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def coinage_on():
''',
     '''def bigbuyers_on():
    """Show the Big Buyers Check entry only while big_buyers.mode is public (read live from config.json)."""
    try:
        import big_buyers_tg
        return big_buyers_tg.is_on()
    except Exception:
        return False


def coinage_on():
'''),
    ('''    if coinage_on():
        import coin_age_tg
        rows.append([dict(coin_age_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if coinage_on():
        import coin_age_tg
        rows.append([dict(coin_age_tg.MENU_BUTTON)])
    if bigbuyers_on():
        import big_buyers_tg
        rows.append([dict(big_buyers_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "big_buyers" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Big Buyers Check (/bigbuyers, alias /buyercheck, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address, $TICKER or DexScreener / Solscan / Pump.fun / Birdeye link, reads the main pool's last trades (GeckoTerminal, up to 300; pools and program accounts left out) and works out per buying wallet buy USD and buy count. Reports how many different wallets made the buys, buys per buying wallet, and the top buyer and top 3 buyer share of buy money; cross-checked with GeckoTerminal pool transactions h1 / h6 (buys vs buyers) and Jupiter stats1h. If the trade list is missing, the GeckoTerminal buys-per-buyer ratio is used. Verdict: MANY DIFFERENT BUYERS / SOME BUYING IS CONCENTRATED / A FEW WALLETS ARE DOING MOST OF THE BUYING / TOO FEW TRADES / COULD NOT CHECK. Demos: demo many | demo some | demo few | demo thin. Information only, NFA. Edit live, no restart. See big_buyers_tg.py."}
    add = json.dumps({"big_buyers": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
