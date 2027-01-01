# Costco Cat Portfolio Rug-Exposure Scan

Read-only Solana wallet scanner. Paste a public address or open a demo portfolio to see rugged, dead, thin-LP, and Token-2022 / authority / insider flags, a Wallet Health Grade, and a shareable Lives Left PNG card.

No wallet connect. No paid API keys.

## Scripts

Install with `npm install`:

```bash
npm install
npx tsc --noEmit
npm test
npm run build
npm start
```

`npm run dev` starts the Vite app plus the local read-only RPC / DexScreener / RugCheck proxy.

## Safety

The scanner only accepts public wallet addresses. Seed phrases, extended private keys, hex / base58 / base64 private keys, and JSON keypairs are blocked and cleared.

Live scans prefer the built-in proxy. The public wallet address is sent to Solana RPC, DexScreener, and RugCheck through that proxy. If the proxy is unavailable, the browser may contact those public APIs directly.

NFA · Research aid only. Not affiliated with Costco Wholesale.
