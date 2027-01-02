#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for the Year-End PnL Helper (refuses if already patched).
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
if "pnl_helper_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import same_dev_tg  # Dec 25 2026: /samedev /devbag Same-Dev Bag Check (config "same_dev" mode); a failure here must never stop the bot''',
     '''try:
    import pnl_helper_tg  # Dec 25 2026: /taxpnl /costbasis Year-End PnL Helper (config "pnl_helper" mode); a failure here must never stop the bot
except Exception:
    pnl_helper_tg = None
try:
    import same_dev_tg  # Dec 25 2026: /samedev /devbag Same-Dev Bag Check (config "same_dev" mode); a failure here must never stop the bot'''),
    ('''    # /samedev and /devbag (Same-Dev Bag Check, Dec 25 2026): members paste a token mint, a link or a PUBLIC wallet on purpose,
''',
     '''    # /taxpnl and /costbasis (Year-End PnL Helper, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if TAXPNL_CMD_RE.match(text.strip()):
        return None, None
    # /samedev and /devbag (Same-Dev Bag Check, Dec 25 2026): members paste a token mint, a link or a PUBLIC wallet on purpose,
'''),
    ('''SAMEDEV_CMD_RE = re.compile(r"(?i)^/(?:samedev|devbag)(?:@\\w+)?(?:\\s|$)")
''',
     '''SAMEDEV_CMD_RE = re.compile(r"(?i)^/(?:samedev|devbag)(?:@\\w+)?(?:\\s|$)")
TAXPNL_CMD_RE = re.compile(r"(?i)^/(?:taxpnl|costbasis)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if same_dev_tg is not None and same_dev_tg.handles(cmd):   # Dec 25 2026: /samedev /devbag (False while mode is off = unknown command)
''',
     '''    if pnl_helper_tg is not None and pnl_helper_tg.handles(cmd):   # Dec 25 2026: /taxpnl /costbasis (False while mode is off = unknown command)
        try:
            handled = pnl_helper_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("pnl_helper_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if same_dev_tg is not None and same_dev_tg.handles(cmd):   # Dec 25 2026: /samedev /devbag (False while mode is off = unknown command)
'''),
    ('''    if same_dev_tg is not None:   # Dec 25 2026: /samedev pasted secrets are never stored verbatim
''',
     '''    if pnl_helper_tg is not None:   # Dec 25 2026: /taxpnl pasted secrets are never stored verbatim
        try:
            _ph = pnl_helper_tg.redact_for_log(text)
            if _ph is not None:
                text = _ph
        except Exception as e:
            sys.stderr.write("pnl_helper log redaction failed: %s\\n" % type(e).__name__)
    if same_dev_tg is not None:   # Dec 25 2026: /samedev pasted secrets are never stored verbatim
'''),
    ('''        if same_dev_tg is not None and str(_cb.get("data") or "").startswith("samedev:"):   # Dec 25 2026: /tools menu button -> Same-Dev Bag Check
''',
     '''        if pnl_helper_tg is not None and str(_cb.get("data") or "").startswith("taxpnl:"):   # Dec 25 2026: /tools menu button -> Year-End PnL Helper
            try:
                pnl_helper_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("pnl_helper_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if same_dev_tg is not None and str(_cb.get("data") or "").startswith("samedev:"):   # Dec 25 2026: /tools menu button -> Same-Dev Bag Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "taxpnl_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def samedev_on():
''',
     '''def taxpnl_on():
    """Show the Year-End PnL Helper entry only while pnl_helper.mode is public (read live from config.json)."""
    try:
        import pnl_helper_tg
        return pnl_helper_tg.is_on()
    except Exception:
        return False


def samedev_on():
'''),
    ('''    if samedev_on():
        import same_dev_tg
        rows.append([dict(same_dev_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if samedev_on():
        import same_dev_tg
        rows.append([dict(same_dev_tg.MENU_BUTTON)])
    if taxpnl_on():
        import pnl_helper_tg
        rows.append([dict(pnl_helper_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "pnl_helper" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Year-End PnL / Cost-Basis Helper (/taxpnl, alias /costbasis, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a PUBLIC Solana wallet or Solscan / Solana Explorer account link, reads this year's public swaps and transfers and estimates realized wins/losses with FIFO cost basis from the SOL actually spent, top winning/losing tokens, swap count and fees paid; says when the wallet has more history than the scan window. Add csv for a CSV file. Demos: demo profit | demo loss | demo active. Estimate only, not tax advice. Edit live, no restart. See pnl_helper_tg.py."}
    add = json.dumps({"pnl_helper": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
