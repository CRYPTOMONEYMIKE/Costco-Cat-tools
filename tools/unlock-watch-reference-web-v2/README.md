# Unlock Watch

Read-only Solana token unlock and vesting watch for the Costco Cat ($CCAT) community.

Paste a token mint to see whether Jupiter Lock or Streamflow vaults show up among the top 100 holders, how much of the supply they hold, and when the next cliff or unlock hits.

This app never connects a wallet. It checks public data only, and only the top 100 holders.

## Scripts

```bash
npm install
npm test
npm run build
npx tsc --noEmit
npm run dev
```

## What a clean result means

If no lock vaults are found, the app says: **No on-chain lock vaults found among the top 100 holders**. That is not the same as saying locks are absent everywhere.

If the public holder list or Solana RPC cannot be reached, the app says: **Couldn't check (RPC / API unavailable)**.

Not financial advice.

