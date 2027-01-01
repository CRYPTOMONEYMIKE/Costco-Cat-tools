import json
p='bot.py'; s=open(p).read()
def rep(old, new, count=1):
    global s
    assert s.count(old)==count, (old, s.count(old))
    s=s.replace(old,new)
rep('''try:\n    import xcheck                # Dec 24 2026''', '''try:\n    import honest_bags_tg        # Dec 25 2026: /bags /honestbags /realvalue Honest Bags (config "honest_bags" mode); a failure here must never stop the bot\nexcept Exception:\n    honest_bags_tg = None\ntry:\n    import xcheck                # Dec 24 2026''')
rep('''    if STOCK_CMD_RE.match(text.strip()):\n        return None, None\n''', '''    if STOCK_CMD_RE.match(text.strip()):\n        return None, None\n    # /bags, /honestbags and /realvalue (Honest Bags, Dec 25 2026): members paste their PUBLIC wallet address on\n    # purpose to see paper value vs real exit value, so address moderation is skipped and the command handler answers.\n    if BAGS_CMD_RE.match(text.strip()):\n        return None, None\n''')
rep("SHIELD_CMD_RE = re.compile(" , "BAGS_CMD_RE = re.compile(r\"(?i)^/(?:bags|honestbags|realvalue)(?:@\\w+)?(?:\\s|$)\")\nSHIELD_CMD_RE = re.compile(")
rep('''    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''', '''    if honest_bags_tg is not None and honest_bags_tg.handles(cmd):   # Dec 25 2026: /bags /honestbags /realvalue (False while mode is off = unknown command)\n        try:\n            handled = honest_bags_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)\n        except Exception as e:\n            log("honest_bags_error", error=redact(f"{type(e).__name__}: {e}"))\n            return True\n        if handled:\n            return True\n    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger''')
rep('''        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''', '''        if honest_bags_tg is not None and str(_cb.get("data") or "").startswith("bags:"):   # Dec 25 2026: /tools menu -> Honest Bags how-to\n            try:\n                honest_bags_tg.on_menu_callback(sys.modules[__name__], _cb)\n            except Exception as e:\n                log("honest_bags_callback_error", error=redact(f"{type(e).__name__}: {e}"))\n            return\n        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):''')
open(p,'w').write(s)

p='free_tools_menu.py'; s=open(p).read()
rep('''def menu_buttons():''', '''def bags_on():\n    """Show the Honest Bags entry only while honest_bags.mode is public (read live from config.json)."""\n    try:\n        import honest_bags_tg\n        return honest_bags_tg.is_on()\n    except Exception:\n        return False\n\n\ndef menu_buttons():''')
rep('''    if stock_on():\n        import stock_check_tg\n        rows.append([dict(stock_check_tg.MENU_BUTTON)])\n    return''', '''    if stock_on():\n        import stock_check_tg\n        rows.append([dict(stock_check_tg.MENU_BUTTON)])\n    if bags_on():\n        import honest_bags_tg\n        rows.append([dict(honest_bags_tg.MENU_BUTTON)])\n    return''')
rep('''(example: /stock TSLAx)."]\n''', '''(example: /stock TSLAx)."]\n    if bags_on():\n        lines += ["", "\\U0001F392 Honest Bags: /bags <public wallet> \\u2014 see a wallet's paper value vs what it could really get if sold right now, after liquidity and price impact (aliases /honestbags, /realvalue). Public address only, never your seed phrase."]\n''')
open(p,'w').write(s)

p='config.json'; raw=open(p).read(); c=json.loads(raw)
assert 'honest_bags' not in c
c['honest_bags']={"mode": "public", "user_cooldown_seconds": 30, "_note": "Honest Bags (/bags, aliases /honestbags /realvalue, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. Edit live, no restart. See honest_bags_tg.py."}
indent = 2 if raw.startswith('{\n  ') else None
open(p,'w').write(json.dumps(c, indent=indent, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))
print("patched")
