# Costco Cat Safety Check & Pre-Sign Firewall (v2.0.9)

A free, zero-tracking **Chrome / Edge / Brave / Firefox (MV3)** browser extension built for the Costco Cat ($CCAT) community.

## What's included in v2.0.9
1. **Real-Time Pre-Sign Firewall (EVM & Solana):**
   - Acts as a local, read-only pre-sign warning layer before wallet requests reach MetaMask, Phantom, Solflare, EIP-6963, and Wallet Standard providers (including top frames and iframes, legacy `send`/`sendAsync`, and EIP-5792 `wallet_sendCalls`).
   - Detects blind `eth_sign`, unlimited ERC-20 `approve` / `increaseAllowance`, Permit2 on-chain & gasless Permit signatures, Seaport/Blur zero-consideration drainers, dangerous `multicall` / `aggregate3Value` batches, Solana `SetAuthority`, `Approve`/`ApproveChecked`, System `Assign`, known Solana drainers, and Solana v0 Address Lookup Table (ALT) hidden programs.
   - Displays a plain-English warning inside an XSS-proof closed Shadow DOM overlay with collapsible Technical Details below, and rejects blocked requests with standard EIP-1193 code `4001`.
2. **Hijacked Front-End Guard (20 Watched DeFi Sites):**
   - Monitors 20 curated official DeFi/crypto front-ends locally for unexpected external script origins, dangerous `data:`/`blob:`/`javascript:` scripts, injected `<iframe srcdoc>` frames, suspicious inline drainer patterns, and fake seed-phrase forms or modals.
3. **Inline DexScreener & Pump.fun Safety Badges:**
   - Displays a clean read-only token safety summary on DexScreener and Pump.fun token pages using public read-only APIs (DexScreener + RugCheck full `/report`) with offline fallback and official `$CCAT` verification.
4. **Daily Signed Threat List (Ed25519 Verified):**
   - Verifies signed daily updates locally with WebCrypto **Ed25519**, `keyId` checking, persistent anti-rollback version floor, and automatic offline fallback.
5. **v1.1.0 Core Preserved 100%:**
   - Local 495,508 scam domain + 5,931 scam page hash index, lookalike detector, and **Paste to Check** (with instant seed-phrase/private-key warning).

## Privacy & Zero Tracking
- Never reads, logs, stores, or transmits wallet addresses, balances, private keys, seed phrases, or browsing history.
- Content scripts run locally on `https://*/*` solely for on-device wallet request inspection and DeFi front-end hijack detection.
- Zero analytics, zero cookies, zero telemetry, zero remote code execution.

## Store Packaging
- **Chrome / Edge / Brave (CWS):** `manifest.json` at zip root, runtime files only (no `tests/`, `scripts/`, `store_kit_docs/`, `package.json`, or `README.md`). Requires Chrome 137+ (WebCrypto Ed25519).
- **Firefox (AMO):** Separate build with `manifest.firefox.json` copied as `manifest.json` at zip root (Gecko 129.0+, `data_collection_permissions: ["none"]`).
