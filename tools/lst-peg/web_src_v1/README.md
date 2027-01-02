# LST Depeg & Exit Check

Read-only Solana helper for the Costco Cat community. It compares a liquid staking token's live market price with the SOL that token can actually redeem on-chain.

**Is My Staked SOL Token Worth What It Should Be?**

## What it does

- Loads a curated list of SPL Stake Pool LSTs (JitoSOL, bSOL, jupSOL, bonkSOL, dSOL, bbSOL, hSOL).
- Reads on-chain fair value from `total_lamports / pool_token_supply`.
- Reads market price from Jupiter lite prices (LST USD / SOL USD).
- Shows a plain-English verdict and a Sell Now vs Unstake calculator.
- Accepts a custom stake pool address or known LST mint.
- Never connects a wallet and never asks anyone to sign.

mSOL uses Marinade's verified on-chain `msol_price`. INF is Sanctum Infinity, which is not an SPL Stake Pool, so it is shown as market-price-only.

## Safety

- Read-only. No wallet buttons.
- Secret-Input Guard rejects seed phrases and private keys before any network request.
- Content-Security-Policy allows only this site, Jupiter lite, and the public Solana RPC.

## Scripts

```bash
npm install
npm test
npx tsc --noEmit
npm run build
npm run dev
```

## Data sources

- Market: `https://lite-api.jup.ag/price/v3`
- Chain: `https://solana-rpc.publicnode.com`


