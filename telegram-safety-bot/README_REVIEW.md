# Phase 12A + 12B wired (/admincheck, /scamcheck, /sendcheck, /sweeper, /approvals) - review bundle

bot_source/ = live /workspace/telegram source after wiring Phase 12A (/admincheck, /scamcheck, /sendcheck) and 12B (/sweeper, /approvals).
backup_pre/ = the telegram files before this wiring. backup_pre_phase11bc/ = Phase 11B/11C pre-change files (from the previous bundle).
phase12_wiring_*.diff = diffs of each changed file.
Run tests: cd bot_source && PYTHONDONTWRITEBYTECODE=1 python3 test_phase7_suites_unittest.py
