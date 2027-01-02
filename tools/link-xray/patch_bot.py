#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Link X-Ray (refuses if already patched).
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
if "link_xray_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import portfolio_scan_tg     # Dec 25 2026: /portscan /rugscan Portfolio Rug-Exposure Scan (config "portfolio_scan" mode); a failure here must never stop the bot''',
     '''try:
    import link_xray_tg          # Dec 25 2026: /linkxray /checklink Link X-Ray (config "link_xray" mode); a failure here must never stop the bot
except Exception:
    link_xray_tg = None
try:
    import portfolio_scan_tg     # Dec 25 2026: /portscan /rugscan Portfolio Rug-Exposure Scan (config "portfolio_scan" mode); a failure here must never stop the bot'''),
    ('''    # /portscan and /rugscan (Portfolio Rug-Exposure Scan, Dec 25 2026): members paste a PUBLIC Solana wallet on purpose
''',
     '''    # /linkxray and /checklink (Link X-Ray, Dec 25 2026): members paste a suspicious link on purpose to see phishing
    # and fake-airdrop signs, so link-based moderation is skipped and the command handler answers with the verdict.
    # If someone pastes a secret by mistake, the command handler refuses it (and deletes it).
    if LINKXRAY_CMD_RE.match(text.strip()):
        return None, None
    # /portscan and /rugscan (Portfolio Rug-Exposure Scan, Dec 25 2026): members paste a PUBLIC Solana wallet on purpose
'''),
    ('''PORTSCAN_CMD_RE = re.compile(r"(?i)^/(?:portscan|rugscan)(?:@\\w+)?(?:\\s|$)")
''',
     '''PORTSCAN_CMD_RE = re.compile(r"(?i)^/(?:portscan|rugscan)(?:@\\w+)?(?:\\s|$)")
LINKXRAY_CMD_RE = re.compile(r"(?i)^/(?:linkxray|checklink)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if portfolio_scan_tg is not None and portfolio_scan_tg.handles(cmd):   # Dec 25 2026: /portscan /rugscan (False while mode is off = unknown command)
''',
     '''    if link_xray_tg is not None and link_xray_tg.handles(cmd):   # Dec 25 2026: /linkxray /checklink (False while mode is off = unknown command)
        try:
            handled = link_xray_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("link_xray_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if portfolio_scan_tg is not None and portfolio_scan_tg.handles(cmd):   # Dec 25 2026: /portscan /rugscan (False while mode is off = unknown command)
'''),
    ('''    if portfolio_scan_tg is not None:   # Dec 25 2026: /portscan pasted secrets are never stored verbatim
''',
     '''    if link_xray_tg is not None:   # Dec 25 2026: /linkxray pasted secrets are never stored verbatim
        try:
            _lx = link_xray_tg.redact_for_log(text)
            if _lx is not None:
                text = _lx
        except Exception as e:
            sys.stderr.write("link_xray log redaction failed: %s\\n" % type(e).__name__)
    if portfolio_scan_tg is not None:   # Dec 25 2026: /portscan pasted secrets are never stored verbatim
'''),
    ('''        if portfolio_scan_tg is not None and str(_cb.get("data") or "").startswith("portscan:"):   # Dec 25 2026: /tools menu -> Portfolio Rug-Exposure Scan how-to
''',
     '''        if link_xray_tg is not None and str(_cb.get("data") or "").startswith("linkxray:"):   # Dec 25 2026: /tools menu -> Link X-Ray how-to
            try:
                link_xray_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("link_xray_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if portfolio_scan_tg is not None and str(_cb.get("data") or "").startswith("portscan:"):   # Dec 25 2026: /tools menu -> Portfolio Rug-Exposure Scan how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "linkxray_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def linkxray_on():
    """Show the Link X-Ray entry only while link_xray.mode is public (read live from config.json)."""
    try:
        import link_xray_tg
        return link_xray_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if portscan_on():
        import portfolio_scan_tg
        rows.append([dict(portfolio_scan_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if portscan_on():
        import portfolio_scan_tg
        rows.append([dict(portfolio_scan_tg.MENU_BUTTON)])
    if linkxray_on():
        import link_xray_tg
        rows.append([dict(link_xray_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "link_xray" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20, "live": True,
               "_note": "Link X-Ray (/linkxray, alias /checklink, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only phishing-link and fake-airdrop inspector. live = DNS, RDAP and pinned HEAD redirect trace with SSRF blocking. Answers defang links. Edit live, no restart. See link_xray_tg.py. /link stays the older Link Check. /xray stays the web-tool shortcut."}
    add = json.dumps({"link_xray": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
