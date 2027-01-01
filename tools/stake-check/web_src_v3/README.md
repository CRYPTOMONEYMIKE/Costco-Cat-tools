# SOL Stake & Validator Health Check

Read-only educational staking health tool for the Costco Cat ($CCAT) community.

Paste a Solana **stake account** address or a **validator vote** pubkey. The app never asks you to connect a wallet, and it never needs a seed phrase or private key.

## What it checks

- Stake state: Active, Activating, Deactivating, Inactive, Uninitialized
- Staked SOL and rent-exempt reserve
- Validator commission, delinquent status, and recent epoch vote credits
- Staker vs withdrawer authority, plus lockup custodian

## Safety

- No wallet connect
- Secret-Input Guard rejects seed phrases and private keys locally, with zero network calls
- Public Solana RPC reads only

Read-only educational staking health tool — not financial advice.

## Scripts

```bash
npm install
npm test
npx tsc --noEmit
npm run build
npm run dev
```

