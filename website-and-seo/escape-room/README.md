# Costco Cat Safety Escape Room + Safety Certificate (#8)

Built Saturday, Dec 19, 2026 (PT, UTC-7). Local build only: not published to Wix, not added to the Telegram bot, nothing posted.

## What it is
A short, mobile-friendly web game for newcomers. Players go through 6 rooms, each showing a realistic tricky situation, pick what they would do, and get instant feedback. The feedback explains the answer in simple words first (about a 13-year-old reading level), then offers a "Deeper Technical Breakdown" underneath. At the end they get a score out of 6 and can make a shareable Safety Certificate PNG right in the browser.

No external APIs, no wallet connection, no seed phrase, no tracking. Everything runs in the browser, so it can be hosted as a static page on costcocat.com or used as a Telegram Mini App later (needs Mike's 👍 before anything goes live).

## The 6 rooms
1. The "Free Airdrop" DM: a surprise prize DM with a countdown and a claim link to a fake site.
2. Two Coins Named $CCAT: a copycat coin with the same name and picture but a different contract address.
3. "Reclaim Your Free SOL": a wallet drainer site pretending to give back account rent.
4. The Hidden Token-2022 Trap: a token with a 10% transfer fee and a permanent delegate.
5. "Admin Support" Needs Your Seed Phrase: a fake admin DM asking for the 12-word recovery phrase.
6. The Bundled Launch: early wallets took 78% of supply in the first block and still hold most of it.

Score ranks: 6/6 = Costco Cat Safety Certified, 4-5 = Costco Cat Safety Trained, 0-3 = Costco Cat Safety Learner.

## Files
- index.html, styles.css, app.js: the game (mobile-first layout, score tracker, feedback, results, certificate, tools list)
- assets/ccat_mascot.jpg: official Costco Cat mascot (resized)
- assets/mascot_data.js: the same mascot embedded as a data URI, so the certificate can be saved even if index.html is opened straight from a file
- assets/favicon.png, favicon.ico: tab icon
- generate_certificate.py: Pillow command-line certificate generator (server / bot side)
- test_escape_room.py: automated tests
- tests_browser/browser_check.js: headless Chrome walkthrough (mobile + desktop + file:// open)
- samples/: sample certificates, browser screenshots, downloaded browser certificates, test output

## Certificate
Both generators draw a 1200x1500 PNG with the display name, score, rank, stars, date, the mascot, costcocat.com, the official $CCAT contract address EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH, and "Not financial advice. Not affiliated with Costco Wholesale."

Browser: finish the game, type a name or handle, tap "Create certificate", then "Download PNG".

Command line:
    python3 generate_certificate.py --name "@yourhandle" --score 6 --out certificate.png
    python3 generate_certificate.py --name "Cat Lover" --score 4 --date 2026-12-19 --out certificate.png

## Try it locally
    cd escape_room
    python3 -m http.server 8765
    # open http://localhost:8765/index.html

## Tests
    python3 test_escape_room.py
    node tests_browser/browser_check.js http://localhost:8765/     (optional, needs Playwright + Chrome)

## Notes
- Wording follows the Costco Cat rules: plain words, technical details below, and none of the bot's filtered words.
- Publishing to costcocat.com or adding a Mini App button in @CostcopussycatCCAT_bot needs Mike's 👍 first.
