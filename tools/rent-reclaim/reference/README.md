# Costco Cat Rent Reclaim

Read-only Solana rent estimator and fake-incinerator safety check.

Paste a **public** wallet address, or load a demo wallet. The page counts empty SPL Token and Token-2022 accounts, adds up the rent locked in those accounts, and explains how to reclaim it without signing anything here.

This app never connects a wallet.

## What it checks

- Secret-input guard for seed phrases, JSON keypairs, and private keys. Matching pastes are cleared in the browser and are not sent over the network.
- Empty, frozen, dust, and held token accounts.
- Lookalike reclaim and incinerator URLs, including punycode and homoglyphs.
- A before-you-sign checklist: a real close only uses `CloseAccount` and sends SOL into the wallet.

## Run

```bash
npm install
npm test
npm run build
npm run dev
```

Live scans use `https://solana.api.pocket.network`, then the same-origin `/api/rpc` proxy if the browser call fails. The proxy only allows `getTokenAccountsByOwner`, `getBalance`, and `getAccountInfo`.

Not financial advice. Costco Cat is not affiliated with Costco Wholesale.
