# Costco Cat Crypto First-Aid Emergency Kit

Read-only, mobile-first recovery and revoke guide for Solana, Ethereum, and Base.

NFA · Research aid only. Not affiliated with Costco Wholesale.

## What it does

- 60-second triage by chain and incident type
- Ordered action checklist with progress
- Local-only incident log with a STOP guard for seed phrases and private keys
- Copyable incident report and a 1200×675 PNG action card

Nothing on this page connects a wallet, signs a transaction, or makes a network call.

## Scripts

```bash
npm ci
npx tsc --noEmit
npm test
npm run build
```

## Hard rules

- Never paste a seed phrase or private key into the incident log
- Nobody in DMs can reverse a blockchain transaction
- Official revoke tools only: [revoke.cash](https://revoke.cash) for EVM, Phantom/Solflare Connected Apps for Solana
