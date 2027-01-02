# Costco Cat Lend Health Check (lend-health, Telegram v1, Dec 25 2026)

"How close am I to being liquidated?" A member types `/lendhealth <public wallet>` and the bot reads that wallet's
live Jupiter Lend borrow positions and says, in plain words, each loan's health, liquidation price (or ratio for
correlated vaults like JupSOL/SOL), how far it can fall before liquidation, the penalty, and a what-if table.

This is a Python port of the approved v2 web app "Liquidation Health Check" (Kepler #2 APPROVED, Dec 23 2026,
ready for Mike's Publish click). The web app itself was not changed or published by this build.
`web_src_v2/` holds the approved v2 TypeScript source (identical to `lend-health-v2-source-bundle.txt`).

## Parity with the approved v2 logic
Same scales and rules as v2: collateral factor / liquidation threshold on a 1e3 scale, liquidation penalty in
basis points (100 = 1.00%), oracle prices / 1e15, debt = borrow + dustBorrow, supply-only rows (borrow 0) ignored,
bands safe (>30% cushion) / watch (10-30%) / danger (<10%) / liquidatable (LTV >= threshold or isLiquidated),
stress drops 10/20/30% (1/2/5% of the ratio for correlated vaults), worst loan first.
Checked against the v2 TypeScript run on 4 saved live samples (`samples/`): summaries, bands, LTV, penalties and
stress tables match exactly.

## Safety
- Public wallet address only. Seed phrases, base58/hex private keys and JSON keypair files are refused before any
  network call, never echoed back, and never logged.
- Read-only GET to https://lite-api.jup.ag/lend/v1/borrow/positions?users=<wallet>. https only, fixed host
  allow-list, redirects refused, timeouts, size cap, 30 s cache. No keys.
- Output is label-safe for Telegram (no @ mentions, no links, dots in token names shown as [.]).

## Layout
- `lh/guard.py` input guard (port of src/guard.ts)
- `lh/mathx.py`, `lh/vault.py`, `lh/health.py` math, correlated-vault detection, analysis and plain-English summary
- `lh/net.py` allow-listed read-only client
- `lh/check.py` lookup; `lh/fmt.py` Telegram/CLI rendering
- `cli.py`: `python3 cli.py <public wallet> [--json]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline, saved samples)
- `parity/`: script that runs the approved TypeScript logic for comparison

## Telegram
- `/workspace/telegram/lend_health_tg.py`: `/lendhealth <public wallet>`, alias `/liquidation`
- `/tools` menu button: "🏦 Lend Health (/lendhealth)" (callback `lendhealth:how`), shown while public
- Hooks in `bot.py` (import, command dispatch, callback, moderation exemption so a wallet pasted after
  /lendhealth is answered) and `free_tools_menu.py`
- Config `config.json -> lend_health.mode` = off | admins | public (live, no restart). Shipped as public.
- `/peg` and `/pegs` are unchanged (`/pegs` stays the Market Safety Board command).
- Test: `cd /workspace/telegram && python3 test_lend_health_tg.py`
- Backups of the files before the change: `/workspace/change-backups/lend-health-20261225/`
