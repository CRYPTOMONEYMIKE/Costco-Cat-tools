"""Apply Stake Check Telegram hooks to the live bot files (run from /workspace/telegram)."""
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
need("stake_check_tg" not in STATE["s"], "not already patched")
rep('''try:\n    import xcheck                # Dec 24 2026''', '''try:\n    import stake_check_tg        # Dec 25 2026: /stake /stakecheck Stake Check (config "stake_check" mode); a failure here must never stop the bot\nexcept Exception:\n    stake_check_tg = None\ntry:\n    import xcheck                # Dec 24 2026''')
rep('''    if LSTPEG_CMD_RE.match(text.strip()):\n        return None, None\n''', '''    if LSTPEG_CMD_RE.match(text.strip()):\n        return None, None\n    # /stake and /stakecheck (Stake Check, Dec 25 2026): members paste a PUBLIC wallet, stake account or validator\n    # address on purpose to check staking health, so address moderation is skipped and the command handler answers.\n    if STAKECHECK_CMD_RE.match(text.strip()):\n        return None, None\n''')
rep("SHIELD_CMD_RE = re.compile(", "STAKECHECK_CMD_RE = re.compile(r\"(?i)^/(?:stake|stakecheck)(?:@\\w+)?(?:\\s|$)\")\nSHIELD_CMD_RE = re.compile(")
rep('''    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''', '''    if stake_check_tg is not None and stake_check_tg.handles(cmd):   # Dec 25 2026: /stake /stakecheck (False while mode is off = unknown command)\n        try:\n            handled = stake_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)\n        except Exception as e:\n            log("stake_check_error", error=redact(f"{type(e).__name__}: {e}"))\n            return True\n        if handled:\n            return True\n    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''')
rep('''        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''', '''        if stake_check_tg is not None and str(_cb.get("data") or "").startswith("stakecheck:"):   # Dec 25 2026: /tools menu -> Stake Check how-to\n            try:\n                stake_check_tg.on_menu_callback(sys.modules[__name__], _cb)\n            except Exception as e:\n                log("stake_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))\n            return\n        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''')
open(p, 'w').write(STATE["s"])

p = 'free_tools_menu.py'
STATE["s"] = open(p).read()
rep('''def menu_buttons():''', '''def stakecheck_on():\n    """Show the Stake Check entry only while stake_check.mode is public (read live from config.json)."""\n    try:\n        import stake_check_tg\n        return stake_check_tg.is_on()\n    except Exception:\n        return False\n\n\ndef menu_buttons():''')
rep('''        rows.append([dict(lst_peg_tg.MENU_BUTTON)])\n    return''', '''        rows.append([dict(lst_peg_tg.MENU_BUTTON)])\n    if stakecheck_on():\n        import stake_check_tg\n        rows.append([dict(stake_check_tg.MENU_BUTTON)])\n    return''')
old_line = [ln for ln in STATE["s"].split("\n") if "LST Peg Check: /lst [ticker or mint]" in ln]
need(len(old_line) == 1, "LST Peg menu text line")
rep(old_line[0] + "\n", old_line[0] + "\n" + '''    if stakecheck_on():\n        lines += ["", "\\U0001FA7A Stake Check: /stake <wallet, stake account or validator> \\u2014 check native SOL stake accounts (state, validator commission, delinquent voting, stake share, withdraw authority, lockup) or a validator's health (alias /stakecheck). Public address only, never your seed phrase."]\n''')
open(p, 'w').write(STATE["s"])

p = 'config.json'
raw = open(p).read()
c = json.loads(raw)
need('stake_check' not in c, "stake_check not already in config")
c['stake_check'] = {"mode": "public", "user_cooldown_seconds": 20, "_note": "Stake Check (/stake, alias /stakecheck, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Edit live, no restart. See stake_check_tg.py."}
indent = 2 if raw.startswith('{\n  ') else None
open(p, 'w').write(json.dumps(c, indent=indent, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))
print("patched")
