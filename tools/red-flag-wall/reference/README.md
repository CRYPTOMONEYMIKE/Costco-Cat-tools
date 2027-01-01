# Costco Cat Red-Flag Wall

Read-only, mobile-first archive of fictionalized crypto rug-pull and scam case studies.

**NFA · Research aid only.** Not affiliated with Costco Wholesale.

## What it does

- Search by title, pattern, red flag, or chain
- Filter by category and severity
- Open a case for the timeline, 15-second checklist, and share tools
- Copy a plain-text X / Telegram summary
- Export a 1200×675 PNG receipt card

All data ships with the app. There are no wallet connections, secrets, or server-side URL fetches.

## Scripts

```bash
npm ci
npx tsc --noEmit
npm test
npm run build
npm run dev
```

## Safety notes

- Search input is sanitized before matching
- Rendered strings go through React text nodes and display sanitization
- Case studies are labeled `EDUCATIONAL CASE STUDY`
- Costco Cat / `$CCAT` is never used as a scam or rug example
