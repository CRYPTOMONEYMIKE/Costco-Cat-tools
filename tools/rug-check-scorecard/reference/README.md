# Costco Cat 15-Second Rug-Check Scorecard

A mobile-first, read-only Solana token safety scorecard. Paste a mint address, read a plain-English A–F grade, and download a shareable PNG receipt.

## Safety rules

- No wallet connect, seed phrase, private key, or signing prompts
- Seed phrases and private keys are rejected with a STOP message
- Explorer links are parsed locally; the app never fetches a pasted URL
- Public data only, from RugCheck and DexScreener
- Demo rugs use the fictional ticker `$FAKEPUMP`
- Every scorecard and PNG includes **NFA · Research aid only**

## Scripts

```bash
npm ci
npm run typecheck
npm test
npm run build
npm run dev
```

## Demo presets

- **USDC (Safe / Grade A)** — live lookup of `EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v`
- **Mid-Risk Launch (Demo)** — fictional `$PAPER` snapshot
- **High-Risk Rug Trap (Demo)** — fictional `$FAKEPUMP` snapshot
