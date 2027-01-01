# Costco Cat Fee Trail

Fee Trail is a clean, beginner-friendly, read-only Solana page. It answers one question:

**Who gets paid the creator fees on this Pump.fun coin?**

No wallet connect. No signing. Paste a public coin address, or try one of the three offline demos.

## What it checks

1. Secret Guard rejects seed phrases, private keys, PEM / `xprv` / `nsec1` secrets, and JSON byte arrays before any network call.
2. It derives the Pump.fun bonding-curve PDA and reads that account.
3. If the curve is missing, it says **Not a Pump.fun bonding-curve token**.
4. It reads the creator field, then checks whether that creator is a Pump Fees sharing-config PDA.
5. For a split, it shows each shareholder, the percent, and whether the admin is revoked.
6. It reads the creator-vault SOL balance and subtracts rent so rent is not mistaken for unclaimed fees.
7. If the RPC cannot be read, it says **Couldn't read this coin right now, try again**. It never invents a `$0` or “no fees” result after a failed read.

## Demos

- Single-creator coin with unclaimed SOL in the vault
- 60/40 fee-sharing coin whose admin can still change the split
- Locked community split with admin revoked

## Run

```bash
npm install
npm test
npx tsc --noEmit
npm run build
npm run dev
```

## Networks

Live reads use:

- `https://solana-rpc.publicnode.com`
- fallback `https://solana.api.pocket.network`
- `https://api.dexscreener.com` for name, symbol, and price
- `https://api.coingecko.com` only if a SOL/USD price is still missing

## Brand

Costco Cat Fee Trail is a Costco Cat helper. It is not financial advice. Not affiliated with Costco Wholesale.

[costcocat.com](https://costcocat.com)
