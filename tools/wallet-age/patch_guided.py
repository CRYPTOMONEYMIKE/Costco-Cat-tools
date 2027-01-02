#!/usr/bin/env python3
"""Install or upgrade guided_tools (Dec 29 2026, v3) in bot.py, free_tools_menu.py and config.json.

Idempotent and upgrade-aware: a fresh bot, a v1/v2 install and a current install all end in the same state.
All changes are prepared and validated in memory first (anchors found, Python compiles, JSON parses); only then is
each file backed up and written through a temp file + os.replace(). Nothing is written if any step fails.

Requires these files next to bot.py (copy them first): guided_tools.py, guided_base.py, dm_waiting.py, plus the tool
modules (wallet_age_tg.py, ape_check_tg.py, import_list_tg.py). bag_watch_tg.py imports dm_waiting too.
Usage: python3 patch_guided.py [config_key=json ...]   (adds each config section only if missing)
       PATCH_TG_DIR=/path/to/copy python3 patch_guided.py   (install into a copy, used by the install test)
"""
import os as _os

if _os.environ.get("ALLOW_PATCH_GUIDED") != "1":
    raise SystemExit("patch_guided.py is DISABLED (Dec 29 2026, Kepler #2 review): the guided tools are already wired "
                     "into the live bot. Deploy by copying the module files listed in README 'Deploy'. "
                     "Tests run it on temp copies with ALLOW_PATCH_GUIDED=1; never run it on the live bot.")

import json
import os
import shutil
import sys
import time

TG = os.environ.get("PATCH_TG_DIR") or "/workspace/telegram"
REQUIRED = ("guided_tools.py", "guided_base.py", "dm_waiting.py")

IMPORT_BLOCK = ("try:\n    import guided_tools  # Dec 29 2026: guided /tools buttons (Wallet Age & Funder Check and newer tools); a failure here must never stop the bot\n"
                "except Exception:\n    guided_tools = None\n")
GROUP_BLOCK = ("    if guided_tools is not None and guided_tools.handles(cmd):   # Dec 29 2026: guided tools (/walletage and newer)\n"
               "        try:\n            handled = guided_tools.on_command(sys.modules[__name__], st, msg, cmd, rest)\n"
               "        except Exception as e:\n            log(\"guided_tools_error\", error=redact(f\"{type(e).__name__}: {e}\"))\n            return True\n"
               "        if handled:\n            return True\n")
REDACT_BLOCK = ("    if guided_tools is not None:   # Dec 29 2026: guided tools pasted secrets are never stored verbatim\n"
                "        try:\n            _gt = guided_tools.redact_for_log(text)\n            if _gt is not None:\n                text = _gt\n"
                "        except Exception as e:\n            sys.stderr.write(\"guided_tools log redaction failed: %s\\n\" % type(e).__name__)\n")
CALLBACK_BLOCK = ("        if guided_tools is not None and guided_tools.owns_callback(_cb.get(\"data\")):   # Dec 29 2026: /tools guided tool buttons -> open DM prompt\n"
                  "            try:\n                guided_tools.on_menu_callback(sys.modules[__name__], _cb)\n"
                  "            except Exception as e:\n                log(\"guided_tools_callback_error\", error=redact(f\"{type(e).__name__}: {e}\"))\n            return\n")
DM_BLOCK = ("            if guided_tools is not None and \"message\" in upd:   # Dec 29 2026: guided tools DM (/start <tool>, the answer to its prompt, /<tool> <input>)\n"
            "                try:\n                    if guided_tools.handle_private(sys.modules[__name__], msg):\n                        return\n"
            "                except Exception as e:\n                    log(\"guided_tools_error\", error=redact(f\"{type(e).__name__}: {e}\"))\n                    return\n")
MOD_BLOCK = ("    # Guided /tools commands (/walletage, /whofunded, /apecheck, Dec 29 2026): skip link moderation ONLY for a plain-text\n"
             "    # command from a member allowed to use that tool, followed by exactly one address or one validated explorer link.\n"
             "    # Everything else (extra text/links, hidden links, captions, edits, buttons, admin-only tools) is moderated normally.\n"
             "    if guided_tools is not None:\n        try:\n            if guided_tools.moderation_exempt(sys.modules[__name__], msg):\n                return None, None\n"
             "        except Exception as e:\n            sys.stderr.write(\"guided_tools classify check failed: %s\\n\" % type(e).__name__)\n")
OLD_MOD_LINE = "            if guided_tools.is_tool_command(text):\n"
NEW_MOD_LINE = "            if guided_tools.moderation_exempt(sys.modules[__name__], msg):\n"
MENU_ANCHOR = "        rows.append([dict(bag_watch_tg.MENU_BUTTON)])\n"
MENU_BLOCK = ("    try:   # Dec 29 2026: guided tools, one button each (no extra menu text)\n"
              "        import guided_tools\n        rows += guided_tools.menu_rows()\n"
              "    except Exception as e:\n        import sys\n"
              "        sys.stderr.write(\"guided_tools menu failed: %s\\n\" % type(e).__name__)\n")


class PatchError(Exception):
    pass


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def insert_before(s, anchor, block, marker):
    if marker in s:
        return s
    i = s.find(anchor)
    if i < 0:
        raise PatchError("anchor not found: " + anchor[:80])
    return s[:i] + block + s[i:]


def dm_order(s):
    """Guided tools' DM hook must run BEFORE Bag Watch's (v1 installed it after)."""
    g, b = s.find(DM_BLOCK), s.find("            if bag_watch_tg is not None and \"message\" in upd:")
    if g < 0 or b < 0 or g < b:
        return s
    s = s.replace(DM_BLOCK, "", 1)
    b = s.find("            if bag_watch_tg is not None and \"message\" in upd:")
    return s[:b] + DM_BLOCK + s[b:]


def patch_bot(s):
    s = insert_before(s, "try:\n    import phishing_screenshot_tg", IMPORT_BLOCK, "import guided_tools  # Dec 29 2026")
    s = insert_before(s, "    if bag_watch_tg is not None and bag_watch_tg.handles(cmd):", GROUP_BLOCK, "guided_tools.on_command(")
    s = insert_before(s, "    if bag_watch_tg is not None:   # Dec 29 2026: /bagwatch pasted secrets", REDACT_BLOCK, "guided_tools.redact_for_log(")
    s = insert_before(s, "        if bag_watch_tg is not None and str(_cb.get(\"data\") or \"\").startswith(\"bagwatch:\"):", CALLBACK_BLOCK,
                      "guided_tools.on_menu_callback(")
    s = insert_before(s, "            if phishing_screenshot_tg is not None and \"message\" in upd:   # Dec 28 2026", DM_BLOCK,
                      "guided_tools.handle_private(")
    s = dm_order(s)
    if OLD_MOD_LINE in s:                      # v2 -> v3: narrow the moderation exemption
        s = s.replace(OLD_MOD_LINE, NEW_MOD_LINE)
    s = insert_before(s, "    # /excessrent and /rentexcess (Excess Rent Finder", MOD_BLOCK, "guided_tools.moderation_exempt(")
    return s


def patch_menu(s):
    if "guided_tools.menu_rows()" in s:
        return s
    i = s.find(MENU_ANCHOR)
    if i < 0:
        raise PatchError("menu anchor not found")
    j = i + len(MENU_ANCHOR)
    return s[:j] + MENU_BLOCK + s[j:]


def patch_config(raw, args):
    c = json.loads(raw)
    new = raw
    for arg in args:
        k, v = arg.split("=", 1)
        if k in c:
            continue
        body = new.rstrip()
        if not body.endswith("}"):
            raise PatchError("config.json does not end with }")
        new = body[:-1].rstrip() + ",\n  " + json.dumps(k) + ": " + json.dumps(json.loads(v), ensure_ascii=False) + "\n}\n"
    json.loads(new)
    return new


def write_atomic(p, text, bk):
    os.makedirs(bk, exist_ok=True)
    shutil.copy2(p, os.path.join(bk, os.path.basename(p)))
    tmp = p + ".tmp_guided"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, p)


def main(args):
    missing = [f for f in REQUIRED if not os.path.exists(os.path.join(TG, f))]
    if missing:
        raise PatchError("copy these next to bot.py first: " + ", ".join(missing))
    files = {n: os.path.join(TG, n) for n in ("bot.py", "free_tools_menu.py", "config.json")}
    old = {n: _read(p) for n, p in files.items()}
    new = {"bot.py": patch_bot(old["bot.py"]), "free_tools_menu.py": patch_menu(old["free_tools_menu.py"]),
           "config.json": patch_config(old["config.json"], args)}
    for n in ("bot.py", "free_tools_menu.py"):
        compile(new[n], n, "exec")             # validate before anything is written
    changed = [n for n in files if new[n] != old[n]]
    bk = os.path.join(TG, "change-backups", "guided_tools_" + time.strftime("%Y%m%d_%H%M%S"))
    for n in changed:
        write_atomic(files[n], new[n], bk)
        print(n + " patched")
    if not changed:
        print("already up to date")
    return changed


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except PatchError as e:
        sys.exit("patch_guided: " + str(e) + " (nothing written)")
