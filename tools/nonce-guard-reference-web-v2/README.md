# Costco Cat Nonce Guard

A beginner-friendly, **read-only** Solana web app that checks a public wallet address for:

1. **Wallet owner takeover** — the wallet account is no longer owned by the System Program.
2. **Durable nonce traps** — recent transactions that use `advanceNonce`, `initializeNonce`, or `authorizeNonce` ("sign now, drain later").

This app never asks you to connect a wallet. Paste a **public** address only.

## Secret Guard

Before any network call, the app rejects:

- 12-word or 24-word seed phrases
- Base58 private keys (64-byte secrets, usually 87–88 characters)
- JSON byte arrays such as `[12, 45, ...]`

If you pasted a secret by mistake, treat that secret as exposed and move funds to a wallet created from a **brand-new** seed phrase.

## Run locally

```bash
npm install
npm test
npx tsc --noEmit
npm run build
npm run preview
```

Then open the preview URL. Use the three offline demo buttons if you want to try the app without a wallet.

## Live check

The live check reads public Solana RPC data from:

- `https://solana-rpc.publicnode.com`
- fallback: `https://solana.api.pocket.network`

It inspects the last 35 transactions. Each transaction is requested with `jsonParsed` and `maxSupportedTransactionVersion: 0`. If a public RPC reports that a newer transaction version is required, the app retries that read with version 1 so a readable wallet is not treated as a failed scan.

Older durable-nonce signatures that have **not** been broadcast yet cannot be seen by any scanner until they appear on-chain.

If the RPC cannot be read, the app shows **Couldn't read this wallet right now, try again**. It never shows a Safe verdict after a failed read.

## Honest limits

- A normal unused address can be unfunded. That is **not** a compromise.
- This tool cannot see a signed durable-nonce transaction that is still sitting offline.
- A Safe result only covers the checks above, for the recent history window.

## Safety hub

- Site: [https://costcocat.com](https://costcocat.com)
- First-aid / safety hub: [Stay Safe guide](https://www.costcocat.com/post/stay-safe-costco-cat-scam-wallet-safety-guide)
