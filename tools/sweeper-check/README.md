# Costco Cat Sweeper-Bot Detector (sweeper-check, Telegram v1, Dec 25 2026)

Read-only. Given a PUBLIC Solana wallet (or a Solscan / Solana Explorer / SolanaFM / Solana Beach account link),
the detector reads the wallet's recent public transactions and token accounts and looks for sweeper-bot /
compromised-wallet signs:

- rapid auto-sweeps: SOL arrives, then within 30 seconds leaves again, sending on at least half of what came in,
  and the outflow drains the wallet (leaves 0.003 SOL or less, or moves at least 90% of the SOL it had)
- repeated sweeps to the same destination wallet
- sweeps that leave the wallet near empty
- outgoing SOL transfers whose fee was paid by another wallet (the wallet did not start them itself)
- token accounts with a balance that still have a delegate (someone else allowed to move the tokens);
  a foreign close authority is listed as evidence but does not change the verdict by itself
- tokens (not USDC/USDT) that arrived and left again within minutes, listed as evidence only

Plain-English verdict first: LIKELY COMPROMISED / WATCH / NO SWEEPER SIGNS. LIKELY COMPROMISED adds urgent steps:
DO NOT send more SOL or tokens to this wallet; move any remaining assets only if safe; create a brand-new wallet
on a clean device; never share seed phrases; check token delegates. Technical evidence below (inbound -> outbound
times, seconds and slots, recurring destination, left-behind balance), read-only / NFA reminder.

## Data sources
- Solana JSON-RPC, read-only methods only: getAccountInfo (balance, wallet vs token mint / token account / program),
  getSignaturesForAddress (latest 150), getTransaction (jsonParsed, maxSupportedTransactionVersion 1; newest 60
  successful transactions, 4 parallel reads, 75 s budget), getTokenAccountsByOwner (SPL Token + Token-2022).
- Endpoint order: api.mainnet-beta.solana.com first, then Pocket, PublicNode, Helius last (Helius returned 429).
- A live scan takes about 5-30 s.

## Commands
- /sweepcheck - how to use
- /sweepcheck <public wallet address> or a Solscan / Solana Explorer account link - live check
- /sweepcheck demo - demo list; /sweepcheck demo compromised | demo watch | demo clean (offline, made-up data)
- Alias: /solsweep.
- /sweeper was NOT used: it is already the EVM EIP-7702 Sweeper Check. /drainercheck was not used.
- /tools button: "🧹 Sweeper Check (/sweepcheck)" (callback sweepcheck:how), shown while public.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secret Guard copied unchanged from the Holder Entry Map (identical SHA-256 for secret_guard.py and web_secrets.py),
  and the inputs.py link checks (base64 "+" and "/" keypair checks) are identical to entry-map's.
  Secrets are refused before any logging or network call, redacted in recent.jsonl, and the pasted message is
  deleted when possible. Public wallets and explorer links are not flagged.
- Never connects a wallet, never signs, never asks for keys.

## Known limits
- Looks at the newest 60 successful transactions only; a sweeper that is quiet right now can be missed.
- A fast manual forward that empties the wallet can look similar. It is a warning sign, not proof.
- Token accounts with a zero balance are ignored for delegate / close-authority flags.

## Layout
- sweepercheck/: inputs, scan, demos, render, check, net, secret_guard, web_secrets, addresses, base58,
  bip39_english, jsutil, jsnum
- cli.py: python3 cli.py [wallet | link | demo compromised|watch|clean]
- tests/: python3 -m unittest discover -s tests -v
- telegram_integration/: sweeper_check_tg.py, test_sweeper_check_tg.py, modified bot.py / free_tools_menu.py / config.json
- backups_before_change/: bot files before the change (also /workspace/change-backups/sweeper-check-20261225/)
- Config: config.json -> "sweeper_check": {"mode": "off|admins|public", "user_cooldown_seconds": 30}. Live: public.
- Live bot folder: /workspace/telegram.
