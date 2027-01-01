# Costco Cat Tokenomics Lab

Interactive, client-side crypto safety simulator. Plug in a token’s supply, price, pool liquidity, unlocks, and holder concentration, then see FDV vs market cap, constant-product slippage, and 12-month dilution before you buy.

NFA · Research aid only. Not affiliated with Costco Wholesale.

## Scripts

```bash
npm ci
npx tsc --noEmit
npm test
npm run build
npm run dev
```

No wallet connect, private keys, or backend. All math runs in the browser.
