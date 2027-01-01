# Costco Cat Link X-Ray

Read-only phishing link and fake airdrop inspector for crypto users.

Paste a URL. Link X-Ray scores it from 0–100, lists red flags and green signals, and explains what to do next in plain English. It never opens, iframes, or executes the untrusted page in your browser.

**NFA · Research aid only.** A clean score is not a promise that a site is safe.

## Safety rules

- 100% read-only. The app never renders remote HTML.
- If you paste a 12/24-word seed phrase or a private key, the box is cleared immediately, nothing is sent to the server, and a red STOP warning appears.
- The backend `/api/xray` uses strict SSRF protection: private, loopback, and link-local addresses are blocked. Live checks use DNS, RDAP, and HEAD requests with a short timeout and at most 5 redirects.

## Demo presets

- Clean Official Site (Grade A): `https://jup.ag`
- Typosquat / Homoglyph Fake Airdrop (Grade F): `https://phäntom-claim-airdrop.xyz/connect-wallet`
- Subdomain Drainer Trap (Grade F): `https://claim.jupiter-bonus-drop.top/verify-wallet`

## Run locally

```bash
npm ci
npx tsc --noEmit
npm test
npm run build
npm run dev
```

## Disclaimer

Not financial advice. Costco Cat is not affiliated with Costco Wholesale. Costco Cat will never ask for your seed phrase or private key.
