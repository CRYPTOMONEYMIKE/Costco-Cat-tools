# Costco Cat Exit Ladder (exit-ladder, Telegram v1, Dec 25 2026)

Members type `/exitladder` (alias `/ladder`) in the Costco Cat Telegram group to plan a trade before buying:
position size from bankroll + risk, stop-loss or rug-zero mode, round-trip fee drag, a take-profit ladder with the
house-money rung, drawdown recovery, and rug survival.

Ported from the Exit-Ladder Trade Planner web v2 that Kepler #2 marked **APPROVED / GOOD TO PUBLISH** on Dec 23 2026
(see `exit-ladder-review-v2-2026-12-23.md`). The approved v2 web source is kept as reference in
`web_src_v2/` inside the release (stored on the box at `/workspace/tools/exit-ladder-reference-web-v2/`, outside this
folder only because its `index.html` has a bare "&" that makes Semgrep report a partial-parse WARN).

## Commands
- `/exitladder` — how to use + the 3 approved example scenarios
- `/exitladder micro` · `/exitladder swing` · `/exitladder fomo` — the approved example scenarios
- `/exitladder <bankroll> <risk%> [stop] [ladder] [options]`, e.g. `/exitladder 2000 3 stop=25`
- `/exitladder 2000 $60 rug scalper` — dollar max loss + ladder preset (initial | scalper | degen)
- `/exitladder 1000 2 2x:50 5x:25 10x:15` — custom rungs
- Options: `fee=` `slip=` `pri=` (SOL) `sol=` (SOL price) `mcap=` `price=`
- Alias: `/ladder` (no collision: `/exit` stays the existing exit-liquidity check)
- `/tools` button: "🪜 Exit Ladder (/exitladder)" (callback `exitladder:how`), shown while public

Defaults for a custom plan: rug-zero stop (the stop may never fill), Initial-Out ladder, bot fee 1%, slippage 2%,
priority 0.001 SOL at $150 SOL (same defaults as the web app). Offline: no network calls, no wallet, no addresses.

## Kepler #2 v2 notes kept in the port
- computeFeeDrag(0) -> cashOutlayUsd 0
- percent-mode 2 x priority-fee floor for the $0-position note
- targetMcap <= 0 rejected in mcap mode
- headline risk % aligned with position.maxLossUsd
- Parity: 404 plans (the 3 scenarios, defaults, 400 seeded random plans incl. mcap rungs and invalid ladders) were run
  through the approved web v2 TypeScript math and compared with the Python port: all fields, headline and subhead match.
  Two port bugs found by that check were fixed (feesAndSlippageUsd when net proceeds are 0; formatPlainUsd half rounding).
- Web-only fixes (target mcap input sync, DexScreener/Jupiter lookups, async races, PNG export, CSP) do not apply to the
  offline Telegram planner; live token lookup is not included.

## /tools length
Before: 3,972 chars / 3,997 UTF-16 units. Telegram counts UTF-16 units (limit 4,096). Adding the Exit Ladder line alone
would have made it 4,078 chars / 4,104 UTF-16 units (over). Fix: removed the repeated tail "Public ... only, never your
seed phrase." from the Lend Health, Honest Bags, Program Guard, LST Peg, Stake Check and Volume X-Ray lines (the menu
header still says "never share your seed phrase"). Now: 3,798 chars / 3,824 UTF-16 units. Checked by test.

## Safety
- Seed phrases, private keys, keypair files and PEM/xprv/nsec1 secrets are refused, never echoed or logged; the pasted
  message is deleted when possible.
- Label-safe output: no @ mentions, no links.

## Layout
- `el/`: math, scenarios, parse, render, check, guard, base58
- `cli.py`: `python3 cli.py [args]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline; includes parity_cases.json from web v2)
- `telegram_integration/`: exit_ladder_tg.py, test_exit_ladder_tg.py, modified bot.py / free_tools_menu.py / config section
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/exit-ladder-20261225/`)

## Telegram
- `/workspace/telegram/exit_ladder_tg.py`
- Config `config.json -> exit_ladder.mode` = off | admins | public (live, no restart). Shipped as public.
- Test: `cd /workspace/telegram && python3 test_exit_ladder_tg.py`
