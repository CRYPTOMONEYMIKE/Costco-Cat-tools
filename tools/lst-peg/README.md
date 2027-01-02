# Costco Cat LST Peg Check (lst-peg, Telegram v1, Dec 25 2026)

"Is your staked SOL token worth what it should be?" A member types `/lst` to see all curated Solana liquid staking
tokens at once, or `/lst <ticker or mint>` (alias `/lstpeg`; a mint, SPL Stake Pool address, Marinade state address,
or a Solscan link also works). Adding an amount (`/lst JitoSOL 10`) adds a Sell Now vs Unstake comparison.

- Fair value: SPL Stake Pool `total_lamports / pool_token_supply` (JitoSOL, bSOL, jupSOL, bonkSOL, dSOL, bbSOL, hSOL);
  mSOL uses Marinade's on-chain `msol_price` (byte 512 / 2^32). INF is market-price-only.
- Market price: Jupiter lite price v3 (LST USD / SOL USD). Spread = (market - fair) / fair.
- Verdicts (web v1 thresholds): Healthy / Normal within +/-0.50%; Slight Discount or Slight Premium up to 1.50%;
  Depeg Warning below -1.50%; Trading Above Fair Value above +1.50%.

Ported to Python from the LST Depeg & Exit Check web v1 source (`web_src_v1/`), which Kepler #2 APPROVED on
Dec 23 2026 (0 must-fix items). The web app itself was not changed or published by this build.

## Kepler #2 optional notes and how this build handles them
1. Custom pool lookup did not check the owner before decoding >=282-byte accounts: a pasted account is decoded as a
   stake pool only if its owner is an SPL Stake Pool program, and its pool_mint must be a real token mint.
2. Secret guard missed seed phrases with leading prose, 13-word phrases, and JSON keypairs with quoted numbers:
   all three are refused (any run of 12+ word tokens, "seed/private/recovery phrase" wording, quoted byte numbers).
3. No network timeout / in-flight lock: every request has an 8 s timeout and 20 s deadline; Telegram runs at most
   4 checks at once; RPC fallbacks (pocket, mainnet-beta) if publicnode fails.
4. Stale pool epochs not flagged: a pool with last_update_epoch behind the current epoch gets a note (1 epoch behind)
   or a "Stale data" banner (2+ epochs behind).
5. OG image / frame-ancestors: web-only, not applicable.
6. Calculator "Difference vs fair value" used gross fair value before the withdrawal fee: the Telegram output shows
   the difference vs the unstake value AFTER the fee, and labels the gross-fair difference "before fee".
Extra: a market price more than 50% away from fair value is shown as "Needs More Data" instead of a verdict.

## Safety
- Public ticker / mint / stake pool address only. Seed phrases (plain, numbered, leading prose), base58 / 64-hex /
  128-hex private keys (with or without 0x), JSON keypair files, PEM / xprv / nsec1 are refused before any network
  call, never echoed, never logged. In Telegram the pasted message is deleted when possible.
- Read-only: only getAccountInfo, getMultipleAccounts, getEpochInfo and Jupiter price reads. https only, fixed host
  allow-list, redirects refused, size caps. No keys.
- Output is label-safe (no @ mentions, no links).

## Layout
- `lp/`: guard, catalog, base58, stake_pool, marinade, verdict, exit_calc, net, inspect, fmt
- `cli.py`: `python3 cli.py [ticker | mint | pool | link] [amount] [--json]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline, fixtures from Dec 23 2026)
- `telegram_integration/`: lst_peg_tg.py, test_lst_peg_tg.py, modified bot.py / free_tools_menu.py / config section
- `backups_before_change/`: bot files before the change (`/workspace/change-backups/lst-peg-20261225/`)

## Telegram
- `/workspace/telegram/lst_peg_tg.py`: `/lst [ticker or mint]`, alias `/lstpeg`
- `/tools` menu button: "📈 LST Peg Check (/lst)" (callback `lstpeg:how`), shown while public
- Config `config.json -> lst_peg.mode` = off | admins | public (live, no restart). Shipped as public.
- Test: `cd /workspace/telegram && python3 test_lst_peg_tg.py`
