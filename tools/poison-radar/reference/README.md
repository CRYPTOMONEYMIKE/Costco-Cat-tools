# Poison Radar

Costco Cat Address Poisoning History Checker and Before-You-Paste Address Diff Tool.

This is a **100% read-only** Solana safety app. It never connects a wallet, never asks you to sign, and never wants a seed phrase.

## What it does

- Scans recent public wallet history for address-poisoning lookalikes and dust spam
- Shows a side-by-side character diff so matching ends and a different middle are obvious
- Includes an offline paste checker for Solana and EVM addresses
- Ships three demo wallets: poisoned, dust-spammed, and clean
- Exports a dark-mode verdict card as PNG

## Safety

If a seed phrase, JSON keypair, or private key is pasted, the field is cleared immediately and nothing is sent over the network. Public addresses are allowed, including ones that happen to contain `xprv` or `yprv`.

## Develop

```bash
npm install
npm test
npm run build
npm run dev
```

Live reads use `https://solana-rpc.publicnode.com`, with a same-origin `/api/rpc` fallback that only allows `getSignaturesForAddress` and `getTransaction`.
