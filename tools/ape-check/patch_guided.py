#!/usr/bin/env python3
"""Wire guided_tools (Dec 29 2026) into bot.py, free_tools_menu.py and config.json. Idempotent; re-reads files each run.
Usage: python3 patch_guided.py [config_key=json ...]  (adds each config section only if missing)."""
import os as _os

if _os.environ.get("ALLOW_PATCH_GUIDED") != "1":
    raise SystemExit("patch_guided.py is DISABLED (Dec 29 2026, Kepler #2 review N3): it is an old installer that writes "
                     "incomplete wiring. The guided tools are already wired into the live bot; deploy by copying the module "
                     "files. Never run this on the live bot.")

import json
import os
import shutil
import sys
import time

TG = "/workspace/telegram"
BK = os.path.join(TG, "change-backups", "guided_tools_" + time.strftime("%Y%m%d_%H%M%S"))


def backup(p):
    os.makedirs(BK, exist_ok=True)
    shutil.copy2(p, os.path.join(BK, os.path.basename(p)))


def insert_before(s, anchor, block, marker):
    if marker in s:
        return s, False
    i = s.find(anchor)
    if i < 0:
        raise SystemExit("anchor not found: " + anchor[:80])
    return s[:i] + block + s[i:], True


def main():
    p = os.path.join(TG, "bot.py")
    s = open(p, encoding="utf-8").read()
    orig = s
    s, _ = insert_before(s, "try:\n    import phishing_screenshot_tg", (
        "try:\n    import guided_tools  # Dec 29 2026: guided /tools buttons (Wallet Age & Funder Check and newer tools); a failure here must never stop the bot\n"
        "except Exception:\n    guided_tools = None\n"), "import guided_tools  # Dec 29 2026")
    s, _ = insert_before(s, "    if bag_watch_tg is not None and bag_watch_tg.handles(cmd):", (
        "    if guided_tools is not None and guided_tools.handles(cmd):   # Dec 29 2026: guided tools (/walletage and newer)\n"
        "        try:\n            handled = guided_tools.on_command(sys.modules[__name__], st, msg, cmd, rest)\n"
        "        except Exception as e:\n            log(\"guided_tools_error\", error=redact(f\"{type(e).__name__}: {e}\"))\n            return True\n"
        "        if handled:\n            return True\n"), "guided_tools.on_command(")
    s, _ = insert_before(s, "    if bag_watch_tg is not None:   # Dec 29 2026: /bagwatch pasted secrets", (
        "    if guided_tools is not None:   # Dec 29 2026: guided tools pasted secrets are never stored verbatim\n"
        "        try:\n            _gt = guided_tools.redact_for_log(text)\n            if _gt is not None:\n                text = _gt\n"
        "        except Exception as e:\n            sys.stderr.write(\"guided_tools log redaction failed: %s\\n\" % type(e).__name__)\n"), "guided_tools.redact_for_log(")
    s, _ = insert_before(s, "        if bag_watch_tg is not None and str(_cb.get(\"data\") or \"\").startswith(\"bagwatch:\"):", (
        "        if guided_tools is not None and guided_tools.owns_callback(_cb.get(\"data\")):   # Dec 29 2026: /tools guided tool buttons -> open DM prompt\n"
        "            try:\n                guided_tools.on_menu_callback(sys.modules[__name__], _cb)\n"
        "            except Exception as e:\n                log(\"guided_tools_callback_error\", error=redact(f\"{type(e).__name__}: {e}\"))\n            return\n"), "guided_tools.on_menu_callback(")
    s, _ = insert_before(s, "            if phishing_screenshot_tg is not None and \"message\" in upd:   # Dec 28 2026", (
        "            if guided_tools is not None and \"message\" in upd:   # Dec 29 2026: guided tools DM (/start <tool>, the answer to its prompt, /<tool> <input>)\n"
        "                try:\n                    if guided_tools.handle_private(sys.modules[__name__], msg):\n                        return\n"
        "                except Exception as e:\n                    log(\"guided_tools_error\", error=redact(f\"{type(e).__name__}: {e}\"))\n                    return\n"), "guided_tools.handle_private(")
    if s != orig:
        backup(p)
        open(p, "w", encoding="utf-8").write(s)
        print("bot.py patched")
    p = os.path.join(TG, "free_tools_menu.py")
    s = open(p, encoding="utf-8").read()
    anchor = "        rows.append([dict(bag_watch_tg.MENU_BUTTON)])\n"
    if "guided_tools.menu_rows()" not in s:
        i = s.find(anchor)
        if i < 0:
            raise SystemExit("menu anchor not found")
        j = i + len(anchor)
        block = ("    try:   # Dec 29 2026: guided tools, one button each (no extra menu text)\n"
                 "        import guided_tools\n        rows += guided_tools.menu_rows()\n"
                 "    except Exception as e:\n        import sys\n"
                 "        sys.stderr.write(\"guided_tools menu failed: %s\\n\" % type(e).__name__)\n")
        backup(p)
        open(p, "w", encoding="utf-8").write(s[:j] + block + s[j:])
        print("free_tools_menu.py patched")
    p = os.path.join(TG, "config.json")
    raw = open(p, encoding="utf-8").read()
    c = json.loads(raw)
    new = raw
    for arg in sys.argv[1:]:
        k, v = arg.split("=", 1)
        if k in c:
            continue
        body = new.rstrip()
        if not body.endswith("}"):
            raise SystemExit("config.json does not end with }")
        new = body[:-1].rstrip() + ",\n  " + json.dumps(k) + ": " + json.dumps(json.loads(v), ensure_ascii=False) + "\n}\n"
    if new != raw:
        json.loads(new)   # must stay valid JSON
        backup(p)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(new)
        os.replace(tmp, p)
        print("config.json updated")

if __name__ == "__main__":
    main()
