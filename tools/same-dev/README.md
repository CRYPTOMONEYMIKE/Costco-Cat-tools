# Costco Cat Same-Dev Bag Check (same-dev, Telegram v1, Dec 25 2026)

Read-only. Given a Solana token mint (or a Solscan / Solana Explorer / Pump.fun / Birdeye / DexScreener link),
Same-Dev Bag Check finds the token's creator/dev wallet and lists the other coins launched by that same dev,
with symbol, mint, market cap, liquidity and a status (alive / low-liq / rugged/dead). It also tries to find the
wallet that first sent SOL to the dev (the funding wallet), and gives a plain-English risk verdict written for a
13-year-old, with technical details below it.

Given a PUBLIC wallet instead (research note: "wallet -> group held coins by creator"), it groups the coins that
wallet holds by the dev who made each coin, so members can see when several bags come from the same dev.

## Data sources
- Solana JSON-RPC (Pocket, mainnet-beta, Helius last if HELIUS_API_KEY is set), read-only methods only:
  getAccountInfo (mint vs wallet), getTokenAccountsByOwner (wallet mode), getSignaturesForAddress + getTransaction
  (funding wallet; only when the creator's history fits in 3 pages of 1,000 signatures).
- RugCheck token report: creator, creatorTokens list (when RugCheck provides it; it is often null), risks
  ("creator history" danger mark), creator balance, launchpad.
- Jupiter lite-api token search: symbol, dev, market cap, liquidity, audit.devMints / devMigrations.
- DexScreener: fallback liquidity / market cap, and resolving a DexScreener pair link to its base token.
- Helius getAssetsByCreator was tried but returned HTTP 429 (rate limited), so it is not used.

Status rules: rugged/dead = marked rugged, liquidity < $100, or market cap < $5,000 (same dead line as /dev);
low-liq = liquidity < $1,000; otherwise alive; unknown = no market data.

## Commands
- /samedev - how to use
- /samedev <token mint> or a Solscan / DexScreener / Pump.fun link - same-dev report for that coin
- /samedev <public wallet> or a Solscan account link of a wallet - group held coins by dev
- /samedev demo - demo list; /samedev demo serialrug | demo clean | demo fresh | demo wallet (offline)
- Alias: /devbag. /dev and /copycat are NOT aliases (existing tools).
- /tools button: "🧬 Same-Dev Check (/samedev)" (callback samedev:how), shown while public.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secret Guard copied unchanged from Excess Rent Finder / Red Flag Wall (identical SHA-256), plus one extra check
  in inputs.secret_in_link: a base64 64-byte keypair inside a link path/query, including percent-encoded forms,
  because the shared guard splits link parts on "+" and a base64 key containing "+" could slip through.
  Secrets are refused before any logging or network call, redacted in recent.jsonl, and the pasted message is
  deleted when possible. Public mints, wallets and explorer links are not flagged.
- Never connects a wallet, never signs, never asks for keys.

## Known limits
- RugCheck often returns creatorTokens = null, so the list of other coins can be missing; the Jupiter all-time
  launch count (devMints) is still shown and used for the verdict.
- A dev can launch from other wallets, so "no other coins" is not proof.
- The funding wallet is only found when the creator's full history is visible (busy creators are skipped).

## Layout
- samedev/: inputs, scan, demos, render, check, net, secret_guard, web_secrets, addresses, base58, bip39_english, jsutil, jsnum
- cli.py: python3 cli.py [mint | link | wallet | demo ...]
- tests/: python3 -m unittest discover -s tests -v
- telegram_integration/: same_dev_tg.py, test_same_dev_tg.py, modified bot.py / free_tools_menu.py / config.json
- backups_before_change/: bot files before the change (also /workspace/change-backups/same-dev-20261225/)
- Config: config.json -> "same_dev": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Live: public.
