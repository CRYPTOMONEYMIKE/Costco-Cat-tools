#!/usr/bin/env python3
"""Dec 31 2026 (Mike approved suggestion #2): disk-space alert, run every watchdog pass (~5 min).
Alerts once when /workspace crosses 85% and once when it crosses 93% (df Use%). Re-arms when usage drops
5 points below a level (widened Dec 31 2026 from 2 because normal fluctuation between 83% and 86% caused repeat alerts). Writes the alert to logs/disk_alerts.log and data/disk_alert_pending.txt; the hourly
'Caller lookup fetch' routine reads the pending file, tells Mike, and clears it. Read-only on everything else."""
import json, os, shutil, datetime
from zoneinfo import ZoneInfo
os.chdir(os.path.dirname(os.path.abspath(__file__)))
STATE = "data/disk_alert_state.json"
LEVELS = (85, 93)
u = shutil.disk_usage("/workspace")
# Match df's Use%: used / (used + available)
pct = round(100 * u.used / (u.used + u.free))
free_gb = u.free / 1e9
try: st = json.load(open(STATE))
except Exception: st = {"alerted": []}
alerted = set(st.get("alerted", []))
now = datetime.datetime.now(ZoneInfo("America/Dawson_Creek")).strftime("%Y-%m-%d %I:%M %p PT")
for lvl in LEVELS:
    if pct >= lvl and lvl not in alerted:
        line = f"{now} DISK ALERT /workspace is {pct}% full (crossed {lvl}%), {free_gb:.1f} GB free. If it fills, bot data files get cut off."
        open("logs/disk_alerts.log", "a").write(line + "\n")
        open("data/disk_alert_pending.txt", "a").write(line + "\n")
        alerted.add(lvl)
    elif pct <= lvl - 5 and lvl in alerted:
        alerted.discard(lvl)
st = {"alerted": sorted(alerted), "last_pct": pct, "last_check": now}
json.dump(st, open(STATE + ".tmp", "w")); os.replace(STATE + ".tmp", STATE)
print(f"disk {pct}% {free_gb:.1f}GB free")
