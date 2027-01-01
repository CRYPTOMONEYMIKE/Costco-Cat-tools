# Costco Cat Wallet Radar (wallet-radar, Telegram v1, Dec 25 2026)

Read-only check of a PUBLIC wallet for risky token delegates, Token-2022 permanent-delegate / close-authority traps
(Solana), and unlimited or risky token approvals (EVM: Ethereum, Base, Arbitrum, BSC, Polygon).

Ported from the Costco Cat Wallet Radar web app built Dec 22 2026 (source in `reference/`, copied from
`/tmp/kep441_scan/bundles/wallet-radar`; its own tests pass 20/20 and tsc is clean). No Kepler #2 review of Wallet Radar
was found on file.

## Commands
- `/walletradar` - how to use
- `/walletradar <Solana wallet>` or a Solscan / Solana Explorer account link
- `/walletradar <0x wallet> [eth|base|arbitrum|bsc|polygon]` (default Ethereum), or an Etherscan-family /address/ link
  (the explorer host picks the chain)
- `/walletradar demo clean | demo risky | demo evm` - the three fictional web demos (no network call)
- Alias: `/delegates`
- `/tools` button: "📡 Wallet Radar (/walletradar)" (callback `walletradar:how`), shown while public.
- `/approvals` is NOT used: it is the existing Phase 12B EVM token & NFT approval viewer.

## Scoring (same as the web app)
Start at 100. Each danger finding -22, caution -10, info -1. Grades: A >= 90, B >= 80, C >= 70, D >= 55, else F.

## Fixes vs the web app
1. Token-2022 mint details are loaded from the RPC that answered the Token-2022 account query (the web app reused the
   SPL endpoint, which can be a different, failing RPC). Other endpoints are tried if that one fails.
2. If some Token-2022 mint accounts come back unreadable, the result is marked partial instead of silently "ok".
3. If a wallet holds more than 80 different Token-2022 mints, the reply says only the first 80 were checked.
4. A partial result is labelled in the reply, so a grade is not read as complete when checks were skipped.
5. A permanent delegate or mint close authority that is the wallet itself is shown as info (-1) instead of danger or
   caution, because nobody else gains that power from it.
6. Third-party token symbols, names and spender names are cleaned before display (no @mentions, links, control or
   bidi characters; length capped).
7. GoPlus code 4029 (too many requests) is reported as a rate limit instead of a generic upstream error.
8. Secret Guard is stronger: numbered seed lists, seed phrases with leading prose, PEM, xprv/yprv/zprv, nsec1, JSON
   keypair objects, spaced byte lists, and secrets hidden inside links are refused too.

Parity: 1,427 comparisons against the web TypeScript (address detection, grades, unlimited detection, scoring, demos,
error classification, 150 Solana fixtures, 150 GoPlus fixtures, 62 Solana scans, 55 EVM scans). 0 mismatches once the
documented fixes above are accounted for.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secrets (seed phrases incl. numbered lists / leading prose, base58 keypairs, 64/128 hex seeds, PEM, xprv/yprv/zprv,
  nsec1, JSON keypair bytes) are refused before any network call, never echoed or logged (including recent.jsonl, via a
  log-redaction hook in bot.py); in Telegram the pasted message is deleted when possible.
- Network: read-only Solana JSON-RPC (getTokenAccountsByOwner, getMultipleAccounts) and a GET of the public GoPlus
  approval API. https only, fixed host allow-list, redirects refused, JSON required, size cap, timeouts.
- Only the validated public address is sent. No wallet connect, no signing.
- Output is label-safe (no @ mentions, no links in the text).

## Layout
- `wradar/`: score, solana_parse, evm_parse, secret_guard, net, scan, demos, render, check, base58, bip39_english
  (package named `wradar` to avoid clashes with other tool packages)
- `cli.py`: `python3 cli.py [demo clean|risky|evm | <public wallet> [chain]] [--json]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline; parity runs the reference TypeScript with node)
- `telegram_integration/`: wallet_radar_tg.py, test_wallet_radar_tg.py, modified bot.py / free_tools_menu.py / config section
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/wallet-radar-20261225/`)

## Telegram
- `/workspace/telegram/wallet_radar_tg.py`
- Config `config.json -> wallet_radar.mode` = off | admins | public (live, no restart). Shipped as public.
- Test: `cd /workspace/telegram && python3 test_wallet_radar_tg.py`
