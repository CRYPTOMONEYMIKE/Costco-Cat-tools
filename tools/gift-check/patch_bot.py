#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Bought or Gifted Check (refuses if already patched).
Usage: patch_bot.py <telegram_dir>

Note: the original patch_bot.py was removed by mistake during scratch cleanup after the deploy. This copy was
rebuilt from the deployed diffs (backups_before_change/ vs the live files) and reproduces the same result."""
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
if "gift_check_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import pair_check_tg  # Dec 26 2026: /paircheck /sidepools Real Pool / Side-Pool Check (config "pair_check" mode); a failure here must never stop the bot''',
     '''try:
    import gift_check_tg  # Dec 26 2026: /giftcheck /boughtor Bought or Gifted Check (config "gift_check" mode); a failure here must never stop the bot
except Exception:
    gift_check_tg = None
try:
    import pair_check_tg  # Dec 26 2026: /paircheck /sidepools Real Pool / Side-Pool Check (config "pair_check" mode); a failure here must never stop the bot'''),
    ('''    # /paircheck and /sidepools (Real Pool / Side-Pool Check, Dec 26 2026): members paste a token mint, pool address or link
''',
     '''    # /giftcheck and /boughtor (Bought or Gifted Check, Dec 26 2026): members paste a public wallet (and maybe a mint) or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if GIFT_CHECK_CMD_RE.match(text.strip()):
        return None, None
    # /paircheck and /sidepools (Real Pool / Side-Pool Check, Dec 26 2026): members paste a token mint, pool address or link
'''),
    ('''PAIR_CHECK_CMD_RE = re.compile(r"(?i)^/(?:paircheck|sidepools)(?:@\\w+)?(?:\\s|$)")
''',
     '''PAIR_CHECK_CMD_RE = re.compile(r"(?i)^/(?:paircheck|sidepools)(?:@\\w+)?(?:\\s|$)")
GIFT_CHECK_CMD_RE = re.compile(r"(?i)^/(?:giftcheck|boughtor)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if pair_check_tg is not None and pair_check_tg.handles(cmd):   # Dec 26 2026: /paircheck /sidepools (False while mode is off = unknown command)
''',
     '''    if gift_check_tg is not None and gift_check_tg.handles(cmd):   # Dec 26 2026: /giftcheck /boughtor (False while mode is off = unknown command)
        try:
            handled = gift_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("gift_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if pair_check_tg is not None and pair_check_tg.handles(cmd):   # Dec 26 2026: /paircheck /sidepools (False while mode is off = unknown command)
'''),
    ('''    if pair_check_tg is not None:   # Dec 26 2026: /paircheck pasted secrets are never stored verbatim
''',
     '''    if gift_check_tg is not None:   # Dec 26 2026: /giftcheck pasted secrets are never stored verbatim
        try:
            _gc = gift_check_tg.redact_for_log(text)
            if _gc is not None:
                text = _gc
        except Exception as e:
            sys.stderr.write("gift_check log redaction failed: %s\\n" % type(e).__name__)
    if pair_check_tg is not None:   # Dec 26 2026: /paircheck pasted secrets are never stored verbatim
'''),
    ('''        if pair_check_tg is not None and str(_cb.get("data") or "").startswith("paircheck:"):   # Dec 26 2026: /tools menu button -> Real Pool / Side-Pool Check
''',
     '''        if gift_check_tg is not None and str(_cb.get("data") or "").startswith("giftcheck:"):   # Dec 26 2026: /tools menu button -> Bought or Gifted Check
            try:
                gift_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("gift_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if pair_check_tg is not None and str(_cb.get("data") or "").startswith("paircheck:"):   # Dec 26 2026: /tools menu button -> Real Pool / Side-Pool Check
'''),
])

menu = TG + "/free_tools_menu.py"
if "giftcheck_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def paircheck_on():
''',
     '''def giftcheck_on():
    """Show the Bought or Gifted Check entry only while gift_check.mode is public (read live from config.json)."""
    try:
        import gift_check_tg
        return gift_check_tg.is_on()
    except Exception:
        return False


def paircheck_on():
'''),
    ('''    if paircheck_on():
        import pair_check_tg
        rows.append([dict(pair_check_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if paircheck_on():
        import pair_check_tg
        rows.append([dict(pair_check_tg.MENU_BUTTON)])
    if giftcheck_on():
        import gift_check_tg
        rows.append([dict(gift_check_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "gift_check" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 30,
               "_note": "Bought or Gifted Check (/giftcheck, alias /boughtor, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Read-only: given a public Solana wallet or Solscan / Solana Explorer account link, optionally followed by one token mint, checks how each held coin first arrived: bought (paid for) or gifted (sent for free), and whether the sender was the coin's creator or a wallet the creator first funded. Verdict: MOSTLY BOUGHT / SOME GIFTS / GIFTED BY THE CREATOR / ONLY JUNK GIFTS / EXCHANGE WALLET / COULD NOT CHECK; single coin: BOUGHT / GIFTED / GIFTED BY THE CREATOR. Demos: demo bought | demo gifted | demo devgift | demo spam | demo partial. Information only, NFA. Edit live, no restart. See gift_check_tg.py."}
    add = json.dumps({"gift_check": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
