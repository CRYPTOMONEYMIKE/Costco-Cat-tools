# Costco Cat SOL Stake & Validator Health Check (stake-check, Telegram v1, Dec 25 2026)

A member types `/stake <address>` (alias `/stakecheck`) with a PUBLIC address:
- **stake account**: state (Active, Activating, Deactivating, Inactive, Uninitialized), balance and delegated SOL
  (+ USD), validator vote account, commission, delinquent status, activated stake and network share, recent epoch
  credits, stake vs withdraw authority, lockup, and the v3 verdict (Healthy / Caution / Action Needed).
- **validator vote account**: commission, delinquent status, activated stake, network share, rank, epoch credits,
  concentration note.
- **wallet**: lists the wallet's native stake accounts (stake or withdraw authority) and checks each one, worst first
  (up to 10 shown). If the wallet lookup is unavailable it says so instead of claiming there is no stake.
- **validator identity (node) address**: recognised and shown as its validator.
Optional prefixes: `/stake validator <vote>` and `/stake wallet <address>`; Solscan links work.

Ported to Python from the stake-check web v3 source (`web_src_v3/`), which Kepler #2 APPROVED / signed off on
Dec 23 2026. The web app itself was not changed or published by this build.

## Kepler #2 notes and how this build handles them
v1 must-fix 1 (missing validator early-return hid authority/lockup risks): ported, no early return.
v1 must-fix 2 (CoinGecko no timeout): 3.5 s price timeout, silent None.
v1 must-fix 3 (RPC timeout blocked backup): per-endpoint failures fall through to pocket / mainnet-beta.
v1 must-fix 4 (non-stake program accounts shown as wallets): kept as "other"; in auto mode a vote account is checked
  as a validator directly, and `/stake stake <vote>` keeps the v3 "other" guidance.
v1 should-fix 7 + v2 must-fix (inactive stake verdict, inactive + active lockup copy): ported exactly, with tests.
v1 minor 10 (demo lockup date) and web-only items (CSP, OG image, clipboard, lint script, UI races): not applicable.
Extra for Telegram: wallet stake listing, validator identity lookup, concentration info (never changes the verdict),
and a stronger secret guard (64-hex, 0x, PEM, xprv, nsec1, prefixed / prose / 13-word phrases, quoted-number keypairs).

## Safety
- Public addresses only. Secrets are refused before any network call, never echoed, never logged; in Telegram the
  pasted message is deleted when possible.
- Read-only RPC: getAccountInfo, getEpochInfo, getVoteAccounts, getProgramAccounts (wallet stake listing only), plus
  CoinGecko SOL/USD. https only, fixed host allow-list, redirects refused, timeouts and size caps. No keys.
- Output is label-safe (no @ mentions, no links).

## Layout
- `stk/`: base58, guard, stake, validator, verdict, net, lookup, fmt (package named `stk` because stock-check already
  uses a package named `sc`)
- `cli.py`: `python3 cli.py [address] [validator|wallet prefix] [--json]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline, fixtures from Dec 25 2026)
- `telegram_integration/`: stake_check_tg.py, test_stake_check_tg.py, modified bot.py / free_tools_menu.py / config section
- `backups_before_change/`: bot files before the change (`/workspace/change-backups/stake-check-20261225/`)

## Telegram
- `/workspace/telegram/stake_check_tg.py`: `/stake [address]`, alias `/stakecheck`
- `/tools` menu button: "🩺 Stake Check (/stake)" (callback `stakecheck:how`), shown while public
- Config `config.json -> stake_check.mode` = off | admins | public (live, no restart). Shipped as public.
- Test: `cd /workspace/telegram && python3 test_stake_check_tg.py`
