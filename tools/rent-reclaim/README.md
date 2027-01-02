# Costco Cat Rent Reclaim (rent-reclaim, Telegram v1, Dec 25 2026)

Read-only Solana rent scanner. A member sends a **public** wallet address (or a Solscan / Solana Explorer account link)
and the bot counts empty SPL Token and Token-2022 accounts, adds up the exact rent (lamports) locked in them plus a
USD estimate, lists frozen, dust, held, wrapped-SOL and close-authority-restricted accounts separately, and explains
how to close empty accounts safely. It also checks "reclaim SOL" / incinerator links for fake-site signs.
It never connects a wallet, never signs anything and never asks for keys.

Ported from the Costco Cat Rent Reclaim web app (source in `reference/`, copied from
`/tmp/kep441_scan/bundles/rent-reclaim`).

## Commands
- `/rentreclaim` - how to use
- `/rentreclaim <public wallet>` or a Solscan account link - live read-only scan
- `/rentreclaim demo` - demo list; `/rentreclaim demo clean | big-bag | frozen` (big-bag = the web app's
  "Active Memecoin Trader" demo, 82 empty accounts)
- `/rentreclaim url <link>` (or just paste a link) - fake-incinerator link check (STOP / CAUTION / OFFICIAL)
- Alias: `/reclaim`. `/rent` is NOT an alias: it is the existing /tools shortcut for the Solana Rent & Dust Checker
  web app.
- `/tools` button: "💰 Rent Reclaim (/rentreclaim)" (callback `rentreclaim:how`), shown while public.

## Parity
2,341 comparisons against the web TypeScript: rent reports, summaries, SOL/USD formatting, RPC account parsing,
account classification, all 3 demos, the web Secret Guard, the fake-incinerator URL checker (incl. punycode
decoding), SOL price picking, price fetchers, pubkey checks, backoff and wallet scans. 0 mismatches. Plus 9,010
number-formatting comparisons with JavaScript (0 mismatches).

## Telegram additions (not in the web app)
1. Empty accounts whose close authority is set to a different wallet are moved out of the closeable count and
   listed as close-authority restricted.
2. Solscan / Solana Explorer / SolanaFM / Solana Beach account links are accepted.
3. A pasted link is run through the web app's fake-incinerator URL checker. URL parsing uses Node's WHATWG URL
   parser (stdin only, fixed argv) so results match the browser exactly; a small fallback parser is used only if
   Node is missing.
4. RPC endpoints: the web app's Pocket and mainnet-beta endpoints, then Helius as a last resort when
   HELIUS_API_KEY is set. Only read methods (getBalance, getTokenAccountsByOwner) are allowed.
5. Secret Guard adds base64 64-byte keypairs, JSON keypair objects, WIF, xprv family, PEM, nsec1, keys embedded in
   prose, comma/semicolon seed lists and repeated-word seed phrases (e.g. the standard test vector).

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secrets are refused before any network call, never echoed or logged (recent.jsonl redaction hook in bot.py), and
  the pasted message is deleted when the bot has permission. Valid public wallet addresses are not secrets.
- If the guard itself fails, it fails closed.

## Layout
- `rrec/`: rent, summary, demos, demo_keys, secret_guard, phishing, price, net, scan, check, render, jsnum, base58,
  bip39_english, constants
- `cli.py`: `python3 cli.py [wallet | solscan link | demo ... | url <link>]`
- `tests/`: `python3 -m unittest discover -s tests -v` (parity runs the reference TypeScript with node)
- `telegram_integration/`: rent_reclaim_tg.py, test_rent_reclaim_tg.py, modified bot.py / free_tools_menu.py / config.json
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/rent-reclaim-20261225/`)
- Config: config.json -> "rent_reclaim": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Live: public.
