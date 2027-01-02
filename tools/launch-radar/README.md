# Costco Cat Launch Radar (launch-radar, Telegram v1, Dec 25 2026)

Read-only Solana launch check. A member sends a token mint, a Solscan / Solana Explorer / SolanaFM / Solana Beach
token link, or a DexScreener Solana link (token mint or pair address). Launch Radar reads the top Solana pool where
the mint is the base token from public DexScreener data and gives a 0-100 Safety Score from 7 checks: liquidity,
pair age (first 5 minutes), FDV vs liquidity, volume vs liquidity, buy vs sell pressure, price swings, and
multi-pair / copycat pools. Verdicts: LOW RISK SIGNALS (72+), CAUTION (42-71), HIGH RISK (under 42). It never
connects a wallet, never signs anything and never asks for keys.

Ported from the Costco Cat Launch Radar web app v2 (source in `reference/app/`, extracted from
`/workspace/costco_cat_tools/kepler2_reviews/dec22_source_zips/launch-radar-source-v2.zip`; identical to
`/tmp/kep441_scan/bundles/launch-radar` apart from its node_modules). No newer launch-radar source was found
elsewhere in /workspace.

## Commands
- `/launchradar` - how to use
- `/launchradar <mint>` - live Safety Score
- `/launchradar <Solscan, explorer or DexScreener link>` - same; a DexScreener pair link is resolved to its base token
- `/launchradar demo` - demo list
- `/launchradar demo healthy` (aliases harbor, established, low) - FICTIONAL DEMO healthy established pool ($HARBOR)
- `/launchradar demo thin` (aliases pond, fresh, caution) - FICTIONAL DEMO thin-liquidity fresh launch ($POND)
- `/launchradar demo high` (aliases washl, wash, rug, high risk) - FICTIONAL DEMO high-risk wash/rug pattern ($WASHL)
- Typing one of the three fictional demo mints directly also shows that offline demo (same as the web app).
- Alias: `/firstradar`. `/launchcheck` is NOT an alias (existing Daily Launch Check list). Neither "launchradar"
  nor "firstradar" matches any existing bot command or moderation filter.
- `/tools` button: "🚀 Launch Radar (/launchradar)" (callback `launchradar:how`), shown while mode is public.

## Parity
40,792 comparisons against the web TypeScript v2: base58 decoding and CA/WIF/secret-key checks, the web STOP guard,
input validation, formatting (USD, pct, ratio, age, UTC stamps, receipt stamp, short CA, clip), all 7 scoring checks,
verdicts, top metrics and share summaries on the 3 demos, fixed edge cases and 250 random snapshots, demo cards,
pair picking and snapshot building, URL allow-listing, number coercion, and 67 full scans with mocked network
responses (secrets, empty, invalid, demos, no pairs, non-Solana, rate-limit, HTTP errors, network, abort, bad JSON).
0 mismatches.
Reference vitest: 7 files, 33/33 passed. Reference tsc: 0 errors.

## Telegram additions
1. Solscan / explorer / DexScreener links are accepted; DexScreener pair links are resolved with the public
   `/latest/dex/pairs/solana/<pair>` endpoint.
2. Telegram rendering: verdict with score, top metrics, top pool, all 7 checks with status marks and plain
   explanations, takeaway, notes, honest-limit note. Label-safe: token names are sanitised, no @ mentions and no
   clickable links.
3. Secret Guard = the web STOP guard plus the shared Telegram guard (base64 64-byte keypairs, JSON keypair objects,
   WIF, xprv family, PEM, nsec1, labelled/embedded secrets, comma seed lists, secrets hidden inside link paths).
4. Link false-positive fix: the web guard treats any text of exactly 12 or 24 alphabetic words as a seed phrase, and
   `https://explorer.solana.com/address/<mint>` can split into exactly 12 words when digits inside the mint split it.
   A recognized Solana link is re-checked with the link removed; it is cleared only if its address is a valid public
   32-byte address and nothing else in the message is a secret. Real secrets (including a secret pasted next to such
   a link) stay refused. Covered by unit and Telegram tests.
5. Network: HTTPS GET only to api.dexscreener.com, redirects refused, size cap, 10 s timeout.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secrets are refused before any logging or network call, never echoed or logged (recent.jsonl redaction hook in
  bot.py), and the pasted message is deleted when the bot has permission. Valid public mints are not secrets.
- If the guard itself fails, it fails closed.

## Layout
- `lradar/`: scan logic ported from the web app, plus Telegram input parsing, rendering and Secret Guard
- `tests/`: `python3 -m unittest discover -s tests -v` (parity runs the reference TypeScript with node)
- `telegram_integration/`: launch_radar_tg.py, test_launch_radar_tg.py, modified/ bot.py, free_tools_menu.py, config.json, launch_radar_tg.py
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/launch-radar-20261225/`)
- Config: config.json -> "launch_radar": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Live: public.
  Mode is read on each command, so it can be changed without a restart.

## Reference copy notes
- `reference/app/hooks/`: node resolver hook so the parity runner can import extensionless .ts imports and JSON
  word lists (based on the Bubble X-Ray reference hook). No source behaviour changed.
- `reference/app/node_modules` is a symlink to the original bundle's node_modules and is excluded from releases.
