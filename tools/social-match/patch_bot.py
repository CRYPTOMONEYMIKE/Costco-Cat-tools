#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Social Links Match Check (refuses if already patched).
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
if "social_match_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import from_peak_tg  # Dec 26 2026: /frompeak /peakcheck From-the-Peak Check (config "from_peak" mode); a failure here must never stop the bot''',
     '''try:
    import social_match_tg  # Dec 26 2026: /socialmatch /linkmatch Social Links Match Check (config "social_match" mode); a failure here must never stop the bot
except Exception:
    social_match_tg = None
try:
    import from_peak_tg  # Dec 26 2026: /frompeak /peakcheck From-the-Peak Check (config "from_peak" mode); a failure here must never stop the bot'''),
    ('''    # /frompeak and /peakcheck (From-the-Peak Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
''',
     '''    # /socialmatch and /linkmatch (Social Links Match Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if SOCIAL_MATCH_CMD_RE.match(text.strip()):
        return None, None
    # /frompeak and /peakcheck (From-the-Peak Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
'''),
    ('''FROM_PEAK_CMD_RE = re.compile(r"(?i)^/(?:frompeak|peakcheck)(?:@\\w+)?(?:\\s|$)")
''',
     '''FROM_PEAK_CMD_RE = re.compile(r"(?i)^/(?:frompeak|peakcheck)(?:@\\w+)?(?:\\s|$)")
SOCIAL_MATCH_CMD_RE = re.compile(r"(?i)^/(?:socialmatch|linkmatch)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if from_peak_tg is not None and from_peak_tg.handles(cmd):   # Dec 26 2026: /frompeak /peakcheck (False while mode is off = unknown command)
''',
     '''    if social_match_tg is not None and social_match_tg.handles(cmd):   # Dec 26 2026: /socialmatch /linkmatch (False while mode is off = unknown command)
        try:
            handled = social_match_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("social_match_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if from_peak_tg is not None and from_peak_tg.handles(cmd):   # Dec 26 2026: /frompeak /peakcheck (False while mode is off = unknown command)
'''),
    ('''    if from_peak_tg is not None:   # Dec 26 2026: /frompeak pasted secrets are never stored verbatim
''',
     '''    if social_match_tg is not None:   # Dec 26 2026: /socialmatch pasted secrets are never stored verbatim
        try:
            _sm = social_match_tg.redact_for_log(text)
            if _sm is not None:
                text = _sm
        except Exception as e:
            sys.stderr.write("social_match log redaction failed: %s\\n" % type(e).__name__)
    if from_peak_tg is not None:   # Dec 26 2026: /frompeak pasted secrets are never stored verbatim
'''),
    ('''        if from_peak_tg is not None and str(_cb.get("data") or "").startswith("frompeak:"):   # Dec 26 2026: /tools menu button -> From-the-Peak Check
''',
     '''        if social_match_tg is not None and str(_cb.get("data") or "").startswith("socialmatch:"):   # Dec 26 2026: /tools menu button -> Social Links Match Check
            try:
                social_match_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("social_match_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if from_peak_tg is not None and str(_cb.get("data") or "").startswith("frompeak:"):   # Dec 26 2026: /tools menu button -> From-the-Peak Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "socialmatch_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def frompeak_on():
''',
     '''def socialmatch_on():
    """Show the Social Links Match Check entry only while social_match.mode is public (read live from config.json)."""
    try:
        import social_match_tg
        return social_match_tg.is_on()
    except Exception:
        return False


def frompeak_on():
'''),
    ('''    if frompeak_on():
        import from_peak_tg
        rows.append([dict(from_peak_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if frompeak_on():
        import from_peak_tg
        rows.append([dict(from_peak_tg.MENU_BUTTON)])
    if socialmatch_on():
        import social_match_tg
        rows.append([dict(social_match_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "social_match" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Social Links Match Check (/socialmatch, alias /linkmatch, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address, $TICKER or DexScreener / Solscan / Pump.fun / Birdeye link, compares the X account and website in the coin's own on-chain metadata (Metaplex or Token-2022 metadata file) with the ones Jupiter and DexScreener show (GeckoTerminal cross-check). Post links count as the account that wrote them; X community links are labelled separately. Verdict: SOCIAL LINKS MATCH / SOME LINKS ARE MISSING OR DIFFERENT IN A SMALL WAY / SOCIAL LINKS DO NOT MATCH / NO SOCIAL LINKS FOUND / STOCK OR WRAPPED TOKEN / COULD NOT CHECK (never green on missing data). Demos: demo match | demo mismatch | demo community | demo no-socials | demo post-link | demo metadata-unreachable. Information only, NFA. Edit live, no restart. See social_match_tg.py."}
    add = json.dumps({"social_match": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
