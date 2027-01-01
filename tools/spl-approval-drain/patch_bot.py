#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for the SPL Approval & Drain Checker (refuses if already patched).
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
if "spl_drain_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import big_buyers_tg  # Dec 26 2026: /bigbuyers /buyercheck Big Buyers Check (config "big_buyers" mode); a failure here must never stop the bot''',
     '''try:
    import spl_drain_tg  # Dec 27 2026: /detox /spldetox SPL Approval & Drain Checker (config "spl_drain" mode); a failure here must never stop the bot
except Exception:
    spl_drain_tg = None
try:
    import big_buyers_tg  # Dec 26 2026: /bigbuyers /buyercheck Big Buyers Check (config "big_buyers" mode); a failure here must never stop the bot'''),
    ('''    # /bigbuyers and /buyercheck (Big Buyers Check, Dec 26 2026): members paste a token mint, pool address,
''',
     '''    # /detox and /spldetox (SPL Approval & Drain Checker, Dec 27 2026): members paste a PUBLIC Solana wallet or a
    # Solscan / explorer account link on purpose, so address/link moderation is skipped and the command handler answers
    # (and refuses + deletes a secret).
    if SPL_DRAIN_CMD_RE.match(text.strip()):
        return None, None
    # /bigbuyers and /buyercheck (Big Buyers Check, Dec 26 2026): members paste a token mint, pool address,
'''),
    ('''BIG_BUYERS_CMD_RE = re.compile(r"(?i)^/(?:bigbuyers|buyercheck)(?:@\\w+)?(?:\\s|$)")
''',
     '''BIG_BUYERS_CMD_RE = re.compile(r"(?i)^/(?:bigbuyers|buyercheck)(?:@\\w+)?(?:\\s|$)")
SPL_DRAIN_CMD_RE = re.compile(r"(?i)^/(?:detox|spldetox)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if big_buyers_tg is not None and big_buyers_tg.handles(cmd):   # Dec 26 2026: /bigbuyers /buyercheck (False while mode is off = unknown command)
''',
     '''    if spl_drain_tg is not None and spl_drain_tg.handles(cmd):   # Dec 27 2026: /detox /spldetox (False while mode is off = unknown command)
        try:
            handled = spl_drain_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("spl_drain_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if big_buyers_tg is not None and big_buyers_tg.handles(cmd):   # Dec 26 2026: /bigbuyers /buyercheck (False while mode is off = unknown command)
'''),
    ('''    if big_buyers_tg is not None:   # Dec 26 2026: /bigbuyers pasted secrets are never stored verbatim
''',
     '''    if spl_drain_tg is not None:   # Dec 27 2026: /detox pasted secrets are never stored verbatim
        try:
            _sdx = spl_drain_tg.redact_for_log(text)
            if _sdx is not None:
                text = _sdx
        except Exception as e:
            sys.stderr.write("spl_drain log redaction failed: %s\\n" % type(e).__name__)
    if big_buyers_tg is not None:   # Dec 26 2026: /bigbuyers pasted secrets are never stored verbatim
'''),
    ('''        if big_buyers_tg is not None and str(_cb.get("data") or "").startswith("bigbuyers:"):   # Dec 26 2026: /tools menu button -> Big Buyers Check
''',
     '''        if spl_drain_tg is not None and str(_cb.get("data") or "").startswith("detox:"):   # Dec 27 2026: /tools menu button -> SPL Approval & Drain Checker
            try:
                spl_drain_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("spl_drain_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if big_buyers_tg is not None and str(_cb.get("data") or "").startswith("bigbuyers:"):   # Dec 26 2026: /tools menu button -> Big Buyers Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "spl_drain_tg" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def bigbuyers_on():
''',
     '''def detox_on():
    """Show the SPL Approval & Drain Checker entry only while spl_drain.mode is public (read live from config.json)."""
    try:
        import spl_drain_tg
        return spl_drain_tg.is_on()
    except Exception:
        return False


def bigbuyers_on():
'''),
    ('''    if bigbuyers_on():
        import big_buyers_tg
        rows.append([dict(big_buyers_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if bigbuyers_on():
        import big_buyers_tg
        rows.append([dict(big_buyers_tg.MENU_BUTTON)])
    if detox_on():
        import spl_drain_tg
        rows.append([dict(spl_drain_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "spl_drain" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "SPL Approval & Drain Checker (/detox, alias /spldetox, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given one PUBLIC Solana wallet or a Solscan / explorer account link, lists active SPL Token and Token-2022 approvals (delegate with approved amount > 0) with revoke steps, and checks the last 40 transactions for drain signs (multi-asset sweeps, Approve / SetAuthority, large sends to new wallets) with Solscan links. Demos: demo delegates | demo drained | demo clean. /approvals, /delegates and /drain are unchanged. Edit live, no restart. See spl_drain_tg.py."}
    add = json.dumps({"spl_drain": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
