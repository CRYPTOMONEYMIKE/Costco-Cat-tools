# Costco Cat Rug-Proof Simulator

A mobile-first, client-side crypto-safety bootcamp. Players work through 10 clearly labeled **FICTIONAL SIMULATION** missions, get instant feedback, and can export a 1200×675 certificate.

This app is a research aid only. It is not financial advice. Costco Cat is not affiliated with Costco Wholesale.

## What it does

- 10 fictional scam-survival missions with 3–4 choices each
- Safety Score, streak, and `Mission X of 10` progress
- Retry missed missions or restart the bootcamp
- Optional display name / handle, sanitized and clamped to 24 characters
- Canvas-rendered **Costco Cat Certified Rug-Proof** PNG badge
- One-click X / Telegram share text

The certificate rank uses the first-try score:

| Score | Rank |
|---|---|
| 9–10 | Rug-Proof Legend |
| 6–8 | Sharp Scout |
| 0–5 | Needs More Drills |

## Safety properties

- 100% client-side. No wallet connection, no secrets, no server-side URL fetches.
- Mission tokens, sites, chats, and contracts are fictional.
- `$CCAT` and Costco Cat are never used as a scam, rug, or bad example.
- Handle input strips control characters and HTML, then clamps length.

## Scripts

```bash
npm ci
npx tsc --noEmit
npm test
npm run build
npm run dev
```

## Footer links

- [costcocat.com](https://costcocat.com)
- [Rug-Check](https://rug-check.apps.grok.bot)
- [Scam Survival Academy](https://scam-academy.apps.grok.bot)
