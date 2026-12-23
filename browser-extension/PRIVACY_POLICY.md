# Privacy Policy — Costco Cat Safety Check & Pre-Sign Firewall (v2.0.9)

Effective Date: December 20, 2026
Publisher: Costco Cat ($CCAT) — https://costcocat.com
Privacy Page URL: https://costcocat.com/extension-privacy

## Plain-English Summary
We do **not** collect, store, sell, or share your personal data, wallet addresses, balances, private keys, seed phrases, or browsing history. Almost everything runs 100% locally inside your browser.

## What Runs Locally On Your Device
- **Pre-Sign Firewall & Hijacked Front-End Guard (`https://*/*` content scripts):** Content scripts run on `https://*/*` tabs (including iframes) strictly on your device to intercept wallet signing prompts before you sign and to inspect 20 watched DeFi sites for unexpected script/iframe/seed-phrase injections. **Nothing inspected by these content scripts is ever logged or sent to any server.**
- **Scam Domain & Paste Checker:** Checks URLs and pasted text locally against the bundled 495,508-domain / 5,931-page hash index and local lookalike rules.
- **Local Preferences (`chrome.storage.local`):** Stores only your local Firewall ON/OFF toggle, local blocked-request counter, and the verified signed threat list cache on your own device.

## Minimal Read-Only Network Requests (Zero Tracking)
1. **Once-Daily Signed Threat List:** Fetches a static signed JSON file from `https://raw.githubusercontent.com/CRYPTOMONEYMIKE/Costco-Cat-tools/main/threat-list/daily_threat_list.json` using `credentials: "omit"` and `referrerPolicy: "no-referrer"`, verified locally via WebCrypto Ed25519 + anti-rollback checks. Works 100% offline via the bundled signed fallback.
2. **Inline DexScreener & Pump.fun Token Badges:** Only when you visit a token page on `dexscreener.com` or `pump.fun`, queries public read-only token metadata endpoints (`api.dexscreener.com` and `api.rugcheck.xyz`) for the **public token contract address** (never your wallet address), using `credentials: "omit"` and `referrerPolicy: "no-referrer"`.

## What This Extension NEVER Does
- Never reads, logs, stores, or transmits your wallet address, balances, seed phrase, or private keys.
- Never modifies transactions, injects ads, or tracks your browsing.
- Zero analytics, zero cookies, zero telemetry, zero remote code execution.

## Permissions Justification (Chrome MV3 & Firefox AMO)
- `tabs` & `activeTab`: Read the active tab URL locally to show the SAFE / NOT LISTED / WARN / SCAM toolbar badge.
- `storage`: Persist your local Firewall toggle, local blocked counter, and verified threat-list cache on your device.
- `alarms`: Schedule the once-daily Ed25519 threat-list check.
- `content_scripts` on `https://*/*`: Required so the local Pre-Sign Firewall and DeFi Hijack Guard can protect wallet signing prompts on any dApp you visit (zero data leaves your device).
- Scoped `host_permissions`: Strictly limited to `raw.githubusercontent.com/CRYPTOMONEYMIKE/Costco-Cat-tools/*`, `api.dexscreener.com/*`, and `api.rugcheck.xyz/*` (no `<all_urls>`).

## Contact
Questions? Reach us via https://costcocat.com.
