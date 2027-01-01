#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Handed-Out Supply Check (refuses if already patched).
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
if "handed_out_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import holder_breadth_tg  # Dec 26 2026: /holderbreadth /dustholders Holder Breadth Check (config "holder_breadth" mode); a failure here must never stop the bot''',
     '''try:
    import handed_out_tg  # Dec 26 2026: /handedout /devside Handed-Out Supply Check (config "handed_out" mode); a failure here must never stop the bot
except Exception:
    handed_out_tg = None
try:
    import holder_breadth_tg  # Dec 26 2026: /holderbreadth /dustholders Holder Breadth Check (config "holder_breadth" mode); a failure here must never stop the bot'''),
    ('''    # /holderbreadth and /dustholders (Holder Breadth Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
''',
     '''    # /handedout and /devside (Handed-Out Supply Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if HANDED_OUT_CMD_RE.match(text.strip()):
        return None, None
    # /holderbreadth and /dustholders (Holder Breadth Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
'''),
    ('''HOLDER_BREADTH_CMD_RE = re.compile(r"(?i)^/(?:holderbreadth|dustholders)(?:@\\w+)?(?:\\s|$)")
''',
     '''HOLDER_BREADTH_CMD_RE = re.compile(r"(?i)^/(?:holderbreadth|dustholders)(?:@\\w+)?(?:\\s|$)")
HANDED_OUT_CMD_RE = re.compile(r"(?i)^/(?:handedout|devside)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if holder_breadth_tg is not None and holder_breadth_tg.handles(cmd):   # Dec 26 2026: /holderbreadth /dustholders (False while mode is off = unknown command)
''',
     '''    if handed_out_tg is not None and handed_out_tg.handles(cmd):   # Dec 26 2026: /handedout /devside (False while mode is off = unknown command)
        try:
            handled = handed_out_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("handed_out_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if holder_breadth_tg is not None and holder_breadth_tg.handles(cmd):   # Dec 26 2026: /holderbreadth /dustholders (False while mode is off = unknown command)
'''),
    ('''    if holder_breadth_tg is not None:   # Dec 26 2026: /holderbreadth pasted secrets are never stored verbatim
''',
     '''    if handed_out_tg is not None:   # Dec 26 2026: /handedout pasted secrets are never stored verbatim
        try:
            _ho = handed_out_tg.redact_for_log(text)
            if _ho is not None:
                text = _ho
        except Exception as e:
            sys.stderr.write("handed_out log redaction failed: %s\\n" % type(e).__name__)
    if holder_breadth_tg is not None:   # Dec 26 2026: /holderbreadth pasted secrets are never stored verbatim
'''),
    ('''        if holder_breadth_tg is not None and str(_cb.get("data") or "").startswith("holderbreadth:"):   # Dec 26 2026: /tools menu button -> Holder Breadth Check
''',
     '''        if handed_out_tg is not None and str(_cb.get("data") or "").startswith("handedout:"):   # Dec 26 2026: /tools menu button -> Handed-Out Supply Check
            try:
                handed_out_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("handed_out_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if holder_breadth_tg is not None and str(_cb.get("data") or "").startswith("holderbreadth:"):   # Dec 26 2026: /tools menu button -> Holder Breadth Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "handedout_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def holderbreadth_on():
''',
     '''def handedout_on():
    """Show the Handed-Out Supply Check entry only while handed_out.mode is public (read live from config.json)."""
    try:
        import handed_out_tg
        return handed_out_tg.is_on()
    except Exception:
        return False


def holderbreadth_on():
'''),
    ('''    if holderbreadth_on():
        import holder_breadth_tg
        rows.append([dict(holder_breadth_tg.MENU_BUTTON)])
    if poolcash_on():
        import pool_cash_tg
        rows.append([dict(pool_cash_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if holderbreadth_on():
        import holder_breadth_tg
        rows.append([dict(holder_breadth_tg.MENU_BUTTON)])
    if poolcash_on():
        import pool_cash_tg
        rows.append([dict(pool_cash_tg.MENU_BUTTON)])
    if handedout_on():
        import handed_out_tg
        rows.append([dict(handed_out_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "handed_out" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Handed-Out Supply Check (/handedout, alias /devside, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address, $TICKER or DexScreener / Solscan / Pump.fun / Birdeye link, checks how each big holder first got the coin (bought, or sent / handed out) and whether the sender was the creator, the creator fee-sharing account, or a wallet the creator funded. Pools, vaults, lockers, burns and program-owned accounts are left out; exchange wallets are labelled and not counted. Verdict: BIG HOLDERS BOUGHT THEIR COINS / SOME COINS WERE HANDED OUT / CREATOR HANDED SUPPLY TO SIDE WALLETS / CREATOR UNKNOWN / COULD NOT CHECK. Demos: demo all-bought | demo some-handed | demo dev-side-bags | demo fee-account-sender | demo history-too-long. Information only, NFA. Edit live, no restart. See handed_out_tg.py."}
    add = json.dumps({"handed_out": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
