# Costco Cat Holder Entry Map (entry-map, Telegram v1, Dec 25 2026)

Read-only. Given a Solana token mint (or a Solscan / Solana Explorer / SolanaFM / Solana Beach / DexScreener /
Pump.fun / Birdeye link), the map looks at the top holders and estimates WHEN each big holder got in:

- launch wave (first hour after launch), early (first day), mid-run, late buyer
- entry time = first transaction of the holder's token account
- entry price, only when that first transaction was a buy paid in SOL or USDC/USDT (rent-only SOL drops and
  payments in another coin are not treated as a SOL buy price); compared with today's price -> in profit /
  about even / underwater, as a multiple
- share of checked big-holder supply that got in early, and early holders sitting on profit (sell overhang)
- pools, lockers, burns, exchanges, program-owned vaults / pool accounts and the dev wallet are left out
- very busy holder accounts that cannot be traced back within the page budget are marked; their entry is
  "on or before" the oldest transaction seen
- plain-English verdict first, holder-by-holder breakdown below, read-only / NFA reminder

## Data sources
- RugCheck token report: top holders with owners, knownAccounts labels (AMM / locker), markets, creator, detectedAt.
- Solana JSON-RPC, read-only methods only: getAccountInfo (mint vs wallet vs token account), getMultipleAccounts
  (skip program-owned holders), getSignaturesForAddress + getTransaction (jsonParsed, maxSupportedTransactionVersion 1),
  and getTokenLargestAccounts + getTokenSupply only as a fallback when RugCheck has no holder list.
- Endpoint order: api.mainnet-beta.solana.com first, then Pocket, PublicNode, Helius last (Helius returned 429).
- DexScreener: price USD, SOL price (only from SOL-quoted pairs; USDC-quoted priceNative is not a SOL price),
  pair creation time, market cap, liquidity; SOL/USD from the WSOL/USDC pair.
- Scan caps: up to 10 wallet holders, 5 signature pages (5,000 signatures) per holder, 26 pages total, 75 s budget.

## Commands
- /entrymap - how to use
- /entrymap <token mint> or a Solscan / DexScreener / Pump.fun / Birdeye link - live map
- /entrymap demo - demo list; /entrymap demo sniperheavy | demo organic | demo underwater (offline, made-up data)
- Alias: /holderentry.
- /tools button: "🗺️ Holder Entry Map (/entrymap)" (callback entrymap:how), shown while public.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secret Guard copied unchanged from the Year-End PnL Helper (identical SHA-256 for secret_guard.py and web_secrets.py),
  and the inputs.py link checks (base64 "+" and "/" keypair checks) are identical to pnl-helper's.
  Secrets are refused before any logging or network call, redacted in recent.jsonl, and the pasted message is
  deleted when possible. Public mints, wallets and explorer links are not flagged.
- Never connects a wallet, never signs, never asks for keys.

## Known limits
- Entry price is the price of the holder's FIRST transaction only; later buys / sells are not averaged.
- Holders who received coins by transfer, or paid with another coin, have a known entry time but no entry price.
- Top-20 holder list only; a live scan takes about 20-50 s.
- Estimates from public data. NFA.

## Layout
- entrymap/: inputs, scan, demos, render, check, net, secret_guard, web_secrets, addresses, base58, bip39_english,
  jsutil, jsnum
- cli.py: python3 cli.py [mint | link | demo sniperheavy|organic|underwater]
- tests/: python3 -m unittest discover -s tests -v
- telegram_integration/: entry_map_tg.py, test_entry_map_tg.py, modified bot.py / free_tools_menu.py / config.json
- backups_before_change/: bot files before the change (also /workspace/change-backups/entry-map-20261225/)
- Config: config.json -> "entry_map": {"mode": "off|admins|public", "user_cooldown_seconds": 30}. Live: public.
- Live bot folder: /workspace/telegram.
