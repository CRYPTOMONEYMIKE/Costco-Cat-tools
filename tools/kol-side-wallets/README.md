# Costco Cat KOL Side-Wallet Finder (kol-side-wallets, standalone v3.1, Dec 29 2026)

Read-only research. Give a caller handle or a public Solana wallet and it lists other wallets linked to it by
direct on-chain SOL or token transfers, with the transactions behind each link.

Every link is labelled **"Evidence-based lead, not proof of ownership"**. A transfer shows that two wallets moved
SOL or tokens between them. It does not show who controls either wallet.

## Commands
    python3 cli.py                      # how to use
    python3 cli.py gake                 # by caller handle (pump.fun board name or X handle, @ optional)
    python3 cli.py <public wallet>      # by wallet; Solscan / GMGN / pump.fun profile links work too
    python3 cli.py list                 # the caller wallets on file
    python3 cli.py gake --json          # full data
    python3 cli.py gake --show-spam     # also show unsolicited incoming token transfers
    python3 cli.py gake --no-cache      # neither read nor save cached transactions

## Caller wallet list
`data/caller_wallets.json`: **301 wallets, 302 handles** (one wallet is listed under both JeanPhill and JeanPhilDev), 251 with an X handle.

Sources checked:
- Red Flags weekly copytrader snapshots, `/workspace/redflags/weekly_copytrader/snapshot_2026-12-1[47].json`, `snapshot_2026-12-21.json`, `snapshot_2026-12-28.json`, `snapshot_2026-12-29.json`. These come from the dethective KOLlector board and map a caller handle to a wallet. The snapshots store the wallet lower-cased, which loses base58 case.
- The original base58 case was taken from each caller's page on dethective.com/tailers/<handle> on Dec 29 2026 (saved in `data/sources/`). For 263 wallets the same cased address also appears in our own saved Red Flags / Telegram data, and all 263 matched.
- `/workspace/redflags/tools/caller_wallets.json` is empty (`{}`).
- `redflags/caller_dossiers_2026-12-16/DOSSIERS.md` says no investigation recorded a public wallet for those callers.
- Receipts Ledger stores caller handles and calls, but no caller wallet addresses.
- Caller lookup data under `/workspace/telegram/caller` stores X posts, not wallets.

The board attribution is third-party. It is recorded as the source, not treated as proof of who controls the wallet.

## How links are found
1. Scan the newest 3,000 signatures (at most 3 pages of 1,000), plus unread signatures remembered from earlier lookups, skipping failed transactions. Public signature lists do not say whether a transaction is a swap, so the transaction itself must be read to classify it.
2. Reuse previously checked transactions from the per-wallet cache. Fetch up to 300 additional successful transactions per lookup, using up to 8 parallel requests. When there are more unread transactions, about two thirds of this budget checks the newest ones and one third samples older ones. The next lookup fetches newer transactions and continues with ones not yet checked.
3. Skip failed transactions, DEX swaps (known DEX / router / launchpad programs, or swap logs), transactions that call any other program, mass distributions (same sender sends SOL, or the same token, to 5+ recipients in one transaction), and dust (under 0.001 SOL, under 0.01 USDC/USDT, zero-amount tokens).
4. Keep plain System Program SOL transfers and SPL Token / Token-2022 transfers where the wallet is the sender or the receiver. Token accounts are resolved to their owners.
5. Drop counterparties that are exchanges (14 labelled hot wallets from `telegram/prepump_system/cex_addresses.json`), program accounts, token accounts, or accounts owned by a program. If a counterparty's account type cannot be checked, leave it out and mark the result partial.
6. Rank leads:
   - stronger lead: SOL or tokens moved both ways
   - lead: direct transfer signed by the caller wallet
   - weak lead: incoming SOL or other transfer the caller wallet did not sign (can be unsolicited or spam)
   - Hidden by default: incoming token transfers the caller wallet did not sign, unless the caller wallet also sent something directly to that sender. The reply reports how many were hidden. Use --show-spam to show them last as "possible spam"; --json also includes a sample of the hidden transfers.
   Each lead lists up to 5 transactions with time (Pacific Time, America/Vancouver), amount, asset, direction and signature.

## Network limits and cache
- Displayed times use America/Vancouver, Mike's time zone. Since November 2026 this zone stays at UTC-7 throughout the year, unlike America/Los_Angeles, which is UTC-8 in winter. Earlier transactions still use the historical offset. The computer's own time zone is not used.
- Public RPC only (Helius is not used): solana-rpc.publicnode.com, solana.api.pocket.network, api.mainnet-beta.solana.com.
- Read methods only: getSignaturesForAddress, getTransaction, getMultipleAccounts. getAccountInfo is on the shared allow-list but is not needed by the scan.
- 30 second deadline per lookup, shared if a handle matches more than one wallet. The lookup runs in daemon threads and returns the best partial result when the deadline is reached. Counterparty accounts that were not checked are left out.
- 700 HTTP RPC calls max per lookup, retries included; each parallel transaction request counts as one call. 5 second request timeout. Rate-limited or unavailable hosts cool down with backoff, and other hosts are used.
- Some public nodes have pruned older history. Every short signature page is cross-checked on the other hosts and the results are merged. Null transactions are also checked on the other hosts. A short, non-empty history is considered complete only when one node returned every signature in the merged page and a different node returned at least one of those signatures. If only one node returned history, or the nodes returned unrelated signatures, the result is partial and history is not marked exhausted. If one additional node fails but the other two confirm the history, the result is not marked partial just because of that failure.
- Transaction version 1 is requested (maxSupportedTransactionVersion 1).
- About 6 seconds are kept back so the counterparty account checks can still run.
- Local cache: history_cache/<wallet>.json, or the directory set by KOL_SIDE_WALLETS_CACHE. It stores compact public transfer data for checked transactions, including which transactions were swaps. Transactions without usable transfers are stored in a shorter form. Up to 6,000 transactions per wallet and 400 wallets are kept; if a wallet exceeds that, older transactions outside the current scan are removed first. Cached results are reused even when a public node no longer returns that history. Counterparty accounts and filters are rechecked on every lookup. Only blockchain access is read-only; the cache is a local file.
- kolside/net.py also contains the older scanner client used by the legacy custom-client interface; its default limits match the current 30 seconds, 700 calls and 5 second timeout.
- If a limit is hit or older history remains, the result says "Partial result" and should be treated as a floor.
- Never signs, never sends, never asks for keys. Seed phrases and private keys are refused by the shared Secret Guard (copied from Same-Dev Bag Check).

## Known limits
- The scan is bounded, and all three public RPC nodes may themselves keep limited history.
- Exchange deposit addresses are not labelled, so a few can slip through.
- Wallets that only interact through swaps or programs will not show links.
- Hidden unsolicited token transfers can occasionally be legitimate incoming payments; use --show-spam to inspect them.

## Layout
- kolside/: inputs, registry, analyze, deep, render, check, net, labels, plus the shared guard files (secret_guard, web_secrets, addresses, base58, bip39_english, jsutil)
- data/caller_wallets.json, data/exchanges.json, data/sources/
- cli.py
- tests/: python3 -m unittest discover -s tests -v
- kolside/render.py: render_telegram() builds one plain-text Telegram message of at most 4,000 UTF-16 units and always keeps the disclaimer.
- INTEGRATION.md: notes for adding it to /tools later. Not wired in. /workspace/telegram was not edited.
