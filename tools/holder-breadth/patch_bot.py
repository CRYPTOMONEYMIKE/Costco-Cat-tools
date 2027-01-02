#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Holder Breadth Check (refuses if already patched).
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
if "holder_breadth_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import meta_check_tg  # Dec 26 2026: /metacheck /namechange Name & Logo Change Check (config "meta_check" mode); a failure here must never stop the bot''',
     '''try:
    import holder_breadth_tg  # Dec 26 2026: /holderbreadth /dustholders Holder Breadth Check (config "holder_breadth" mode); a failure here must never stop the bot
except Exception:
    holder_breadth_tg = None
try:
    import meta_check_tg  # Dec 26 2026: /metacheck /namechange Name & Logo Change Check (config "meta_check" mode); a failure here must never stop the bot'''),
    ('''    # /metacheck and /namechange (Name & Logo Change Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
''',
     '''    # /holderbreadth and /dustholders (Holder Breadth Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if HOLDER_BREADTH_CMD_RE.match(text.strip()):
        return None, None
    # /metacheck and /namechange (Name & Logo Change Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
'''),
    ('''META_CHECK_CMD_RE = re.compile(r"(?i)^/(?:metacheck|namechange)(?:@\\w+)?(?:\\s|$)")
''',
     '''META_CHECK_CMD_RE = re.compile(r"(?i)^/(?:metacheck|namechange)(?:@\\w+)?(?:\\s|$)")
HOLDER_BREADTH_CMD_RE = re.compile(r"(?i)^/(?:holderbreadth|dustholders)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if meta_check_tg is not None and meta_check_tg.handles(cmd):   # Dec 26 2026: /metacheck /namechange (False while mode is off = unknown command)
''',
     '''    if holder_breadth_tg is not None and holder_breadth_tg.handles(cmd):   # Dec 26 2026: /holderbreadth /dustholders (False while mode is off = unknown command)
        try:
            handled = holder_breadth_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("holder_breadth_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if meta_check_tg is not None and meta_check_tg.handles(cmd):   # Dec 26 2026: /metacheck /namechange (False while mode is off = unknown command)
'''),
    ('''    if meta_check_tg is not None:   # Dec 26 2026: /metacheck pasted secrets are never stored verbatim
''',
     '''    if holder_breadth_tg is not None:   # Dec 26 2026: /holderbreadth pasted secrets are never stored verbatim
        try:
            _hb = holder_breadth_tg.redact_for_log(text)
            if _hb is not None:
                text = _hb
        except Exception as e:
            sys.stderr.write("holder_breadth log redaction failed: %s\\n" % type(e).__name__)
    if meta_check_tg is not None:   # Dec 26 2026: /metacheck pasted secrets are never stored verbatim
'''),
    ('''        if meta_check_tg is not None and str(_cb.get("data") or "").startswith("metacheck:"):   # Dec 26 2026: /tools menu button -> Name & Logo Change Check
''',
     '''        if holder_breadth_tg is not None and str(_cb.get("data") or "").startswith("holderbreadth:"):   # Dec 26 2026: /tools menu button -> Holder Breadth Check
            try:
                holder_breadth_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("holder_breadth_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if meta_check_tg is not None and str(_cb.get("data") or "").startswith("metacheck:"):   # Dec 26 2026: /tools menu button -> Name & Logo Change Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "holderbreadth_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def metacheck_on():
''',
     '''def holderbreadth_on():
    """Show the Holder Breadth Check entry only while holder_breadth.mode is public (read live from config.json)."""
    try:
        import holder_breadth_tg
        return holder_breadth_tg.is_on()
    except Exception:
        return False


def metacheck_on():
'''),
    ('''    if metacheck_on():
        import meta_check_tg
        rows.append([dict(meta_check_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if metacheck_on():
        import meta_check_tg
        rows.append([dict(meta_check_tg.MENU_BUTTON)])
    if holderbreadth_on():
        import holder_breadth_tg
        rows.append([dict(holder_breadth_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "holder_breadth" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Holder Breadth Check (/holderbreadth, alias /dustholders, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address, $TICKER or DexScreener / Solscan / Pump.fun / Birdeye link, compares the holder count (GeckoTerminal, Jupiter, RugCheck) with how the supply is spread (top 10 / 11-20 / 21-40 / rest) and how many of the biggest holders are dust (under about $5). Pools, AMM vaults, lockers and burns are left out of the top-holder ranking. Verdict: REAL CROWD / TOP-HEAVY / HOLDER COUNT LOOKS PADDED / SOMEWHAT SPREAD OUT / FEW HOLDERS SO FAR / COULD NOT CHECK. Demos: demo spread | demo topheavy | demo dust | demo disagree. Information only, NFA. Edit live, no restart. See holder_breadth_tg.py."}
    add = json.dumps({"holder_breadth": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
