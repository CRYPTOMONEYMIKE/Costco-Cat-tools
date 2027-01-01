"""Apply Exit Ladder Telegram hooks to the live bot files (run from /workspace/telegram)."""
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
need("exit_ladder_tg" not in STATE["s"], "not already patched")
rep('''try:\n    import xcheck                # Dec 24 2026''', '''try:\n    import exit_ladder_tg        # Dec 25 2026: /exitladder /ladder Exit Ladder (config "exit_ladder" mode); a failure here must never stop the bot\nexcept Exception:\n    exit_ladder_tg = None\ntry:\n    import xcheck                # Dec 24 2026''')
rep('''    if FEETRAIL_CMD_RE.match(text.strip()):\n        return None, None\n''', '''    if FEETRAIL_CMD_RE.match(text.strip()):\n        return None, None\n    # /exitladder and /ladder (Exit Ladder, Dec 25 2026): an offline position-size / take-profit planner. If someone\n    # pastes a secret by mistake, the command handler refuses it (and deletes it) instead of address moderation acting.\n    if EXITLADDER_CMD_RE.match(text.strip()):\n        return None, None\n''')
rep("SHIELD_CMD_RE = re.compile(", "EXITLADDER_CMD_RE = re.compile(r\"(?i)^/(?:exitladder|ladder)(?:@\\w+)?(?:\\s|$)\")\nSHIELD_CMD_RE = re.compile(")
rep('''    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''', '''    if exit_ladder_tg is not None and exit_ladder_tg.handles(cmd):   # Dec 25 2026: /exitladder /ladder (False while mode is off = unknown command)\n        try:\n            handled = exit_ladder_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)\n        except Exception as e:\n            log("exit_ladder_error", error=redact(f"{type(e).__name__}: {e}"))\n            return True\n        if handled:\n            return True\n    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''')
rep('''        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''', '''        if exit_ladder_tg is not None and str(_cb.get("data") or "").startswith("exitladder:"):   # Dec 25 2026: /tools menu -> Exit Ladder how-to\n            try:\n                exit_ladder_tg.on_menu_callback(sys.modules[__name__], _cb)\n            except Exception as e:\n                log("exit_ladder_callback_error", error=redact(f"{type(e).__name__}: {e}"))\n            return\n        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''')
open(p, 'w').write(STATE["s"])

p = 'free_tools_menu.py'
STATE["s"] = open(p).read()
rep('''def menu_buttons():''', '''def exitladder_on():\n    """Show the Exit Ladder entry only while exit_ladder.mode is public (read live from config.json)."""\n    try:\n        import exit_ladder_tg\n        return exit_ladder_tg.is_on()\n    except Exception:\n        return False\n\n\ndef menu_buttons():''')
rep('''        rows.append([dict(fee_trail_tg.MENU_BUTTON)])\n    return''', '''        rows.append([dict(fee_trail_tg.MENU_BUTTON)])\n    if exitladder_on():\n        import exit_ladder_tg\n        rows.append([dict(exit_ladder_tg.MENU_BUTTON)])\n    return''')
# /tools was 3,972 chars (3,997 UTF-16 units) after Fee Trail. Telegram counts UTF-16 units (limit 4,096),
# so drop the repeated "Public ... only, never your seed phrase." tails (the menu header already says
# "never share your seed phrase") to keep /tools cleanly under the limit with room for the next tools.
for tail in (" Public address only, never your seed phrase.", " Public mint only, never your seed phrase.",
             " Public Program ID only, never your seed phrase.", " Public ticker or address only, never your seed phrase."):
    need(tail in STATE["s"], "compact tail " + tail)
    STATE["s"] = STATE["s"].replace(tail, "")
old_line = [ln for ln in STATE["s"].split("\n") if "Fee Trail: /feetrail <coin mint>" in ln]
need(len(old_line) == 1, "Fee Trail menu text line")
rep(old_line[0] + "\n", old_line[0] + "\n" + '''    if exitladder_on():\n        lines += ["", "\\U0001FA9C Exit Ladder: /exitladder <bankroll> <risk%> \\u2014 plan position size + take-profit ladder (alias /ladder)."]\n''')
open(p, 'w').write(STATE["s"])

p = 'config.json'
raw = open(p).read()
c = json.loads(raw)
need('exit_ladder' not in c, "exit_ladder not already in config")
c['exit_ladder'] = {"mode": "public", "user_cooldown_seconds": 10, "_note": "Exit Ladder (/exitladder, alias /ladder, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Edit live, no restart. See exit_ladder_tg.py."}
indent = 2 if raw.startswith('{\n  ') else None
open(p, 'w').write(json.dumps(c, indent=indent, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))
print("patched")
