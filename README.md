# 🐱 Costco Cat Safety Tools 🛡️

Hey everyone, Mike here! 👋 Welcome to the Costco Cat toolbox. 🧰🐾

## What is this? 🤔

Think of this repo like a free safety kit for crypto. 🎒

Scammers love crypto because once your coins are gone, nobody can undo it. 😬 So we built tools that help regular people check things **before** they click, sign, or send.

Here's the simple version:

1. 🤖 **A Telegram safety bot.** Type a command like `/check` or `/link` and it tells you what it finds, in plain words.
2. 🧩 **A browser extension.** It looks at the site in your tab and warns you if it's a known scam site. It only reads, and it never touches your wallet.
3. 🌐 **Website stuff.** Safety Lab, the Escape Room game, SEO guides and blog drafts for costcocat.com.
4. 🔎 **Research notes.** Ideas for the next tools.
5. 🎓 **Lessons.** Our free Crypto Class lessons and quizzes.

**Golden rules we live by 🐱💛**
- 🚫 We will NEVER ask for your seed phrase or private key. Nobody real will.
- 👀 Everything here is read-only. Nothing signs or sends anything for you.
- 🧠 A green result is not a promise. Always do your own research.

---

## 🛠️ Technical Breakdown

### Repo map

| Folder | What it is |
|---|---|
| [`telegram-safety-bot/`](telegram-safety-bot/) | Telegram safety bot source as wired live through Phase 15.1 (`/airdrop`, `/bridge` and earlier), plus all 23 test suites |
| [`browser-extension/`](browser-extension/) | Costco Cat Safety Check v1.1.0 read-only extension for Chrome and Firefox, tests, store listing and privacy policy |
| [`website-and-seo/`](website-and-seo/) | Safety Lab, Escape Room, Telegram Mini App wrapper, tool guide pages, Wix page drafts, SEO guides and blog drafts for costcocat.com |
| [`tools-and-research/`](tools-and-research/) | Build tracker, social tool discovery, deep research on next tools, standalone tool packages, review notes |
| [`web-safety-hub/`](web-safety-hub/) | Costco Cat Web Safety Hub v1.0.2: offline, single-file, embeddable 5-tab safety toolkit for costcocat.com |
| [`cli-and-watch/`](cli-and-watch/) | Safety Kit CLI (`costco-cat-safety-kit`) and Hijacked Front-End Watch (`frontend_watch`) |
| [`education-and-guides/`](education-and-guides/) | 54 Crypto Class lessons (markdown), holiday lessons, voiceover scripts, Safety Quiz bank, community kit |

### Features

**Telegram safety bot**
- Token checks (`/check`, `/scan`), dev wallet history, copycat token checks, Token-2022 trap checks
- Link checks (`/link`) with lookalike-domain detection (v2) and a local phishing/drainer blocklist of about 493k domains
- Wallet health check, launch bundle X-ray, transaction explainer (`/tx`), wallet recap card (`/wrapped`)
- Market Safety Board (`/pegs`, `/funding`, `/fees`), EVM token safety check (`/evm`), weekly safety recap drafts
- Watch Bot price/liquidity alerts, Crypto Class lessons, Safety Quiz, prediction contest
- Before-you-sign and after-drain (Phase 11B/11C, wired in): `/presign` unsigned-transaction decoder and `/drain` wallet drain tracer
- Admin, DM and send checks (Phase 12A, wired in): `/admincheck` admin impersonator check, `/scamcheck` pasted DM/email/post scam scoring, `/sendcheck` destination check before you send
- EVM wallet checks (Phase 12B, wired in): `/sweeper` EIP-7702 sweeper/delegation check and `/approvals` token approval check
- Phase 13 to 15 (wired in): `/nftcheck`, `/meet`, `/repocheck`, `/locks`, `/hlwallet`, `/copytrap`, `/polycheck`, `/airdrop` fake-airdrop and EIP-712 drain checker, `/bridge` canonical bridge and wrapped-token verifier
- Tests: 23 suites, 2,052/2,052 checks passing (Phase 15.1 release)

**Browser extension (v1.0.3)**
- Manifest V3, Chrome and Firefox builds
- Local hash lookup of known scam domains and paths; no browsing history leaves the device
- Permissions: `tabs`, `activeTab` only

**Website**
- Safety Lab (read-only web hub), Escape Room with printable certificate, Telegram Mini App wrapper
- SEO research, pillar/cluster drafts and 2,000+ blog drafts

### Setup

Requirements: Python 3.10+ (standard library only) and Node 18+ for the extension tests.

```bash
# Telegram bot
cd telegram-safety-bot
gunzip -k job2a_phishing_drainer_domains.json.gz
cp config.example.json config.json      # then set your group chat_id
export TELEGRAM_BOT_TOKEN="..."          # never commit this
python3 bot.py

# Bot tests
python3 -m unittest discover -s . -p 'test_phase*.py'

# Extension tests
cd ../browser-extension
python3 tools/build_store_packages.py && python3 test_store_kit.py
```

### Privacy and secrets

- No tokens, API keys, cookies or private keys are in this repo. The bot reads its token from the `TELEGRAM_BOT_TOKEN` environment variable.
- `config.example.json` has the group chat ID blanked out (`0`).
- Runtime state (SQLite databases, caches, logs) is git-ignored.

### Disclaimer ⚠️

- **Not financial advice (NFA).** These tools are for education and safety research only. Always do your own research (DYOR).
- A clean result does not guarantee a token, link or site is safe. Scam lists are never complete.
- **Costco Cat is not affiliated with, endorsed by, or sponsored by Costco Wholesale.**

### License

MIT. See [LICENSE](LICENSE).
