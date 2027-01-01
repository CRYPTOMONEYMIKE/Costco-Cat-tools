#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Same-Dev Bag Check (refuses if already patched).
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
if "same_dev_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import excess_rent_tg  # Dec 25 2026: /excessrent /rentexcess Excess Rent Finder (config "excess_rent" mode); a failure here must never stop the bot''',
     '''try:
    import same_dev_tg  # Dec 25 2026: /samedev /devbag Same-Dev Bag Check (config "same_dev" mode); a failure here must never stop the bot
except Exception:
    same_dev_tg = None
try:
    import excess_rent_tg  # Dec 25 2026: /excessrent /rentexcess Excess Rent Finder (config "excess_rent" mode); a failure here must never stop the bot'''),
    ('''    # /excessrent and /rentexcess (Excess Rent Finder, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
''',
     '''    # /samedev and /devbag (Same-Dev Bag Check, Dec 25 2026): members paste a token mint, a link or a PUBLIC wallet on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if SAMEDEV_CMD_RE.match(text.strip()):
        return None, None
    # /excessrent and /rentexcess (Excess Rent Finder, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
'''),
    ('''EXCESSRENT_CMD_RE = re.compile(r"(?i)^/(?:excessrent|rentexcess)(?:@\\w+)?(?:\\s|$)")
''',
     '''EXCESSRENT_CMD_RE = re.compile(r"(?i)^/(?:excessrent|rentexcess)(?:@\\w+)?(?:\\s|$)")
SAMEDEV_CMD_RE = re.compile(r"(?i)^/(?:samedev|devbag)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if excess_rent_tg is not None and excess_rent_tg.handles(cmd):   # Dec 25 2026: /excessrent /rentexcess (False while mode is off = unknown command)
''',
     '''    if same_dev_tg is not None and same_dev_tg.handles(cmd):   # Dec 25 2026: /samedev /devbag (False while mode is off = unknown command)
        try:
            handled = same_dev_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("same_dev_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if excess_rent_tg is not None and excess_rent_tg.handles(cmd):   # Dec 25 2026: /excessrent /rentexcess (False while mode is off = unknown command)
'''),
    ('''    if excess_rent_tg is not None:   # Dec 25 2026: /excessrent pasted secrets are never stored verbatim
''',
     '''    if same_dev_tg is not None:   # Dec 25 2026: /samedev pasted secrets are never stored verbatim
        try:
            _sd = same_dev_tg.redact_for_log(text)
            if _sd is not None:
                text = _sd
        except Exception as e:
            sys.stderr.write("same_dev log redaction failed: %s\\n" % type(e).__name__)
    if excess_rent_tg is not None:   # Dec 25 2026: /excessrent pasted secrets are never stored verbatim
'''),
    ('''        if excess_rent_tg is not None and str(_cb.get("data") or "").startswith("excessrent:"):   # Dec 25 2026: /tools menu button -> Excess Rent Finder
''',
     '''        if same_dev_tg is not None and str(_cb.get("data") or "").startswith("samedev:"):   # Dec 25 2026: /tools menu button -> Same-Dev Bag Check
            try:
                same_dev_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("same_dev_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if excess_rent_tg is not None and str(_cb.get("data") or "").startswith("excessrent:"):   # Dec 25 2026: /tools menu button -> Excess Rent Finder
'''),
])

menu = TG + "/free_tools_menu.py"
if "samedev_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def excessrent_on():
''',
     '''def samedev_on():
    """Show the Same-Dev Bag Check entry only while same_dev.mode is public (read live from config.json)."""
    try:
        import same_dev_tg
        return same_dev_tg.is_on()
    except Exception:
        return False


def excessrent_on():
'''),
    ('''    if excessrent_on():
        import excess_rent_tg
        rows.append([dict(excess_rent_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if excessrent_on():
        import excess_rent_tg
        rows.append([dict(excess_rent_tg.MENU_BUTTON)])
    if samedev_on():
        import same_dev_tg
        rows.append([dict(same_dev_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "same_dev" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20,
               "_note": "Same-Dev Bag Check (/samedev, alias /devbag, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a Solana token mint or Solscan / DexScreener / Pump.fun link, finds the creator/dev wallet and lists other coins launched by that same dev (symbol, mint, market cap, liquidity, alive / low-liq / rugged/dead), plus the wallet that first funded the dev when visible, with a plain-English verdict. Given a PUBLIC wallet, groups the coins it holds by dev. Demos: demo serialrug | demo clean | demo fresh | demo wallet. Edit live, no restart. See same_dev_tg.py."}
    add = json.dumps({"same_dev": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
