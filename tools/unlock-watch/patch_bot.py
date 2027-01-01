"""Apply Unlock Watch Telegram hooks to the live bot files (run from /workspace/telegram)."""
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
need("unlock_watch_tg" not in STATE["s"], "not already patched")
rep('''try:\n    import xcheck                # Dec 24 2026''', '''try:\n    import unlock_watch_tg       # Dec 25 2026: /unlockwatch /unlocks Unlock Watch (config "unlock_watch" mode); a failure here must never stop the bot\nexcept Exception:\n    unlock_watch_tg = None\ntry:\n    import xcheck                # Dec 24 2026''')
rep('''    if NONCEGUARD_CMD_RE.match(text.strip()):\n        return None, None\n''', '''    if NONCEGUARD_CMD_RE.match(text.strip()):\n        return None, None\n    # /unlockwatch and /unlocks (Unlock Watch, Dec 25 2026): members paste a PUBLIC token mint on purpose to see lock\n    # vaults and upcoming unlocks. If someone pastes a secret by mistake, the command handler refuses it (and deletes\n    # it) instead of address moderation acting.\n    if UNLOCKWATCH_CMD_RE.match(text.strip()):\n        return None, None\n''')
rep("SHIELD_CMD_RE = re.compile(", "UNLOCKWATCH_CMD_RE = re.compile(r\"(?i)^/(?:unlockwatch|unlocks)(?:@\\w+)?(?:\\s|$)\")\nSHIELD_CMD_RE = re.compile(")
rep('''    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''', '''    if unlock_watch_tg is not None and unlock_watch_tg.handles(cmd):   # Dec 25 2026: /unlockwatch /unlocks (False while mode is off = unknown command)\n        try:\n            handled = unlock_watch_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)\n        except Exception as e:\n            log("unlock_watch_error", error=redact(f"{type(e).__name__}: {e}"))\n            return True\n        if handled:\n            return True\n    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''')
rep('''    if nonce_guard_tg is not None:   # Dec 25 2026: /nonceguard pasted secrets are never stored verbatim''', '''    if unlock_watch_tg is not None:   # Dec 25 2026: /unlockwatch pasted secrets are never stored verbatim\n        try:\n            _uw = unlock_watch_tg.redact_for_log(text)\n            if _uw is not None:\n                text = _uw\n        except Exception as e:\n            sys.stderr.write("unlock_watch log redaction failed: %s\\n" % type(e).__name__)\n    if nonce_guard_tg is not None:   # Dec 25 2026: /nonceguard pasted secrets are never stored verbatim''')
rep('''        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''', '''        if unlock_watch_tg is not None and str(_cb.get("data") or "").startswith("unlockwatch:"):   # Dec 25 2026: /tools menu -> Unlock Watch how-to\n            try:\n                unlock_watch_tg.on_menu_callback(sys.modules[__name__], _cb)\n            except Exception as e:\n                log("unlock_watch_callback_error", error=redact(f"{type(e).__name__}: {e}"))\n            return\n        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''')
open(p, 'w').write(STATE["s"])

p = 'free_tools_menu.py'
STATE["s"] = open(p).read()
rep('''def menu_buttons():''', '''def unlockwatch_on():\n    """Show the Unlock Watch entry only while unlock_watch.mode is public (read live from config.json)."""\n    try:\n        import unlock_watch_tg\n        return unlock_watch_tg.is_on()\n    except Exception:\n        return False\n\n\ndef menu_buttons():''')
rep('''        rows.append([dict(nonce_guard_tg.MENU_BUTTON)])\n    return''', '''        rows.append([dict(nonce_guard_tg.MENU_BUTTON)])\n    if unlockwatch_on():\n        import unlock_watch_tg\n        rows.append([dict(unlock_watch_tg.MENU_BUTTON)])\n    return''')
# No /tools text line for Unlock Watch: the menu text only has room for the one-tap button while keeping
# >= 150 UTF-16 units spare (the Exit Ladder and Nonce Guard suites check that).
open(p, 'w').write(STATE["s"])

p = 'config.json'
raw = open(p).read()
c = json.loads(raw)
need('unlock_watch' not in c, "unlock_watch not already in config")
c['unlock_watch'] = {"mode": "public", "user_cooldown_seconds": 20, "_note": "Unlock Watch (/unlockwatch, alias /unlocks, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Edit live, no restart. See unlock_watch_tg.py. /locks stays the older Phase 13C check."}
indent = 2 if raw.startswith('{\n  ') else None
open(p, 'w').write(json.dumps(c, indent=indent, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))
print("patched")
