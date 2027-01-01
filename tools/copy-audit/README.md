# Costco Cat Copy-Trader Wallet Audit (copy-audit, Telegram v1, Dec 25 2026)

Read-only audit of a PUBLIC Solana wallet: "Would YOU have made money copying this wallet?" It rebuilds closed trades
(FIFO lots) from the wallet's recent public history and checks whether the headline PnL is real and copyable, or a trap:
one lucky trade (best-trade strip-out), tokens that arrived by transfer and were sold as fake profit, sells whose buys are
older than the scanned window, first-block / ultra-short holds, and high-slippage microcap exits. It then replays the
trades with a copy delay (default 2 blocks), $200 buys and 1.5% fees+slippage, exactly like the web app defaults.
It never connects a wallet, never signs anything and never asks for keys.

Ported from the Costco Cat Copy-Trader Wallet Audit web app (source in `reference/`, extracted from
`/workspace/costco_cat_tools/kepler2_reviews/dec22_source_zips/copy-audit-source.zip`; same source as
`/tmp/kep441_scan/bundles/copy-audit` apart from package-lock metadata).

## Commands
- `/copyaudit` - how to use
- `/copyaudit <public wallet>` - live audit
- `/copyaudit <Solscan / Solana Explorer / SolanaFM / Solana Beach wallet link>` - same
- `/copyaudit <wallet> 30d 5s` - optional window (7d, 30d, 90d, all) and copy delay (1b, 2b, 5s, 15s)
- `/copyaudit demo` - demo list
- `/copyaudit demo trap` (exit-trap) | `demo lottery` | `demo dump` (transfer-dump) | `demo swing` - the 4 educational presets (offline)
- Typing one of the four preset placeholder addresses directly also shows that demo.
- Alias: `/whaleaudit`. `/copytrap` is NOT an alias (existing Phase 14A Copy-Trader Trap Check). Neither "copyaudit"
  nor "whaleaudit" matches any existing bot command or moderation filter.
- `/tools` button: "🕵️ Copy-Trader Audit (/copyaudit)" (callback `copyaudit:how`), shown while mode is public.

## Parity
2,453 case groups / 416,777 leaf values compared against the web TypeScript: base58, the web STOP guard, price paths and
interpolation, formatting (USD, signed USD, pct, win rate, hold, short address, UTC stamp, median), trade reconstruction,
window filters, PnL / win rate / strip-out / adjusted PnL, trap flags, fee math, copy delays, single-trade and full copy
replays, all presets across windows and delays with verdicts, best-share text and plain summaries, transaction
normalisation, ledger events from transactions, and 40 live scans with mocked RPC/DexScreener responses (invalid, empty,
rate limit, 403, HTTP errors, network failure, bad JSON, null body, DexScreener failure, event cap). 0 mismatches.
Reference vitest: 6 files, 25/25 passed. Reference tsc: 0 errors.

## Telegram additions
1. Solscan / explorer wallet links are accepted; optional window and delay words.
2. Telegram rendering: verdict headline + detail, realized PnL, win rate, PnL without best trade, best trade share,
   adjusted PnL, trap flags, copy replay, up to 8 recent closed trades, window note, honest-limit note. Label-safe:
   token symbols are sanitised, no @ mentions and no clickable links.
3. Secret Guard = the web STOP guard plus the shared Telegram guard (base64 64-byte keypairs, JSON keypair objects,
   WIF, xprv family, PEM, nsec1, labelled/embedded secrets, comma seed lists, secrets hidden inside link paths).
4. Link false-positive fix: a recognized Solana wallet link that the seed heuristic flags is re-checked with the link
   removed; it is cleared only if its address is a valid public 32-byte address and nothing else is a secret.
5. Network: JSON-RPC POST only to solana-rpc.publicnode.com / api.mainnet-beta.solana.com and HTTPS GET only to
   api.dexscreener.com; redirects refused, size cap, timeouts.

## Reference copy notes
- `reference/src/lib/dexscreener.ts`: Semgrep could only partially parse the original file (parser bug around the
  `[...new Set(...)]` / `new Map<...>()` / chunked `Promise.all` block). The unique-mint list is now built with a simple
  loop and token markets are fetched one at a time instead of in parallel batches of 8. Results are unchanged
  (parity 0 mismatches, vitest 25/25); only request concurrency differs.
- `reference/hooks/`: node resolver hook so the parity runner can import extensionless .ts imports.
- `reference/node_modules` is a symlink to the original bundle's node_modules and is excluded from releases.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secrets are refused before any logging or network call, never echoed or logged (recent.jsonl redaction hook in
  bot.py), and the pasted message is deleted when the bot has permission. Valid public wallets and Solscan /
  explorer.solana.com wallet links are not secrets.
- If the guard itself fails, it fails closed.

## Layout
- `caudit/`: audit logic ported from the web app, plus Telegram input parsing, rendering and Secret Guard
- `tests/`: `python3 -m unittest discover -s tests -v` (parity runs the reference TypeScript with node)
- `telegram_integration/`: copy_audit_tg.py, test_copy_audit_tg.py, modified/ bot.py, free_tools_menu.py, config.json, copy_audit_tg.py
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/copy-audit-20261225/`)
- Config: config.json -> "copy_audit": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Live: public.
  Mode is read on each command, so it can be changed without a restart.
