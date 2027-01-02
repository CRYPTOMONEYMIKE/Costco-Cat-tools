# Costco Cat Copycat & Serial-Rugger Radar

Read-only Solana web app that checks a ticker or mint for lookalike clone tokens, spoofed metadata, and creator wallets that launched more than one token.

## Safety

- No wallet connect
- No private key or seed phrase fields
- No signing prompts
- Public DexScreener and RugCheck lookups only
- NFA · Paper research aid only

## Scripts

```bash
npm ci
npx tsc --noEmit
npm test
npm run build
npm run dev
```

## Demos

- Live Ticker Clone Scan (BONK)
- Serial-Rugger Chain (Fictional Demo — $FAKECAT / $FAKECAT2)
- Clean Original Token (Live USDC)
