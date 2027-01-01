#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Dev Cash-Out Trace (refuses if already patched).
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
if "dev_cashout_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import lp_owners_tg  # Dec 26 2026: /lpowners /wholp LP Owner Check (config "lp_owners" mode); a failure here must never stop the bot''',
     '''try:
    import dev_cashout_tg  # Dec 26 2026: /devcashout /devcash Dev Cash-Out Trace (config "dev_cashout" mode); a failure here must never stop the bot
except Exception:
    dev_cashout_tg = None
try:
    import lp_owners_tg  # Dec 26 2026: /lpowners /wholp LP Owner Check (config "lp_owners" mode); a failure here must never stop the bot'''),
    ('''    # /lpowners and /wholp (LP Owner Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
''',
     '''    # /devcashout and /devcash (Dev Cash-Out Trace, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if DEV_CASHOUT_CMD_RE.match(text.strip()):
        return None, None
    # /lpowners and /wholp (LP Owner Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
'''),
    ('''LP_OWNERS_CMD_RE = re.compile(r"(?i)^/(?:lpowners|wholp)(?:@\\w+)?(?:\\s|$)")
''',
     '''LP_OWNERS_CMD_RE = re.compile(r"(?i)^/(?:lpowners|wholp)(?:@\\w+)?(?:\\s|$)")
DEV_CASHOUT_CMD_RE = re.compile(r"(?i)^/(?:devcashout|devcash)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if lp_owners_tg is not None and lp_owners_tg.handles(cmd):   # Dec 26 2026: /lpowners /wholp (False while mode is off = unknown command)
''',
     '''    if dev_cashout_tg is not None and dev_cashout_tg.handles(cmd):   # Dec 26 2026: /devcashout /devcash (False while mode is off = unknown command)
        try:
            handled = dev_cashout_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("dev_cashout_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if lp_owners_tg is not None and lp_owners_tg.handles(cmd):   # Dec 26 2026: /lpowners /wholp (False while mode is off = unknown command)
'''),
    ('''    if lp_owners_tg is not None:   # Dec 26 2026: /lpowners pasted secrets are never stored verbatim
''',
     '''    if dev_cashout_tg is not None:   # Dec 26 2026: /devcashout pasted secrets are never stored verbatim
        try:
            _dc = dev_cashout_tg.redact_for_log(text)
            if _dc is not None:
                text = _dc
        except Exception as e:
            sys.stderr.write("dev_cashout log redaction failed: %s\\n" % type(e).__name__)
    if lp_owners_tg is not None:   # Dec 26 2026: /lpowners pasted secrets are never stored verbatim
'''),
    ('''        if lp_owners_tg is not None and str(_cb.get("data") or "").startswith("lpowners:"):   # Dec 26 2026: /tools menu button -> LP Owner Check
''',
     '''        if dev_cashout_tg is not None and str(_cb.get("data") or "").startswith("devcashout:"):   # Dec 26 2026: /tools menu button -> Dev Cash-Out Trace
            try:
                dev_cashout_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("dev_cashout_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if lp_owners_tg is not None and str(_cb.get("data") or "").startswith("lpowners:"):   # Dec 26 2026: /tools menu button -> LP Owner Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "devcashout_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def lpowners_on():
''',
     '''def devcashout_on():
    """Show the Dev Cash-Out Trace entry only while dev_cashout.mode is public (read live from config.json)."""
    try:
        import dev_cashout_tg
        return dev_cashout_tg.is_on()
    except Exception:
        return False


def lpowners_on():
'''),
    ('''    if lpowners_on():
        import lp_owners_tg
        rows.append([dict(lp_owners_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if lpowners_on():
        import lp_owners_tg
        rows.append([dict(lp_owners_tg.MENU_BUTTON)])
    if devcashout_on():
        import dev_cashout_tg
        rows.append([dict(dev_cashout_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "dev_cashout" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Dev Cash-Out Trace (/devcashout, alias /devcash, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address, $TICKER or DexScreener / Solscan / Pump.fun / Birdeye link, checks whether the creator sold, how much SOL they took, and where that SOL went next (known exchange wallet, fresh wallet, wallet holding the coin, or still held). Coins moved to another wallet are 'moved, not sold' and followed one hop. Creator fees are not counted as sales. Verdict: DEV HASN'T CASHED OUT / DEV TOOK SOME PROFIT / DEV CASHED OUT / DEV MOVED COINS, NOT SOLD / CREATOR UNKNOWN / COULD NOT CHECK. Demos: demo holding | demo partial | demo cashed-exchange | demo transferred-not-sold | demo unknown-creator. Information only, NFA. Edit live, no restart. See dev_cashout_tg.py."}
    add = json.dumps({"dev_cashout": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
