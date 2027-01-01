# Costco Cat Rug-Check Scorecard (rug-check-scorecard, Telegram v1, Dec 25 2026)

Read-only plain-English A-F safety grade for a Solana token. It reads public RugCheck (report + summary) and
DexScreener data and scores 5 checks worth 20 points each: mint & freeze authority, top holders & insiders,
liquidity & LP lock, token age & trading, and creator & risk flags. Total 0-100 maps to A (>=90), B (>=75),
C (>=60), D (>=40), F. It never connects a wallet, never signs anything and never asks for keys.

Ported from the Costco Cat 15-Second Rug-Check Scorecard web app (source in `reference/`, extracted from
`/workspace/costco_cat_tools/kepler2_reviews/dec22_source_zips/rug-check-scorecard-source.zip`; identical to
`/tmp/kep441_scan/bundles/rug-check-scorecard`).

## Commands
- `/rugscore` - how to use
- `/rugscore <mint>` - live scorecard
- `/rugscore <RugCheck / DexScreener / Solscan / Birdeye link>` - same (links parsed locally, never fetched)
- `/rugscore <Solana Explorer / SolanaFM / Solana Beach token link>` - same (Telegram addition)
- `/rugscore demo` - demo list
- `/rugscore demo usdc` - live lookup of the official USDC mint (Grade A)
- `/rugscore demo mid` - fictional $PAPER mid-risk launch (offline)
- `/rugscore demo high` - fictional $FAKEPUMP rug trap, Grade F (offline)
- Typing either fictional demo mint directly also shows that demo (same as the web app).
- Alias: `/ruggrade`. `/scorecard` is NOT an alias (existing Caller Receipts alias of /ledger); `/rugscan` stays
  Portfolio Rug Scan. Neither "rugscore" nor "ruggrade" matches any existing bot command or moderation filter.
- `/tools` button: "📋 Rug Scorecard (/rugscore)" (callback `rugscore:how`), shown while mode is public.

## Parity
2,602 case groups / 171,994 leaf values compared against the web TypeScript: base58 decode/validation/shortening,
the web STOP guard, link extraction, input validation, formatting (USD, pct, age, UTC stamp, clamp), grade bands,
~790 snapshots scored (all 5 checks, statuses, plain + technical lines, verified-major logic, takeaway, share
summary), demos, lookup URL allow-list, live snapshot building from API payloads, and ~560 lookups with mocked
RugCheck/DexScreener responses (404/429/5xx, network failure, timeout, bad JSON, null body, empty pairs, 204).
0 mismatches. Reference vitest: 5 files, 19/19 passed. Reference tsc: 0 errors.

## Telegram additions
1. Solana Explorer / SolanaFM / Solana Beach token links are accepted in addition to the web app's link hosts.
2. Telegram rendering: grade + score, 5 checks with status marks, plain-English lines and technical details,
   takeaway, notes, scan time, honest-limit note. Label-safe: token names/symbols are sanitised, no @ mentions and
   no clickable links.
3. Secret Guard = the web STOP guard plus the shared Telegram guard (base64 64-byte keypairs, JSON keypair objects,
   WIF, xprv family, PEM, nsec1, labelled/embedded secrets, comma seed lists, secrets hidden inside link paths).
4. Link false-positive fix: a recognized Solana link that the seed heuristic flags is re-checked with the link
   removed; it is cleared only if it holds a valid public 32-byte address, nothing else is a secret, and the link
   has no base58 run longer than 44 chars. (The web link parser cuts path segments at 44 chars, so a WIF or
   88-char key inside a link would otherwise be truncated into something mint-shaped; that is now refused.)
5. Network: HTTPS GET only to api.rugcheck.xyz and api.dexscreener.com; redirects refused, size cap, 8 s timeout.

## Reference copy notes
- `reference/src/lib/base58.test.ts`: the test fixture variable named with the words "private" + "Key" was renamed
  to `sampleKeypair` so the secret-leak regex scan does not flag the public test vector. Test logic unchanged
  (vitest 19/19).
- `reference/hooks/`: node resolver hook so the parity runner can import extensionless .ts imports.
- `reference/node_modules` is a symlink to the original bundle's node_modules and is excluded from releases.
- Demo snapshots stamp fetchedAt with the wall clock; the parity runner pins that clock on both sides.
- Web quirk kept for parity: the liquidity technical line prints "Market cap to LP ratio: unknownx" when the ratio
  is unknown (the "x" suffix sits outside the ternary in the web source).

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secrets are refused before any logging or network call, never echoed or logged (recent.jsonl redaction hook in
  bot.py), and the pasted message is deleted when the bot has permission. Valid public mints and explorer links are
  not secrets.
- If the guard itself fails, it fails closed.

## Layout
- `rscore/`: scorecard logic ported from the web app, plus Telegram input parsing, rendering and Secret Guard
- `tests/`: `python3 -m unittest discover -s tests -v` (parity runs the reference TypeScript with node)
- `telegram_integration/`: rug_check_scorecard_tg.py, test_rug_check_scorecard_tg.py, modified/ bot.py,
  free_tools_menu.py, config.json, rug_check_scorecard_tg.py
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/rug-check-scorecard-20261225/`)
- Config: config.json -> "rug_check_scorecard": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Live: public.
  Mode is read on each command, so it can be changed without a restart.
