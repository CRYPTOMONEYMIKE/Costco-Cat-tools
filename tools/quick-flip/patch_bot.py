#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Quick-Flip Check (refuses if already patched).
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
if "quick_flip_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import sold_gone_tg  # Dec 26 2026: /soldgone /exitedsellers Sold-and-Gone Check (config "sold_gone" mode); a failure here must never stop the bot''',
     '''try:
    import quick_flip_tg  # Dec 26 2026: /quickflip /flipcheck Quick-Flip Check (config "quick_flip" mode); a failure here must never stop the bot
except Exception:
    quick_flip_tg = None
try:
    import sold_gone_tg  # Dec 26 2026: /soldgone /exitedsellers Sold-and-Gone Check (config "sold_gone" mode); a failure here must never stop the bot'''),
    ('''    # /soldgone and /exitedsellers (Sold-and-Gone Check, Dec 26 2026): members paste a token mint, pool address,
''',
     '''    # /quickflip and /flipcheck (Quick-Flip Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if QUICK_FLIP_CMD_RE.match(text.strip()):
        return None, None
    # /soldgone and /exitedsellers (Sold-and-Gone Check, Dec 26 2026): members paste a token mint, pool address,
'''),
    ('''SOLD_GONE_CMD_RE = re.compile(r"(?i)^/(?:soldgone|exitedsellers)(?:@\\w+)?(?:\\s|$)")
''',
     '''SOLD_GONE_CMD_RE = re.compile(r"(?i)^/(?:soldgone|exitedsellers)(?:@\\w+)?(?:\\s|$)")
QUICK_FLIP_CMD_RE = re.compile(r"(?i)^/(?:quickflip|flipcheck)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if sold_gone_tg is not None and sold_gone_tg.handles(cmd):   # Dec 26 2026: /soldgone /exitedsellers (False while mode is off = unknown command)
''',
     '''    if quick_flip_tg is not None and quick_flip_tg.handles(cmd):   # Dec 26 2026: /quickflip /flipcheck (False while mode is off = unknown command)
        try:
            handled = quick_flip_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("quick_flip_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if sold_gone_tg is not None and sold_gone_tg.handles(cmd):   # Dec 26 2026: /soldgone /exitedsellers (False while mode is off = unknown command)
'''),
    ('''    if sold_gone_tg is not None:   # Dec 26 2026: /soldgone pasted secrets are never stored verbatim
''',
     '''    if quick_flip_tg is not None:   # Dec 26 2026: /quickflip pasted secrets are never stored verbatim
        try:
            _qf = quick_flip_tg.redact_for_log(text)
            if _qf is not None:
                text = _qf
        except Exception as e:
            sys.stderr.write("quick_flip log redaction failed: %s\\n" % type(e).__name__)
    if sold_gone_tg is not None:   # Dec 26 2026: /soldgone pasted secrets are never stored verbatim
'''),
    ('''        if sold_gone_tg is not None and str(_cb.get("data") or "").startswith("soldgone:"):   # Dec 26 2026: /tools menu button -> Sold-and-Gone Check
''',
     '''        if quick_flip_tg is not None and str(_cb.get("data") or "").startswith("quickflip:"):   # Dec 26 2026: /tools menu button -> Quick-Flip Check
            try:
                quick_flip_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("quick_flip_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if sold_gone_tg is not None and str(_cb.get("data") or "").startswith("soldgone:"):   # Dec 26 2026: /tools menu button -> Sold-and-Gone Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "quickflip_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def soldgone_on():
''',
     '''def quickflip_on():
    """Show the Quick-Flip Check entry only while quick_flip.mode is public (read live from config.json)."""
    try:
        import quick_flip_tg
        return quick_flip_tg.is_on()
    except Exception:
        return False


def soldgone_on():
'''),
    ('''    if soldgone_on():
        import sold_gone_tg
        rows.append([dict(sold_gone_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if soldgone_on():
        import sold_gone_tg
        rows.append([dict(sold_gone_tg.MENU_BUTTON)])
    if quickflip_on():
        import quick_flip_tg
        rows.append([dict(quick_flip_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "quick_flip" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Quick-Flip Check (/quickflip, alias /flipcheck, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address, $TICKER or DexScreener / Solscan / Pump.fun / Birdeye link, reads the main pool's last trades (GeckoTerminal, up to 300; pools and program accounts left out) and works out per wallet buy USD, sell USD, buy count and sell count. Flippers = wallets with at least one buy and one sell in the window; bots / market makers (many trades both ways) labelled separately. Flip volume share = (flippers' buys + sells) / total volume. Verdict: MOSTLY HOLDING / MIXED / MOSTLY QUICK FLIPPING / MOSTLY SELLING / BOTS / MARKET MAKERS DO MOST OF THE TRADING / TOO FEW TRADES / COULD NOT CHECK. Shows the window length. Demos: demo holding | demo mixed | demo flipping | demo bots | demo thin. Information only, NFA. Edit live, no restart. See quick_flip_tg.py."}
    add = json.dumps({"quick_flip": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
