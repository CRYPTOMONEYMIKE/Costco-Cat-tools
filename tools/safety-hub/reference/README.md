# Costco Cat Safety Hub

Read-only, mobile-first crypto safety portal for the Costco Cat community. Paste a Solana CA, `0x` wallet, `$TICKER`, or suspicious URL. The hub detects the shape locally and routes you to the matching check.

## Safety rules

- 100% read-only. No wallet connect. No seed phrase or private key handling.
- STOP guard on paste and change: 12/24-word BIP39 phrases, `0x` + 64-hex keys, base58 Solana secret keys, and 64-byte JSON keypairs are cleared immediately and never sent.
- URL inspection is local-only. The hub does not fetch untrusted sites.
- NFA · Research aid only. Not affiliated with Costco Wholesale.

## Tools

1. 15-Second Rug-Check Scorecard — https://rug-check.apps.grok.bot
2. Copycat & Serial-Rugger Radar — in this hub
3. Wallet Radar (Solana + EVM) — in this hub
4. Phishing Link & Fake Airdrop X-Ray — in this hub, local-only
5. Scam Survival Academy — https://scam-academy.apps.grok.bot

## Scripts

```bash
npm ci
npx tsc --noEmit
npm test
npm run build
npm run dev
```

Fictional demo buttons use made-up addresses and a lookalike `.example` URL. They are labelled **FICTIONAL DEMO**.
