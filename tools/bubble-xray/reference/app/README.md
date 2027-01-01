# Costco Cat Holder Bubble Map & Bundle X-Ray

Mobile-first research aid for Solana token holders. Paste a mint, or open a sample, to see a draggable bubble map of top holders and any wallets that look linked by direct on-chain transfers.

## What it shows

- Interactive bubble map: size is share of supply, color is role
- Linked insider clusters with connecting lines
- Labeled pools, lockers, and exchanges so LP wallets are not mistaken for insiders
- Plain-English verdict and top-10 concentration with and without labeled infrastructure
- Client-side 1200×675 PNG X-Ray card and a copyable summary

## Live free data

All requests run in the browser. No API keys and no wallet connect.

- RugCheck report: `https://api.rugcheck.xyz/v1/tokens/{mint}/report`
- RugCheck insider graph: `https://api.rugcheck.xyz/v1/tokens/{mint}/insiders/graph`
- DexScreener pairs: `https://api.dexscreener.com/latest/dex/tokens/{mint}`

DexScreener stats use only Solana pairs whose `baseToken.address` matches the mint exactly.

## Samples

- Live JUP
- Live USDC
- Offline simulated bundled cluster, for when you want to see the map before a live scan or if a free API is rate-limiting

## Safety

The mint box blocks seed phrases, extended private keys, hex private keys, base58 Solana private keys, and JSON keypair arrays before they are inserted.

On-chain links only show wallets that interacted directly. Clusters funded through a CEX or bridge may not appear.

NFA · Research aid only. Not affiliated with Costco Wholesale.

## Scripts

```bash
npm ci
npx tsc --noEmit
npm test
npm run build
```
