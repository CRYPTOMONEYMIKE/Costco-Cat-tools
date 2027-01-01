#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Coin Age Check (refuses if already patched).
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
if "coin_age_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import quick_flip_tg  # Dec 26 2026: /quickflip /flipcheck Quick-Flip Check (config "quick_flip" mode); a failure here must never stop the bot''',
     '''try:
    import coin_age_tg  # Dec 26 2026: /coinage /howold Coin Age Check (config "coin_age" mode); a failure here must never stop the bot
except Exception:
    coin_age_tg = None
try:
    import quick_flip_tg  # Dec 26 2026: /quickflip /flipcheck Quick-Flip Check (config "quick_flip" mode); a failure here must never stop the bot'''),
    ('''    # /quickflip and /flipcheck (Quick-Flip Check, Dec 26 2026): members paste a token mint, pool address,
''',
     '''    # /coinage and /howold (Coin Age Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if COIN_AGE_CMD_RE.match(text.strip()):
        return None, None
    # /quickflip and /flipcheck (Quick-Flip Check, Dec 26 2026): members paste a token mint, pool address,
'''),
    ('''QUICK_FLIP_CMD_RE = re.compile(r"(?i)^/(?:quickflip|flipcheck)(?:@\\w+)?(?:\\s|$)")
''',
     '''QUICK_FLIP_CMD_RE = re.compile(r"(?i)^/(?:quickflip|flipcheck)(?:@\\w+)?(?:\\s|$)")
COIN_AGE_CMD_RE = re.compile(r"(?i)^/(?:coinage|howold)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if quick_flip_tg is not None and quick_flip_tg.handles(cmd):   # Dec 26 2026: /quickflip /flipcheck (False while mode is off = unknown command)
''',
     '''    if coin_age_tg is not None and coin_age_tg.handles(cmd):   # Dec 26 2026: /coinage /howold (False while mode is off = unknown command)
        try:
            handled = coin_age_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("coin_age_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if quick_flip_tg is not None and quick_flip_tg.handles(cmd):   # Dec 26 2026: /quickflip /flipcheck (False while mode is off = unknown command)
'''),
    ('''    if quick_flip_tg is not None:   # Dec 26 2026: /quickflip pasted secrets are never stored verbatim
''',
     '''    if coin_age_tg is not None:   # Dec 26 2026: /coinage pasted secrets are never stored verbatim
        try:
            _ca = coin_age_tg.redact_for_log(text)
            if _ca is not None:
                text = _ca
        except Exception as e:
            sys.stderr.write("coin_age log redaction failed: %s\\n" % type(e).__name__)
    if quick_flip_tg is not None:   # Dec 26 2026: /quickflip pasted secrets are never stored verbatim
'''),
    ('''        if quick_flip_tg is not None and str(_cb.get("data") or "").startswith("quickflip:"):   # Dec 26 2026: /tools menu button -> Quick-Flip Check
''',
     '''        if coin_age_tg is not None and str(_cb.get("data") or "").startswith("coinage:"):   # Dec 26 2026: /tools menu button -> Coin Age Check
            try:
                coin_age_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("coin_age_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if quick_flip_tg is not None and str(_cb.get("data") or "").startswith("quickflip:"):   # Dec 26 2026: /tools menu button -> Quick-Flip Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "coinage_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def quickflip_on():
''',
     '''def coinage_on():
    """Show the Coin Age Check entry only while coin_age.mode is public (read live from config.json)."""
    try:
        import coin_age_tg
        return coin_age_tg.is_on()
    except Exception:
        return False


def quickflip_on():
'''),
    ('''    if quickflip_on():
        import quick_flip_tg
        rows.append([dict(quick_flip_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if quickflip_on():
        import quick_flip_tg
        rows.append([dict(quick_flip_tg.MENU_BUTTON)])
    if coinage_on():
        import coin_age_tg
        rows.append([dict(coin_age_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "coin_age" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Coin Age Check (/coinage, alias /howold, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address, $TICKER or DexScreener / Solscan / Pump.fun / Birdeye link, reads the coin's creation time (Jupiter createdAt; cross-checked with Jupiter firstPool, RugCheck detectedAt, GeckoTerminal and DexScreener oldest pool), launchpad, graduation time and main pool opening time. If Jupiter createdAt is over a day later than the earliest pool, the earliest pool time is used; if Jupiter has no createdAt, the oldest pool time is used and called the pool age. Verdict (descriptive, not safety): BRAND NEW (under 1 hour) / NEW (under 1 day) / RECENT (under 30 days) / OLDER COIN (30 days or more) / COULD NOT CHECK. Times in PT. Demos: demo minutes | demo hours | demo days | demo old | demo graduated | demo no-date. Information only, NFA. Edit live, no restart. See coin_age_tg.py."}
    add = json.dumps({"coin_age": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
