# Costco Cat Copy-Trader Wallet Audit

Would YOU have made money copying this wallet?

Read-only Solana wallet audit for copy-traders. Paste a public address or open an educational preset to see whether headline PnL is real and copyable, or a trap: one lucky ticket, transferred tokens sold as fake profit, or first-block snipes that turn copiers into exit liquidity.

## Features

- Live scan via public Solana RPC and DexScreener, capped to a recent window
- Four built-in educational presets that work without waiting on RPC
- Realized PnL, win rate, best-trade strip-out, and trap flags
- Copy-delay replay with buy size and fees/slippage
- STOP guard for seed phrases and private keys
- 1200×675 PNG report card and plain-text summary

## Scripts

```bash
npm ci
npx tsc --noEmit
npm test
npm run build
```

NFA · Research aid only. Not affiliated with Costco Wholesale.
