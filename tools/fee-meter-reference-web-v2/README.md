# Costco Cat Fee Meter

Read-only Solana swap fee calculator. Compare Jupiter Direct, Phantom, MetaMask, trading bots, and a custom venue. No wallet connection.

## Scripts

- `npm test` — unit tests for fee math, presets, ranking, and edge cases
- `npm run build` — typecheck and production build
- `npm run dev` — local Vite server

## Fee model

Each trade is one swap. Round-trip cost is a buy plus a matching sell. Monthly and annual burn count every swap entered. SOL price is fetched from DexScreener when available and never overwrites a price the user typed.

Estimates only. Not financial advice. Not affiliated with Costco Wholesale.
