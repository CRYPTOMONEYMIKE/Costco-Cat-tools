# Costco Cat ($CCAT) Telegram Mini App

One-tap tools hub for the Costco Cat Telegram group (`t.me/costcopussycat`, bot `@CostcopussycatCCAT_bot`).

Members open the Mini App from Telegram and use crypto tools without typing commands.

## What it does

- Token check from DexScreener, with public Solana RPC mint data when DexScreener has no pair
- Bitcoin fees and difficulty from mempool.space
- Crypto Fear & Greed from alternative.me
- Stablecoin supply and chain activity from DefiLlama
- Bitcoin and Ether ETF flows from Farside Investors
- Exchange and wallet status checks
- Red Flags feed from `data/redflags.json`
- Read-only $CCAT holder check for mint `EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH`

No trading, no custody, no transaction signing.

## Setup

```bash
npm install
npm test
npm run dev
```

Set `TELEGRAM_BOT_TOKEN` in the published app secrets. Never put the token in client code.

When the token is set, API routes require valid Telegram `initData`. Preview mode is only for local checks: set `ALLOW_PREVIEW_MODE=1` outside production. Production returns 503 if the token is unset.

## Update Red Flags

Edit `data/redflags.json`. Keep the example entry clearly labeled until real callouts replace it.

## Safety

Admins never DM first. Never share your seed phrase. NFA, DYOR. Not affiliated with Costco Wholesale.
