# Costco Cat Excess Rent Finder (excess-rent, Telegram v1, Dec 25 2026)

Read-only Solana scanner. Solana lowered the rent-exempt minimum (SIMD-0437; step 3 live on mainnet since
Dec 9 2026: a 165-byte token account now needs 754,475 lamports instead of 2,039,280). Older token accounts still
hold the old, bigger deposit, and the account owner can withdraw the extra with the token program's
WithdrawExcessLamports instruction without closing the account.

A member sends a **public** wallet address (or a Solscan / Solana Explorer account link). The bot reads the
wallet's SPL Token and Token-2022 accounts (getTokenAccountsByOwner, jsonParsed), asks
getMinimumBalanceForRentExemption for each account's actual byte length (cached per length), and computes
excess = max(0, lamports - current minimum) for every account. Results are split into:

- **Still holding tokens**: excess withdrawable without closing. /rentreclaim does not count these.
- **Empty (0 tokens)**: excess shown, plus the full lamports returned if the empty accounts are closed, with a
  "do not add" note so nobody double-counts.
- Wrapped SOL (native) accounts are skipped (their lamports include the wrapped SOL itself).

It adds a live SOL/USD estimate (same DexScreener helper as Rent Reclaim, with fallback), lists the accounts with
the largest stuck excess, and gives safe plain-English steps. It also checks "claim excess SOL" / "rent refund"
links for drainer signs (STOP / CAUTION / OFFICIAL), extending Rent Reclaim's fake-reclaim link checker.
It never connects a wallet, never signs anything and never asks for keys.

## Commands
- /excessrent - how to use
- /excessrent <public wallet> or a Solscan account link - live read-only scan
- /excessrent demo - demo list; /excessrent demo whale | demo held | demo scamlink (offline)
- /excessrent url <link> (or just paste a link) - fake "claim excess SOL" link check
- Alias: /rentexcess. /rent, /rentreclaim and /reclaim are NOT aliases (existing rent tools).
- /tools button: "💸 Excess Rent (/excessrent)" (callback excessrent:how), shown while public.

## Live check (Dec 25 2026)
- 39HzkK84...: 0.089020 SOL excess, 0.087552 SOL of it in 117 accounts that still hold tokens (matches the research probe).
- 7PTm4sip...: 0.003347 SOL excess, all in held accounts (matches the research probe).

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secret Guard copied unchanged from Red Flag Wall (shared Telegram guard): seed phrases, private keys, WIF, PEM,
  xprv, nsec1, base64/JSON keypairs, and private keys hidden inside explorer links are refused before any logging
  or network call, never echoed or logged (recent.jsonl redaction hook in bot.py), and the pasted message is
  deleted when the bot has permission. Valid public wallet addresses and explorer account links are not secrets.
- If the guard itself fails, it fails closed.
- RPC: read-only methods only (getTokenAccountsByOwner, getBalance, getMinimumBalanceForRentExemption), https
  allow-list, redirects refused.

## Layout
- xrent/: excess (math + parsing), scan (input + live scan), demos, render, check, phishing (link check),
  net, price, jsnum, secret_guard, web_secrets, addresses, base58, bip39_english, jsutil, constants
- cli.py: python3 cli.py [wallet | solscan link | demo ... | url <link>]
- tests/: python3 -m unittest discover -s tests -v
- telegram_integration/: excess_rent_tg.py, test_excess_rent_tg.py, modified bot.py / free_tools_menu.py / config.json
- backups_before_change/: bot files before the change (also /workspace/change-backups/excess-rent-20261225/)
- Config: config.json -> "excess_rent": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Live: public.
