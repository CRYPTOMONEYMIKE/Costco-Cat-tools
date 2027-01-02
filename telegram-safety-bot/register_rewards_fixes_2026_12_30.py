#!/usr/bin/env python3
"""Dec 30 2026 v2: $COST Rewards Check fixes. Idempotent anchor edits on the CURRENT live files.
bot.py: start the rewards alert loop at startup (M1). config.json: creator in rewards_check.excluded_wallets (M2)."""
import json
import pathlib
import sys

L = pathlib.Path("/workspace/telegram")
GPSN = "GPSn5yrQYnXfpWBi4jNLPkihzE92SuJtick6uL2o12a7"


def must(c, what):
    if not c:
        sys.exit("ABORT: " + what)


bot = L / "bot.py"
bs = bot.read_text(encoding="utf-8")
CALL = "rewards_check_tg.start_loop(sys.modules[__name__])"
if CALL not in bs:
    anchor = '        log("holder_tracker_start_error", error=redact(f"{type(e).__name__}: {e}"))\n'
    must(bs.count(anchor) == 1, "bot.py holder_tracker startup anchor")
    block = ('    try:   # Dec 30 2026: $COST Rewards Check line alerts keep running after restarts (admins-only /rewards; '
             'no-op when off or dry-run)\n'
             '        import rewards_check_tg\n'
             '        ' + CALL + '\n'
             '    except Exception as e:\n'
             '        log("rewards_check_start_error", error=redact(f"{type(e).__name__}: {e}"))\n')
    bs = bs.replace(anchor, anchor + block, 1)
    compile(bs, "bot.py", "exec")
    bot.write_text(bs, encoding="utf-8")
    print("bot.py updated")
else:
    print("bot.py already has the startup call")

cp = L / "config.json"
cs = cp.read_text(encoding="utf-8")
cfg = json.loads(cs)
sec = cfg.get("rewards_check")
must(isinstance(sec, dict), "rewards_check section")
# config.json is kept in json.dumps(indent=2, ensure_ascii=False) form (no trailing newline) by the other builders;
# only rewrite it when that holds, so nothing else in the file changes. Fall back to the one-line section form.
pretty = json.dumps(cfg, indent=2, ensure_ascii=False) == cs
old = '"rewards_check": ' + json.dumps(sec)
must(pretty or cs.count(old) == 1, "config.json format not recognised; edit rewards_check by hand")
new = dict(sec)
ex = [w for w in (new.get("excluded_wallets") or []) if isinstance(w, str)]
if GPSN not in ex:
    ex.insert(0, GPSN)
new["excluded_wallets"] = ex
new["mode"] = sec.get("mode", "admins")
note = new.get("_note", "")
add = (" excluded_wallets starts with the creator GPSn...12a7 (RugCheck CREATOR) so it stays excluded if RugCheck "
       "is down; the last good RugCheck answer is cached in data/rewards_creator_cache.json.")
if "rewards_creator_cache" not in note:
    new["_note"] = note + add
if pretty:
    cfg["rewards_check"] = new
    cs2 = json.dumps(cfg, indent=2, ensure_ascii=False)
else:
    cs2 = cs.replace(old, '"rewards_check": ' + json.dumps(new), 1)
json.loads(cs2)
if cs2 != cs:
    cp.write_text(cs2, encoding="utf-8")
    print("config updated")
else:
    print("config already up to date")
