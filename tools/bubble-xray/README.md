# Costco Cat Holder Bubble Map & Bundle X-Ray (bubble-xray, Telegram v1, Dec 25 2026)

Read-only Solana holder check. A member sends a token mint, a Solscan / Solana Explorer / SolanaFM / Solana Beach
token link, a DexScreener Solana link (token mint or pair address), or a Bubblemaps Solana link. Bubble X-Ray maps the
top holders, labels pools, lockers, exchanges and burns so LP wallets are not mistaken for insiders, groups wallets
that look linked by direct on-chain transfers into clusters (the bundled-supply pattern), and shows top-10
concentration with and without labeled infrastructure. It never connects a wallet, never signs anything and never
asks for keys.

Ported from the Costco Cat Holder Bubble Map & Bundle X-Ray web app v2 (source in `reference/app/`, extracted from
`/workspace/costco_cat_tools/kepler2_reviews/dec22_source_zips/bubble-xray-source-v2.zip`; identical to
`/tmp/kep441_scan/bundles/bubble-xray`). No newer bubble-xray source was found elsewhere in /workspace.

## Commands
- `/bubblexray` - how to use
- `/bubblexray <mint>` - live holder map
- `/bubblexray <Solscan, explorer, DexScreener or Bubblemaps link>` - same; a DexScreener pair link is resolved to its base token
- `/bubblexray demo` - demo list
- `/bubblexray demo bundle` (aliases bundled, cluster, simulated, sample) - offline simulated bundled cluster
- `/bubblexray demo jup` - live scan of Jupiter (JUP)
- `/bubblexray demo usdc` - live scan of USD Coin (USDC)
- Typing the offline demo mint `DemoBundle1111111111111111111111111111111` directly also shows the offline demo
  (that sample mint contains "o", which is not base58, so it could never be scanned live).
- Alias: `/bubbles`. `/bundle` is NOT an alias (existing bundle check). `/xray` is NOT an alias (Link X-Ray web shortcut).
  Neither "bubbles" nor "bubblexray" matches any moderation filter.
- `/tools` button: "🫧 Bubble X-Ray (/bubblexray)" (callback `bubblexray:how`), shown while mode is public.

## Parity
34,151 comparisons against the web TypeScript: web STOP guard and JSON keypair detection, mint checks and extraction,
holder/address labels and infrastructure detection, full holder analysis (clusters, edges, linked ids, top-10 raw and
excluding infrastructure) on the demo, the clusters.test.ts fixture and 120 random reports/graphs, DexScreener market
summary, formatting (pct, USD, Intl number, short address, UTC stamp), verdicts and technical notes, the offline demo
and plain summary, and 40 full live scans with mocked network responses (including failure, rate-limit, abort,
bad-JSON and missing-holder paths). 0 mismatches.
Reference vitest: 7 files, 30/30 passed. Reference tsc: 0 errors.

## Telegram additions
1. Solscan / explorer / DexScreener / Bubblemaps links are accepted; DexScreener pair links are resolved with the public
   `/latest/dex/pairs/solana/<pair>` endpoint.
2. A base58 string that does not decode to 32 bytes is rejected before any network call.
3. Telegram rendering: verdict, top-10 raw vs excluding labeled infrastructure, linked clusters with shortened wallets,
   top 12 holders with a text bar for bubble size and role, market line, RugCheck flags, warnings, honest-limit note.
   Label-safe: token names are sanitised, no @ mentions and no clickable links.
4. Secret Guard = the web STOP guard plus the shared Telegram guard (base64 64-byte keypairs, JSON keypair objects,
   WIF, xprv family, PEM, nsec1, labelled/embedded secrets, comma seed lists, secrets hidden inside link paths).
5. Network: HTTPS GET only to api.dexscreener.com and api.rugcheck.xyz, redirects refused, size cap, timeouts.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secrets are refused before any logging or network call, never echoed or logged (recent.jsonl redaction hook in
  bot.py), and the pasted message is deleted when the bot has permission. Valid public mints are not secrets.
- If the guard itself fails, it fails closed.

## Layout
- `bxray/`: scan logic ported from the web app, plus Telegram input parsing, rendering and Secret Guard
- `tests/`: `python3 -m unittest discover -s tests -v` (parity runs the reference TypeScript with node)
- `telegram_integration/`: bubble_xray_tg.py, test_bubble_xray_tg.py, modified/ bot.py, free_tools_menu.py, config.json, bubble_xray_tg.py
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/bubble-xray-20261225/`)
- Config: config.json -> "bubble_xray": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Live: public.
  Mode is read on each command, so it can be changed without a restart.

## Reference copy notes
- `reference/app/hooks/`: node resolver hook so the parity runner can import extensionless .ts imports (copied from
  the Copycat Radar reference). No source behaviour changed.
