# Costco Cat: Deep Research on the Next Crypto Tools (Phase 8 blueprint)

Prepared Saturday, Dec 19, 2026, about 6:10 PM PT (UTC-7). This is research only. Nothing was built, posted, deployed or sent.

## 0. What was checked first (duplicate guard)

Read in full before researching:
- /workspace/costco_cat_tools/BUILD_TRACKER.md (Phases 1–7, including the Phase 7 review fixes, 425/425 tests)
- /workspace/costco_cat_tools/phase7_go_deeper_menu_2026-12-19.md (all 12 menu items)
- /workspace/costco_cat_tools/tool_ideas_2026-12-18.md (original shortlist + "also worth doing")
- Live command list in /workspace/telegram (bot.py, features.py, watch_bot.py, extras.py)

**Already built or already queued, so NOT recommended again below:**

| Phase | Tools |
|---|---|
| Pre-existing | /check red-flag scan, /paper + /leaderboard, /score + /ascore, /caller, /points, referrals, /watchlog, lessons, prediction contest, Whale Watch, Red Flags, Launch Watch, Safety Quiz, copycat-ticker watch |
| 1 | /dev Dev Detective · /twins Copycat Checker · Token-2022 traps in /check · /link |
| 2 | /wallet Wallet Health Check · /bundle Launch Bundle X-Ray |
| 3 | Watch Bot /watch /unwatch /watchlist |
| 4 | #6 Safety Lab web hub (built, awaiting hosting) · #8 Escape Room + Certificate (built, awaiting hosting) |
| 5 | /scan full report · Watch Bot v2 (/watchwallet, buttons, thresholds, digest) · Red Flags review queue feed |
| 6 | Multi-chain /scan · PNG scan cards · /caller track record · /wallet v2 exposure radar |
| 7A/7B | Stronger /link (493k blocklist) · Caller Receipt cards · Paper PnL cards · /fund Dev Funding Trace · /map Holder Cluster Map · /poison |
| 7C | Dev-sell / top-holder alerts · /launchcheck · /exit · /fresh |
| Queued, not built | Telegram Mini App for Safety Lab + Escape Room (menu #8) · Browser extension (menu #9; hash index + icons saved, code not written) · Hyperliquid Whale Board (Dec 18 "also worth doing") |

Every idea below says exactly how it differs from these.

## 1. Sources searched and what was verified

**X (public read API, 5 rounds, about 38 searches, posts from 2026):** open-source Solana tools, Telegram safety bots, smart-money/wallet trackers, cabal/cluster tools, transaction simulation and drainers, MEV/sandwich, unlocks, AI on-chain agents, LP/DLMM tools, serial deployers, KOL wallets, X-account checks, Mini Apps, organic/bot volume, Hyperliquid whales, funding rates, GitHub security repos, MCP servers, pump.fun graduation, wallet labels, airdrop phishing, community safety bots, portfolio trackers, holder history, transaction explainers, scanner track records, website drainers, fake admins, dev proceeds, creator fees, stablecoins, early buyers, paid boosts, CTO, lookalike sites, wallet "wrapped", shareable score cards, position sizing.
Raw results: /workspace/costco_cat_tools/deep_research_raw/x_round1.txt … x_round5.txt (filtered copies *_f.txt).

**Most useful X posts found (engagement as shown by X at read time):**
- @zettelkastten "23 free github repos memecoin traders use" (Oct 10, 2026; 430 likes, 788 bookmarks): https://x.com/zettelkastten/status/2109016596861575451. Lists handi-cat wallet tracker, vybe top traders / trader PnL, rug-check-mcp, GMGN agent skills, revoke.cash, Rabby simulation, Phantom/Scam Sniffer/MetaMask blocklists.
- @zettelkastten "the only 30 free tools you need in the trenches" (Dec 10, 2026; 256 likes, 452 bookmarks): https://x.com/zettelkastten/status/2130965240816779498. Names trench.bot, metasleuth, kolscan, pumpdata.fun, cielo, arkham, tweetscout, getmoni, kaito, vybe, hyperdash, tokenomist, among others.
- @zettelkastten "someone put 4,801 kol wallets into one free search bar" (Oct 17, 2026; 50 likes, 64 bookmarks): https://x.com/zettelkastten/status/2111446005237387420. kollector (dethective.com/kollector), kolscan leaderboards, GMGN KOL monitor.
- @Kallias_X "PAID MEMECOIN TOOL -> FREE ALTERNATIVE" (Dec 7, 2026; 27 bookmarks): https://x.com/Kallias_X/status/2130026101644910863
- @huseyin1tekin "The full crypto research toolkit" (Dec 6, 2026; 73 likes): https://x.com/huseyin1tekin/status/2129517140818448791. DefiLlama unlocks/hacks, Tokenomist, RootData, Rekt, SlowMist.
- @Principia_X "31 OF THE 50 EARLY BUYERS … ALREADY HOLD 0%" (Nov 6, 2026; 12 bookmarks): https://x.com/Principia_X/status/2118790544516104377. Uses the Axiom Early Buyers tab (Remaining / Held).
- @bopzopapp early-buyers update (Dec 8, 2026): https://x.com/bopzopapp/status/2130191993972388320. First 70 buyers, still holding vs sold, which exchange funded them.
- @ocellusapp X account history in token overview (Sep 25, 2026): https://x.com/ocellusapp/status/2103439723003834812. Compares account creation date with token launch, and lifetime activity.
- @oculyx_xyz X on every token (Nov 30, 2026): https://x.com/oculyx_xyz/status/2127311127222628379. Followers, account age, handle-change count.
- @sons_family "check" replies on X (Oct 31, 2026; 37 likes): https://x.com/sons_family/status/2116498921417572736. Includes website/domain age, X account checks, and a timestamped stat card "so old screenshots can't be recycled".
- @h100envy bundlescan sandwich explainer (Nov 10, 2026; 41 likes, 34 bookmarks): https://x.com/h100envy/status/2120209170766897296. Shows that what a sandwich can take is roughly slippage × buy size.
- @DEFADE_ bundle checks (Oct 24, 2026): https://x.com/DEFADE_/status/2114076543387566419. Bundles that wait, funders two hops back, supply moved to fresh wallets, "bundler memory".
- @RetroChainer WolfBrain (Sep 21, 2026; 121 likes, 159 bookmarks): https://x.com/RetroChainer/status/2102042508754649232. Wallet "DNA" (sniper, flipper, accumulator, whale or bot) and coordinated "pack" buys.
- @TrenchWrapped26 wallet year-in-review (Dec 2, 2026; 62 likes): https://x.com/TrenchWrapped26/status/2128102239956779339. Paste a wallet: PnL, best/worst coin, sold early, trader type; no connect.
- @0xF4ith FihRadar, 92 KOL wallets (Nov 13, 2026): https://x.com/0xF4ith/status/2121329355250958566
- @nialldarwinlabs social-signal memecoin scanner (Sep 24, 2026; 170k views): https://x.com/nialldarwinlabs/status/2103135751235887430. First mentions, which X accounts post first, how fast a call spreads.
- @jasperbellx Hyperliquid/perp tools list (Oct 22, 2026; 194 bookmarks): https://x.com/jasperbellx/status/2113251656162791919
- @feesleft "Did they claim?" (Dec 17, 2026): https://x.com/feesleft/status/2133702652772958335
- @bit2swaz @solsafebot Telegram security bot (May 19, 2026): https://x.com/bit2swaz/status/2056805086878482855. Wallet checks, tx simulation, program logs in plain English.
- @Defi_Warhol on TrenchRadar Telegram scanner (Mar 7, 2026): https://x.com/Defi_Warhol/status/2030337447083786698

**GitHub (GitHub search API + raw READMEs; star counts at read time):**
- h100envy/crawl-hive (153★): https://github.com/h100envy/crawl-hive. Open-source memecoin safety swarm. Key ideas: a public **Track Record** ("did the verdict come true?"), a 24-hour follow-up DM ("we called it / it held / we missed this one"), Launch Radar, website **drainer-script check** on the project's site, Telegram Mini App, and on-chain Merkle "proof" of verdicts.
- DracoR22/handi-cat_wallet-tracker (209★): https://github.com/DracoR22/handi-cat_wallet-tracker. Telegram bot that tracks Solana wallets in real time.
- jayrabol/solana-holder-clusters (MIT): https://github.com/jayrabol/solana-holder-clusters. Shared-funder clustering, transfer links, labels; needs an RPC that allows getProgramAccounts.
- getkenning/kenning (56★): https://github.com/getkenning/kenning. Desktop app that names copied addresses and warns about lookalikes and clipboard hijackers.
- Tao-2022/solana-jito-mev-detector (22★): https://github.com/Tao-2022/solana-jito-mev-detector. Detects Jito-bundle sandwiches/frontruns on a transaction and estimates the loss.
- vybenetwork/solana-trader-pnl-api (199★): https://github.com/vybenetwork/solana-trader-pnl-api. Wallet PnL and top-PnL traders per token; needs a Vybe API key.
- buddies2705/awesome-memecoin-trading (32★): https://github.com/buddies2705/awesome-memecoin-trading. Catalog of ~295 terminals, trackers, bubble maps, bundle/sandwich detectors, safety scanners.
- gl1tchbased-pixel/gl1tch-coin (5★): https://github.com/gl1tchbased-pixel/gl1tch-coin. Free multi-chain scanner with Telegram bot, API, MCP, Yield X-Ray.
- LW-ARTS/claimscan: https://github.com/LW-ARTS/claimscan. Creator-fee scanner across 13 launchpads.
- kukapay/rug-check-mcp: https://github.com/kukapay/rug-check-mcp

**Web:** FeeScan creator-fee explorer https://feescan.xyz/ · DeFade bundle explainer https://defade.org/blog/what-defade-checks-in-a-bundle · Sorsa username-history checker https://api.sorsa.io/playground/username-history-check · DefiLlama unlocks https://defillama.com/unlocks · kollector https://dethective.com/kollector · kolscan https://kolscan.io · trench.bot https://trench.bot · crt.sh Certificate Transparency search https://crt.sh

**Free data sources tested live tonight (Dec 19, about 6:00 PM PT):**

| Source | Result | Use |
|---|---|---|
| Jupiter tokens v2 search/recent (lite-api.jup.ag) | 200 | Returns **organicScore + organicScoreLabel**, holderCount, audit, launchpad, dev, twitter. Not shown by any current member tool. |
| DexScreener orders/v1/{chain}/{ca} | 200 | Shows paid **tokenProfile** orders (e.g. $LASTTRUCK 6kmkc…pump: "tokenProfile approved") and boosts. |
| DexScreener token-boosts latest/top | 200 | 27–30 boosted tokens; already used internally by feeds/redflags, never shown to members. |
| DefiLlama stablecoins API | 200 | 491 stablecoins with price (USDT 0.99927, USD1 0.99894 at read time). |
| DefiLlama emissions API (unlocks) | **402** | "only available on the DefiLlama Pro API" ($300/month). An undocumented dataset URL (defillama-datasets.llama.fi/emissions/jupiter) returned 200, but it is not a supported free API, so don't build on it. |
| Hyperliquid info API (metaAndAssetCtxs) | 200 | 235 perp markets with funding, open interest, mark price. |
| crt.sh Certificate Transparency | 200, but some queries gave 502 | Wildcard search works, but "%jup.ag%" only returned jup.ag's own subdomains. Lookalikes like "jup-ag…" need separate pattern queries. Slow (about 17–22 s) and flaky, so retry and cache. |
| RugCheck new_tokens, Jupiter recent, GeckoTerminal new pools, public Solana RPC | 200 | Already used by Phases 1–7. |
| X API user lookup | works | Returns created_at, followers, following, post count (tested on @early4lph4). Username history is not provided. |

**Costco Cat's own data already on the box (read-only check):**
- /workspace/telegram/prepump_system/data/state.db (collector, Nov 9 – Dec 19, 2026): pools 498,219 · snapshots 1,013,014 · prices 1,228,260 · holder_hist 48,067 rows across 27,768 mints · trades_sum 16,106 rows (all with organic_share) · early_buys 28,599 · evals 4,487.
- /workspace/telegram/rugger_study/data/universe.jsonl: 27,143 price-tracked mints with rug labels.
- This history is a moat nobody else in the community has. Several ideas below use it.

## 2. Gap analysis: what would make Costco Cat indispensable

Phases 1–7 answer "is this coin dangerous right now?" very well. What members still can't get for free inside Costco Cat:

1. **Proof that our checks work.** No scanner in the group shows whether its past verdicts came true. CrawlHive built exactly this ("did the verdict come true?"). Costco Cat has the data to do it.
2. **Who is behind the coin off-chain.** We check the chain, but not the project's X account (age vs launch, activity) or its website's age.
3. **What the early buyers did after launch.** /bundle shows who bought in the first blocks and what they hold now; nobody shows the first 50–70 buyers' hold times and how many already left.
4. **Whether hype is paid or real.** Paid DexScreener profiles/boosts and Jupiter's organic score are free to read but invisible to members.
5. **Protection for the Costco Cat name itself.** /link checks a link a member pastes. Nothing watches for new fake Costco Cat domains before members see them.
6. **Understanding what happened to a wallet.** Members paste transaction links asking "what happened?"; nothing explains a transaction in plain words.
7. **Personal, shareable, fun outputs.** Paper cards exist, but nothing turns a member's own wallet or the community's week into a shareable picture.
8. **Beyond memecoins.** Stablecoin pegs, unlocks, perp funding and Hyperliquid whales are what intermediate members ask about; only the Hyperliquid board was suggested before.

## 3. The ideas, by tier

Effort key: **Quick** = a few hours · **Medium** = about 1 day · **Deep** = 2–3 days.

### Tier 1: High-impact / high-moat flagship builds

#### T1-A. Costco Cat Safety Track Record ("Did our warning come true?") ⭐ flagship
- **Plain English:** Every /scan and /check result is saved with the price and liquidity at that moment. 24 hours and 7 days later the bot looks again and records what happened (liquidity gone, crashed 80%+, held up). A public page and a /trackrecord command show, in plain words, how often each warning level was right, including misses. Optional weekly "Report Card" post for Mike to approve.
- **Who is building it:** CrawlHive's Track Record page and 24-hour follow-up DMs (https://github.com/h100envy/crawl-hive, "Track Record and Launch Radar" section), plus on-chain Merkle proof of verdicts. @sons_family timestamps stat cards so old screenshots can't be recycled (https://x.com/sons_family/status/2116498921417572736).
- **Why not a duplicate:** No Phase 1–7 tool stores verdicts and checks outcomes. Scans are not logged with their verdict today (checked: no scan log file). /launchcheck is a snapshot of today's launches, not an accuracy record.
- **Data:** Our own scan results (new log), DexScreener/GeckoTerminal for later price and liquidity (free), plus a back-test on state.db / rugger_study universe (27k labeled mints) so the page isn't empty on day one.
- **Effort:** Deep (2–3 days) including the back-test, the outcome checker job, the /trackrecord command and a static web page.
- **Moat:** Trust. A community that publishes its own misses is rare, and it gives Red Flags and lessons real numbers.

#### T1-B. Costco Cat Impersonation Watch (new fake-site early warning)
- **Plain English:** Several times a day, check public Certificate Transparency logs and the 493k phishing list for newly issued certificates on domains that look like Costco Cat / $CCAT (and optionally Phantom, Jupiter, pump.fun). New lookalikes go to a private review list for Mike/Red Flags, and /link answers can say "this domain was first seen on <date>".
- **Who is building it:** Certificate Transparency monitoring is the standard brand-protection method (ChainPatrol guide https://chainpatrol.com/learn/how-to-monitor-for-lookalike-domains; PhishFence https://phishfence.io/learn/find-lookalike-domains). Open-source hunters watch CT logs for new crypto-scam domains (ImLunaHey/hunter, hack-protect-labs/crypto-nrd-feed on GitHub).
- **Why not a duplicate:** /link (Phase 1, strengthened in 7A) checks a URL a member already has. This finds fakes before anyone pastes them, and protects the Costco Cat name specifically. The "Which CCAT is real?" page covers fake tokens, not fake websites.
- **Data:** crt.sh (free; tested: works but slow and sometimes 502, so retry + cache), Kepler #2's phishing list (already on the box), GoPlus phishing (free).
- **Effort:** Medium (about 1 day). Needs a lookalike generator (character swaps, added words like "claim", "airdrop", "verify") because substring search alone misses "costc0cat"-style names.
- **Note:** Alerts stay private/review-only; nothing posts automatically.

#### T1-C. Wallet Story: /walletstory <public wallet> + Wallet Wrapped card
- **Plain English:** Paste a public wallet and get a plain-English story: how old the wallet is, what it trades, how long it usually holds, whether it behaves like a sniper, flipper, holder or bot, its best and worst coin, and "sold early" moments. Rendered as a branded Costco Cat card people share. A December "Wallet Wrapped" version is a natural seasonal hook.
- **Who is building it:** @TrenchWrapped26 (https://x.com/TrenchWrapped26/status/2128102239956779339), WolfBrain "Wolf DNA" wallet types (https://x.com/RetroChainer/status/2102042508754649232), vybe trader PnL (https://github.com/vybenetwork/solana-trader-pnl-api, key needed).
- **Why not a duplicate:** /wallet and /wallet v2 show balances, rent, approvals, spam tokens and exposure. They don't describe trading behaviour or history. /watchwallet alerts on moves; it doesn't profile.
- **Data:** Public Solana RPC getSignaturesForAddress + getTransaction (free, rate-limited), Jupiter price/metadata (free). Full PnL across thousands of trades is heavy on free RPC, so cap history (e.g. last 300 transactions) and label it "recent activity".
- **Effort:** Deep (2 days) for the profiler + card; Quick add-on for the Wrapped styling.

#### T1-D. Safety Lab "Deep Report" web page (extends the built Safety Lab)
- **Plain English:** Once Mike approves hosting the Safety Lab, add one long report page per coin that stacks every Phase 1–7 check plus the new ones below (X account, early buyers, paid vs organic, creator fees), each with a "checked / noted / needs a look / couldn't be read" label and a share link.
- **Who is building it:** Ocellus report layout with "could not be read" states (https://x.com/ocellusapp/status/2103439723003834812); CrawlHive Contract X-Ray panel (https://github.com/h100envy/crawl-hive).
- **Why not a duplicate:** It is the planned home for the new checks, not a new scanner. Listed so the Phase 8 pieces are designed to plug into it.
- **Effort:** Medium after hosting is approved (depends on Mike's 👍 for hosting).

### Tier 2: Killer Telegram bot & community utilities

#### T2-A. /socials <CA>: Project X-Account & Website Check
- **Plain English:** Shows the coin's linked X account: when it was created compared with when the coin launched, followers/following, how many posts it has made, and whether the account existed long before the coin. Also shows the website domain and, where possible, its certificate age. Plain summary first ("This X account was made 2 days before the coin launched").
- **Who is building it:** Ocellus (account age vs token launch, lifetime activity), Oculyx/Montra (followers, age, handle changes), @sons_family (domain age + X checks), TweetScout/Sorsa (account quality; handle history via Sorsa https://api.sorsa.io/playground/username-history-check).
- **Why not a duplicate:** No current tool looks at socials. /scan lists social links from DexScreener but doesn't evaluate them. /twins checks copycat tokens, not accounts.
- **Data:** DexScreener/Jupiter token metadata for the linked X handle (free), X API user lookup (created_at, followers, post count; available through our X connector), crt.sh for domain first-seen date (free, flaky). Handle-change history needs a third party (Sorsa), so leave it out of v1.
- **Effort:** Medium (about 1 day).

#### T2-B. /early <CA>: Early Buyers: Who Stayed, Who Left
- **Plain English:** Looks at the first ~50–70 buyers of a coin and shows how many still hold, how many hold 0%, how long they held before selling, and whether several were funded from the same exchange withdrawal window. "31 of the first 50 buyers already sold" is the kind of line beginners understand.
- **Who is building it:** Axiom Early Buyers tab, explained by @Principia_X (https://x.com/Principia_X/status/2118790544516104377); bopzop early buyers (https://x.com/bopzopapp/status/2130191993972388320).
- **Why not a duplicate:** /bundle looks only at the launch slot + 2 blocks (bundled supply). /fresh looks at whether top holders are new wallets. /early follows the first buyers over time: hold duration and exits.
- **Data:** Public RPC (launch transactions, current balances), RugCheck holders; our collector's early_buys table (28,599 rows) for recent coins. Public RPC limits mean partial results on busy coins, so report "checked N of M".
- **Effort:** Deep (1–2 days).

#### T2-C. /hype <CA>: Paid Promotion vs Organic Demand
- **Plain English:** Tells members whether attention looks paid: DexScreener paid profile, boosts bought (amount), and Jupiter's organic score (low/medium/high), plus buy/sell counts. "Trending because people bought boosts" vs "organic buyers".
- **Who is building it:** DexScreener boosts are a known promotion signal ("DEX PAID + 10 BOOSTS" posts are common, e.g. https://x.com/Puddgy_sol/status/2119361634837877004). GLITCH scanner lists "DexScreener promotion" among its checks (https://github.com/gl1tchbased-pixel/gl1tch-coin). Jupiter publishes organicScore.
- **Why not a duplicate:** Boost feeds are used internally for discovery (controls.py, feeds.py, redflags.py) but no member command shows them. Nothing shows organic score.
- **Data:** DexScreener orders/v1 and boosts (free, tested), Jupiter tokens v2 organicScore (free, tested), DexScreener txns (free). Collector trades_sum organic_share for coins we track.
- **Effort:** Quick (3–5 hours).

#### T2-D. /tx <signature>: "What happened in this transaction?"
- **Plain English:** Paste a Solana transaction signature or Solscan link. The bot explains in plain words what moved: swaps, transfers, new token approvals/delegates, authority changes, account closures, and whether it failed and why.
- **Who is building it:** @solsafebot explains program logs in plain English (https://x.com/bit2swaz/status/2056805086878482855); tx-explainer (https://abdeldjalilchougui.biz/blog/tx-explainer); solfail decodes failures (GitHub adityajha2005/solfail).
- **Why not a duplicate:** No current tool reads a transaction. /poison and /wallet read wallet history for specific patterns only.
- **Data:** Public RPC getTransaction with jsonParsed encoding (free).
- **Effort:** Medium (about 1 day). Beginners use it after a scare, which builds trust.

#### T2-E. /fees <CA>: Creator Fees Check (pump.fun)
- **Plain English:** For pump.fun coins, shows who receives the creator fees, whether fees were redirected (e.g. to a community wallet in a CTO), and recent fee claims, where readable.
- **Who is building it:** FeeScan (https://feescan.xyz/), claimscan (https://github.com/LW-ARTS/claimscan), @feesleft "Did they claim?" (https://x.com/feesleft/status/2133702652772958335). Debate on creators farming fees: https://x.com/duckydevs/status/2009705113384845708
- **Why not a duplicate:** /dev shows the creator's past coins; nothing shows fee recipient or claims.
- **Data:** Public RPC on pump.fun creator-vault accounts (free). Needs a short feasibility test first.
- **Effort:** Medium.

#### T2-F. /sandwich <wallet or signature>: Sandwich / Slippage Loss Check
- **Plain English:** Checks whether a wallet's recent swaps were sandwiched and estimates what it lost; explains that a high slippage setting is roughly the most a sandwich can take.
- **Who is building it:** bundlescan explainer (https://x.com/h100envy/status/2120209170766897296), solana-jito-mev-detector (https://github.com/Tao-2022/solana-jito-mev-detector).
- **Why not a duplicate:** Nothing in Phases 1–7 covers trade execution costs.
- **Data:** Public RPC (free) but slot-level reads are heavy; best limited to one signature or the last ~20 swaps.
- **Effort:** Deep (2 days). Lower priority because of RPC load.

#### T2-G. Market Safety Board: /pegs, /funding, /unlocks
- **Plain English:** For intermediate members: stablecoin peg status (/pegs), perp funding and open interest on the biggest Hyperliquid markets (/funding), and upcoming unlocks for larger tokens (/unlocks).
- **Who is building it:** DefiLlama stablecoins and unlocks, Hyperliquid dashboards like Hyperdash (https://hyperdash.info), listed in @zettelkastten's 30 free tools.
- **Why not a duplicate:** All current tools are token/wallet safety. The Hyperliquid Whale Board (suggested Dec 18) is separate; /funding is market-wide funding, not whale positions.
- **Data:** DefiLlama stablecoins (free, tested), Hyperliquid info (free, tested). **Unlocks: DefiLlama's API returned 402 (Pro, $300/month)**, so /unlocks needs a paid plan or manual curation. Don't promise it on free data.
- **Effort:** Quick for /pegs and /funding (half a day together).

### Tier 3: Growth / viral / shareable tools

#### T3-A. Safety Track Record card (weekly)
- **Plain English:** A branded card: "This week Costco Cat checked N coins. X were flagged high risk; Y of those lost most of their liquidity within 24h." Built from T1-A data. Mike approves before any post.
- **Why not a duplicate:** /launchcheck summarises today's launches; this reports our own accuracy.
- **Effort:** Quick once T1-A exists.

#### T3-B. Wallet Wrapped cards
- **Plain English:** Shareable year-in-review card for a public wallet (from T1-C). Seasonal and very shareable in late December.
- **Effort:** Quick once T1-C exists.

#### T3-C. Community Weekly Report card
- **Plain English:** A card showing what the group checked this week: most-scanned coins, how many came back high risk, top caller receipts, quiz winners. Uses group logs and existing caller data.
- **Why not a duplicate:** Caller receipt cards are per caller; this is a community summary. Overlaps with existing recaps, so keep it tool-focused.
- **Effort:** Quick to Medium.

#### T3-D. Early Buyers card
- **Plain English:** Picture version of T2-B: 50 dots, green = still holding, grey = sold. Very screenshot-friendly.
- **Effort:** Quick once T2-B exists.

#### T3-E. "Is this hype paid?" card
- **Plain English:** Picture version of T2-C with paid boosts vs organic score.
- **Effort:** Quick once T2-C exists.

### Considered and not recommended now
- **Serial-rugger blacklist as a verdict:** our own repeat-rugger study (Dec 13–14) found flagging by earlier rugs had precision 14.5% vs a 15.9% base rate. Keep it as evidence for Red Flags, not a member-facing score.
- **Copy trading / sniper bots / trading terminals:** need wallets or keys, and conflict with the safety-first, read-only approach.
- **Token unlock tracker on free data:** DefiLlama unlock API is paid (402).
- **Transaction simulation before signing:** needs wallet connection or an extension; the browser extension is already queued (menu #9).
- **Wallet PnL via Vybe / Birdeye / Helius:** need keys or are out of quota.

## 4. Top 5 recommended Phase 8 build order (impact per effort)

| Order | Build | Tier | Effort | Why this order |
|---|---|---|---|---|
| 1 | **/hype Paid vs Organic** (+ card) | T2-C / T3-E | Quick (3–5 h) | Free data tested tonight, brand-new signal for members, instant shareable card. |
| 2 | **/socials X-Account & Website Check** | T2-A | Medium (1 day) | Fills the off-chain gap; uses X lookup we already have. |
| 3 | **Safety Track Record** (+ weekly card) | T1-A / T3-A | Deep (2–3 days) | Biggest trust/moat build; start logging verdicts on day 1 so data builds while the rest is made. |
| 4 | **Impersonation Watch** for fake Costco Cat sites | T1-B | Medium (1 day) | Protects the $CCAT name and members; private review only. |
| 5 | **/early Early Buyers: Who Stayed, Who Left** (+ dot card) | T2-B / T3-D | Deep (1–2 days) | Popular check among traders (Axiom tab), easy for beginners to read. |

Next in line: Wallet Story + Wrapped cards (T1-C/T3-B, seasonal), /tx explainer (T2-D), /pegs + /funding (T2-G), /fees (T2-E), /sandwich (T2-F).
Also still waiting on Mike from earlier phases: hosting Safety Lab + Escape Room, the Mini App, and the browser extension.

## 5. Rules to keep for Phase 8
- Free public APIs only (Helius/Birdeye out of quota; DefiLlama unlocks paid).
- Read-only; public addresses only; never ask for keys or wallet connect.
- Plain words first, technical details below; no banned words in member-facing text.
- Any live bot change, post, or site publish needs Mike's 👍. Every finished code bundle goes to Kepler #2 for review.
- Back up each release zip for the Omen.

## 6. Caveats
- X engagement numbers are as shown at read time on Dec 19, 2026.
- crt.sh was flaky (502 on some queries) and slow; Impersonation Watch must retry and cache.
- Public RPC rate limits affect /early, Wallet Story and /sandwich; all should report partial coverage honestly ("checked N of M").
- crawlhive.xyz did not respond to a direct fetch tonight; its features are cited from its GitHub README, which loaded fine.
