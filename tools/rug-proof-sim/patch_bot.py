#!/usr/bin/env python3
"""Patch bot.py, free_tools_menu.py and config.json for Rug-Proof Simulator (refuses if already patched).
Usage: patch_bot.py <telegram_dir>"""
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
if "rug_proof_sim_tg" in open(bot, encoding="utf-8").read():
    raise SystemExit("bot.py already patched")
patch(bot, [
    ('''try:
    import tokenomics_lab_tg  # Dec 25 2026: /tokenomics /fdvlab Tokenomics Lab (config "tokenomics_lab" mode); a failure here must never stop the bot''',
     '''try:
    import rug_proof_sim_tg  # Dec 25 2026: /rugsim /rugproof Rug-Proof Simulator (config "rug_proof_sim" mode); a failure here must never stop the bot
except Exception:
    rug_proof_sim_tg = None
try:
    import tokenomics_lab_tg  # Dec 25 2026: /tokenomics /fdvlab Tokenomics Lab (config "tokenomics_lab" mode); a failure here must never stop the bot'''),
    ('''    # /tokenomics and /fdvlab (Tokenomics Lab, Dec 25 2026): members type token numbers (or paste a PUBLIC mint or link by mistake),
''',
     '''    # /rugsim and /rugproof (Rug-Proof Simulator, Dec 25 2026): members play a practice game and may paste a secret by mistake,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if RUGSIM_CMD_RE.match(text.strip()):
        return None, None
    # /tokenomics and /fdvlab (Tokenomics Lab, Dec 25 2026): members type token numbers (or paste a PUBLIC mint or link by mistake),
'''),
    ('''TOKENOMICS_CMD_RE = re.compile(r"(?i)^/(?:tokenomics|fdvlab)(?:@\\w+)?(?:\\s|$)")
''',
     '''TOKENOMICS_CMD_RE = re.compile(r"(?i)^/(?:tokenomics|fdvlab)(?:@\\w+)?(?:\\s|$)")
RUGSIM_CMD_RE = re.compile(r"(?i)^/(?:rugsim|rugproof)(?:@\\w+)?(?:\\s|$)")
'''),
    ('''    if tokenomics_lab_tg is not None and tokenomics_lab_tg.handles(cmd):   # Dec 25 2026: /tokenomics /fdvlab (False while mode is off = unknown command)
''',
     '''    if rug_proof_sim_tg is not None and rug_proof_sim_tg.handles(cmd):   # Dec 25 2026: /rugsim /rugproof (False while mode is off = unknown command)
        try:
            handled = rug_proof_sim_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("rug_proof_sim_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if tokenomics_lab_tg is not None and tokenomics_lab_tg.handles(cmd):   # Dec 25 2026: /tokenomics /fdvlab (False while mode is off = unknown command)
'''),
    ('''    if tokenomics_lab_tg is not None:   # Dec 25 2026: /tokenomics pasted secrets are never stored verbatim
''',
     '''    if rug_proof_sim_tg is not None:   # Dec 25 2026: /rugsim pasted secrets are never stored verbatim
        try:
            _rps = rug_proof_sim_tg.redact_for_log(text)
            if _rps is not None:
                text = _rps
        except Exception as e:
            sys.stderr.write("rug_proof_sim log redaction failed: %s\\n" % type(e).__name__)
    if tokenomics_lab_tg is not None:   # Dec 25 2026: /tokenomics pasted secrets are never stored verbatim
'''),
    ('''        if tokenomics_lab_tg is not None and str(_cb.get("data") or "").startswith("tokenomics:"):   # Dec 25 2026: /tools menu -> Tokenomics Lab how-to
''',
     '''        if rug_proof_sim_tg is not None and str(_cb.get("data") or "").startswith("rugsim:"):   # Dec 25 2026: /tools menu + game buttons -> Rug-Proof Simulator
            try:
                rug_proof_sim_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("rug_proof_sim_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if tokenomics_lab_tg is not None and str(_cb.get("data") or "").startswith("tokenomics:"):   # Dec 25 2026: /tools menu -> Tokenomics Lab how-to
'''),
])

menu = TG + "/free_tools_menu.py"
if "rugsim_on" in open(menu, encoding="utf-8").read():
    raise SystemExit("free_tools_menu.py already patched")
patch(menu, [
    ('''def menu_buttons():
''',
     '''def rugsim_on():
    """Show the Rug-Proof Simulator entry only while rug_proof_sim.mode is public (read live from config.json)."""
    try:
        import rug_proof_sim_tg
        return rug_proof_sim_tg.is_on()
    except Exception:
        return False


def menu_buttons():
'''),
    ('''    if tokenomics_on():
        import tokenomics_lab_tg
        rows.append([dict(tokenomics_lab_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
''',
     '''    if tokenomics_on():
        import tokenomics_lab_tg
        rows.append([dict(tokenomics_lab_tg.MENU_BUTTON)])
    if rugsim_on():
        import rug_proof_sim_tg
        rows.append([dict(rug_proof_sim_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}
'''),
])

cfgp = TG + "/config.json"
raw = open(cfgp, encoding="utf-8").read()
if "rug_proof_sim" not in json.loads(raw):
    body = raw.rstrip()
    if not body.endswith("}"):
        raise SystemExit("config.json does not end with }")
    body = body[:-1].rstrip()
    section = {"mode": "public", "user_cooldown_seconds": 3,
               "_note": "Rug-Proof Simulator (/rugsim, alias /rugproof, + /tools button). off = ignored for everyone; admins = group admins only; public = everyone. 10-mission fictional crypto-safety practice game with inline A/B/C/D buttons, feedback, retry drills, ranks and a certificate badge. Sub-commands: start, a|b|c|d, next, retry, restart, share, cert, name <display name>. No network calls. Edit live, no restart. See rug_proof_sim_tg.py."}
    add = json.dumps({"rug_proof_sim": section}, indent=2, ensure_ascii=False)
    inner = add[1:-1].strip("\n")
    sep = "" if body.endswith("{") else ","
    out = body + sep + "\n" + inner + "\n}\n"
    json.loads(out)
    open(cfgp, "w", encoding="utf-8").write(out)
print("patched")
