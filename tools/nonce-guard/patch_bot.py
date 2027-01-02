"""Apply Nonce Guard Telegram hooks to the live bot files (run from /workspace/telegram)."""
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
need("nonce_guard_tg" not in STATE["s"], "not already patched")
rep('''try:\n    import xcheck                # Dec 24 2026''', '''try:\n    import nonce_guard_tg        # Dec 25 2026: /nonceguard Nonce Guard (config "nonce_guard" mode); a failure here must never stop the bot\nexcept Exception:\n    nonce_guard_tg = None\ntry:\n    import xcheck                # Dec 24 2026''')
rep('''    if EXITLADDER_CMD_RE.match(text.strip()):\n        return None, None\n''', '''    if EXITLADDER_CMD_RE.match(text.strip()):\n        return None, None\n    # /nonceguard (Nonce Guard, Dec 25 2026): members paste a PUBLIC wallet address on purpose to check for a wallet\n    # takeover or durable nonce trap. If someone pastes a secret by mistake, the command handler refuses it (and\n    # deletes it) instead of address moderation acting.\n    if NONCEGUARD_CMD_RE.match(text.strip()):\n        return None, None\n''')
rep("SHIELD_CMD_RE = re.compile(", "NONCEGUARD_CMD_RE = re.compile(r\"(?i)^/nonceguard(?:@\\w+)?(?:\\s|$)\")\nSHIELD_CMD_RE = re.compile(")
rep('''    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''', '''    if nonce_guard_tg is not None and nonce_guard_tg.handles(cmd):   # Dec 25 2026: /nonceguard (False while mode is off = unknown command)\n        try:\n            handled = nonce_guard_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)\n        except Exception as e:\n            log("nonce_guard_error", error=redact(f"{type(e).__name__}: {e}"))\n            return True\n        if handled:\n            return True\n    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''')
rep('''        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''', '''        if nonce_guard_tg is not None and str(_cb.get("data") or "").startswith("nonceguard:"):   # Dec 25 2026: /tools menu -> Nonce Guard how-to\n            try:\n                nonce_guard_tg.on_menu_callback(sys.modules[__name__], _cb)\n            except Exception as e:\n                log("nonce_guard_callback_error", error=redact(f"{type(e).__name__}: {e}"))\n            return\n        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''')
open(p, 'w').write(STATE["s"])

p = 'free_tools_menu.py'
STATE["s"] = open(p).read()
rep('''def menu_buttons():''', '''def nonceguard_on():\n    """Show the Nonce Guard entry only while nonce_guard.mode is public (read live from config.json)."""\n    try:\n        import nonce_guard_tg\n        return nonce_guard_tg.is_on()\n    except Exception:\n        return False\n\n\ndef menu_buttons():''')
rep('''        rows.append([dict(exit_ladder_tg.MENU_BUTTON)])\n    return''', '''        rows.append([dict(exit_ladder_tg.MENU_BUTTON)])\n    if nonceguard_on():\n        import nonce_guard_tg\n        rows.append([dict(nonce_guard_tg.MENU_BUTTON)])\n    return''')
old_line = [ln for ln in STATE["s"].split("\n") if "Exit Ladder: /exitladder <bankroll> <risk%>" in ln]
need(len(old_line) == 1, "Exit Ladder menu text line")
rep(old_line[0] + "\n", old_line[0] + "\n" + '''    if nonceguard_on():\n        lines += ["", "\\U0001F570\\uFE0F Nonce Guard: /nonceguard <public wallet> \\u2014 wallet takeover + durable nonce trap check."]\n''')
open(p, 'w').write(STATE["s"])

p = 'config.json'
raw = open(p).read()
c = json.loads(raw)
need('nonce_guard' not in c, "nonce_guard not already in config")
c['nonce_guard'] = {"mode": "public", "user_cooldown_seconds": 20, "_note": "Nonce Guard (/nonceguard + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Edit live, no restart. See nonce_guard_tg.py. /nonce stays the older Phase 16 check."}
indent = 2 if raw.startswith('{\n  ') else None
open(p, 'w').write(json.dumps(c, indent=indent, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))
print("patched")
