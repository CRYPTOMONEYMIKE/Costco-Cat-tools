# Costco Cat Crypto First-Aid (crypto-first-aid, Telegram v1, Dec 25 2026)

Read-only emergency triage and recovery checklist for people who just leaked a seed phrase or private key, signed a
bad transaction or approval, clicked a scam link / connected to a drainer, are watching funds leave, or were hit by a
fake support / recovery scam. Chains: Solana and EVM (Ethereum, Base, Arbitrum, BSC, Polygon). Fully offline: the tool
makes no network calls, never connects a wallet and never signs anything.

Ported from the Costco Cat Crypto First-Aid Emergency Kit web app (source in `reference/`, copied from
`/tmp/kep441_scan/bundles/crypto-first-aid`; its own vitest suite passes 19/19 and tsc is clean).

## Commands
- `/firstaid` - menu with quick-pick buttons (Seed leaked, Signed something bad, Connected to a drainer,
  Funds leaving now, Fake support, Solana, EVM)
- `/firstaid seed-leaked | bad-sign | approval-drainer | draining | fake-support` - asks which chain (chain buttons)
- `/firstaid solana | evm | ethereum | base | arbitrum | bsc | polygon` - chain menu (incident buttons)
- `/firstaid <chain> <problem>` - the full plan, e.g. `/firstaid solana seed-leaked`, `/firstaid base bad-sign`
- `/firstaid demo` - demo list; `/firstaid demo <problem>` - a practice plan
- Alias: `/hacked`. `/drainer` is NOT an alias: "drainer" is a moderation scam phrase, so /drainer is removed by
  moderation before any command runs (checked with bot.classify). /firstaid and /hacked had no existing use.
- `/tools` button: "🚑 Crypto First-Aid (/firstaid)" (callback `firstaid:how`), shown while public.

Every plan: plain-English summary first, numbered steps, then the web kit's details, then our own tools
(/walletradar, /nonceguard and /signdecoder for Solana; /walletradar, /approvals and /sweeper for EVM), then the
recovery-scam DM warning and the never-share-your-seed line. Label-safe: sites named without links, no @ mentions.

## Parity
2,076 comparisons against the web TypeScript: Secret Guard (detectSecret over fields and chains, paste guard), all 12
triage plans (3 chains x 4 incidents, every title, detail and link), progress label/percent, sanitizers (address, tx
hash, URL, notes), incident report formatting and log secret checks. 0 mismatches.

## Telegram additions (not in the web app)
1. Arbitrum, BSC and Polygon reuse the Ethereum plan with the chain name (and BNB for BSC) swapped, and tell the user
   to switch the revoke.cash network.
2. A "fake-support" plan built from the web kit's own rules.
3. Evidence step says "into a private note" instead of "into the incident log below" (Telegram has no incident log),
   and the seed step says "this chat" instead of "this page".
4. Quick-pick inline buttons; callback data is checked against a strict pattern.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secret Guard = the ported web STOP guard plus base64 64-byte keypairs, JSON keypair objects, comma/semicolon seed
  lists and nsec1. Seed phrases (12/15/18/21/24), private keys (base58/base64 keypairs, 64-hex, WIF, PEM, xprv family)
  and JSON keypairs are refused before anything is stored, never echoed or logged (recent.jsonl redaction hook in
  bot.py), and the pasted message is deleted when the bot has permission. The STOP reply tells the victim the wallet
  should be treated as compromised and warns about recovery-scam DMs.
- If the guard itself fails, it fails closed (long word lists or key-like blobs are treated as secrets).

## Layout
- `cfaid/`: triage, secrets, guard, sanitize, report, copy, render, base58, bip39_english
- `cli.py`: `python3 cli.py [problem | chain problem | demo ...]`
- `tests/`: `python3 -m unittest discover -s tests -v` (parity runs the reference TypeScript with node)
- `telegram_integration/`: crypto_first_aid_tg.py, test_crypto_first_aid_tg.py, modified bot.py / free_tools_menu.py / config section
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/crypto-first-aid-20261225/`)
- Config: config.json -> "crypto_first_aid": {"mode": "off|admins|public", "user_cooldown_seconds": 10}. Live: public.
