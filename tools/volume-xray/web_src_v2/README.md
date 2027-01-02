# Costco Cat Organic Volume & Wash-Trade X-Ray

Read-only Solana and multi-chain scanner. Paste a token contract, or tap a live example / built-in scenario, to see whether recent volume looks organic or painted by wash-trade bots.

**100% Read-Only • No Wallet Needed**

## What it checks

1. Unique traders vs trade count
2. Top wallet concentration
3. Ping-pong / round-trip wash loops
4. Repeated identical trade sizes
5. Buy/sell imbalance and cadence
6. Volume-to-liquidity ratio

Live data comes from DexScreener and GeckoTerminal, with same-origin `/api/` fallbacks if the browser cannot reach those APIs directly.

## Scripts

```bash
npm install
npm test
npm run dev
npm run build
```

Not financial advice. Not affiliated with Costco Wholesale.
