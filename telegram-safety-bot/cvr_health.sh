#!/usr/bin/env bash
# One-line health check for caller_vs_random (cvr-v1). Read-mostly: `ensure` only restarts the
# collector if it is not running. Prints "OK ..." (exit 0) or "ATTENTION ..." (exit 1).
# Dec 17 2026 lock fix: also fails (exit 1) on duplicate caller_vs_random run processes, a run holding a
# deleted/replaced index or samples DB open, a run without its single-instance lock, or a failing index quick_check.
cd /workspace/telegram || exit 2
ens=$(python3 caller_vs_random.py ensure 2>&1 | tail -1)
guard=$(python3 prepump_system/proc_guard.py cvr 2>&1); grc=$?
idx=$(python3 - <<'PY' 2>&1
import sqlite3
try:
    c = sqlite3.connect("file:/workspace/telegram/observations/caller_vs_random/outcomes.jsonl.idx.db?mode=ro", uri=True, timeout=20)
    print(c.execute("PRAGMA quick_check").fetchone()[0])
except Exception as e:
    print("error: %s" % e)
PY
)
python3 caller_vs_random.py status 2>/dev/null | python3 -c '
import sys,json
ens=sys.argv[1]; guard=sys.argv[2]; grc=int(sys.argv[3]); idx=sys.argv[4]
try: s=json.load(sys.stdin)
except Exception: print("ATTENTION status unreadable;",ens,"|",guard.replace(chr(10)," | ")); sys.exit(1)
bad=[k for k,v in (s.get("ledgers_verify") or {}).items() if not v]
t=s.get("tracked",{})
msg="called=%s matched=%s panel=%s due_now=%s ledgers_ok=%s; ensure: %s; idx quick_check=%s; %s"%(t.get("called"),t.get("matched"),t.get("panel"),s.get("due_now"),not bad,ens,idx,guard.replace(chr(10)," | "))
if bad or not s.get("running_pid") or ens.startswith("started") or "DUPLICATE" in ens or grc!=0 or idx!="ok":
    print("ATTENTION"+(" ledgers failing verify: "+",".join(bad) if bad else "")+"; "+msg); sys.exit(1)
print("OK "+msg)' "$ens" "$guard" "$grc" "$idx"
