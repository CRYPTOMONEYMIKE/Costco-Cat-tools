#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Graduation Health Check (refuses if already patched).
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
if "grad_check_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import lp_watch_tg  # Dec 25 2026: /lpwatch /pooldrain Liquidity Drain Watch (config "lp_watch" mode); a failure here must never stop the bot''',
     '''try:
    import grad_check_tg  # Dec 25 2026: /gradcheck /aftergrad Graduation Health Check (config "grad_check" mode); a failure here must never stop the bot
except Exception:
    grad_check_tg = None
try:
    import lp_watch_tg  # Dec 25 2026: /lpwatch /pooldrain Liquidity Drain Watch (config "lp_watch" mode); a failure here must never stop the bot'''),
    ('''    # /lpwatch and /pooldrain (Liquidity Drain Watch, Dec 25 2026): members paste a token mint, pool address or link
''',
     '''    # /gradcheck and /aftergrad (Graduation Health Check, Dec 25 2026): members paste a token mint, pool address or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if GRAD_CHECK_CMD_RE.match(text.strip()):
        return None, None
    # /lpwatch and /pooldrain (Liquidity Drain Watch, Dec 25 2026): members paste a token mint, pool address or link
'''),
    ('''LP_WATCH_CMD_RE = re.compile(r"(?i)^/(?:lpwatch|pooldrain)(?:@\\w+)?(?:\\s|$)")
''',
     '''LP_WATCH_CMD_RE = re.compile(r"(?i)^/(?:lpwatch|pooldrain)(?:@\\w+)?(?:\\s|$)")
GRAD_CHECK_CMD_RE = re.compile(r"(?i)^/(?:gradcheck|aftergrad)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if lp_watch_tg is not None and lp_watch_tg.handles(cmd):   # Dec 25 2026: /lpwatch /pooldrain (False while mode is off = unknown command)
''',
     '''    if grad_check_tg is not None and grad_check_tg.handles(cmd):   # Dec 25 2026: /gradcheck /aftergrad (False while mode is off = unknown command)
        try:
            handled = grad_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("grad_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if lp_watch_tg is not None and lp_watch_tg.handles(cmd):   # Dec 25 2026: /lpwatch /pooldrain (False while mode is off = unknown command)
'''),
    ('''    if lp_watch_tg is not None:   # Dec 25 2026: /lpwatch pasted secrets are never stored verbatim
''',
     '''    if grad_check_tg is not None:   # Dec 25 2026: /gradcheck pasted secrets are never stored verbatim
        try:
            _gc = grad_check_tg.redact_for_log(text)
            if _gc is not None:
                text = _gc
        except Exception as e:
            sys.stderr.write("grad_check log redaction failed: %s\\n" % type(e).__name__)
    if lp_watch_tg is not None:   # Dec 25 2026: /lpwatch pasted secrets are never stored verbatim
'''),
    ('''        if lp_watch_tg is not None and str(_cb.get("data") or "").startswith("lpwatch:"):   # Dec 25 2026: /tools menu button -> Liquidity Drain Watch
''',
     '''        if grad_check_tg is not None and str(_cb.get("data") or "").startswith("gradcheck:"):   # Dec 25 2026: /tools menu button -> Graduation Health Check
            try:
                grad_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("grad_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if lp_watch_tg is not None and str(_cb.get("data") or "").startswith("lpwatch:"):   # Dec 25 2026: /tools menu button -> Liquidity Drain Watch
'''),
])

menu = TG + "/free_tools_menu.py"
if "gradcheck_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def lpwatch_on():
''',
     '''def gradcheck_on():
    """Show the Graduation Health Check entry only while grad_check.mode is public (read live from config.json)."""
    try:
        import grad_check_tg
        return grad_check_tg.is_on()
    except Exception:
        return False


def lpwatch_on():
'''),
    ('''    if lpwatch_on():
        import lp_watch_tg
        rows.append([dict(lp_watch_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if lpwatch_on():
        import lp_watch_tg
        rows.append([dict(lp_watch_tg.MENU_BUTTON)])
    if gradcheck_on():
        import grad_check_tg
        rows.append([dict(grad_check_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "grad_check" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Graduation Health Check (/gradcheck, alias /aftergrad, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address or DexScreener / Solscan / Pump.fun / Birdeye link, checks whether a launchpad coin (pump.fun and similar) is still on its bonding curve or has graduated, how far along the curve it is, how long the curve took to fill (under 90 seconds = bundle-style on pump.fun), and whether the price held up or dumped after graduation, measured against the coin's own price right after graduation. Older coins (graduated over 7 days ago) are judged on liquidity now. Verdict: STILL ON THE CURVE / JUST GRADUATED / GRADUATED AND HOLDING UP / GRADUATED, COOLING OFF / GRADUATED AND DUMPED / NOT A LAUNCHPAD COIN / COULD NOT CHECK. Demos: demo curve | demo just-graduated | demo holding | demo dumped | demo not-launchpad. NFA. Edit live, no restart. See grad_check_tg.py."}
    add = json.dumps({"grad_check": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
