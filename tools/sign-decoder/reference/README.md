# Costco Cat Before-You-Sign Solana Transaction Decoder

Read-only safety tool for Solana users. Paste a raw transaction (base64 or base58; legacy, v0, or v1), a transaction signature, or load a built-in trap scenario. The app explains the transaction in plain English and never connects a wallet.

Live app slug: `sign-decoder`

## Features

- Secret-input guard for seed phrases, JSON keypairs, and base58/base64 private keys
- Offline client-side decoding of legacy, v0 (Address Lookup Tables), and v1 messages
- Instruction explanations for System, SPL Token, Token-2022, ATA, Compute Budget, Memo, Jupiter, Raydium, Pump.fun, Metaplex, and Stake
- Signature lookup and optional read-only simulation via `https://solana-rpc.publicnode.com` with `maxSupportedTransactionVersion: 1`
- Four built-in scenarios and a downloadable verdict card PNG

## Scripts

```bash
npm install
npm test
npm run build
npm run dev
```

This project is not affiliated with Costco Wholesale.
