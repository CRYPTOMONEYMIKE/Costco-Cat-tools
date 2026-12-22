# Phase 10A EVM Safety Scanner: /evm <0xAddress>

Standalone, read-only Python package for Kepler #1's Costco Cat ($CCAT) Telegram safety bot. **Pure Python 3 standard library** (urllib, json, re, time, dataclasses, threading). No pip packages or API keys needed. Built to match the Phase 9 Market Safety Board style and packaging.

## What's inside

| Command | Function | Data sources |
|---|---|---|
| /evm <0xAddress> | handle_evm_command(text) / scan_evm_token(address, chain=None) | GoPlus Security + DexScreener |
| /evm <chain> <0xAddress> | same, with chain hint eth / base / bsc / arb | GoPlus Security + DexScreener |

- GoPlus Security API: `https://api.gopluslabs.io/api/v1/token_security/{chain_id}?contract_addresses={addr}`
- DexScreener API: `https://api.dexscreener.com/latest/dex/tokens/{addr}`

Chains: Ethereum ("1"), Base ("8453"), BNB Smart Chain ("56"), Arbitrum ("42161").

`scan_evm_token()` returns an `EvmScanResult` dataclass: ok, address, chain_id, chain_name, chain_source (hint / dexscreener / goplus_probe), status (green / yellow / red), verdict, partial, cached, error, error_kind, token_name, token_symbol, security (parsed GoPlus fields), market (parsed DexScreener fields), red_flags, yellow_flags, notes, info, sources, checked_at. It never raises on API problems. `format_evm_result(result)` turns it into Telegram-ready plain text.

## Input handling

- Strict validation: `^0x[a-fA-F0-9]{40}$`. Anything else is rejected before any network call, with a usage hint.
- Solana addresses get a clear note that /evm is for 0x addresses and Solana tokens use /scan <CA>.
- Input that looks like a seed phrase (12+ words) is refused and never echoed back.
- Basescan / BscScan / Arbiscan / Etherscan and DexScreener links are accepted, and the link's chain is used as the hint.
- Chain hints: eth, ethereum, base, bsc, bnb, arb, arbitrum, or the numeric chain ids. The hint can come before or after the address. Unknown hints get a friendly error.
- Auto-detect (no hint): DexScreener pairs on the 4 supported chains where the token is the base token are grouped by chain, and the chain with the deepest liquidity wins. If the address trades on more than one chain, the reply says so and lists the others. If DexScreener has nothing, GoPlus is probed on Ethereum, Base, BSC and Arbitrum in that order.

## Checks

- **Honeypot & trading blocks:** is_honeypot, cannot_buy, cannot_sell_all, trading_cooldown, transfer_pausable, is_blacklisted, slippage_modifiable
- **Taxes:** buy_tax, sell_tax, transfer_tax. GoPlus returns decimals ("0.05" = 5%), so values are multiplied by 100.
- **Contract & owner:** is_mintable, is_proxy, hidden_owner, can_take_back_ownership, owner_change_balance, selfdestruct, is_open_source, owner_address (zero / dead / 0x…01 = renounced)
- **LP & holders:** lp_holders (locked % + burned % to burn/zero/dead addresses), lp_holder_count, holders (top non-burn holder %), holder_count
- **Market (DexScreener):** chain, DEX, quote token, price USD, liquidity USD, 24h volume, pair age

## Verdict rules

- 🔴 **HIGH RISK / DANGER:** is_honeypot, cannot_sell_all, cannot_buy, selfdestruct, owner_change_balance, hidden_owner together with other owner powers (mintable, pausable, blacklist, changeable tax, take-back ownership, proxy), or buy/sell/transfer tax of 25% or more.
- 🟡 **CAUTION:** tax 5% to under 25%, mintable, proxy, not open source, hidden owner alone, can_take_back_ownership, transfer_pausable, blacklist, trading cooldown, changeable tax, creator made honeypots before, LP under 50% locked or burned, top holder 20% or more, DEX liquidity under $1,000.
- 🟡 **CAUTION / PARTIAL DATA:** GoPlus or DexScreener failed, timed out, was rate-limited (HTTP 429 or GoPlus code 4029), had no data for the token on that chain, or GoPlus left out core fields (is_open_source, is_proxy, is_honeypot, or both buy and sell tax). **Never green when partial or degraded.** A red flag still shows 🔴 even if other data is missing.
- 🟢 **LOWER RISK:** complete data from both sources and none of the flags above.

Fields GoPlus doesn't return for a token (shown as "not reported") are not treated as failures by themselves, because GoPlus leaves some fields out for big, well-known tokens (for example Base USDC has no LP holder list). Missing core fields do count as partial.

## Caching

In-memory TTL cache, 10 minutes by default (`TTLCache`). **Only complete, non-partial results are cached.** Partial, degraded, error, not-found and invalid-input results are never cached, and neither are auto-detect results where the address trades on more than one chain. Cached results are returned as copies with `cached=True`. `clear_cache()` empties it.

## Output layout

Mike's Dec 18 2026 post rule: a plain-English summary a 13-year-old can follow at the top, in Mike's voice, with 3+ emojis and a clear verdict badge (🔴 / 🟡 / 🟢). Then "── Technical Details (GoPlus Security + DexScreener) ──" below, and NFA at the end. Token names are cleaned (links and @ stripped). The banned-word check (the bot's standing banned-word list, including "publicly named" and "zero minimum holding threshold", plus AI giveaways like delve / tapestry / game-changer) is run by the unit tests on every output and every source string.

## Telegram bot integration

```python
# Copy the evm_safety_scanner/ folder next to bot.py, then:
from evm_safety_scanner import handle_evm_command

if text.split()[0].split("@")[0].lower() == "/evm":
    reply = handle_evm_command(text)      # "/evm 0x…", "/evm base 0x…", "/evm@Bot eth 0x…", bare "/evm" = usage
    send(reply, "command:/evm", reply_to=msg["message_id"])

# or programmatic:
from evm_safety_scanner import scan_evm_token, format_evm_result
res = scan_evm_token("0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", chain="base")
print(res.status, res.partial, format_evm_result(res))
```

These calls block on the network (12 s timeout per API call by default). In an async bot, run them in a thread: `await asyncio.to_thread(handle_evm_command, text)`. handle_evm_command() returns None for messages that aren't /evm, and turns unexpected errors into an honest yellow message. Add /evm to /help and /tools, and give it the same per-user cooldown as the other tools.

**Optional recap logging:** so the Phase 10B weekly recap can read /evm verdicts, the bot's normal reply logging already records the first 80 chars of each reply in actions.log with why="command:/evm". The 🔴/🟡/🟢 badge and "Status:" line are in that part, so no extra logging is needed.

## CLI

```bash
python3 -m evm_safety_scanner 0x6982508145454Ce325dDbE47a25d4ec3d2311933
python3 -m evm_safety_scanner base 0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913
python3 -m evm_safety_scanner 0x... --chain arb --json
```

Exit codes: 0 = ok, 2 = invalid input or data unavailable (output is still a friendly yellow message), 3 = banned-word check failed.

## Tests

```bash
python3 -m unittest discover -s tests -v     # mocked unit tests, no network
python3 smoke_live.py                        # live API smoke test (needs internet); output saved in smoke_live_output.txt
```

## Standing rules

Read-only. Public addresses and public APIs only. Never asks for keys, seed phrases or wallet connects.
