# Costco Cat Fee Meter (fee-meter, Telegram v1, Dec 25 2026)

`/feemeter` used to be only a web-link shortcut to https://fee-meter.apps.grok.bot. It is now a full in-chat tool in the
Costco Cat Telegram group. The web app stays available as an optional "Open Fee Meter web app" URL button under replies.

Ported from the Fee Meter web v2 that Kepler #2 marked **APPROVED / Ready to ship** on Dec 23 2026
(`fee-meter-review-v2-2026-12-23.md`). The approved v2 web source is kept as reference at
`/workspace/tools/fee-meter-reference-web-v2/` (outside this folder only so the checker does not typecheck the React app
without its node_modules) and is included in the release as `web_src_v2/`. The reference copy matches
`fee-meter-v2-source-bundle.txt` file for file (18/18).

## Commands
- `/feemeter` - how to use + the 3 approved example traders
- `/feemeter small-bag | casual | degen` - the approved web v2 presets
- `/feemeter <trade size $> <trades per day> [venue]`, e.g. `/feemeter 25 5 bots`
- `/feemeter 250 4/week phantom` - trades per week
- `/feemeter degen phantom slip=2` - start from an example, then change things
- Venues: jupiter | phantom | metamask | bots (default, same as the web app's starting selection) | custom
- Options: `pri=<SOL>` `tip=<SOL Jito tip for bots>` `slip=<%>` `sol=<SOL price $>`
- Custom venue fees: `cfee=<%>` `cpri=<SOL>` `ctip=<SOL>` `cslip=<%>`
- `/tools` button: "💸 Fee Meter in chat (/feemeter)" (callback `feemeter:how`), shown while public. The older
  "💸 Swap Fee Comparator" web URL button stays, so the existing free-tools menu tests keep passing.
- `/fees` is NOT used: it is the existing SOL & ETH gas / pump.fun creator fee command.
- While `fee_meter.mode` is off (or admins-only for a non-admin), `/feemeter` falls back to the old web-link shortcut.

## Kepler #2 v2 fixes kept in the port
1. Unrecoverable round trips (roundTripRate >= 1) show "Fees >= trade" instead of 0.0%.
2. Zero-trade ranking tie-break on one-way cost before name (Jupiter ahead of Custom).
3. recommendedSwitchVenue excludes Custom unless Custom is selected (headline + savings vs recommended route).
4. Singular "1 time a day/week".
5. SOL price: prefer chainId solana pairs, then most liquid SOL/USDC or SOL/USDT; 7 s timeout; fallback $59.06.
6. A SOL price the user typed (sol=) is never overwritten by the live quote and skips the network call.
(NumberField editing UX, PNG verdict card and footer link attributes are web-UI only.)

Parity: 496 items / 64,453 leaf values (445 venue comparisons incl. the presets, defaults and 400 seeded random cases,
37 formatting values, 10 DexScreener payloads, the 3 presets) from the approved v2 TypeScript match the Python port.
Two port issues were found and fixed by that check: Intl toLocaleString rounds the shortest decimal representation
(1.005 -> $1.01) unlike toFixed, and JSON integers must be treated as IEEE doubles like JavaScript.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Fee Meter only needs plain numbers. Secrets (seed phrases incl. numbered lists / leading prose, base58 keypairs,
  64/128 hex seeds, PEM, xprv/yprv/zprv, nsec1, JSON keypair bytes) are refused before any network call, never echoed
  or logged (including recent.jsonl / queue, via a /feemeter log-redaction hook in bot.py); in Telegram the pasted
  message is deleted when possible.
- Network: only a GET of the public DexScreener SOL token endpoint for the live SOL price (https only, fixed host
  api.dexscreener.com, redirects refused, 7 s timeout, size cap, 60 s cache). No wallet, no addresses.
- Output is label-safe (no @ mentions, no links in the text).

## Layout
- `fmeter/`: fees, format, headline, presets, solprice, jsnum, parse, render, check, guard, base58 (package named
  `fmeter` to avoid clashes with other tool packages)
- `cli.py`: `python3 cli.py [args] [--offline] [--json]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline; parity_reference_output.json.gz from web v2)
- `telegram_integration/`: fee_meter_tg.py, test_fee_meter_tg.py, modified bot.py / free_tools_menu.py / config section
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/fee-meter-20261225/`)

## Telegram
- `/workspace/telegram/fee_meter_tg.py`
- Config `config.json -> fee_meter.mode` = off | admins | public (live, no restart). Shipped as public.
- Test: `cd /workspace/telegram && python3 test_fee_meter_tg.py`
