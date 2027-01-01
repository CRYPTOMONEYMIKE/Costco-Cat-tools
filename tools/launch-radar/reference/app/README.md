# Costco Cat Launch Radar

Read-only, mobile-first Solana launch scanner. Paste a contract address, read a transparent 0–100 Safety Score for the first 5 minutes of a pool, and export a shareable receipt.

## Safety rules

- 100% client-side. No wallet connect, seed phrase, private key, or signing.
- STOP guard clears 12/24-word seed phrases, WIF keys, 64-hex and 128-hex keys, and JSON keypair arrays before any network call.
- Live scans fetch public DexScreener market data from the browser only after strict base58 validation, and score only Solana pairs where the scanned mint is the base token.
- Demo buttons use fictional snapshots labeled **FICTIONAL DEMO**.
- Every result, summary, and PNG includes **NFA · Research aid only** and **Not affiliated with Costco Wholesale.**

## Scripts

```bash
npm ci
npx tsc --noEmit
npm test
npm run build
npm run dev
```

## Demo presets

- **FICTIONAL DEMO · Healthy Established Pool** — fictional `$HARBOR` snapshot
- **FICTIONAL DEMO · Thin-Liquidity Fresh Launch** — fictional `$POND` snapshot
- **FICTIONAL DEMO · High-Risk Wash/Rug Pattern** — fictional `$WASHL` snapshot
