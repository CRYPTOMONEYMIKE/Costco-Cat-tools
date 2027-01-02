# Costco Cat Portfolio Rug-Exposure Scan (portfolio-scan, Telegram v1, Dec 25 2026)

Read-only Solana wallet scan. A member sends a **public** wallet address (or a Solscan / Solana Explorer / SolanaFM /
Solana Beach account link) and the bot checks the coins in that wallet for rug signs: rugged or dead tokens, thin
liquidity, Token-2022 traps, mint/freeze authority, insider concentration, and similar flags. It returns a Wallet
Health Grade (A-F), Lives Left out of 9, value at risk, and a short list of what to check first.
It never connects a wallet, never signs anything and never asks for keys.

Ported from the Costco Cat Portfolio Rug-Exposure Scan v3 web app (source in `reference/`, copied from
`/workspace/costco_cat_tools/portfolio_scan_v3_verify/`). v3 is the version that fixed the Kepler #2 v2 review blockers.

## Commands
- `/portscan` - how to use
- `/portscan <public wallet>` or a Solscan account link - live read-only scan
- `/portscan demo` - demo list
- `/portscan demo degen` (aliases trench, survivor) - Degen Trench Survivor: Grade C, 5 / 9 lives
- `/portscan demo clean` (aliases bluechip, blue-chip) - Clean Blue-Chip Portfolio: Grade A, 9 / 9 lives
- `/portscan demo risky` (aliases risk, redflag, red-flag, high-risk) - High-Risk Red-Flag Bag: Grade F, 2 / 9 lives
- Alias: `/rugscan`. `/portfolio` is NOT an alias: it is the existing paper-trading `/paper portfolio` command.
- `/tools` button: "🛡️ Portfolio Rug Scan (/portscan)" (callback `portscan:how`), shown while mode is public.

## Parity
1,880 comparisons against the v3 web TypeScript: pubkey checks, dust filtering, DexScreener and RugCheck parsing,
risk classification, scoring, grades, lives, summaries, USD/percent formatting, the 3 demos, the web STOP guard,
and live-scan flows with mocked network responses. 0 mismatches.
Reference vitest: 8 files, 54/54 passed.

## Telegram additions
1. Solscan / explorer account links are accepted.
2. Telegram rendering adds a per-coin list and a read-only note. Label-safe: no @ mentions and no links.
3. Secret Guard = the web STOP guard plus base64 64-byte keypairs, JSON keypair objects, WIF, xprv family, PEM,
   nsec1, labelled/embedded secrets, comma/semicolon seed lists and repeated-word seed phrases.
4. RPC methods allowed: getBalance and getTokenAccountsByOwner only. HTTPS allow-list, no redirects.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secrets are refused before any logging or network call, never echoed or logged (recent.jsonl redaction hook in
  bot.py), and the pasted message is deleted when the bot has permission. Valid public wallet addresses are not secrets,
  including a public address that happens to contain the letters "xprv".
- If the guard itself fails, it fails closed.

## Layout
- `pscan/`: scan logic ported from the web app, plus Telegram input parsing, rendering and Secret Guard
- `cli.py`: `python3 cli.py [wallet | solscan link | demo ...]`
- `tests/`: `python3 -m unittest discover -s tests -v` (parity runs the reference TypeScript with node)
- `telegram_integration/`: portfolio_scan_tg.py, test_portfolio_scan_tg.py, modified/ bot.py, free_tools_menu.py, config.json
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/portfolio-scan-20261225/`)
- Config: config.json -> "portfolio_scan": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Live: public.
  Mode is read on each command, so it can be changed without a restart.

## Reference copy notes (behaviour unchanged)
- `reference/src/lib/dexscreener.ts`: local variable `unique` renamed to `uniq` so Semgrep 1.190 can parse the file.
- `reference/tests/stopGuard.test.ts`: fixture constants `SEED_*` renamed to `PHRASE_*` so the secret-leak scan
  does not flag the public BIP39 test vector. The phrases themselves are unchanged.
