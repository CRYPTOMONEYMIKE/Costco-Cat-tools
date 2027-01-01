#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for What Is This Address? (refuses if already patched).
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
if "what_address_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import paired_with_tg  # Dec 26 2026: /pairedwith /quotepair Paired-With Check (config "paired_with" mode); a failure here must never stop the bot''',
     '''try:
    import what_address_tg  # Dec 26 2026: /whataddress /addresstype What Is This Address? (config "what_address" mode); a failure here must never stop the bot
except Exception:
    what_address_tg = None
try:
    import paired_with_tg  # Dec 26 2026: /pairedwith /quotepair Paired-With Check (config "paired_with" mode); a failure here must never stop the bot'''),
    ('''    # /pairedwith and /quotepair (Paired-With Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
''',
     '''    # /whataddress and /addresstype (What Is This Address?, Dec 26 2026): members paste an address, .sol name or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if WHAT_ADDRESS_CMD_RE.match(text.strip()):
        return None, None
    # /pairedwith and /quotepair (Paired-With Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
'''),
    ('''PAIRED_WITH_CMD_RE = re.compile(r"(?i)^/(?:pairedwith|quotepair)(?:@\\w+)?(?:\\s|$)")
''',
     '''PAIRED_WITH_CMD_RE = re.compile(r"(?i)^/(?:pairedwith|quotepair)(?:@\\w+)?(?:\\s|$)")
WHAT_ADDRESS_CMD_RE = re.compile(r"(?i)^/(?:whataddress|addresstype)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if paired_with_tg is not None and paired_with_tg.handles(cmd):   # Dec 26 2026: /pairedwith /quotepair (False while mode is off = unknown command)
''',
     '''    if what_address_tg is not None and what_address_tg.handles(cmd):   # Dec 26 2026: /whataddress /addresstype (False while mode is off = unknown command)
        try:
            handled = what_address_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("what_address_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if paired_with_tg is not None and paired_with_tg.handles(cmd):   # Dec 26 2026: /pairedwith /quotepair (False while mode is off = unknown command)
'''),
    ('''    if paired_with_tg is not None:   # Dec 26 2026: /pairedwith pasted secrets are never stored verbatim
''',
     '''    if what_address_tg is not None:   # Dec 26 2026: /whataddress pasted secrets are never stored verbatim
        try:
            _wa = what_address_tg.redact_for_log(text)
            if _wa is not None:
                text = _wa
        except Exception as e:
            sys.stderr.write("what_address log redaction failed: %s\\n" % type(e).__name__)
    if paired_with_tg is not None:   # Dec 26 2026: /pairedwith pasted secrets are never stored verbatim
'''),
    ('''        if paired_with_tg is not None and str(_cb.get("data") or "").startswith("pairedwith:"):   # Dec 26 2026: /tools menu button -> Paired-With Check
''',
     '''        if what_address_tg is not None and str(_cb.get("data") or "").startswith("whataddress:"):   # Dec 26 2026: /tools menu button -> What Is This Address?
            try:
                what_address_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("what_address_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if paired_with_tg is not None and str(_cb.get("data") or "").startswith("pairedwith:"):   # Dec 26 2026: /tools menu button -> Paired-With Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "whataddress_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def pairedwith_on():
''',
     '''def whataddress_on():
    """Show the What Is This Address? entry only while what_address.mode is public (read live from config.json)."""
    try:
        import what_address_tg
        return what_address_tg.is_on()
    except Exception:
        return False


def pairedwith_on():
'''),
    ('''    if pairedwith_on():
        import paired_with_tg
        rows.append([dict(paired_with_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if pairedwith_on():
        import paired_with_tg
        rows.append([dict(paired_with_tg.MENU_BUTTON)])
    if whataddress_on():
        import what_address_tg
        rows.append([dict(what_address_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "what_address" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "What Is This Address? (/whataddress, alias /addresstype, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given one Solana address (coin mint, pool, wallet, token account, pump fee account, program or other account), a .sol name, or a Solscan / Solana Explorer / DexScreener / Pump.fun / Birdeye link, says exactly what kind of thing the address is and which coin it belongs to. Verdict: THIS IS A COIN / THIS IS A POOL, NOT THE COIN / THIS IS A WALLET / THIS IS A TOKEN ACCOUNT / PUMP FEE ACCOUNT / PROGRAM / OTHER ACCOUNT / COULD NOT CHECK. Demos: demo mint | demo pool | demo wallet | demo token-account | demo fee-account | demo program | demo empty. Information only, NFA. Edit live, no restart. See what_address_tg.py."}
    add = json.dumps({"what_address": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
