# Costco Cat Honest Bags

Honest Bags answers one question in plain English:

**My wallet says $X on paper — how much can I really walk away with if I sell?**

It is a beginner-friendly, **read-only** Solana web app. Paste a public wallet address or try a sample bag. There is no wallet connect, and the app will refuse seed phrases and private keys before any network call.

## What you can do

1. **Wallet Scan** — See Paper Value vs Real Exit Value, the gap, and a per-coin label:
   - `Cash` for SOL, USDC, and USDT
   - `Easy Exit` under 3% price impact
   - `Costly Exit` from 3% to 15%
   - `Trapped` above 15%, a dead pool, or no sell route
2. **Round-Trip Check** — Paste a token CA and a dollar amount to see what an immediate buy-then-sell would return.
3. **Verdict Card** — Download a 1200×630 PNG with the paper vs exit comparison.

Sample scenarios (offline, one click):

- Thin-Pool Memecoin Bag
- Clean Blue-Chip Wallet
- Trapped Dead-Pool Bag

## Safety

- Read-only. Public addresses only.
- Secret Guard rejects 12/24-word seed phrases, 64-byte base58 private keys, and JSON byte arrays.
- If the Solana RPC cannot be read, the app shows **Couldn't read this wallet right now, try again**. It never pretends a failed read is an empty $0 wallet.
- Quote errors stay in three states: Quoted OK, No sell route found (HTTP 400), or Quote failed or rate-limited (retry).

## Run locally

```bash
npm install
npm run dev
```

Checks:

```bash
npx tsc --noEmit
npm test
npm run build
```

## Data sources

- Token accounts: `https://solana.api.pocket.network` (SPL Token and Token-2022)
- SOL balance: `https://solana-rpc.publicnode.com` with Pocket fallback
- SOL price: CoinGecko USD/CAD, DexScreener fallback
- Token paper prices: DexScreener, Jupiter Price v3 backup
- Live sell quotes: Jupiter swap quote API

Not affiliated with Costco Wholesale. Not financial advice.

[costcocat.com](https://costcocat.com)
