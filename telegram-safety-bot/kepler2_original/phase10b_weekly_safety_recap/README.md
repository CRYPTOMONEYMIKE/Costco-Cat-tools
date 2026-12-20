# Phase 10B Weekly High-Risk Traps & Safety Recap Generator

Standalone Python 3 module + CLI for Kepler #1's Costco Cat ($CCAT) Telegram safety bot. **Standard library only.** It reads the bot's real logs and builds two ready-to-approve drafts for Mike's 👍: a Telegram weekly recap and an X weekly recap. **Preview only. It never posts anything.**

(The drafts call these "high-risk traps caught", because the bot's own banned-word list blocks the more loaded word for them.)

## Real bot log formats supported (checked against phase9a_complete/bot_source)

- **actions.log**: one JSON object per line from `bot.log()`: `{"ts": "2026-12-19 21:56:21 MST", "dry_run": true, "action": "scan_cmd", "where": "private", "user_id": 900001}`.
  - Command lines: `scan_cmd`, `caller_cmd`, `p7_cmd`/`p8a_cmd`/`p8b_cmd`/`p8c_cmd`/`watch_cmd`/`brandwatch_cmd` (with a `cmd` field)`.
  - Replies: `sendMessage` / `sendPhoto` / `sendDocument` in live mode, `WOULD_sendMessage` / `WOULD_sendPhoto` in dry-run, with `why` = `command:/scan`, `private:/scan` or `command:/scan:card`. `params.text` / `params.caption` hold the first 80 chars of the reply, which is where the verdict sits (for example `Safety Score: 100/100 (LOOKS CLEAN)` or `🟡 Status: CAUTION`).
  - `red_flag_watch_queued` lines with `mint` and `triggers`.
  - Timestamps are local box time with a zone name (MST on the bot box, which is UTC-7, the same as Vancouver PT now). The zone name is honoured.
- **recent.jsonl**: one JSON object per line from `bot.record_recent()`: `{"message_id": 20, "date": 1797742579, "text": "/scan EYwS…", "outcome": "command", ...}`. `date` is epoch seconds.
- **red_flags_watch_queue.jsonl**: `{"mint": ..., "symbol": ..., "triggers": ["severe_liq_drop", "mint_auth_changed"], "timestamp_epoch": 1797742574, "status": "pending_review", ...}`.
- **Fallbacks:** generic JSONL or a JSON array (`ts`/`timestamp`/`time`/`date` + `command`/`cmd`/`tool` + `verdict`/`status`/`risk_label` + `category`/`flags`/`triggers` + `mint`/`address`/`wallet`), pipe-delimited lines (`2026-12-18 10:00:00 PST | /scan | red | <address> | honeypot`) and plain text lines starting with a timestamp.

## How things are counted

- **Safety checks:** actions.log writes a `<cmd>_cmd` line for private-DM commands and a reply line for replies. For each command the larger of the two is used, and `:card` replies count when there is no separate text reply. That stops the same check being counted twice. If actions.log has no command events, commands in recent.jsonl are counted instead. Safety commands: /scan, /check, /tx, /wrapped, /evm, /pegs, /funding, /fees, /dev, /wallet, /bundle, /caller and the other safety tools. Watch-list and admin commands are not counted.
- **Verdicts:** read from reply text/captions. Safety Score 80+ = green, 60–79 = yellow, under 60 = red. Otherwise 🔴 / HIGH RISK / HIGH CAUTION = red, 🟡 / 🟠 / CAUTION / PARTIAL = yellow, 🟢 / LOOKS CLEAN / LOWER RISK = green. Replies with no verdict are counted as "no verdict in log".
- **High-risk traps caught** = 🔴 red verdicts + Red Flags queued. If the Red Flags queue file exists, matching `red_flag_watch_queued` lines in actions.log are not counted again.
- **Top risk categories:** Red Flags triggers (big liquidity drop, mint authority changed, freeze authority changed) plus risk words found in flagged replies (honeypot, mint, freeze, liquidity, holders, tax, hidden owner/proxy, copycat, bundle, approvals/drainers, dev selling).
- **Unique tokens/wallets checked:** Solana and 0x addresses found in recent.jsonl commands, reply text and Red Flags. They are only counted, never printed.
- **Dry-run entries:** actions.log lines with `dry_run: true` are test entries and are left out by default (same as community_weekly.py). Use `--include-dry-run` to count them. The real snapshot in phase9a_complete is all dry-run test traffic.

## Date window

All windows are America/Vancouver (PT) and labelled "PT".
- `--days 7` (default): the last 7 × 24 hours up to now.
- `--since YYYY-MM-DD` / `--until YYYY-MM-DD`: PT calendar days, both inclusive. With only `--until`, the window is the `--days` days ending that day.

## Edge cases

- Missing files are listed in the draft and never crash the run.
- A week with no activity gets an honest quiet-week draft that says every count is zero. No numbers are made up.
- Malformed lines are counted as skipped. Lines without a usable time are counted separately.
- Secrets: seed-phrase-like word runs, 64-hex private keys, long base58 secret keys, Telegram bot tokens, key=value secrets, PEM blocks and xprv keys are redacted. Category labels are redacted too, and every draft gets a final redaction pass.

## Drafts

1. **Telegram Weekly Recap Draft:** Mike's voice, 3+ emojis, plain summary on top (checks run, high-risk traps caught, cautions, lower-risk results), "── Technical Stats Breakdown ──" below, NFA, marked as a draft for Mike's 👍.
2. **X Weekly Recap Draft:** main post at or under 280 (X-weighted length, where emojis count as 2), 3+ emojis, plain hook plus key numbers, NFA, no @ handles, plus an optional thread reply with the technical breakdown.

Both drafts are checked for banned words, emoji count, secrets, the X limit and @ signs. The CLI exits 3 if a check fails.

## CLI

```bash
python3 -m weekly_safety_recap --log-dir /path/to/bot_source
python3 -m weekly_safety_recap --log-dir /path/to/bot_source --days 7
python3 -m weekly_safety_recap --log-dir /path/to/bot_source --since 2026-12-12 --until 2026-12-18
python3 -m weekly_safety_recap --actions a.log --recent r.jsonl --redflags q.jsonl --extra export.txt
python3 -m weekly_safety_recap --log-dir . --include-dry-run --json --out-dir ./recap_out
```

`--out-dir` saves `telegram_draft.txt`, `x_draft.txt` and `metrics.json`. Exit codes: 0 = ok, 2 = bad date window, 3 = draft check failed.

## Integration for Kepler #1

```python
from weekly_safety_recap import build_weekly_recap

out = build_weekly_recap(log_dir=HERE, days=7)      # or since="2026-12-12", until="2026-12-18"
telegram_draft = out["telegram"]
x_main, x_reply = out["x"]["main"], out["x"]["reply"]
metrics = out["metrics"]
```

Send both drafts to Mike for approval only. Nothing is posted automatically. It can run weekly next to the existing community_weekly.py report, which reads track_record.db. This recap reads only the log files.

## Tests

```bash
python3 -m unittest discover -s tests -v
```
