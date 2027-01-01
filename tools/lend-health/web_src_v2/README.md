# Liquidation Health Check

How Close Am I to Being Liquidated?

A read-only Jupiter Lend checker for the Costco Cat community. Paste a public Solana wallet to see borrow health, liquidation price, distance to liquidation, penalty, and a simple stress table. No wallet connect. No signing.

## What it reads

- Positions: `https://lite-api.jup.ag/lend/v1/borrow/positions?users={wallet}`
- Vaults: `https://lite-api.jup.ag/lend/v1/borrow/vaults`

Supply-only rows with borrow amount 0 are ignored. Correlated vaults such as JupSOL/SOL talk about the collateral-to-debt ratio, not SOL's dollar price.

v1 checks Jupiter Lend positions using Jupiter Lend's live oracle prices.

## Scripts

```bash
npm install
npm test
npx tsc --noEmit
npm run build
npm run preview
```

