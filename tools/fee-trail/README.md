# Costco Cat Fee Trail (fee-trail, Telegram v1, Dec 25 2026)

A member types `/feetrail <coin mint>` (alias `/feetrace`) and gets a read-only answer to one question:

**Who gets paid the creator fees on this Pump.fun coin?**

Note: the build brief described Fee Trail as a transaction-fee / priority-fee / Jito-tip inspector. The approved
fee-trail web app (Kepler #2 APPROVED v2, Dec 23 2026) is the Pump.fun creator-fee tool, so that is what was ported.

What it checks:
1. Secret guard rejects seed phrases / private keys before any network call.
2. Derives the Pump.fun bonding-curve PDA and reads it. Missing / wrong owner / undecodable -> "Not a Pump.fun bonding-curve token".
3. Reads the creator field. Missing or all-zero creator -> "This older curve does not store a creator address".
4. If the creator is the Pump Fees sharing-config PDA, reads the split: each shareholder, percent, admin, admin revoked or not.
5. Otherwise one wallet gets 100% (or the holder-rewards vault when the curve says so).
6. Reads the creator-vault SOL balance and subtracts rent so rent is not mistaken for unclaimed fees.
7. Adds token name/symbol and SOL/USD from DexScreener (CoinGecko fallback) when available.
8. RPC failure -> "Couldn't read this coin right now, try again". Never a fake $0 or "no fees".

Inputs: coin mint, or a pump.fun / DexScreener / Solscan / Birdeye / GeckoTerminal link. Offline demos:
`/feetrail demo single`, `/feetrail demo sharing`, `/feetrail demo locked`.

## Kepler #2 notes and how this build handles them
- v1 BLOCKER base58 all-zero key (33 '1's): fixed in v2; Python base58 round-trips DEFAULT_PUBKEY to 32 bytes (tested), and an
  81-byte curve with an all-zero creator reports unknown-creator instead of an RPC error (tested).
- v1 should-fix pickBestPair quote-token fallback: kept fixed, returns None (tested).
- v1 should-fix sharing-config fetch on single-creator coins: kept fixed; sharing config is fetched only when the creator is the
  sharing PDA, and sharing.mint must equal the scanned mint (tested).
- v1 should-fix verdict card canvas overflow / +N more / filename: card is web-only; the text reply shows up to 8 recipients then "+N more".
- v1 should-fix seed guard 12/24 only: v2 added 15/18/21 and numbered lists; Telegram guard also covers 13-word phrases, leading
  prose, prefixed phrases, 64-hex, 0x 32-byte, 128-hex, PEM, xprv/yprv/zprv, nsec1, JSON keypairs incl. quoted numbers, secrets inside links.
- v1 polish RPC round-robin primary/fallback: kept (tested). Telegram addition: api.mainnet-beta.solana.com as a third fallback.
- v1 polish demo vault rent 890,880: kept.
- v1 polish "Not affiliated with Costco Wholesale.": included in every reply footer.
- v2 cosmetic card gap: web-only, not applicable.
- Sharing admin address (web Technical details): shown shortened when the admin is still active.

## Safety
- Public coin addresses only. Secrets are refused before any network call, never echoed, never logged; in Telegram the pasted
  message is deleted when possible.
- Read-only: only getAccountInfo and getMinimumBalanceForRentExemption RPC reads, plus DexScreener / CoinGecko GETs. https only,
  fixed host allow-list, redirects refused, timeouts, size caps, JSON content type required. No keys, no wallet connection.
- Output is label-safe (no @ mentions, no links); token names/symbols from APIs are cleaned.

## Layout
- `ft/`: constants, base58, ed25519, pda, rent, decode, net, market, scan, guard, demos, fmt, render, check
- `cli.py`: `python3 cli.py [mint | link | demo single|sharing|locked] [--json]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline)
- `web_src_v2/`: the approved web v2 source (reference only; not changed or published)
- `telegram_integration/`: fee_trail_tg.py, test_fee_trail_tg.py, modified bot.py / free_tools_menu.py / config section
- `backups_before_change/`: bot files before the change (`/workspace/change-backups/fee-trail-20261225/`)

## Telegram
- `/workspace/telegram/fee_trail_tg.py`: `/feetrail [coin mint]`, alias `/feetrace`
- `/fees` was NOT used: bare `/fees` is the SOL/ETH gas check and `/fees <CA>` is the older Market Safety Board creator-fee routing check.
- `/tools` menu button: "🧾 Fee Trail (/feetrail)" (callback `feetrail:how`), shown while public
- Config `config.json -> fee_trail.mode` = off | admins | public (live, no restart). Shipped as public.
- Test: `cd /workspace/telegram && python3 test_fee_trail_tg.py`
