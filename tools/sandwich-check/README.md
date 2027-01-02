# Costco Cat Sandwich Check (sandwich-check, Telegram v1, Dec 25 2026)

Members type `/sandwichcheck <public wallet>` (alias `/mevcheck`) in the Costco Cat Telegram group for a read-only
"Was I sandwiched?" check:

1. Wallet: up to 25 recent swap blocks of a public wallet.
2. Transaction: `/sandwichcheck tx <signature>` checks one swap's exact place in its block.
3. Token / pool: `/sandwichcheck pool <token mint or pool address>` scans up to 12 recent blocks on that market.

A bare transaction signature is auto-detected; Solscan / Solana Explorer links (tx, account, token) are accepted.

Ported from the "Was I Sandwiched?" web v2 that Kepler #2 approved on Dec 23 2026 (v2 review, 30/30 tests; see the
review files in this folder). The approved v2 web source is kept as reference at
`/workspace/tools/sandwich-check-reference-web-v2/` and is included in the release as `web_src_v2/`.

## Commands
- `/sandwichcheck` or `/mevcheck`: how to use
- `/sandwichcheck <public wallet>` · `/sandwichcheck tx <signature>` · `/sandwichcheck pool <mint or pool>`
- `/sandwichcheck demo sandwich | clean | partial`: the 3 approved offline examples (Example / Verified Replay Data)
- `/tools` button: "🥪 Sandwich Check (/sandwichcheck)" (callback `sandwichcheck:how`), shown while public
- `/sandwich` was NOT used: it is the older MEV / Sandwich Attack Detector, which is unchanged.

## Kepler #2 v2 fixes kept in the port
1. Pool/token scans price losses with SOL/USD, never the token price.
2. Versioned (v0) transactions append loadedAddresses writable then readonly in Solana index order.
3. Partial coverage with hits keeps the sandwiched headline and mentions unchecked blocks; no "slot ?".
4. USDC-only hero shows no leading "0 SOL".
5. Multi-hit hero sums SOL and USD across all hits ("Total across N sandwiches").
6. Sell-side wording when the victim sold.
7. Token-mint filter for pool scans is not gated on the token symbol.
8. Distinct no_swaps status.
9. Sub-cent USD formatting (e.g. $0.0004).
10. Demo identifiers are plain text (no explorer links); Telegram output has no links at all.
(Mode-switch abort and OG image are web-UI only.)

Parity: 1,143 comparisons of fixtures, detector results, swap legs, RPC parsing, status/headline/summary text, loss
and USD formatting, check rows, the v2 secret guard, validation, base58, demos and 18 mocked live scans against the
approved v2 TypeScript all match (tests/parity_reference_output.json).

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Public wallets, signatures, mints and pools only. Secrets (seed phrases incl. numbered lists / leading prose, base58
  keypairs, hex seeds, PEM, xprv/yprv/zprv, nsec1, JSON keypair bytes) are refused before any network call, never echoed
  or logged (including recent.jsonl / queue, via a /sandwichcheck + /mevcheck log-redaction hook in bot.py); in Telegram
  the pasted message is deleted when possible. Public 64-byte transaction signatures are allowed (not keypairs).
- Read-only: RPC getSignaturesForAddress / getTransaction / getBlock and GeckoTerminal GET only. https only, fixed host
  allow-list (publicnode, pocket.network, api.geckoterminal.com), redirects refused, timeouts, size caps.
- A missing / rate-limited block says "Couldn't check (RPC unavailable / rate-limited)", never a clean result.
- Output is label-safe (no @ mentions, no links); addresses and signatures shown shortened.

## Layout
- `swc/`: constants, base58, bip39_english, ed25519, jsnum, secret_guard, parse_block, detector, loss_estimate,
  report_format, rpc, scan, fixtures, demos, render, check (package named `swc` because stock-check already uses `sc`)
- `cli.py`: `python3 cli.py [<wallet> | tx <sig> | pool <mint or pool> | demo sandwich|clean|partial] [--json]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline)
- `telegram_integration/`: sandwich_check_tg.py, test_sandwich_check_tg.py, modified bot.py / free_tools_menu.py / config section
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/sandwich-check-20261225/`)

## Telegram
- `/workspace/telegram/sandwich_check_tg.py`
- Config `config.json -> sandwich_check.mode` = off | admins | public (live, no restart). Shipped as public.
- Test: `cd /workspace/telegram && python3 test_sandwich_check_tg.py`
