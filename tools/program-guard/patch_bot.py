"""Apply Program Guard Telegram hooks to the live bot files (run from /workspace/telegram)."""
import json
p = 'bot.py'; s = open(p).read()


def rep(old, new, count=1):
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


rep('''try:\n    import xcheck                # Dec 24 2026''', '''try:\n    import program_guard_tg      # Dec 25 2026: /program /programguard /pguard Program Guard (config "program_guard" mode); a failure here must never stop the bot\nexcept Exception:\n    program_guard_tg = None\ntry:\n    import xcheck                # Dec 24 2026''')
rep('''    if BAGS_CMD_RE.match(text.strip()):\n        return None, None\n''', '''    if BAGS_CMD_RE.match(text.strip()):\n        return None, None\n    # /program, /programguard and /pguard (Program Guard, Dec 25 2026): members paste a PUBLIC Program ID on\n    # purpose to see who can change that app, so address moderation is skipped and the command handler answers.\n    if PGUARD_CMD_RE.match(text.strip()):\n        return None, None\n''')
rep("SHIELD_CMD_RE = re.compile(", "PGUARD_CMD_RE = re.compile(r\"(?i)^/(?:program|programguard|pguard)(?:@\\w+)?(?:\\s|$)\")\nSHIELD_CMD_RE = re.compile(")
rep('''    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''', '''    if program_guard_tg is not None and program_guard_tg.handles(cmd):   # Dec 25 2026: /program /programguard /pguard (False while mode is off = unknown command)\n        try:\n            handled = program_guard_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)\n        except Exception as e:\n            log("program_guard_error", error=redact(f"{type(e).__name__}: {e}"))\n            return True\n        if handled:\n            return True\n    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''')
rep('''        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''', '''        if program_guard_tg is not None and str(_cb.get("data") or "").startswith("pguard:"):   # Dec 25 2026: /tools menu -> Program Guard how-to\n            try:\n                program_guard_tg.on_menu_callback(sys.modules[__name__], _cb)\n            except Exception as e:\n                log("program_guard_callback_error", error=redact(f"{type(e).__name__}: {e}"))\n            return\n        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''')
open(p, 'w').write(s)

p = 'free_tools_menu.py'; s = open(p).read()
rep('''def menu_buttons():''', '''def pguard_on():\n    """Show the Program Guard entry only while program_guard.mode is public (read live from config.json)."""\n    try:\n        import program_guard_tg\n        return program_guard_tg.is_on()\n    except Exception:\n        return False\n\n\ndef menu_buttons():''')
rep('''        rows.append([dict(honest_bags_tg.MENU_BUTTON)])\n    return''', '''        rows.append([dict(honest_bags_tg.MENU_BUTTON)])\n    if pguard_on():\n        import program_guard_tg\n        rows.append([dict(program_guard_tg.MENU_BUTTON)])\n    return''')
old_line = [ln for ln in s.split("\n") if "Honest Bags: /bags <public wallet>" in ln]
assert len(old_line) == 1
rep(old_line[0] + "\n", old_line[0] + "\n" + '''    if pguard_on():\n        lines += ["", "\\U0001F6E1\\uFE0F Program Guard: /program <Program ID> \\u2014 see if a Solana app's code is frozen forever, or who can still change it: one wallet, or a multisig / program admin (aliases /programguard, /pguard). Public Program ID only, never your seed phrase."]\n''')
open(p, 'w').write(s)

p = 'config.json'; raw = open(p).read(); c = json.loads(raw)
assert 'program_guard' not in c
c['program_guard'] = {"mode": "public", "user_cooldown_seconds": 20, "_note": "Program Guard (/program, aliases /programguard /pguard, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Edit live, no restart. See program_guard_tg.py."}
indent = 2 if raw.startswith('{\n  ') else None
open(p, 'w').write(json.dumps(c, indent=indent, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))
print("patched")
