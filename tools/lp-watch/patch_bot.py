#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Liquidity Drain Watch (refuses if already patched).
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
if "lp_watch_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import hijack_check_tg  # Dec 25 2026: /hijackcheck /tokentakeover Token-Account Hijack Check (config "hijack_check" mode); a failure here must never stop the bot''',
     '''try:
    import lp_watch_tg  # Dec 25 2026: /lpwatch /pooldrain Liquidity Drain Watch (config "lp_watch" mode); a failure here must never stop the bot
except Exception:
    lp_watch_tg = None
try:
    import hijack_check_tg  # Dec 25 2026: /hijackcheck /tokentakeover Token-Account Hijack Check (config "hijack_check" mode); a failure here must never stop the bot'''),
    ('''    # /hijackcheck and /tokentakeover (Token-Account Hijack Check, Dec 25 2026): members paste a PUBLIC wallet or a link
''',
     '''    # /lpwatch and /pooldrain (Liquidity Drain Watch, Dec 25 2026): members paste a token mint, pool address or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if LP_WATCH_CMD_RE.match(text.strip()):
        return None, None
    # /hijackcheck and /tokentakeover (Token-Account Hijack Check, Dec 25 2026): members paste a PUBLIC wallet or a link
'''),
    ('''HIJACK_CMD_RE = re.compile(r"(?i)^/(?:hijackcheck|tokentakeover)(?:@\\w+)?(?:\\s|$)")
''',
     '''HIJACK_CMD_RE = re.compile(r"(?i)^/(?:hijackcheck|tokentakeover)(?:@\\w+)?(?:\\s|$)")
LP_WATCH_CMD_RE = re.compile(r"(?i)^/(?:lpwatch|pooldrain)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if hijack_check_tg is not None and hijack_check_tg.handles(cmd):   # Dec 25 2026: /hijackcheck /tokentakeover (False while mode is off = unknown command)
''',
     '''    if lp_watch_tg is not None and lp_watch_tg.handles(cmd):   # Dec 25 2026: /lpwatch /pooldrain (False while mode is off = unknown command)
        try:
            handled = lp_watch_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("lp_watch_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if hijack_check_tg is not None and hijack_check_tg.handles(cmd):   # Dec 25 2026: /hijackcheck /tokentakeover (False while mode is off = unknown command)
'''),
    ('''    if hijack_check_tg is not None:   # Dec 25 2026: /hijackcheck pasted secrets are never stored verbatim
''',
     '''    if lp_watch_tg is not None:   # Dec 25 2026: /lpwatch pasted secrets are never stored verbatim
        try:
            _lw = lp_watch_tg.redact_for_log(text)
            if _lw is not None:
                text = _lw
        except Exception as e:
            sys.stderr.write("lp_watch log redaction failed: %s\\n" % type(e).__name__)
    if hijack_check_tg is not None:   # Dec 25 2026: /hijackcheck pasted secrets are never stored verbatim
'''),
    ('''        if hijack_check_tg is not None and str(_cb.get("data") or "").startswith("hijackcheck:"):   # Dec 25 2026: /tools menu button -> Token-Account Hijack Check
''',
     '''        if lp_watch_tg is not None and str(_cb.get("data") or "").startswith("lpwatch:"):   # Dec 25 2026: /tools menu button -> Liquidity Drain Watch
            try:
                lp_watch_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("lp_watch_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if hijack_check_tg is not None and str(_cb.get("data") or "").startswith("hijackcheck:"):   # Dec 25 2026: /tools menu button -> Token-Account Hijack Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "lpwatch_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def hijackcheck_on():
''',
     '''def lpwatch_on():
    """Show the Liquidity Drain Watch entry only while lp_watch.mode is public (read live from config.json)."""
    try:
        import lp_watch_tg
        return lp_watch_tg.is_on()
    except Exception:
        return False


def hijackcheck_on():
'''),
    ('''    if hijackcheck_on():
        import hijack_check_tg
        rows.append([dict(hijack_check_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if hijackcheck_on():
        import hijack_check_tg
        rows.append([dict(hijack_check_tg.MENU_BUTTON)])
    if lpwatch_on():
        import lp_watch_tg
        rows.append([dict(lp_watch_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "lp_watch" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Liquidity Drain Watch (/lpwatch, alias /pooldrain, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address or DexScreener / Solscan / Pump.fun / Birdeye link, finds the main pool and reads its recent transactions; classifies each by how the pool's own vault balances changed (both sides down = liquidity removed, opposite directions = a trade) to tell a real LP withdrawal from liquidity that fell because people sold and the price dropped. Fee sweeps are not pulls. Verdict: LIQUIDITY PULLED / LIQUIDITY DROPPING / LIQUIDITY STEADY / DEAD POOL / COULD NOT CHECK. Demos: demo steady | demo price-drop | demo pulled | demo dead-pool. NFA. Edit live, no restart. See lp_watch_tg.py."}
    add = json.dumps({"lp_watch": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
