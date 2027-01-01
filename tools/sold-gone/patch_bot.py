#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Sold-and-Gone Check (refuses if already patched).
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
if "sold_gone_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import social_match_tg  # Dec 26 2026: /socialmatch /linkmatch Social Links Match Check (config "social_match" mode); a failure here must never stop the bot''',
     '''try:
    import sold_gone_tg  # Dec 26 2026: /soldgone /exitedsellers Sold-and-Gone Check (config "sold_gone" mode); a failure here must never stop the bot
except Exception:
    sold_gone_tg = None
try:
    import social_match_tg  # Dec 26 2026: /socialmatch /linkmatch Social Links Match Check (config "social_match" mode); a failure here must never stop the bot'''),
    ('''    # /socialmatch and /linkmatch (Social Links Match Check, Dec 26 2026): members paste a token mint, pool address,
''',
     '''    # /soldgone and /exitedsellers (Sold-and-Gone Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if SOLD_GONE_CMD_RE.match(text.strip()):
        return None, None
    # /socialmatch and /linkmatch (Social Links Match Check, Dec 26 2026): members paste a token mint, pool address,
'''),
    ('''SOCIAL_MATCH_CMD_RE = re.compile(r"(?i)^/(?:socialmatch|linkmatch)(?:@\\w+)?(?:\\s|$)")
''',
     '''SOCIAL_MATCH_CMD_RE = re.compile(r"(?i)^/(?:socialmatch|linkmatch)(?:@\\w+)?(?:\\s|$)")
SOLD_GONE_CMD_RE = re.compile(r"(?i)^/(?:soldgone|exitedsellers)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if social_match_tg is not None and social_match_tg.handles(cmd):   # Dec 26 2026: /socialmatch /linkmatch (False while mode is off = unknown command)
''',
     '''    if sold_gone_tg is not None and sold_gone_tg.handles(cmd):   # Dec 26 2026: /soldgone /exitedsellers (False while mode is off = unknown command)
        try:
            handled = sold_gone_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("sold_gone_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if social_match_tg is not None and social_match_tg.handles(cmd):   # Dec 26 2026: /socialmatch /linkmatch (False while mode is off = unknown command)
'''),
    ('''    if social_match_tg is not None:   # Dec 26 2026: /socialmatch pasted secrets are never stored verbatim
''',
     '''    if sold_gone_tg is not None:   # Dec 26 2026: /soldgone pasted secrets are never stored verbatim
        try:
            _sg = sold_gone_tg.redact_for_log(text)
            if _sg is not None:
                text = _sg
        except Exception as e:
            sys.stderr.write("sold_gone log redaction failed: %s\\n" % type(e).__name__)
    if social_match_tg is not None:   # Dec 26 2026: /socialmatch pasted secrets are never stored verbatim
'''),
    ('''        if social_match_tg is not None and str(_cb.get("data") or "").startswith("socialmatch:"):   # Dec 26 2026: /tools menu button -> Social Links Match Check
''',
     '''        if sold_gone_tg is not None and str(_cb.get("data") or "").startswith("soldgone:"):   # Dec 26 2026: /tools menu button -> Sold-and-Gone Check
            try:
                sold_gone_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("sold_gone_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if social_match_tg is not None and str(_cb.get("data") or "").startswith("socialmatch:"):   # Dec 26 2026: /tools menu button -> Social Links Match Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "soldgone_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def socialmatch_on():
''',
     '''def soldgone_on():
    """Show the Sold-and-Gone Check entry only while sold_gone.mode is public (read live from config.json)."""
    try:
        import sold_gone_tg
        return sold_gone_tg.is_on()
    except Exception:
        return False


def socialmatch_on():
'''),
    ('''    if socialmatch_on():
        import social_match_tg
        rows.append([dict(social_match_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if socialmatch_on():
        import social_match_tg
        rows.append([dict(social_match_tg.MENU_BUTTON)])
    if soldgone_on():
        import sold_gone_tg
        rows.append([dict(sold_gone_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "sold_gone" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Sold-and-Gone Check (/soldgone, alias /exitedsellers, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address, $TICKER or DexScreener / Solscan / Pump.fun / Birdeye link, finds the biggest net sellers in the main pool's last trades (GeckoTerminal, up to 300; pools and program accounts left out) and checks what each of the top 6 still holds now (SPL Token + Token-2022 associated token accounts, RugCheck topHolders second look). Labels: LEFT / SOLD PART / TRADER / BOT / BALANCE NOT FOUND. Verdict: BIG SELLERS STILL HOLD / SOME BIG SELLERS LEFT / BIG SELLERS SOLD OUT AND LEFT / TRADERS / BOTS ARE THE BIG SELLERS / TOO FEW TRADES / COULD NOT CHECK. Demos: demo still-hold | demo some-left | demo all-left | demo bots | demo thin. Information only, NFA. Edit live, no restart. See sold_gone_tg.py."}
    add = json.dumps({"sold_gone": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
