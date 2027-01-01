# Costco Cat Wallet Radar

Read-only Solana + EVM checker for risky token delegates, Token-2022 permanent-delegate / close-authority traps, and unlimited EVM approvals.

## Safety

- Paste a **public** wallet address only.
- Never enter a seed phrase or private key.
- If a seed phrase or private key is pasted, the lookup is blocked in the browser and nothing is sent.
- NFA · Research aid only.

## Features

- Auto-detects Solana base58 addresses and `0x` EVM addresses, with Ethereum / Base / Arbitrum / BSC / Polygon selection.
- Three fictional demo wallets for Grade A, Solana traps, and unlimited EVM approvals.
- Live lookups through a same-origin scan API: Solana public RPC (`getTokenAccountsByOwner` for SPL + Token-2022) and the GoPlus Approval Security API.
- Plain-English findings, collapsible technical receipts, and a safe revoke playbook.
- Client-side 1200×675 PNG health card and copy-summary.

## Scripts

```bash
npm ci
npx tsc --noEmit
npm test
npm run build
npm run start
```
