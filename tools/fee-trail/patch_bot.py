"""Apply Fee Trail Telegram hooks to the live bot files (run from /workspace/telegram)."""
import json

STATE = {"s": ""}


def rep(old, new, count=1):
    if STATE["s"].count(old) != count:
        raise SystemExit("patch anchor mismatch: %r (%d)" % (old, STATE["s"].count(old)))
    STATE["s"] = STATE["s"].replace(old, new)


def need(cond, what):
    if not cond:
        raise SystemExit("patch precondition failed: " + what)


p = 'bot.py'
STATE["s"] = open(p).read()
need("fee_trail_tg" not in STATE["s"], "not already patched")
rep('''try:\n    import xcheck                # Dec 24 2026''', '''try:\n    import fee_trail_tg          # Dec 25 2026: /feetrail /feetrace Fee Trail (config "fee_trail" mode); a failure here must never stop the bot\nexcept Exception:\n    fee_trail_tg = None\ntry:\n    import xcheck                # Dec 24 2026''')
rep('''    if VOLXRAY_CMD_RE.match(text.strip()):\n        return None, None\n''', '''    if VOLXRAY_CMD_RE.match(text.strip()):\n        return None, None\n    # /feetrail and /feetrace (Fee Trail, Dec 25 2026): members paste a PUBLIC Pump.fun coin mint on purpose to see\n    # who gets paid its creator fees, so address moderation is skipped and the command handler answers.\n    if FEETRAIL_CMD_RE.match(text.strip()):\n        return None, None\n''')
rep("SHIELD_CMD_RE = re.compile(", "FEETRAIL_CMD_RE = re.compile(r\"(?i)^/(?:feetrail|feetrace)(?:@\\w+)?(?:\\s|$)\")\nSHIELD_CMD_RE = re.compile(")
rep('''    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''', '''    if fee_trail_tg is not None and fee_trail_tg.handles(cmd):   # Dec 25 2026: /feetrail /feetrace (False while mode is off = unknown command)\n        try:\n            handled = fee_trail_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)\n        except Exception as e:\n            log("fee_trail_error", error=redact(f"{type(e).__name__}: {e}"))\n            return True\n        if handled:\n            return True\n    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''')
rep('''        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''', '''        if fee_trail_tg is not None and str(_cb.get("data") or "").startswith("feetrail:"):   # Dec 25 2026: /tools menu -> Fee Trail how-to\n            try:\n                fee_trail_tg.on_menu_callback(sys.modules[__name__], _cb)\n            except Exception as e:\n                log("fee_trail_callback_error", error=redact(f"{type(e).__name__}: {e}"))\n            return\n        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''')
open(p, 'w').write(STATE["s"])

p = 'free_tools_menu.py'
STATE["s"] = open(p).read()
rep('''def menu_buttons():''', '''def feetrail_on():\n    """Show the Fee Trail entry only while fee_trail.mode is public (read live from config.json)."""\n    try:\n        import fee_trail_tg\n        return fee_trail_tg.is_on()\n    except Exception:\n        return False\n\n\ndef menu_buttons():''')
rep('''        rows.append([dict(volume_xray_tg.MENU_BUTTON)])\n    return''', '''        rows.append([dict(volume_xray_tg.MENU_BUTTON)])\n    if feetrail_on():\n        import fee_trail_tg\n        rows.append([dict(fee_trail_tg.MENU_BUTTON)])\n    return''')
old_line = [ln for ln in STATE["s"].split("\n") if "Volume X-Ray: /vol <token mint or ticker>" in ln]
need(len(old_line) == 1, "Volume X-Ray menu text line")
rep(old_line[0] + "\n", old_line[0] + "\n" + '''    if feetrail_on():\n        lines += ["", "\\U0001F9FE Fee Trail: /feetrail <coin mint> \\u2014 see who gets paid the creator fees on a Pump.fun coin: one wallet, a fee split (and whether its admin can still change it), or holder rewards, plus unclaimed SOL waiting in the creator vault (alias /feetrace). Public mint only, never your seed phrase."]\n''')
open(p, 'w').write(STATE["s"])

p = 'config.json'
raw = open(p).read()
c = json.loads(raw)
need('fee_trail' not in c, "fee_trail not already in config")
c['fee_trail'] = {"mode": "public", "user_cooldown_seconds": 20, "_note": "Fee Trail (/feetrail, alias /feetrace, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Edit live, no restart. See fee_trail_tg.py."}
indent = 2 if raw.startswith('{\n  ') else None
open(p, 'w').write(json.dumps(c, indent=indent, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))
print("patched")
