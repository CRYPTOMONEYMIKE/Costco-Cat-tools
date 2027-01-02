"""Apply LST Peg Telegram hooks to the live bot files (run from /workspace/telegram). Already applied on Dec 25 2026;
kept for the record and for re-applying onto the backed-up pre-change files."""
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
rep('''try:\n    import xcheck                # Dec 24 2026''', '''try:\n    import lst_peg_tg            # Dec 25 2026: /lst /lstpeg LST Peg Check (config "lst_peg" mode); a failure here must never stop the bot\nexcept Exception:\n    lst_peg_tg = None\ntry:\n    import xcheck                # Dec 24 2026''')
rep('''    if PGUARD_CMD_RE.match(text.strip()):\n        return None, None\n''', '''    if PGUARD_CMD_RE.match(text.strip()):\n        return None, None\n    # /lst and /lstpeg (LST Peg Check, Dec 25 2026): members paste a PUBLIC LST mint or stake pool address on\n    # purpose to check its peg, so address moderation is skipped and the command handler answers.\n    if LSTPEG_CMD_RE.match(text.strip()):\n        return None, None\n''')
rep("SHIELD_CMD_RE = re.compile(", "LSTPEG_CMD_RE = re.compile(r\"(?i)^/(?:lst|lstpeg)(?:@\\w+)?(?:\\s|$)\")\nSHIELD_CMD_RE = re.compile(")
rep('''    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''', '''    if lst_peg_tg is not None and lst_peg_tg.handles(cmd):   # Dec 25 2026: /lst /lstpeg (False while mode is off = unknown command)\n        try:\n            handled = lst_peg_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)\n        except Exception as e:\n            log("lst_peg_error", error=redact(f"{type(e).__name__}: {e}"))\n            return True\n        if handled:\n            return True\n    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''')
rep('''        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''', '''        if lst_peg_tg is not None and str(_cb.get("data") or "").startswith("lstpeg:"):   # Dec 25 2026: /tools menu -> LST Peg how-to\n            try:\n                lst_peg_tg.on_menu_callback(sys.modules[__name__], _cb)\n            except Exception as e:\n                log("lst_peg_callback_error", error=redact(f"{type(e).__name__}: {e}"))\n            return\n        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''')
open(p, 'w').write(STATE["s"])

p = 'free_tools_menu.py'
STATE["s"] = open(p).read()
rep('''def menu_buttons():''', '''def lstpeg_on():\n    """Show the LST Peg Check entry only while lst_peg.mode is public (read live from config.json)."""\n    try:\n        import lst_peg_tg\n        return lst_peg_tg.is_on()\n    except Exception:\n        return False\n\n\ndef menu_buttons():''')
rep('''        rows.append([dict(program_guard_tg.MENU_BUTTON)])\n    return''', '''        rows.append([dict(program_guard_tg.MENU_BUTTON)])\n    if lstpeg_on():\n        import lst_peg_tg\n        rows.append([dict(lst_peg_tg.MENU_BUTTON)])\n    return''')
old_line = [ln for ln in STATE["s"].split("\n") if "Program Guard: /program <Program ID>" in ln]
need(len(old_line) == 1, "Program Guard menu text line")
rep(old_line[0] + "\n", old_line[0] + "\n" + '''    if lstpeg_on():\n        lines += ["", "\\U0001F4C8 LST Peg Check: /lst [ticker or mint] \\u2014 see if a staked SOL token (JitoSOL, mSOL, bSOL...) is trading at what it can redeem, and compare Sell Now vs Unstake (alias /lstpeg). Just /lst shows all. Public ticker or address only, never your seed phrase."]\n''')
open(p, 'w').write(STATE["s"])

p = 'config.json'
raw = open(p).read()
c = json.loads(raw)
need('lst_peg' not in c, "lst_peg not already in config")
c['lst_peg'] = {"mode": "public", "user_cooldown_seconds": 20, "_note": "LST Peg Check (/lst, alias /lstpeg, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Edit live, no restart. See lst_peg_tg.py."}
indent = 2 if raw.startswith('{\n  ') else None
open(p, 'w').write(json.dumps(c, indent=indent, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))
print("patched")
