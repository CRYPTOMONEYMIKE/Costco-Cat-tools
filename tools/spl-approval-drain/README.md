# Costco Cat SPL Approval & Drain Checker (spl-approval-drain, Telegram v1, Dec 27 2026)

Read-only. Paste one PUBLIC Solana wallet (or a Solscan / Solana Explorer / SolanaFM / Solana Beach account link).
Never connects a wallet, never signs, never asks for a seed phrase or private key.

## Commands
- `/detox` - how to use
- `/detox <public Solana wallet>` or a Solscan / explorer account link
- `/detox demo delegates | demo drained | demo clean` - offline demos (made-up data)
- Alias: `/spldetox`
- `/tools` button: "Token Approvals & Drain Check (/detox <wallet>)" (callback `detox:how`), shown while public.
- Not used: `/approvals` (older EVM approval viewer), `/delegates` (Wallet Radar alias), `/drain` (older post-drain tracer).

## What it checks
1. Active approvals (detox): getTokenAccountsByOwner for SPL Token and Token-2022 (jsonParsed). A token account with a
   delegate and delegatedAmount > 0 is listed with mint, delegate, approved amount (u64::MAX shown as unlimited),
   balance and a Solscan link to the token account, plus revoke steps. Delegate left at 0, a close authority that is
   not the wallet, and Token-2022 permanent delegates held by someone else are listed as extra items.
2. Drain signs: the last 40 signatures, each read with getTransaction (jsonParsed, maxSupportedTransactionVersion 1).
   Uses the wallet's own pre/post balance changes. Flags a sweep (2+ assets left in one transaction, nothing back),
   a rapid burst (3+ assets left across transactions within 10 minutes, nothing back), Approve / ApproveChecked and
   SetAuthority instructions on the wallet's accounts, and large outbound moves (0.5+ SOL, or 80%+ of a balance) or
   sends to a receiver with 5 or fewer transactions. Each flag links to Solscan.
   False-positive guards found in live testing: rent paid to create token accounts is added back to the SOL change,
   and transactions that ran a swap / route are not treated as drains (router swaps can send output elsewhere).

## Network
Read-only JSON-RPC only: getAccountInfo, getTokenAccountsByOwner, getSignaturesForAddress, getTransaction.
Order: mainnet-beta, Pocket, PublicNode, then Helius when HELIUS_API_KEY is set (Helius returned HTTP 429 on
Dec 27 2026). The key is only placed in the request URL and is never logged or shown. https allow-list, redirects
refused, size cap, timeouts.

## Telegram
- /workspace/telegram/spl_drain_tg.py, test_spl_drain_tg.py
- config.json -> "spl_drain": {"mode": "public", "user_cooldown_seconds": 30}
- Live since Dec 27 2026 8:41 PM PT (bot restarted by its watchdog).
