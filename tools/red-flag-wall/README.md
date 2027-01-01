# Costco Cat Red Flag Wall (red-flag-wall, Telegram v1, Dec 25 2026)

Read-only archive of 10 fictionalized, anonymized rug-pull & scam case studies (EDUCATIONAL CASE STUDY). Members browse the wall
5 cases per page, search by title, pattern, red flag or chain, filter by category and severity, open a case for its timeline
("How This Rug Worked"), 15-second checklist, red flags and lesson, and get a plain-text X / Telegram share summary and a
1200x675 PNG receipt card. Never connects a wallet, never asks to sign, never wants a seed phrase, and makes no network calls.

Ported from the Costco Cat Red-Flag Wall web app v2 (source in `reference/`, extracted from
`/workspace/costco_cat_tools/kepler2_reviews/dec22_source_zips/red-flag-wall-source-v2.zip`).

## Commands
- `/redflagwall` - the wall (shows your last search/filters, saved per user for 6 hours in `/workspace/telegram/data/red_flag_wall_views.json`)
- `/redflagwall <words>` - search (e.g. `/redflagwall freeze authority`)
- `/redflagwall <number>` or `/redflagwall case <number or id>` - open a case (1-10)
- `/redflagwall checklist <number>` - 15-second checklist + red flags
- `/redflagwall share <number>` - plain-text X / Telegram summary (same text as the web "Copy X / Telegram Summary")
- `/redflagwall card <number>` (or `png` / `receipt`) - 1200x675 PNG receipt card with the share summary as caption
- `/redflagwall cat <category>` - Serial Ruggers, Fake LP Locks, Copycat Tickers, Bundled Launches, Wallet Drainers, Honeypots
- `/redflagwall sev <severity>` - Critical, High, Medium
- `/redflagwall all` - clear search and filters; `/redflagwall help` - usage
- Buttons: case numbers, Prev/Next page, category and severity filters, Clear, Help; on a case: checklist, share text,
  PNG receipt card, Back to wall, Next case.
- Alias: `/flagwall`. Neither "redflagwall" nor "flagwall" matches any existing bot command or moderation filter.
- `/tools` button: "🚩 Red Flag Wall (/redflagwall)" (callback `rfw:menu`), shown while mode is public.

## Parity
6,641 case groups / 43,443 leaf values compared against the web TypeScript: case archive and filter lists, sanitizeSearchInput /
sanitizeSearchQuery / sanitizeDisplayText (with max lengths) / sanitizeId / isSafeHttpUrl, matchesQuery, filterCases,
findCaseById, share summaries, receipt-card models, receipt-card canvas drawing calls (including text wrapping probes), and
400 App.tsx traces (search, category, severity, open, close, browser back). 0 mismatches.
Reference vitest: 4 files, 27/27 passed. Reference tsc: 0 errors.

## Telegram additions
1. Telegram rendering of the wall list (paged), case study, checklist and share text, with inline buttons. Label-safe: no @
   mentions and no clickable links (costcocat.com is shown with a word joiner).
2. Text shortcuts (number, case/checklist/share/card, cat, sev, all, help).
3. Receipt card PNG redrawn with Pillow in the web layout and colours.
4. Secret Guard = the shared Telegram guard copied unchanged from Rug-Proof Simulator / Tokenomics Lab / Poison Radar (web STOP
   guard plus WIF, base64 64-byte keypairs, JSON keypair objects, xprv family, PEM, nsec1, labelled/embedded secrets, comma seed
   lists, secrets hidden inside link paths).

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secrets are refused before any logging, never echoed or logged (recent.jsonl redaction hook in bot.py), and the
  pasted message is deleted when the bot has permission.
- If the guard itself fails, it fails closed.

## Layout
- `rfw/`: logic ported from the web app (sanitize, search, share, receipt_card), case data (cases.json), Telegram rendering
  and Secret Guard
- `tests/`: `python3 -m unittest discover -s tests -v`; `python3 tests/parity_cases.py` (runs the reference TypeScript with vite-node)
- `telegram_integration/`: red_flag_wall_tg.py, test_red_flag_wall_tg.py, modified/ bot.py, free_tools_menu.py, config.json
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/red-flag-wall-20261225/`)
- Config: config.json -> "red_flag_wall": {"mode": "off|admins|public", "user_cooldown_seconds": 3}. Live: public.
  Mode is read on each command, so it can be changed without a restart.
