"""Apply Volume X-Ray Telegram hooks to the live bot files (run from /workspace/telegram)."""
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
need("volume_xray_tg" not in STATE["s"], "not already patched")
rep('''try:\n    import xcheck                # Dec 24 2026''', '''try:\n    import volume_xray_tg        # Dec 25 2026: /vol /volxray /wash Volume X-Ray (config "volume_xray" mode); a failure here must never stop the bot\nexcept Exception:\n    volume_xray_tg = None\ntry:\n    import xcheck                # Dec 24 2026''')
rep('''    if STAKECHECK_CMD_RE.match(text.strip()):\n        return None, None\n''', '''    if STAKECHECK_CMD_RE.match(text.strip()):\n        return None, None\n    # /vol, /volxray and /wash (Volume X-Ray, Dec 25 2026): members paste a PUBLIC token mint on purpose to check\n    # whether its volume looks organic or wash-traded, so address moderation is skipped and the command handler answers.\n    if VOLXRAY_CMD_RE.match(text.strip()):\n        return None, None\n''')
rep("SHIELD_CMD_RE = re.compile(", "VOLXRAY_CMD_RE = re.compile(r\"(?i)^/(?:vol|volxray|wash)(?:@\\w+)?(?:\\s|$)\")\nSHIELD_CMD_RE = re.compile(")
rep('''    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''', '''    if volume_xray_tg is not None and volume_xray_tg.handles(cmd):   # Dec 25 2026: /vol /volxray /wash (False while mode is off = unknown command)\n        try:\n            handled = volume_xray_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)\n        except Exception as e:\n            log("volume_xray_error", error=redact(f"{type(e).__name__}: {e}"))\n            return True\n        if handled:\n            return True\n    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''')
rep('''        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''', '''        if volume_xray_tg is not None and str(_cb.get("data") or "").startswith("volxray:"):   # Dec 25 2026: /tools menu -> Volume X-Ray how-to\n            try:\n                volume_xray_tg.on_menu_callback(sys.modules[__name__], _cb)\n            except Exception as e:\n                log("volume_xray_callback_error", error=redact(f"{type(e).__name__}: {e}"))\n            return\n        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''')
open(p, 'w').write(STATE["s"])

p = 'free_tools_menu.py'
STATE["s"] = open(p).read()
rep('''def menu_buttons():''', '''def volxray_on():\n    """Show the Volume X-Ray entry only while volume_xray.mode is public (read live from config.json)."""\n    try:\n        import volume_xray_tg\n        return volume_xray_tg.is_on()\n    except Exception:\n        return False\n\n\ndef menu_buttons():''')
rep('''        rows.append([dict(stake_check_tg.MENU_BUTTON)])\n    return''', '''        rows.append([dict(stake_check_tg.MENU_BUTTON)])\n    if volxray_on():\n        import volume_xray_tg\n        rows.append([dict(volume_xray_tg.MENU_BUTTON)])\n    return''')
old_line = [ln for ln in STATE["s"].split("\n") if "Stake Check: /stake <wallet, stake account or validator>" in ln]
need(len(old_line) == 1, "Stake Check menu text line")
rep(old_line[0] + "\n", old_line[0] + "\n" + '''    if volxray_on():\n        lines += ["", "\\U0001F52C Volume X-Ray: /vol <token mint or ticker> \\u2014 see if a token's trading volume looks real (organic) or fake (wash-traded by bots), from its last 300 trades: unique wallets, top-wallet share, ping-pong loops, copy-paste trade sizes, buy/sell balance, volume vs liquidity (aliases /volxray, /wash). Public mint only, never your seed phrase."]\n''')
open(p, 'w').write(STATE["s"])

p = 'config.json'
raw = open(p).read()
c = json.loads(raw)
need('volume_xray' not in c, "volume_xray not already in config")
c['volume_xray'] = {"mode": "public", "user_cooldown_seconds": 20, "_note": "Volume X-Ray (/vol, aliases /volxray /wash, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Edit live, no restart. See volume_xray_tg.py."}
indent = 2 if raw.startswith('{\n  ') else None
open(p, 'w').write(json.dumps(c, indent=indent, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))
print("patched")
