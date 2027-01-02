#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Portfolio Rug-Exposure Scan (refuses if already patched).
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
if "portfolio_scan_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import rent_reclaim_tg       # Dec 25 2026: /rentreclaim /reclaim Rent Reclaim (config "rent_reclaim" mode); a failure here must never stop the bot''',
     '''try:
    import portfolio_scan_tg     # Dec 25 2026: /portscan /rugscan Portfolio Rug-Exposure Scan (config "portfolio_scan" mode); a failure here must never stop the bot
except Exception:
    portfolio_scan_tg = None
try:
    import rent_reclaim_tg       # Dec 25 2026: /rentreclaim /reclaim Rent Reclaim (config "rent_reclaim" mode); a failure here must never stop the bot'''),
    ('''    # /rentreclaim and /reclaim (Rent Reclaim, Dec 25 2026): members paste a PUBLIC Solana wallet on purpose to count
''',
     '''    # /portscan and /rugscan (Portfolio Rug-Exposure Scan, Dec 25 2026): members paste a PUBLIC Solana wallet on purpose
    # to see how much of it sits in rugged, dead or risky coins. If someone pastes a secret by mistake, the command
    # handler refuses it (and deletes it) instead of address moderation acting.
    if PORTSCAN_CMD_RE.match(text.strip()):
        return None, None
    # /rentreclaim and /reclaim (Rent Reclaim, Dec 25 2026): members paste a PUBLIC Solana wallet on purpose to count
'''),
    (r'''RENTRECLAIM_CMD_RE = re.compile(r"(?i)^/(?:rentreclaim|reclaim)(?:@\w+)?(?:\s|$)")
''',
     r'''RENTRECLAIM_CMD_RE = re.compile(r"(?i)^/(?:rentreclaim|reclaim)(?:@\w+)?(?:\s|$)")
PORTSCAN_CMD_RE = re.compile(r"(?i)^/(?:portscan|rugscan)(?:@\w+)?(?:\s|$)")
'''),
    ('''    if rent_reclaim_tg is not None and rent_reclaim_tg.handles(cmd):   # Dec 25 2026: /rentreclaim /reclaim (False while mode is off = unknown command)
''',
     '''    if portfolio_scan_tg is not None and portfolio_scan_tg.handles(cmd):   # Dec 25 2026: /portscan /rugscan (False while mode is off = unknown command)
        try:
            handled = portfolio_scan_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("portfolio_scan_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if rent_reclaim_tg is not None and rent_reclaim_tg.handles(cmd):   # Dec 25 2026: /rentreclaim /reclaim (False while mode is off = unknown command)
'''),
    ('''    if rent_reclaim_tg is not None:   # Dec 25 2026: /rentreclaim pasted secrets are never stored verbatim
''',
     '''    if portfolio_scan_tg is not None:   # Dec 25 2026: /portscan pasted secrets are never stored verbatim
        try:
            _ps = portfolio_scan_tg.redact_for_log(text)
            if _ps is not None:
                text = _ps
        except Exception as e:
            sys.stderr.write("portfolio_scan log redaction failed: %s\\n" % type(e).__name__)
    if rent_reclaim_tg is not None:   # Dec 25 2026: /rentreclaim pasted secrets are never stored verbatim
'''),
    ('''        if rent_reclaim_tg is not None and str(_cb.get("data") or "").startswith("rentreclaim:"):   # Dec 25 2026: /tools menu -> Rent Reclaim how-to
''',
     '''        if portfolio_scan_tg is not None and str(_cb.get("data") or "").startswith("portscan:"):   # Dec 25 2026: /tools menu -> Portfolio Rug-Exposure Scan how-to
            try:
                portfolio_scan_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("portfolio_scan_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if rent_reclaim_tg is not None and str(_cb.get("data") or "").startswith("rentreclaim:"):   # Dec 25 2026: /tools menu -> Rent Reclaim how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "portscan_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def portscan_on():
    """Show the Portfolio Rug-Exposure Scan entry only while portfolio_scan.mode is public (read live from config.json)."""
    try:
        import portfolio_scan_tg
        return portfolio_scan_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if rentreclaim_on():
        import rent_reclaim_tg
        rows.append([dict(rent_reclaim_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if rentreclaim_on():
        import rent_reclaim_tg
        rows.append([dict(rent_reclaim_tg.MENU_BUTTON)])
    if portscan_on():
        import portfolio_scan_tg
        rows.append([dict(portfolio_scan_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "portfolio_scan" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20,
               "_note": "Portfolio Rug-Exposure Scan (/portscan, alias /rugscan, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only scan of a PUBLIC wallet's coins for rug signs, with Wallet Health Grade and Lives Left, plus 3 demo portfolios. Edit live, no restart. See portfolio_scan_tg.py. /portfolio is not an alias (paper-trading /paper portfolio)."}
    add = json.dumps({"portfolio_scan": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
