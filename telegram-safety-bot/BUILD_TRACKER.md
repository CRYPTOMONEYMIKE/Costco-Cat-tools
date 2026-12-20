# Costco Cat Community Tools: Master Build Tracker

Mike green-lit all 8 tools on Friday, Dec 18, 2026, and asked for easiest first, plus a backup of everything built so it can be restored from the Omen.
Last updated: Saturday, Dec 19, 2026, about 1:12 AM PT (UTC-7).

Status key: **LIVE** = working in the live Telegram bot · **NEXT** = next to build · **PLANNED** = queued · **DRAFT** = written but not published.

## Overview

| # | Tool | Status | Live date (PT) | Telegram command / site page | Free APIs used | Omen backup zip |
|---|---|---|---|---|---|---|
| 1 | Dev Detective | LIVE | Dec 18, 2026, 8:18 PM | /dev <CA> (+ dev line in /check) | RugCheck, Jupiter | releases/phase1_telegram_tools_2026-12-18.zip |
| 2 | Copycat Checker | LIVE | Dec 18, 2026, 8:18 PM | /twins <$TICKER, name or CA>; "Which CCAT is real?" page DRAFT | Jupiter, DexScreener, GeckoTerminal | releases/phase1_telegram_tools_2026-12-18.zip |
| 3 | Token-2022 trap check + Link Check | LIVE | Dec 18, 2026, 8:18 PM | trap section in /check; /link <url> | GoPlus token security, GoPlus phishing, public Solana RPC | releases/phase1_telegram_tools_2026-12-18.zip |
| 4 | Wallet Health Check | LIVE | Dec 18, 2026, 9:03 PM | /wallet <public wallet address>; Wallet Health Check page DRAFT | public Solana RPC, Jupiter | releases/phase2_telegram_tools_2026-12-18.zip |
| 5 | Launch Bundle X-Ray | LIVE | Dec 18, 2026, 9:03 PM | /bundle <CA> | RugCheck, public Solana RPC, Jupiter | releases/phase2_telegram_tools_2026-12-18.zip |
| 6 | Costco Cat Safety Lab (all-in-one web scanner) | NEXT | not yet | costcocat.com page (uses the engines from #1 to #5) | DexScreener, GeckoTerminal, RugCheck, Jupiter, GoPlus, public Solana RPC | not yet |
| 7 | Costco Cat Watch Bot (private DM alerts) | LIVE | Dec 19, 2026, 1:10 AM | /watch <CA> [label], /unwatch <CA or #>, /watchlist (private DMs; group use saves + points to DM). /watchwallet not built yet | DexScreener, GeckoTerminal, RugCheck | releases/phase3_telegram_watchbot_2026-12-19.zip |
| 8 | Safety Escape Room + Safety Certificate | PLANNED | not yet | Telegram Mini App + site page | none needed | not yet |

All backup paths are under /workspace/costco_cat_tools/.

## Details

### #1 Dev Detective: LIVE
- Shows who made a coin, how many coins that creator launched before, and whether RugCheck marks the creator's history as a danger sign.
- /check replies now end with a short dev summary.

### #2 Copycat Checker: LIVE
- Lists every coin using the same ticker or name, oldest first. For any CCAT search the official Costco Cat CA EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH is always pinned at the top.
- Draft page: releases/phase1_telegram_tools/which_ccat_is_real_page.md (not published to Wix).

### #3 Token-2022 trap check + /link: LIVE
- /check flags hidden transfer fees, transfer hooks, permanent delegates, freeze and mint authority.
- /link <url> checks links for phishing and lookalike sites, in any topic.

### #4 Wallet Health Check: LIVE
- Read-only. Uses only a PUBLIC wallet address. No wallet connect, no private keys.
- Top: plain summary of SOL balance, empty token accounts and the SOL rent locked in them (summed from the real lamports), active token approvals (delegates), and spam/dust tokens.
- Always includes the warning: never connect your main wallet to a random "free SOL reclaim" site; close empty accounts only inside your own wallet app.
- Handles invalid addresses, token CAs pasted by mistake, and public RPC rate limits with a polite retry message.
- Draft page: releases/phase2_telegram_tools/wallet_health_check_page.md (not published to Wix).

### #5 Launch Bundle X-Ray: LIVE
- For coins whose launch can be reached on free public RPC (up to 3,000 mint transactions): finds the launch, reads the first blocks (launch slot + 2), lists wallets that received supply then (pools excluded), how much they took, and how much they hold now.
- For busy coins (like $Kuromu, with tens of thousands of transactions): says the launch couldn't be replayed, and uses top-holder concentration, biggest wallet, creator holdings and RugCheck linked insider groups instead.
- Runs in about 1 to 3 seconds in live tests.

### #6 Costco Cat Safety Lab: PLANNED
- One free web scanner on costcocat.com combining #1 to #5, with shareable report links and no wallet connect.

### #7 Costco Cat Watch Bot: LIVE (Dec 19, 2026, 1:10 AM PT)
- New module /workspace/telegram/watch_bot.py. Watch lists live in SQLite at /workspace/telegram/watch_bot.sqlite (watches, alerts, users, meta).
- /watch <CA> [label]: adds a Solana token to the person's own list (max 8 per person). Saves the starting price, liquidity, mint/freeze authority and RugCheck flags. Bad CAs, tickers, unknown tokens and duplicates get a friendly explanation.
- /unwatch <CA or #> (or /unwatch all): removes one or all of the person's watches.
- /watchlist: lists the person's watches with current price, % change since added, liquidity and last-checked time/status.
- /watchwallet: replies that wallet watching isn't ready yet (planned follow-up).
- Private chat: the bot now answers /start, /help, /tools and the watch commands in DMs. Other private messages are still ignored as before.
- Group: the watch is saved for that person and the bot sends one short reply saying alerts arrive by DM (and to tap Start in a private chat if they never opened the bot). The reply auto-deletes after 60 s. Watch commands with a CA are no longer treated as shilling.
- Background watcher: a thread inside bot.py checks every 4 minutes, only while at least one active watch exists (zero API calls when empty). Each distinct token is fetched once per cycle (DexScreener batch of 30, GeckoTerminal fallback for launchpad coins like $CCAT, plus the RugCheck report).
- Alerts (private DM): liquidity down 30%+ vs the starting point or the last check; price up or down 35%+ vs the starting point or the last check; mint or freeze authority turned on or changed; new major (warn/danger) RugCheck flag. The same alert type for the same watch is sent at most once per 6 hours. After an alert the starting point resets so one move alerts once. Every alert ends with the NFA / verify on-chain footer.
- If a DM fails 3 times (for example the person never opened the bot), that person's alerts pause until they message the bot privately.
- /help and the new /tools alias list #1 to #7, and note that #6 and #8 are coming to costcocat.com.
- Tests: test_phase3_watch_bot.py 72/72. Regression: Phase 1 29/29, Phase 2 35/35.
- Not yet: dev/top-wallet sell alerts and /watchwallet trade alerts (need RugCheck holders + public RPC signature polling).

### #8 Safety Escape Room + Safety Certificate: PLANNED
- Short game where newcomers face realistic fakes and earn a shareable "Costco Cat Safety Certified" card.

## Rules that apply to every tool
- Free public APIs only (Helius and Birdeye are out of quota).
- Plain words at the top for everyone, technical details below.
- No words that trip the bot's banned-word filter (for example "scam", "rug", "avoid").
- Commands live in 🔎 Contract Scans. In the wrong topic the bot explains where to use them and never deletes the member's message.
- 20-second cooldown per person per tool.
- Test with CLI and dry-runs only. Never post test messages in the live group.
- Back up only the individual source files touched, never the whole /workspace/telegram folder.

## Community Update Blurblet (Mike can reuse this) 🐱

Here's what the Costco Cat crew can use now, all free 👇🐾

🕵️ **/dev <CA>**: see who made a coin and how their earlier coins did 🔍
👯 **/twins $TICKER**: find every copycat coin using the same name. The real Costco Cat CA is always pinned on top 📌
🧪 **/check <CA>**: now also shows dev history and hidden Token-2022 traps ✅
🔗 **/link <url>**: check if a website is fake before you connect your wallet 🛡️
👛 **/wallet <public address>**: see your SOL, empty token accounts holding locked SOL, leftover token approvals, and spam tokens. Read-only, never share your seed phrase 🔐
📦 **/bundle <CA>**: see if early wallets grabbed a big chunk at launch, and if they still hold it 👀
📬 **/watch <CA>**: Watch Bot. Get a private DM alert if a token's liquidity suddenly drops, its price swings hard, or its mint/freeze authority changes. Best in a private chat with @CostcopussycatCCAT_bot 🔔
📭 **/unwatch <CA or #>** · **/watchlist**: stop watching a token, or see your watched tokens with price and liquidity 👀

Use them in 🔎 Contract Scans. Watch Bot works best in a private chat with the bot.
⚠️ Never connect your main wallet to a "free SOL reclaim" site. Those can drain your wallet.
Coming next: the Costco Cat Safety Lab on costcocat.com 🚧🚀

Not financial advice. DYOR. Not affiliated with Costco.

## Change log
- Dec 18, 2026, 8:18 PM PT: Phase 1 (#1 to #3) went live. Backup: releases/phase1_telegram_tools_2026-12-18.zip
- Dec 18, 2026, 9:03 PM PT: Phase 2 (#4 and #5) went live. Backup: releases/phase2_telegram_tools_2026-12-18.zip
- Dec 19, 2026, 1:10 AM PT: Phase 3 (#7 Costco Cat Watch Bot) went live. Backup: releases/phase3_telegram_watchbot_2026-12-19.zip


---

## Phase 4 Completion Update (Sat Dec 19, 2026 — 1:30 AM PT)
All **8 of 8** green-lit Costco Cat community tools are now built, tested, and packaged in verified Omen backup zips:
- **#1 Dev Detective** (`/dev <CA>`) — LIVE in Telegram (`phase1_telegram_tools_2026-12-18.zip`)
- **#2 Copycat Checker** (`/twins <CA or $TICKER>`) — LIVE in Telegram (`phase1_telegram_tools_2026-12-18.zip`)
- **#3 Token-2022 Traps + Link Check** (`/check` + `/link <url>`) — LIVE in Telegram (`phase1_telegram_tools_2026-12-18.zip`)
- **#4 Wallet Health Check** (`/wallet <public address>`) — LIVE in Telegram (`phase2_telegram_tools_2026-12-18.zip`)
- **#5 Launch Bundle X-Ray** (`/bundle <CA>`) — LIVE in Telegram (`phase2_telegram_tools_2026-12-18.zip`)
- **#7 Costco Cat Watch Bot** (`/watch`, `/unwatch`, `/watchlist`, `/tools`) — LIVE in Telegram (`phase3_telegram_watchbot_2026-12-19.zip`, 72/72 tests)
- **#6 Costco Cat Safety Lab** (5-tab read-only web hub + cached proxy + shareable report links) — BUILT & VERIFIED locally (`phase4_safety_lab_2026-12-19.zip`, 35/35 tests, awaiting Mike's 👍 to host/embed on `costcocat.com`)
- **#8 Safety Escape Room + Safety Certificate** (6 interactive rooms + browser/Pillow 1200×1500 PNG certificate) — BUILT & VERIFIED locally (`phase4_escape_room_2026-12-19.zip`, 111/111 tests, awaiting Mike's 👍 to host/embed on `costcocat.com` or Telegram Mini App)

## Tool guide pages published (Sat Dec 19, 2026, about 2:08 AM PT)
- "Which CCAT Is Real? Official Costco Cat ($CCAT) Contract Address": https://www.costcocat.com/post/which-ccat-is-real-costco-cat (HTTP 200). Post id d1a4f6b6-b53d-47ed-bb75-2edd41d3a44a
- "Solana Wallet Health Check: Free, Read-Only, No Wallet Connect": https://www.costcocat.com/post/solana-wallet-health-check-costco-cat (HTTP 200). Post id 2db18ca4-f418-457f-8804-7dfe7ae19eb6
- /scan left off both pages because it is not live in the bot yet. Add it once /scan ships.
- Final content + build script: guide_publish/ (posts.json, which_final.txt, wallet_final.txt)

---

## Phase 5 Completion Update (Sat Dec 19, 2026 — 2:17 AM PT)
**LIVE in `@CostcopussycatCCAT_bot`** (clean restart verified, 191/191 tests passing: 55/55 Phase 5 + 136/136 Phases 1–3 regression):
- **One-command Full Safety Report (`/scan <CA>`):** Chains `#1 Dev Detective` + `#2 Copycat Checker` + `#3 Token-2022 Traps` + `#5 Launch Bundle X-Ray` in parallel into one 0–100 plain-English report card (13-year-old summary first, Technical Breakdown below, configurable `safety_lab_url` link). Works in any group topic and private DMs, exempted from anti-shill.
- **Watch Bot v2 (`watch_bot.py` + `bot.py`):**
  - `/watchwallet <wallet> [label]` & `/unwatchwallet <wallet or #>` (up to 4 wallets/user via free public Solana RPC, 0 API calls when empty).
  - Inline Telegram tap buttons on Watch Bot DM alerts (`📭 Unwatch`, `🔍 Run /check`, `📦 Run /bundle`, plus `👛 Run /wallet` for wallet alerts) with `callback_query` handling & ownership checks.
  - Custom alert thresholds via `/watch <CA> [label] [liq=20%] [price=25%]` and `/watchset <CA or #> liq=20 price=25` (10–90% bounds).
  - Daily 9:00 AM PT DM watch summary toggle via `/watchdigest on|off`.
- **Red Flags review queue auto-feed:** Severe liquidity drops (>=50%) or newly enabled/changed mint or freeze authorities on watched tokens append structured before/after JSONL receipts to `/workspace/telegram/red_flags_watch_queue.jsonl` (deduped per CA per 24h; review queue only — never auto-posts to X or the public group).
- **Updated `/help` & `/tools`** with all new commands; zero banned words across all outputs.
- **Verified Omen backup zip:** `releases/phase5_telegram_upgrades_2026-12-19.zip` (93,584 bytes, SHA-256 `f5458acc807619bb9f11c4fd2b5215acacee52ddcb22496b01ced25b02d12b76`).

## Phase 6 Upgrades: LIVE (Dec 19, 2026, PT)

Backup zip: `releases/phase6_telegram_upgrades_2026-12-19.zip`

| # | Upgrade | Status | Live date (PT) | Telegram command / module | Free APIs used |
|---|---|---|---|---|---|
| 6.1 | Multi-chain `/scan <CA>` (Solana + Base + ETH + BSC + Arb + Polygon) | LIVE | Dec 19, 2026 | `/scan <0x… or Solana CA>` (`safety_tools.py`) | DexScreener, GoPlus EVM, RugCheck, Jupiter, public Solana RPC |
| 6.2 | Shareable Branded 1200×675 PNG Scan Cards | LIVE | Dec 19, 2026 | Auto-attached on `/scan <CA>` in group & DMs (`scan_card.py`, `bot.py`, `features.py`, `watch_bot.py`) | Offline Pillow rendering |
| 6.3 | Caller Track-Record Command (`/caller <handle>`) | LIVE | Dec 19, 2026 | `/caller <handle>` in group Caller Receipts, private DMs & CLI (`caller_history.py`, `caller_lookup.py`, `safety_tools.py`, `watch_bot.py`) | Local verified Costco Cat logs (`repeat_callers.json`, `caller_scores.json`, `early_callers.json`, `late_callers.json`, `caller/cache`) |
| 6.4 | Wallet Exposure & Token-Health Radar (`/wallet` v2) | LIVE | Dec 19, 2026 | `/wallet <public Solana address>` (`safety_tools.py`) | Public Solana RPC, DexScreener batch token lookup, Jupiter |

- All 232+ checks across Phases 1–6 and `caller_lookup` passed (`test_phase1_tools.py` 29/29, `test_phase2_tools.py` 35/35, `test_phase3_watch_bot.py` 72/72, `test_phase5_upgrades.py` 55/55, `test_caller_lookup.py` all passed, `test_phase6_upgrades.py` 41/41).
- Sample PNG previews saved under `/workspace/costco_cat_tools/previews/` (`scan_card_base_dguy.png`, `scan_card_solana_ccat.png`).

---

## Phase 7A + 7B Telegram Tools & Kepler #2 Audit Merge — LIVE (Dec 19, 2026, ~5:08 PM PT)

- **Kepler #2 Audit Fixes Merged:**
  - Fixed `TOKEN_2022_PROGRAM` typo in `watch_bot.py` and `features.py`, and added Token-2022 queries to `watch_bot.fetch_wallet_snapshot()`.
  - Protected official `$CCAT` (`EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH`) from ever being auto-queued into Red Flags or scoring High/Extreme Risk in `/scan`.
  - Added 4,096-character Telegram length guard in `bot.send()` + HTML parse-error plain-text fallback in `bot.act()`.
  - Added graceful fallback when `redflags.py` is absent in `features.py`.
  - Fixed `/link` banned-word URL echo bug, added HTTP 429/5xx retry/backoff + session reuse, fixed `scan_info()` non-blocking `ThreadPoolExecutor` shutdown, capped `safety_tools_cache.json` to 500 entries, cleaned user-facing banned-word leaks in `config.json`, fixed `watch_bot.stats()` SQL union, and improved mobile verify-link formatting.
- **Wave 7A (Quick Wins) — LIVE:**
  - **#2 Stronger `/link`:** Lazy-loads Kepler #2's 493,658-domain phishing/drainer blocklist (`job2a_phishing_drainer_domains.json`) into an O(1) set alongside GoPlus + Costco Cat typosquat checks + `costcopussycat.com` allowlist.
  - **#5 Caller Receipt PNG Cards:** Renders 1200x675 branded Costco Cat PNG cards (`phase7_cards.py`) and auto-attaches them on `/caller` in group and DMs with clean text fallback.
  - **#6 Paper-Trade PnL PNG Cards:** Renders 1200x675 branded Costco Cat PnL cards clearly labeled `PAPER TRADE / PLAY MONEY — NOT REAL FUNDS` and auto-attaches them on `/paper me` and `/paper sell` with clean text fallback.
- **Wave 7B (High-Impact Core) — LIVE:**
  - **#1 Dev Funding Trace (`/fund <CA>`):** Uses RugCheck + free public Solana RPC to trace who sent the creator its initial SOL and whether that same wallet (or creator) also funded top/early buyers.
  - **#4 Holder Cluster Map PNG Card (`/map <CA>`):** Uses RugCheck `topHolders` + `insiderNetworks` + Pillow to render a 1200x675 branded bubble-map PNG showing top holders, LP/creator badges, and linked insider clusters.
  - **#10 Address Poisoning Check (`/poison <public Solana wallet>`):** Read-only public Solana RPC scanner detecting lookalike dust transfers mimicking the user's own wallet or real recent counterparties.
- **Tests:** 294/294 passed (Phases 1-6: 232/232 + Phase 7A/7B: 62/62).
- **Preview PNGs:** `/workspace/costco_cat_tools/previews/caller_receipt_preview.png`, `paper_pnl_preview.png`, `cluster_map_preview.png`.
- **Omen Backup Zip:** `releases/phase7ab_telegram_tools_2026-12-19.zip`

## Phase 7C Telegram Tools — LIVE (Dec 19, 2026, ~5:24 PM PT)

- **#3 Dev-sell / top-holder sell alerts (Watch Bot):** `phase7c_tools.dev_sell_check()` runs inside `watch_bot.run_cycle()` for every watched token (once per mint per cycle, wrapped in try/except so a failure never breaks the watch loop). It tracks the creator wallet plus the 3 biggest non-LP holders, records a baseline on first sight, and adds a DM alert line when the creator sells or moves 20%+ of its holdings (or a top holder 30%+), and the move is at least 0.5% of supply. State lives in `/workspace/telegram/dev_sell_state.json`. Official $CCAT is never tracked or alerted. Wording says "sold or moved" because a balance drop can be a sale or a transfer.
- **#7 Daily Launch Check (`/launchcheck` + CLI):** merges Jupiter recent launches + RugCheck new_tokens (official $CCAT excluded) and adds watched tokens. For each token it shows the /scan 0-100 safety score, liquidity, LP locked %, bundled/insider flag, repeat-creator flag and drained flag, plus totals ("X of N look bundled..."). Saves `/workspace/costco_cat_tools/launchcheck/launchcheck_<date>.txt` and `latest.txt`. It does not post anywhere by itself. CLI: `python3 phase7c_tools.py launchcheck [--save]`.
- **#11 Sell & Exit Check (`/exit <CA>`):** Jupiter sell quotes for about $100 / $500 / $1,000 / $5,000 / $10,000 into SOL with price impact and estimated USD out, a ~$100 buy-then-sell-back round-trip test to catch can't-sell traps, launchpad bonding-curve status and progress estimate, Token-2022 transfer fee, main market LP lock and RugCheck flags. Price falls back to GeckoTerminal pools when Jupiter/DexScreener have no price (needed for $CCAT). Official $CCAT gets a neutral report with no red or trap wording.
- **#12 Fresh-Wallet Radar (`/fresh <CA>`):** checks up to 8 top non-LP, non-creator holders (zero-balance holders skipped). Fresh = 25 or fewer lifetime transactions and first activity within 48h before launch or later. Shows funding age relative to launch, shared-funder clusters and creator-funded fresh wallets. Says "couldn't be checked" (neutral) instead of green when no holders could be read. Refetches RugCheck when a cached report has an empty holder list. Official $CCAT gets a neutral report without cluster flags.
- **Wiring:** `/exit`, `/fresh`, `/launchcheck` work in 🔎 Contract Scans (features.py) and in private DMs (watch_bot.py). `/help`, the wrong-topic redirect text and the DM usage text list them.
- **Bug fix from 7B:** `/fund BONK` and `/map BONK` (ticker instead of CA) failed because `features.resolve()` returns a tuple; tickers now resolve in group and DM.
- **Tests:** 374/374 passed (Phases 1-6: 232, Phase 7A/7B: 62, Phase 7C: 80 in `test_phase7c_tools.py`).
- **Live bot:** restarted under run.sh at 5:24 PM PT, bot.py PID 439854, startup + watch loop clean, no errors.
- **Previews:** `/workspace/costco_cat_tools/previews/phase7c/` (exit_ccat, exit_bonk, exit_bobby_thin_pool, fresh_ccat, launchcheck, devsell_bonk .txt).
- **Known limit:** `/fresh` and dev-sell tracking depend on RugCheck holder lists and the free public RPC, which rate-limits `getTokenLargestAccounts`; results can be partial when RPC is busy.
- **Review bundle (for Kepler #2):** `releases/phase7c_telegram_tools_2026-12-19.zip`

## Phase 7 Review Fixes (Kepler #2 Wave 7A+7B review) — LIVE (Dec 19, 2026, ~5:38 PM PT)

- **1 [CRITICAL] CMD_SHAPE:** `bot.py` now exempts `fund|map|poison|caller|exit|fresh|launchcheck|link` (plus the earlier commands), so members using Phase 7 commands with a CA or wallet are not caught by moderation before the tool runs.
- **2 [HIGH] /poison SPL transfers:** `_extract_tx_transfers` maps token accounts (ATAs) to their owners using `preTokenBalances`/`postTokenBalances`, so USDC/USDT poisoning sent to a wallet's token account is caught. Raw `transfer` amounts are normalized with token decimals when `uiAmount` is missing.
- **3 [HIGH] Cache:** `ST.cached` no longer stores results with `ok: False` (RPC 429 / RugCheck failures), so failures are retried instead of pinned for 15 minutes. Applies to `fund_info`, `map_info`, `poison_info` and the 7C tools.
- **4 [HIGH] /link blocklist:** trailing dots are stripped and every parent suffix is checked, so `evil.com.` and `a.b.evil.com` match a listed `evil.com`.
- **5 [HIGH] Verdicts:** `/fund` shows 🟡 when 0 holders were checked; `/poison` shows 🟡 (never 🟢) when no transactions could be inspected.
- **6 [MEDIUM] /caller:** quiet hours read once per request (fixes the 6 AM PT `UnboundLocalError` race), `local_info` starts as None, and an ack longer than 1024 chars sends the rest as a follow-up message instead of cutting the caption.
- **7 [MEDIUM] /poison:** results cached through `ST.cached`; failed transactions are skipped before taking the latest 12.
- **8 [MEDIUM] Release zip:** now includes `class_mode.py`, `coin_facts.py`, `growth.py`, `predict_bot/`, `redflags.py`, `referral.py` and the small config/data files they read, verified by extracting to `/tmp/verify_p7_zip` and running every suite there.
- **9 [LOW] DM resolvers:** verified DM `/fund`, `/map`, `/exit`, `/fresh` pass `features.resolve` (regression tests added).
- **10 [LOW] Paper sell card:** `paper_sell` returns structured trade numbers through a `detail` dict; `paper_sell_full` no longer regex-parses the text.
- **11 [LOW] Time zones:** `phase7_tools._fmt_ts` and `phase7_cards._pt_stamp` use `ZoneInfo("America/Los_Angeles")` (`phase7c_tools._pt` already did).
- **12 Bonus, Launch Check:** `BwWK17cbHxwWBKZkUYvzxLcNQ1YVyaFezduWbtm2de6s` holds ~50% of supply on most brand-new pump.fun launches, owns 3M+ Token-2022 accounts and ~88k SOL, and is not a signer on its trades. It behaves like a shared launchpad-side vault that RugCheck does not label. It is now treated as pool-like (`INFRA_HOLDERS`) in Launch Check bundled flags, /fresh and dev-sell tracking. Live Launch Check went from 8 of 8 bundled to 0 of 8; a real 25% non-pool holder is still flagged (test).
- **Tests:** 425/425 passed (Phases 1-6: 232, 7A/7B: 62, 7C: 80, review fixes: 51 in `test_phase7_review_fixes.py`).
- **Standalone zip fix:** `watch_bot.db()` now creates its folder if missing, so a fresh extracted zip works. Added `test_phase7_suites_unittest.py`, a unittest wrapper that runs all 8 suites in separate processes. Note: plain `unittest discover -p 'test_phase*.py'` still reports import errors, because the suites are scripts that call `sys.exit()` when imported; run `python3 -m unittest -v test_phase7_suites_unittest` instead.
- **Live bot:** the bot and its `run.sh` watchdog were found stopped at ~5:37 PM PT (no shutdown entry; all background services on the box were gone). Restarted under `run.sh` at 5:37 PM PT, then restarted again at 5:49 PM PT after the standalone-zip fix: bot.py PID 457162, startup + watch loop clean.
- **Release:** `releases/phase7_complete_patched_2026-12-19.zip`

### Phase 8 Wave 8A (Live — Dec 19, 2026)
- **`/hype <CA or ticker>` — Paid Promotion vs Organic Demand + 1200x675 PNG Card (`phase8a_tools.py`, `phase8a_cards.py`):** Pulls DexScreener `orders/v1/{chain}/{ca}` (paid tokenProfile, ads, boosts) + `token-boosts` lists alongside Jupiter tokens v2 `organicScore` + `organicScoreLabel` and local `state.db` `organic_share`, with plain-English verdict first, technical details below, `$CCAT` protection, and a shareable 1200x675 "Is this hype paid?" PNG card.
- **`/socials <CA or ticker>` — Project X-Account & Website Check (`phase8a_tools.py`):** Resolves website + X handle from DexScreener/Jupiter, checks RDAP domain registration date vs token launch, TLS/SSL + redirect check, local ~493k phishing/drainer blocklist, and X account age/followers/posts via free public `fxtwitter` with `oEmbed` fallback. Bare `/socials` (no argument) continues to serve official `$CCAT` links.
- **Costco Cat Safety Track Record (`track_record.py`, `phase8a_cards.py`, `/trackrecord`):** SQLite-backed verdict logger (`data/track_record.db`) wired into `/scan` (Solana + EVM, 6h dedupe), 24h/7d outcome evaluator + CLI (`python3 track_record.py evaluate`), honest hit/miss stats + Historical Backtest (27,143 tracked Solana launches / 4,404 collector evals, clearly separated from live `/scan` verdicts), and 1200x675 Weekly Safety Track Record PNG card.
- **Wiring & Tests:** Wired into `bot.py` (`CMD_SHAPE` + bare `/socials` compat), `features.py` (Contract Scans + 1,024-char caption guard), `watch_bot.py` (private DMs + `USAGE` + `features.resolve`), `safety_tools.py`, and `config.json` (`/help` + `scan_redirect`). **479/479 tests passing** (425 existing + 54 new in `test_phase8a_tools.py`).
- **Release bundle:** `/workspace/costco_cat_tools/releases/phase8a_telegram_tools_2026-12-19.zip` (standalone-verified in `/tmp/verify_p8a_zip`).

### Phase 8 Wave 8B (Live — Dec 19, 2026)
- **Costco Cat Impersonation Watch (`impersonation_watch.py` — Private Review Only):** Monitors Certificate Transparency logs (`crt.sh`, with retry/backoff + 20-min local cache), the ~493k local phishing/drainer list, and targeted DNS lookalike variants of `costcocat.com` / `costcopussycat` / `ccat` against a SQLite allowlist + seen-domains ledger (`data/impersonation_watch.db`). Includes CLI (`python3 impersonation_watch.py check --json|--summary`, `list`) and admin-only private DM `/brandwatch` (`/impersonation`) — never auto-posts to the Telegram group or X.
- **`/early <CA or ticker>` — Early Buyers: Who Stayed, Who Left + 1200x675 50-Dot PNG Card (`phase8b_tools.py`, `phase8b_cards.py`):** Inspects early buyers via local `state.db` `early_buys` + free Solana RPC launch-signature walk, classifies Still Holding (>=75%) / Trimmed (1-74%) / Exited Fully (0%), reports partial coverage honestly (`checked N of M`), protects official `$CCAT`, and renders a 1200x675 50-dot PNG card.
- **Wiring & Tests:** Wired `/early` into `bot.py` (`CMD_SHAPE`), `features.py` (Contract Scans + 1,024-char caption guard), `watch_bot.py` (private DMs + `USAGE` + `features.resolve` + admin-only `/brandwatch`), `safety_tools.py`, and `config.json` (`/help` + `scan_redirect`). **523/523 tests passing** (479 existing + 44 new in `test_phase8b_tools.py`).
- **Release bundle:** `/workspace/costco_cat_tools/releases/phase8b_telegram_tools_2026-12-19.zip` (standalone-verified in `/tmp/verify_p8b_zip`).

## Phase 8 Wave 8C Telegram Tools — LIVE (Dec 19, 2026)

- **#1 Solana Wallet Wrapped / Story (`/walletstory <public wallet>` + 1200x675 PNG card):** `phase8c_tools.walletstory_full()` + `phase8c_cards.render_walletstory_card()` reads public Solana RPC balances, SPL/Token-2022 accounts, recent tx count, active days, and DEX venues to build a shareable Wallet Story card & plain-English summary. Explicitly blocks seed phrases (11+ words) with a safety warning.
- **#2 Plain-English Solana Transaction Decoder (`/tx <signature or Solscan URL>`):** `phase8c_tools.tx_reply()` decodes fees, signer, programs/DEXs invoked, SOL & token balance deltas, and flags authority/approval changes (`setAuthority`, `approve`, `closeAccount`) in plain English first + technical breakdown below.
- **#3 Stablecoin De-Peg & Peg Health Monitor (`/pegs`):** `phase8c_tools.pegs_reply()` pulls live prices & circulating supply from DefiLlama (`stablecoins.llama.fi`) for USDC, USDT, DAI, USDS, PYUSD, FDUSD, USDe, and USD1, flagging any off-peg drift (>=0.5% warning, >=1% de-peg alert).
- **#4 Perp Funding Rate & Overcrowded-Trade Radar (`/funding [symbol]`):** `phase8c_tools.funding_reply()` pulls live Hyperliquid perpetual funding, open interest, and 24h volume across 235+ markets to spot overcrowded longs/shorts (overview or single-coin mode).
- **#5 Live Solana & Ethereum Gas / Priority Fee Check (`/fees`):** `phase8c_tools.fees_reply()` combines Solana `getRecentPrioritizationFees` (median/p75 micro-lamports/CU + est. swap fee) with live Ethereum `eth_gasPrice` (publicnode/llamarpc/cloudflare fallback) to answer whether now is a cheap time to transact.
- **#6 Solana MEV / Sandwich Attack Detector (`/sandwich <tx or public wallet>`):** `phase8c_tools.sandwich_reply()` checks Jito tip usage and inspects adjacent same-slot transactions on the same token mint to detect front-run + back-run sandwich brackets. Zero-inspected runs never print a false green verdict.
- **#7 Community Weekly Safety Report (`community_weekly.py` CLI + admin-only `/weeklyreport` DM + 1200x675 PNG card):** Summarizes weekly safety tool checks, moderation saves, live `/scan` verdicts & 24h accuracy, Brand Impersonation Watch count, and historical proof DB stats. Strictly admin-only private DM preview (not in public `CMD_SHAPE` or `TOOL_CMDS`, never auto-posted publicly).
- **Guardrails:** Plain 13-year-old-friendly English first + technical breakdown below; zero banned words; official `$CCAT` CA (`EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH`) protected; `America/Los_Angeles` (`PT`) timestamps; `ok: False` never cached; Telegram 1,024-char photo caption guard with follow-up text split.
- **Tests:** 665/665 passed across 11 suites (Phases 1-8B: 523 + Wave 8C: 142 in `test_phase8c_tools.py`), verified both on the box and from the extracted standalone release zip.
- **Preview PNGs:** `/workspace/costco_cat_tools/previews/phase8c/walletstory_preview.png`, `/workspace/costco_cat_tools/previews/phase8c/community_weekly_preview.png`.
- **Release Zip:** `/workspace/costco_cat_tools/releases/phase8c_telegram_tools_2026-12-19.zip`

## Phase 8 Wave 8D: Safety Lab Deep Report (T1-D), LIVE (Dec 19, 2026)

- **Deep Report generator (`deep_report.py` + `deep_report_template.html` + CLI):** stacks `/scan` (dev, copycats, Token-2022 traps, launch bundle, 0-100 score), `/check`, `/dev`, `/bundle`, `/fund`, `/early`, `/hype`, `/socials`, `/exit` and `/fresh` for one Solana coin into one standalone, shareable, print-to-PDF-ready HTML page, with Safety Track Record context at the bottom. Plain 13-year-old-friendly verdict at the top, technical evidence under each section. CLI: `python3 deep_report.py <CA or $TICKER> [--out report.html] [--json]`.
- **Four section labels (from the T1-D spec):** Checked / Noted / Needs a look / Couldn't be read. Labels come from each tool's own verdict lines. A check that couldn't be read is never counted as safe; if 0 checks could be read the verdict is "Couldn't read this coin right now" (ok: False, not cached, no HTML file sent).
- **Telegram `/report <CA or $TICKER>`:** works in Contract Scans (features.py) and private DMs (watch_bot.py). Sends the summary text, then the HTML report as a document (new `bot.send_document`). Wrong-topic use gets the usual how-to redirect, no strike.
- **Bug fix found while building:** `/early` crashed with `AttributeError: safety_tools has no attribute '_tx_deltas'` whenever it had to discover early buyers over RPC (present since Wave 8B). Added `safety_tools._tx_deltas(tx, mint)` (same result as `_owner_balances`).
- **Guardrails:** zero banned words in member-facing text; official `$CCAT` CA gets the official verdict and never a "Needs a look" section; `America/Los_Angeles` timestamps; free public data only; nothing published to the Safety Lab site (hosting still awaits Mike's 👍).
- **Tests:** 732/732 passed across 12 suites (Phases 1-8C: 665 + Wave 8D: 67 in `test_phase8d_tools.py`), on the box and from the extracted Phase 8 complete zip.
- **Previews:** `/workspace/costco_cat_tools/previews/phase8d/deep_report_preview.png` (BONK), `deep_report_bonk.html`, `deep_report_ccat.html`, `deep_report_ccat.png`.
- **Release zip:** `/workspace/costco_cat_tools/releases/phase8_complete_2026-12-19.zip`

## Phase 7/8: Kepler #2 Code Review Fixes (6 Telegram fixes), LIVE (Dec 19, 2026)

- **HIGH `/early`:** collector rows with no original buy amount (`bought_raw` None or <= 0) and a positive balance are now `unchecked`, never `holding 100%`. If none of the early buyers can be judged, `/early` returns ok: False with a plain explanation. Mixed results report how many buyers were left out ("not counted as holding"), and a green HOLDING verdict drops to PARTIAL CHECK when fewer than 80% of discovered buyers were fully checked.
- **MEDIUM Deep Report:** if any section is "couldn't be read", the headline drops from green to 🟡 "Some things to check first". Official $CCAT stays official.
- **MEDIUM `/fresh`:** holders skipped after an RPC 429 now stay in the sample as unknown. The verdict is 🟡 Partial check (never green) when `rpc_limited` is true or not every sampled holder was checked. Official $CCAT wording unchanged.
- **LOW `/socials` age:** HTTPS alone no longer counts as verified. "Established socials" needs an X account age or a domain (RDAP) registration age.
- **LOW `/socials` SSRF:** the website check now rejects non-http(s) schemes and any host whose resolved IPs include private, loopback, link-local, multicast, unspecified, reserved, CGNAT (100.64.0.0/10) or metadata addresses, before connecting. Redirects are followed by hand (max 5 hops), and every hop is checked the same way.
- **LOW `/fund`:** a creator funding transfer that is missing or rounds to 0.000 SOL (< 0.0005) now makes the funder unknown (🟡), never "Good news".
- **Tests:** new `test_phase8_k2patch.py` (54 checks). Full suite: 786/786 across 13 suites, on the box and from the extracted zip.
- **Backup:** `/workspace/costco_cat_tools/phase8_k2patch_backup_pre/`
- **Release zip:** `/workspace/costco_cat_tools/releases/phase8_complete_patched_2026-12-19.zip`


---

## Phase 9A: Transaction Explainer, 2026 Wallet Wrapped & Mini App Wrapper (Built Dec 19, 2026)

### 1. `/tx <signature or Solscan URL>` — Plain-English Solana Transaction Explainer: BUILT & LIVE
- Module: `/workspace/telegram/phase9a_tools.py` (routed via `safety_tools.tx_reply`).
- Accepts raw Solana tx signatures or Solscan / SolanaFM / Explorer / SolanaBeach tx URLs.
- Uses free public Solana RPC (`getTransaction` with `encoding: "jsonParsed"`, `maxSupportedTransactionVersion: 0`).
- Plain-English top section + Technical Details below:
  - Decodes failed transaction errors (slippage exceeded, insufficient SOL/funds, account in use, frozen, custom program error codes + log clues).
  - Summarizes net SOL moves (excluding pure network-fee delta), SPL token transfers & `in → out` swaps, **hidden token approvals / delegates (`approve` / `approveChecked` / `setAuthority`)** with explicit red warning, account closures with reclaimed SOL rent, and signer / fee payer.
  - Honest yellow/unverified handling on invalid sig, missing tx, or RPC 429 rate limits (never green, never cached when unreadable).

### 2. `/wrapped <public Solana wallet>` — 2026 Wallet Wrapped + Shareable PNG Card: BUILT & LIVE
- Modules: `/workspace/telegram/phase9a_tools.py` + `/workspace/telegram/phase9a_cards.py`.
- Read-only public wallet address check (rejects seed phrases, invalid addresses, token mint CAs, token accounts, and executable program accounts).
- Free public Solana RPC (`getAccountInfo`, `getBalance`, `getTokenAccountsByOwner` for SPL + Token-2022, `getSignaturesForAddress` up to 100 recent txs).
- Reports SOL balance, active token count, empty token accounts & locked SOL rent, active token approvals/delegates, spam/dust count, honest activity window ("based on last N transactions"), and **2026 Safety Grade** (`A` / `B` / `C` / `Needs Cleanup` — capped at `Partial` and never `A`/green whenever RPC is partial or rate-limited).
- Generates a shareable 1200×675 dark/gold/teal Costco Cat PNG card sent via `send_photos` in 🔎 Contract Scans and private DMs (20s per-user cooldown; registered in `/help` and `/tools`).

### 3. Telegram Mini App Wrapper for Safety Lab + Escape Room: BUILT & READY TO LINK
- Folder: `/workspace/costco_cat_tools/telegram_mini_app/` (`index.html`, `manifest.json`, `README.md`, `bot_wiring_guide.md`).
- Uses Telegram's official `telegram-web-app.js` SDK (`WebApp.ready()`, `WebApp.expand()`, theme sync, Safety Lab / Escape Room mode tabs, HTTPS-only guard, safe fallback link).
- Configurable `SAFETY_LAB_URL` placeholder ready for Mike's published Safety Lab (`bc-171a423c-d12b-5fb4-b328-f30d99cd2e20`).

### Verification (Phase 9A)
- Pre-edit backups: `/workspace/costco_cat_tools/phase9a_backup_pre/`
- Tests: 14/14 suites, **866/866 assertions passed, FAILS: 0** (including 80/80 new assertions in `test_phase9a_tools.py`).
- Release zip: `/workspace/costco_cat_tools/releases/phase9a_complete_2026-12-19.zip` (extracted and verified independently at `/tmp/verify_p9a_zip/`).

## Browser Extension Store Kit v1.0.2 (Chrome Web Store + Firefox AMO), BUILT & VERIFIED (Dec 19, 2026)

- **Store kit folder:** `/workspace/costco_cat_tools/browser_extension_store_kit/` (Mike approved store-ready packaging on Dec 19, 2026). Nothing uploaded to any store; nothing emailed to Kepler #2.
- **Chrome package:** `costco_cat_safety_chrome_v1.0.2.zip` (manifest byte-identical to source, MV3, permissions exactly `tabs` + `activeTab`, no dev/test files).
- **Firefox package:** `costco_cat_safety_firefox_v1.0.2.zip` with `browser_specific_settings.gecko` id `safety-guard@costcocat.com`, `strict_min_version` `109.0`, and `data_collection_permissions.required: ["none"]` (required by AMO for new extensions since Nov 3, 2025). Background is a generated classic script `background/firefox_background.js`: no `service_worker` key (Firefox 109-120 would not start the background with it present), no `type: module` (Firefox 112+), and `chrome` mapped to the promise-based `browser` namespace (Firefox `chrome.*` is callback-only). Mozilla addons-linter: 0 errors (2 warnings that older Firefox ignores the data-collection key).
- **Kepler #2 adversarial review fixes applied to `browser_extension/` (backup: `browser_extension_v102_backup_pre/`):**
  1. MEDIUM lookalikes: `scripts/build_phishing_index.py` no longer imports MetaMask's whitelist (`excluded.protected_list`). The allowlist is curated only (54 domains, down from 108). `metmask.com`, `metacask.com`, `metacask.io`, `opensea.ru` now WARN. OpenSea added as a protected brand.
  2. MEDIUM shared hosting: shared-hosting roots and their subdomains (`sites.google.com`, `docs.google.com`, `drive.google.com`, `t.me`, `discord.gg`, `vercel.app`, `github.io`, ...) are checked BEFORE the allowlist and return NOT LISTED. Known phishing paths/subdomains there stay SCAM; brand lookalikes there stay WARN. `google.com`, `github.com`, `discord.com` stay SAFE.
  3. LOW local addresses: `localhost`, `127.0.0.1` (and other loopback) removed from the allowlist and return NOT LISTED.
  - Side effect: `opensea.app` was on the imported whitelist but is also in the phishing feed, so it now shows SCAM.
- **Docs:** `STORE_LISTING.md`, `PRIVACY_POLICY.md`, `privacy_policy.html` (for costcocat.com/extension-privacy, not published), `README_STORE_KIT.md`.
- **Screenshots (1280x800):** `screenshots/screenshot_1_scam_warning_1280x800.png`, `screenshot_2_safe_costcocat_1280x800.png`, `screenshot_3_not_listed_readonly_1280x800.png`, built from real popup renders.
- **Tests:** source 50/50; Chrome extracted store zip 50/50; Firefox extracted store zip 49/50 (only failure is the Chrome-only "module service worker" manifest assertion; with the Firefox manifest compat test instead, 41/41). Background harness on both packages gives correct badges for all 16 v1.0.2 cases. `test_store_kit.py`: 72/72 in the kit folder.
- **Master archives:** `releases/browser_extension_store_kit_v1.0.2_2026-12-19.zip` and `.tar.gz` (for Kepler #2 review).

---

## Phase 9A — Kepler #2 Review Fixes (patched Dec 19, 2026)

Kepler #2 requested changes on Phase 9A (4 High, 5 Medium, 4 Low). All 13 patched:
- **H1** Shared looks_like_secret() + redact_secrets_for_log() in phase9a_tools.py; /wrapped and /tx warn on space/comma seed phrases, base58 64-byte private keys, JSON byte arrays and 64/128-char hex keys. Valid /tx signatures are not flagged. bot.py record_recent redacts secrets before writing recent.jsonl (safe fallback if import fails), while keeping /tx signature logs.
- **H2** /tx flags parsed/unparsed SystemProgram.assign / assignWithSeed, SPL/Token-2022 Approve (4), SetAuthority (6), ApproveChecked (13) and Token-2022 InitializePermanentDelegate (35) as red authority changes; other unparsed SPL/Token-2022/System instructions downgrade to yellow UNPARSED INSTRUCTION.
- **H3** /wrapped treats a failed getAccountInfo as partial RPC (never Grade A, never cached) and requires token-account value to be a list.
- **H4** _parse_ui_amount() prefers uiAmountString, then uiAmount, then raw amount / 10**decimals in both /tx and /wrapped.
- **M1** /wrapped added to Contract Scans redirect + arg[:400] tuples in features.py; 20s DM cooldown moved into the /wrapped and /tx handler in watch_bot.py (weeklyreport back to 5s).
- **M2** /wrapped uses ST.valid_pubkey() and rejects accounts owned by non-System programs (program/pool/PDA).
- **M3** /tx rejects malformed RPC dicts without meta + transaction (yellow, not cached).
- **M4** Rent reclaimed estimated as closures * ATA rent when a swap is present or the signer gain exceeds normal rent (WSOL unwrap).
- **M5** /wrapped reports "2026 txs (in last N checked)" counted by PT-year of blockTime.
- **L1** Card _wrap_lines keeps all remaining words on the last line (ellipsized only if too wide). Card data coverage now counts the account-type check (5 / 5).
- **L2** Failed txs label approvals/authority changes as "attempted (failed on-chain — not granted)".
- **L3** Signature regex tightened to {64,88}, URL regex anchored, and decoded length must be 64 bytes.
- **L4** Mini App: compact "Open in Browser" button in the top bar, strict CSP meta tag, separate-origin / allow-same-origin hosting notes in README + wiring guide.

Pre-patch backup: /workspace/costco_cat_tools/phase9a_k2patch_backup_pre/
Tests: 14 suites, 942/942 assertions passed, FAILS: 0 (test_phase9a_tools.py 156/156, incl. 76 new regression checks).
Release zip: /workspace/costco_cat_tools/releases/phase9a_complete_patched_2026-12-19.zip

## Phase 9B - Market Safety Board (/pegs, /funding [coin], /fees <CA>) - Dec 19 2026 ~10:40 PM PT
Source: Kepler #2 market_safety_board_v1.zip (33,614 bytes, SHA-256 53f39ec07e65cb1bed1786251f13b8584b1f0a566d3649117853821e13e19602), adversarially reviewed and fixed before wiring.
- Routing: /pegs, /funding [coin] -> Market Safety Board; /fees <CA> -> creator-fee routing check; **bare /fees stays on Phase 8C SOL/ETH gas** (regression-tested in group + DM).
- Review fixes: (1 HIGH) secret echo - seed phrase / 64-byte base58 key / JSON byte array pasted after /fees was echoed on the CA line; now Stop! warning + hidden, and /fees + 64-byte key redacted in recent.jsonl. (2 MEDIUM) bonding curve/pool/fee-sharing PDA that exists but can't be decoded was treated as absent ("not pump.fun") or could stay green; now partial yellow. (3 MEDIUM) token accounts accepted as mints; now mint layout check. (4 LOW) links accepted from any host containing pump.fun path; now host allowlist. (5 LOW) non-dict RPC account entry crashed; now yellow bad_json. (6 LOW) unbounded input echoed; now >400 chars rejected, invalid input hidden, DM args bounded to 401. (7 LOW) no SSRF guard/response cap; now https-only, private hosts blocked, 16 MB cap. (8 LOW) /funding extremes included unknown-OI markets; now excluded. (9 LOW) /funding unknown symbol echoed arbitrary text; now sanitized/truncated.
- New files: telegram/market_safety_board/ (fixed package), telegram/market_safety_board_tools.py (adapter, 90 s in-memory cache that never stores failures/partials), telegram/test_market_safety_board.py, telegram/msb_k2_tests/ (Kepler #2's 47 original tests).
- Changed: safety_tools.py (pegs/funding/fees wrappers), watch_bot.py (USAGE + DM arg bound), features.py (/fees redirect text), phase9a_tools.py (log redaction for /fees keys), config.json (/help text), test_phase7_suites_unittest.py (adds MSB suite).
- Pre-change backup: /workspace/costco_cat_tools/phase9b_backup_pre/ (source_files/ = untouched sources; telegram/ = partial tree copy stopped early).
- Release zip: /workspace/costco_cat_tools/releases/phase9b_market_safety_board_2026-12-19.zip (size + SHA-256 below)
- Tests: 15 suites, 1049/1049 assertions passed, FAILS: 0 on the box AND from the extracted release zip (/tmp/verify_p9b_zip) — existing 942 + test_market_safety_board.py 107/107 (includes Kepler #2's 47 package tests).
- Release zip: 4,936,539 bytes, SHA-256 87985e5ed6e6ede35183b3c166b56fd47185c98e5b56d45013d3914fa82d5a09
- Live bot restarted under run.sh: bot.py PID 746112 -> 780124; actions.log startup + watch_loop_started at 2026-12-19 22:38:43 PT.
- Not sent to Kepler #2 for review yet (no emails sent from this step).

## Phase 10A + 10B - /evm EVM Safety Check + Weekly Safety Recap drafts - Dec 19 2026 ~11:05 PM PT
Source: Kepler #2 phase10a_evm_safety_scanner_2026-12-19.zip (30,140 bytes, SHA-256 a33f0a5dffcbcfa983958a3053f2477ba2c2e476adadb554d5ba103936c912ae) and phase10b_weekly_safety_recap_2026-12-19.zip (26,440 bytes, SHA-256 53f99395cfbbb0f93fa6ef60763869993701033bd0db72cbd7a9863bb8edaebe). Baseline: 10A 63/63, 10B 51 OK (1 skipped snapshot).
- 10A fixes: (HIGH) secrets pasted after /evm (0x 64-hex private key, 64-hex, comma/space seed, JSON key array, base58 secret, key as chain hint) now get the Stop! warning and are never echoed or kept in result.address. (MED) unknown chain hint echo sanitised. (MED) >400 char input rejected. (MED) malformed DexScreener nested fields no longer crash. (LOW) SSRF guard + redirect check + 8 MB response cap + timeout clamp. (LOW) GoPlus "4029" string = rate_limited. (LOW) banned words in token names masked.
- 10B fixes: (HIGH) test traffic polluted live recap (Tester users in recent.jsonl, test Red Flags rows in queue): original said 37 checks / 36 high-risk caught, all test; now excluded -> honest quiet week, 36 test Red Flags left out. (MED) capitalised/truncated seed in category labels leaked; now redacted. (MED) banned words from log labels masked. (LOW) odd command names in metrics collapsed to "other". (LOW) CLI crashes on huge --days / bad dates / out-dir-is-file -> clean exit 2.
- New: telegram/evm_safety_scanner/, telegram/weekly_safety_recap/, telegram/phase10_tools.py, telegram/weekly_recap_cli.py (read-only preview CLI, never posts), telegram/test_phase10_tools.py, telegram/p10_k2_tests/.
- Changed: safety_tools.py, watch_bot.py, features.py, phase9a_tools.py, bot.py (CMD_SHAPE + evm), config.json (/help, scan_redirect), test_phase9a_tools.py + test_market_safety_board.py (two source-tuple assertions accept the added "evm").
- Pre-change backup: /workspace/costco_cat_tools/phase10_backup_pre/source_files/
- Tests: 16 suites, 1252/1252 assertions passed, FAILS: 0 on the box AND from the extracted release zip (existing 1049 + test_phase10_tools.py 203/203, which includes Kepler #2's 113 executed package tests: 63 for 10A + 50 for 10B, with 1 snapshot test skipped).
- Release zip: /workspace/costco_cat_tools/releases/phase10_evm_and_recap_2026-12-19.zip - 5,025,245 bytes, SHA-256 574e6abf21e2ec964e69e2d915377ac9710b0f8139661c41ac78f76e4e00bd5e (151 files, no pycache/logs/env; secret scan 0 hits; the copy of this tracker inside the zip predates this line).

## Phase 11A - Lookalike v2 wired into live /link - Dec 19 2026 ~11:10 PM PT
- Changed: /workspace/telegram/safety_tools.py (link_reply now calls lookalike_v2.augment_link_checks; blocklist, GoPlus and reply format unchanged), test_phase7_suites_unittest.py (runs the new suite).
- New: /workspace/telegram/lookalike_v2.py (also catches repeated-letter copies such as pumppp.fun), lookalike_v2_reply.py, test_lookalike_v2.py.
- Pre-change backup: /workspace/costco_cat_tools/phase11a_backup_pre/source_files/ (safety_tools.py, test_phase7_suites_unittest.py).
- Tests: 17 suites, 1,283/1,283 assertions passed (previous 1,252 + lookalike v2 31), FAILS 0.
- Not sent to Kepler #2 (no emails sent from this step).

## Phase 11B + 11C - /presign Before-You-Sign Decoder + /drain Post-Drain Tracer - wired Dec 19 2026 ~11:30 PM PT
- Built standalone first: /workspace/costco_cat_tools/phase11bc_presign_drain/ (release phase11bc_presign_drain_2026-12-19.zip, 35,208 bytes, SHA-256 3192eaafa0c9662f11e53fc6966653738e063e7db758fd0e3d24f2ada5ad39b9, 24/24 package tests).
- New in /workspace/telegram: phase11bc/ (package + its tests in phase11bc/tests/), test_phase11bc_tools.py (98 checks incl. the 24 package tests).
- Changed: safety_tools.py (presign_reply / drain_reply wrappers, phase11bc_bound_arg: /presign up to 16 KB, /drain 400 chars, pasted secrets never truncated), watch_bot.py (DM support + USAGE lines + bounds), features.py (Contract Scans routing + redirects + bounds), bot.py (CMD_SHAPE treats /presign and /drain as commands whatever follows, so seed pastes reach the Stop! guard), phase9a_tools.py (recent.jsonl: secrets logged only as '/presign [redacted potential secret]' / '/drain [redacted potential secret]'; /presign payloads over 160 chars truncated), config.json (/help line placed after /watchlist so the existing /help lines stay inside Telegram's 4096-char limit), test_phase9a_tools.py + test_market_safety_board.py (tuple assertions accept the added presign/drain; 9A DM-handler window 200 -> 260 chars), test_phase7_suites_unittest.py (comment only; the new suite matches test_phase*.py).
- /presign decodes offline by default (no RPC call); optional simulation exists in the package but is not turned on in the bot.
- Pre-change backup: /workspace/costco_cat_tools/phase11bc_backup_pre/source_files/
- Not sent to Kepler #2 (no emails sent from this step).

## Phase 12A + 12B - /admincheck, /scamcheck, /sendcheck, /sweeper, /approvals - wired Dec 19 2026 ~11:50 PM PT
- Sources: phase12a_admin_send_scam (58 package tests) + phase12b_evm_wallet (51 package tests).
- New in /workspace/telegram: phase12a/, phase12b/ (packages + their tests), test_phase12_tools.py (289 checks incl. the 58 + 51 package tests).
- Changed: safety_tools.py (5 wrappers, phase12_bound_arg: text commands 4,000 chars, address commands 400 chars, pasted secrets never truncated before Stop!; phase12_admin_roster = cached live getChatAdministrators + configured roster fallback; phase12_dm_text), watch_bot.py (DM support, USAGE lines, bounds; banned-word filter exempts only the command name "scamcheck"), features.py (Contract Scans routing + redirect from other topics + bounds), bot.py (CMD_SHAPE + 5 commands), phase9a_tools.py (log redaction/truncation for all 5), config.json (/help line after /watchlist), test_phase9a_tools.py, test_market_safety_board.py, test_phase7ab_tools.py (tuple/banned-word assertions accept the new commands / command name), test_phase7_suites_unittest.py (comment).
- Group impersonation guard (check_member_impersonation) is NOT hooked into message handling; review-only, passive.
- Pre-change backup: /workspace/costco_cat_tools/phase12_backup_pre/source_files/
- Not sent to Kepler #2 (no emails sent from this step).
- Tests: 19 suites, 1,670/1,670 assertions passed, FAILS: 0 on the box AND from the extracted release zip (previous 1,381 + test_phase12_tools.py 289/289, which includes the 58 Phase 12A + 51 Phase 12B package tests).
- Release zip: /workspace/costco_cat_tools/releases/phase12_wired_2026-12-19.zip - 5,438,807 bytes, SHA-256 5695481f545b7ccfa26a61873608a4cc2e05acc7262f06f1aaea7e12b65441e5 (213 files, no pycache/pyc/logs/env; real secret scan 0 hits; 5 "sk-" pattern hits are phishing-domain names inside job2a_phishing_drainer_domains.json).
- Live bot restarted under run.sh (stop.sh + start.sh): bot.py PID 860709 -> 879334; actions.log startup + watch_loop_started at 2026-12-19 23:39:47 PT.
