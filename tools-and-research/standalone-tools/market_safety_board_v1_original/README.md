# Phase 9 Market Safety Board: /pegs, /funding, /fees <CA>

Standalone, read-only Python package for Kepler #1's Telegram bot. **Pure Python 3 standard library** (urllib, json, hashlib, base64). No pip packages or API keys needed.

## What's inside

| Command | Function | Data source |
|---|---|---|
| /pegs | format_pegs() / fetch_pegs() | DefiLlama stablecoins: https://stablecoins.llama.fi/stablecoins?includePrices=true |
| /funding [COIN] | format_funding() / fetch_funding() | Hyperliquid: POST https://api.hyperliquid.xyz/info {"type":"metaAndAssetCtxs"} |
| /fees <CA> | format_fees(ca) / fetch_fees(ca) | Solana RPC (default https://api.mainnet-beta.solana.com, override with SOLANA_RPC_URL or rpc_url=) |

Every format_* function returns Telegram-ready plain text. The top part is short and plain, with emojis. The technical details come below it. Every fetch_* function returns a structured dict with ok, status (green/yellow/red), error and error_kind, and it never raises on API problems.

## Status rules

- **Pegs:** 🟢 within 0.5% of $1.00 · 🟡 0.5% to 1.5% off, or the price is missing or unreadable · 🔴 more than 1.5% off. A missing price is never green. Core list: USDT, USDC, USDS (Sky Dollar), DAI, FDUSD, PYUSD, USDe, USD1, RLUSD, USDG. The largest supply wins when a symbol is shared. Other USD stablecoins with $100M+ supply that are more than 0.5% off peg are listed too.
- **Funding:** hourly % = funding × 100, and annualized % = hourly × 24 × 365. Open interest in USD = openInterest × markPx. Positive funding means longs are paying shorts, and negative means shorts are paying longs. Levels by annualized size: 🟢 under 25% · 🟡 25% to 100% · 🔴 100% or more. The overview shows BTC, ETH and SOL plus the 5 biggest funding rates among markets with at least $250K open interest. /funding COIN shows one market.
- **Fees:** 🟢 means a standard single creator wallet gets the creator fees and everything was read. 🟡 covers fee sharing or custom splits, holder-rewards coins, a custom creator fee, creator fields that don't match, non-pump.fun tokens, invalid CAs, partial reads and RPC errors or 429s. It is never green when data couldn't be read.

## How /fees <CA> reads the chain (checked against live mainnet accounts)

1. It validates the base58 mint: 32 bytes, 32 to 44 chars. pump.fun, Solscan and DexScreener links are accepted. Pasted multi-word text, such as a seed phrase, is rejected without being echoed back in detail.
2. It derives these addresses:
   - bonding curve = PDA ["bonding-curve", mint] under 6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P
   - pool authority = PDA ["pool-authority", mint] under the pump program
   - canonical PumpSwap pool = PDA ["pool", u16(0), pool_authority, mint, WSOL] under pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA
   - fee-sharing config = PDA ["sharing-config", mint] under the Pump Fees program pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ
3. One getMultipleAccounts call reads the mint, bonding curve, pool and sharing config. The layouts follow the official pump-fun/pump-public-docs IDLs:
   - BondingCurve: creator at offset 49, quote_mint at 83, creator_fee_bps at 115, is_holder_reward at 124
   - Pool: coin_creator at 211, is_holder_reward at 270
   - SharingConfig: shareholders vec at 76 (address pubkey + share_bps u16)
4. Fee routing:
   - If the creator field equals the sharing-config PDA, the config's shareholders and their % splits are listed, and the result is marked custom/redirected (yellow).
   - If is_holder_reward is set, the coin is marked as a holder-rewards coin (yellow).
   - Otherwise the creator wallet gets 100% (green), unless a custom creator_fee_bps is set or the curve creator and pool coin_creator differ.
5. As a best effort, it also reads the vault balances: the pump creator vault PDA ["creator-vault", creator or sharing_config], and for PumpSwap the vault authority ["creator_vault", coin_creator] plus its WSOL token account. If the vault read fails, the result is marked partial and yellow.

Base58 and PDA derivation (sha256 plus an ed25519 on-curve check) are implemented in pure Python in solana.py.

## Telegram bot integration

```python
# Copy the market_safety_board/ folder next to bot.py, then:
from market_safety_board import format_pegs, format_funding, format_fees, handle_command

if cmd == "pegs":
    reply = format_pegs()
elif cmd == "funding":
    reply = format_funding(symbol=arg or None)      # /funding  or  /funding SOL
elif cmd == "fees" and arg:
    reply = format_fees(arg)                         # /fees <CA>
# or simply:
reply = handle_command(message_text)   # returns None for commands it doesn't own (e.g. bare /fees)
```

These calls block on the network (12 s timeout by default). In an async bot, run them in a thread: `await asyncio.to_thread(format_pegs)`.

**Note on /fees:** in the Phase 8 bot, bare `/fees` is the SOL/ETH gas and priority-fee check (phase8c_tools.fees_reply). This package only handles `/fees <CA>` (creator fees). Keep routing bare `/fees` to the existing gas check, and send `/fees <CA>` here. handle_command() already returns None for bare /fees so the existing handler can take it.

## CLI

```bash
python3 -m market_safety_board pegs
python3 -m market_safety_board funding
python3 -m market_safety_board funding SOL
python3 -m market_safety_board fees 3gXwGTogQwMtWR1KtsABnuGrDBTZ49sNDGUmspwspump
python3 -m market_safety_board fees <CA> --rpc https://your-rpc --json
```

Exit codes: 0 = ok, 2 = data unavailable or invalid input (the output is still a friendly yellow message), 3 = banned-word check failed.

## Tests

```bash
python3 -m unittest discover -s tests -v     # mocked unit tests
python3 smoke_live.py                        # live API smoke tests (needs internet)
```

## Standing rules

Read-only. It uses public addresses and public APIs only and never asks for keys, seed phrases or wallet connects. Output uses plain words and never contains the banned words, which the unit tests check across all normal, extreme, error and fallback outputs and across every string literal in the package.
