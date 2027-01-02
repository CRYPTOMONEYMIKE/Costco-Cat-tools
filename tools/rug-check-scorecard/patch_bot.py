#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Rug-Check Scorecard (refuses if already patched).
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
if "rug_check_scorecard_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import bubble_xray_tg        # Dec 25 2026: /bubblexray /bubbles Holder Bubble Map & Bundle X-Ray (config "bubble_xray" mode); a failure here must never stop the bot''',
     '''try:
    import rug_check_scorecard_tg  # Dec 25 2026: /rugscore /ruggrade Rug-Check Scorecard (config "rug_check_scorecard" mode); a failure here must never stop the bot
except Exception:
    rug_check_scorecard_tg = None
try:
    import bubble_xray_tg        # Dec 25 2026: /bubblexray /bubbles Holder Bubble Map & Bundle X-Ray (config "bubble_xray" mode); a failure here must never stop the bot'''),
    ('''    # /bubblexray and /bubbles (Holder Bubble Map & Bundle X-Ray, Dec 25 2026): members paste a PUBLIC token mint or a
''',
     '''    # /rugscore and /ruggrade (Rug-Check Scorecard, Dec 25 2026): members paste a PUBLIC token mint or a
    # RugCheck / DexScreener / Solscan link on purpose to grade a token, so address/link moderation is skipped and the
    # command handler answers with the scorecard. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if RUGSCORE_CMD_RE.match(text.strip()):
        return None, None
    # /bubblexray and /bubbles (Holder Bubble Map & Bundle X-Ray, Dec 25 2026): members paste a PUBLIC token mint or a
'''),
    ('''LAUNCHRADAR_CMD_RE = re.compile(r"(?i)^/(?:launchradar|firstradar)(?:@\\w+)?(?:\\s|$)")
''',
     '''LAUNCHRADAR_CMD_RE = re.compile(r"(?i)^/(?:launchradar|firstradar)(?:@\\w+)?(?:\\s|$)")
RUGSCORE_CMD_RE = re.compile(r"(?i)^/(?:rugscore|ruggrade)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if bubble_xray_tg is not None and bubble_xray_tg.handles(cmd):   # Dec 25 2026: /bubblexray /bubbles (False while mode is off = unknown command)
''',
     '''    if rug_check_scorecard_tg is not None and rug_check_scorecard_tg.handles(cmd):   # Dec 25 2026: /rugscore /ruggrade (False while mode is off = unknown command)
        try:
            handled = rug_check_scorecard_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("rug_check_scorecard_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if bubble_xray_tg is not None and bubble_xray_tg.handles(cmd):   # Dec 25 2026: /bubblexray /bubbles (False while mode is off = unknown command)
'''),
    ('''    if bubble_xray_tg is not None:   # Dec 25 2026: /bubblexray pasted secrets are never stored verbatim
''',
     '''    if rug_check_scorecard_tg is not None:   # Dec 25 2026: /rugscore pasted secrets are never stored verbatim
        try:
            _rcs = rug_check_scorecard_tg.redact_for_log(text)
            if _rcs is not None:
                text = _rcs
        except Exception as e:
            sys.stderr.write("rug_check_scorecard log redaction failed: %s\\n" % type(e).__name__)
    if bubble_xray_tg is not None:   # Dec 25 2026: /bubblexray pasted secrets are never stored verbatim
'''),
    ('''        if bubble_xray_tg is not None and str(_cb.get("data") or "").startswith("bubblexray:"):   # Dec 25 2026: /tools menu -> Bubble X-Ray how-to
''',
     '''        if rug_check_scorecard_tg is not None and str(_cb.get("data") or "").startswith("rugscore:"):   # Dec 25 2026: /tools menu -> Rug-Check Scorecard how-to
            try:
                rug_check_scorecard_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("rug_check_scorecard_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if bubble_xray_tg is not None and str(_cb.get("data") or "").startswith("bubblexray:"):   # Dec 25 2026: /tools menu -> Bubble X-Ray how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "rugscore_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def rugscore_on():
    """Show the Rug-Check Scorecard entry only while rug_check_scorecard.mode is public (read live from config.json)."""
    try:
        import rug_check_scorecard_tg
        return rug_check_scorecard_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if copyaudit_on():
        import copy_audit_tg
        rows.append([dict(copy_audit_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if copyaudit_on():
        import copy_audit_tg
        rows.append([dict(copy_audit_tg.MENU_BUTTON)])
    if rugscore_on():
        import rug_check_scorecard_tg
        rows.append([dict(rug_check_scorecard_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "rug_check_scorecard" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 20,
               "_note": "Rug-Check Scorecard (/rugscore, alias /ruggrade, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only plain-English A-F safety grade for a Solana token from 5 checks (mint & freeze authority, top holders & insiders, liquidity & LP lock, token age & trading, creator & risk flags). Uses public RugCheck and DexScreener data. Accepts mint, RugCheck/DexScreener/Solscan/Birdeye/explorer token links, demo usdc|mid|high. Edit live, no restart. See rug_check_scorecard_tg.py. /scorecard stays the Caller Receipts alias of /ledger; /rugscan stays Portfolio Rug Scan."}
    add = json.dumps({"rug_check_scorecard": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
