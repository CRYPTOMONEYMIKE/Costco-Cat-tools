#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Pool Cash Check (refuses if already patched).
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
if "pool_cash_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import holder_breadth_tg  # Dec 26 2026: /holderbreadth /dustholders Holder Breadth Check (config "holder_breadth" mode); a failure here must never stop the bot''',
     '''try:
    import pool_cash_tg  # Dec 26 2026: /poolcash /cashinside Pool Cash Check (config "pool_cash" mode); a failure here must never stop the bot
except Exception:
    pool_cash_tg = None
try:
    import holder_breadth_tg  # Dec 26 2026: /holderbreadth /dustholders Holder Breadth Check (config "holder_breadth" mode); a failure here must never stop the bot'''),
    ('''    # /holderbreadth and /dustholders (Holder Breadth Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
''',
     '''    # /poolcash and /cashinside (Pool Cash Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if POOL_CASH_CMD_RE.match(text.strip()):
        return None, None
    # /holderbreadth and /dustholders (Holder Breadth Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
'''),
    ('''HOLDER_BREADTH_CMD_RE = re.compile(r"(?i)^/(?:holderbreadth|dustholders)(?:@\\w+)?(?:\\s|$)")
''',
     '''HOLDER_BREADTH_CMD_RE = re.compile(r"(?i)^/(?:holderbreadth|dustholders)(?:@\\w+)?(?:\\s|$)")
POOL_CASH_CMD_RE = re.compile(r"(?i)^/(?:poolcash|cashinside)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if holder_breadth_tg is not None and holder_breadth_tg.handles(cmd):   # Dec 26 2026: /holderbreadth /dustholders (False while mode is off = unknown command)
''',
     '''    if pool_cash_tg is not None and pool_cash_tg.handles(cmd):   # Dec 26 2026: /poolcash /cashinside (False while mode is off = unknown command)
        try:
            handled = pool_cash_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("pool_cash_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if holder_breadth_tg is not None and holder_breadth_tg.handles(cmd):   # Dec 26 2026: /holderbreadth /dustholders (False while mode is off = unknown command)
'''),
    ('''    if holder_breadth_tg is not None:   # Dec 26 2026: /holderbreadth pasted secrets are never stored verbatim
''',
     '''    if pool_cash_tg is not None:   # Dec 26 2026: /poolcash pasted secrets are never stored verbatim
        try:
            _pc = pool_cash_tg.redact_for_log(text)
            if _pc is not None:
                text = _pc
        except Exception as e:
            sys.stderr.write("pool_cash log redaction failed: %s\\n" % type(e).__name__)
    if holder_breadth_tg is not None:   # Dec 26 2026: /holderbreadth pasted secrets are never stored verbatim
'''),
    ('''        if holder_breadth_tg is not None and str(_cb.get("data") or "").startswith("holderbreadth:"):   # Dec 26 2026: /tools menu button -> Holder Breadth Check
''',
     '''        if pool_cash_tg is not None and str(_cb.get("data") or "").startswith("poolcash:"):   # Dec 26 2026: /tools menu button -> Pool Cash Check
            try:
                pool_cash_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("pool_cash_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if holder_breadth_tg is not None and str(_cb.get("data") or "").startswith("holderbreadth:"):   # Dec 26 2026: /tools menu button -> Holder Breadth Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "poolcash_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def holderbreadth_on():
''',
     '''def poolcash_on():
    """Show the Pool Cash Check entry only while pool_cash.mode is public (read live from config.json)."""
    try:
        import pool_cash_tg
        return pool_cash_tg.is_on()
    except Exception:
        return False


def holderbreadth_on():
'''),
    ('''    if holderbreadth_on():
        import holder_breadth_tg
        rows.append([dict(holder_breadth_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if holderbreadth_on():
        import holder_breadth_tg
        rows.append([dict(holder_breadth_tg.MENU_BUTTON)])
    if poolcash_on():
        import pool_cash_tg
        rows.append([dict(pool_cash_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "pool_cash" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Pool Cash Check (/poolcash, alias /cashinside, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address, $TICKER or DexScreener / Solscan / Pump.fun / Birdeye link, finds the main pool, reads its on-chain vaults (pool-owned token accounts, or RugCheck vaults for Raydium AMM v4 / CPMM) and reports the real cash side (SOL, USDC or other paired token) versus the liquidity number shown by DexScreener, RugCheck and Jupiter. Verdict: REAL CASH IN THE POOL / THIN CASH / LIQUIDITY NUMBERS DON'T MATCH / ALMOST NO CASH / STILL ON THE BONDING CURVE / COULD NOT CHECK. Demos: demo healthy | demo thin | demo drained | demo site-mismatch | demo curve | demo quote-other. Information only, NFA. Edit live, no restart. See pool_cash_tg.py."}
    add = json.dumps({"pool_cash": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
