#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for LP Owner Check (refuses if already patched).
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
if "lp_owners_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import gift_check_tg  # Dec 26 2026: /giftcheck /boughtor Bought or Gifted Check (config "gift_check" mode); a failure here must never stop the bot''',
     '''try:
    import lp_owners_tg  # Dec 26 2026: /lpowners /wholp LP Owner Check (config "lp_owners" mode); a failure here must never stop the bot
except Exception:
    lp_owners_tg = None
try:
    import gift_check_tg  # Dec 26 2026: /giftcheck /boughtor Bought or Gifted Check (config "gift_check" mode); a failure here must never stop the bot'''),
    ('''    # /giftcheck and /boughtor (Bought or Gifted Check, Dec 26 2026): members paste a public wallet (and maybe a mint) or link
''',
     '''    # /lpowners and /wholp (LP Owner Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if LP_OWNERS_CMD_RE.match(text.strip()):
        return None, None
    # /giftcheck and /boughtor (Bought or Gifted Check, Dec 26 2026): members paste a public wallet (and maybe a mint) or link
'''),
    ('''GIFT_CHECK_CMD_RE = re.compile(r"(?i)^/(?:giftcheck|boughtor)(?:@\\w+)?(?:\\s|$)")
''',
     '''GIFT_CHECK_CMD_RE = re.compile(r"(?i)^/(?:giftcheck|boughtor)(?:@\\w+)?(?:\\s|$)")
LP_OWNERS_CMD_RE = re.compile(r"(?i)^/(?:lpowners|wholp)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if gift_check_tg is not None and gift_check_tg.handles(cmd):   # Dec 26 2026: /giftcheck /boughtor (False while mode is off = unknown command)
''',
     '''    if lp_owners_tg is not None and lp_owners_tg.handles(cmd):   # Dec 26 2026: /lpowners /wholp (False while mode is off = unknown command)
        try:
            handled = lp_owners_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("lp_owners_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if gift_check_tg is not None and gift_check_tg.handles(cmd):   # Dec 26 2026: /giftcheck /boughtor (False while mode is off = unknown command)
'''),
    ('''    if gift_check_tg is not None:   # Dec 26 2026: /giftcheck pasted secrets are never stored verbatim
''',
     '''    if lp_owners_tg is not None:   # Dec 26 2026: /lpowners pasted secrets are never stored verbatim
        try:
            _lo = lp_owners_tg.redact_for_log(text)
            if _lo is not None:
                text = _lo
        except Exception as e:
            sys.stderr.write("lp_owners log redaction failed: %s\\n" % type(e).__name__)
    if gift_check_tg is not None:   # Dec 26 2026: /giftcheck pasted secrets are never stored verbatim
'''),
    ('''        if gift_check_tg is not None and str(_cb.get("data") or "").startswith("giftcheck:"):   # Dec 26 2026: /tools menu button -> Bought or Gifted Check
''',
     '''        if lp_owners_tg is not None and str(_cb.get("data") or "").startswith("lpowners:"):   # Dec 26 2026: /tools menu button -> LP Owner Check
            try:
                lp_owners_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("lp_owners_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if gift_check_tg is not None and str(_cb.get("data") or "").startswith("giftcheck:"):   # Dec 26 2026: /tools menu button -> Bought or Gifted Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "lpowners_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def giftcheck_on():
''',
     '''def lpowners_on():
    """Show the LP Owner Check entry only while lp_owners.mode is public (read live from config.json)."""
    try:
        import lp_owners_tg
        return lp_owners_tg.is_on()
    except Exception:
        return False


def giftcheck_on():
'''),
    ('''    if giftcheck_on():
        import gift_check_tg
        rows.append([dict(gift_check_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if giftcheck_on():
        import gift_check_tg
        rows.append([dict(gift_check_tg.MENU_BUTTON)])
    if lpowners_on():
        import lp_owners_tg
        rows.append([dict(lp_owners_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "lp_owners" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "LP Owner Check (/lpowners, alias /wholp, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint, pool address, $TICKER or DexScreener / Solscan / Pump.fun / Birdeye link, shows who holds each pool's LP tokens: burned, locked (locker, unlock date), held by the launchpad (PumpSwap), or sitting in a wallet that could pull the liquidity. Position-based pools (Meteora DLMM / DAMM v2, Orca Whirlpool, Raydium CLMM) are reported as position-based, never as unlocked. Verdict: LP CAN'T BE PULLED / PARTLY PULLABLE / ONE WALLET CAN PULL IT / NOT APPLICABLE: POSITION-BASED POOLS / COULD NOT CHECK. Demos: demo burned | demo locked | demo pumpswap | demo unlocked-dev | demo dlmm | demo mixed. Information only, NFA. Edit live, no restart. See lp_owners_tg.py."}
    add = json.dumps({"lp_owners": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
