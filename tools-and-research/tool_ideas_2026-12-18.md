# Costco Cat ($CCAT) community tools: research & shortlist
Prepared Friday, Dec 18, 2026, about 8:10 PM PT (UTC-7). Research only. Nothing was posted to Telegram, X or Wix.

Brief: Mike wants the Costco Cat community to get as many helpful tools as possible. He asked us to scrape X and other socials for tools people like, and to research the best tools we can build. He later added: "You can get ambitious because we have lots of usage and time." So this list has quick wins plus 3 ambitious standout builds.

---

## 1. What the Costco Cat bot already has (so we don't build duplicates)

Checked `/workspace/telegram/` (bot.py, features.py, redflags.py, config.json, extras.py, prepump_system/).

| Already live | What it does |
|---|---|
| `/check <CA or $TICKER>` (and pasting a CA in 🔎 Contract Scans) | Red-flag scan using DexScreener + GeckoTerminal + RugCheck. Flags: mint/freeze authority, LP unlocked, linked insider wallets, near-identical holdings (bundle footprint), one big holder, top-10 concentration, dev wallet %, thin liquidity, one-sided trading, liquidity mismatch. Links to Solscan, Bubblemaps, RugCheck. |
| `/paper`, `/leaderboard` | Paper trading with $1,000 play money |
| `/score`, `/ascore` | Queued token scoring (enabled) |
| `/caller` | Caller lookup (public) |
| `/mycoin` | Facts-only sheet. **Currently OFF** until Mike approves. |
| `/points`, `/mylink`, `/myreferrals`, `/watchlog` | Points, referrals, public scan log |
| `/learn`, `/lessons`, `/lesson <n>`, Crypto Class | Lessons |
| Prediction contest (`/predict`...) | Community predictions |
| Whale Watch (9 PM), Red Flags, launch watch, Safety Quiz, news, recaps, copycat-ticker watch (private, Red Flags) | Automated posts and internal monitoring |

**Gaps found in the current `/check` (these are the openings for new tools):**
- **Dev history isn't shown.** RugCheck returns risks such as "Creator history of rugged tokens". The code saves them as notes (`redflags.py` line 277), but `check_text()` in `features.py` never prints the notes to members.
- **No copycat / same-ticker check.** Nothing tells a member "19 other coins use this ticker."
- **No Token-2022 trap check** (transfer fee, transfer hook, permanent delegate, non-transferable, frozen by default). GoPlus returns these for free.
- **No launch bundle / first-buyer breakdown.** It only has the "near-identical holdings" footprint.
- **No wallet tools at all.** No wallet health, approvals/delegates, rent, or spam-token check.
- **No web version.** costcocat.com has no interactive tool page. Its pages are home, blog, nft-collection, portfolio. The blog does have matching explainers to link from new tools (listed in section 5).

---

## 2. Free public APIs: tested live tonight (no keys, no Helius/Birdeye)

| API | Test | Result |
|---|---|---|
| DexScreener `/latest/dex/tokens`, `/search` | CCAT | 200. CCAT returns `pairs: null` (Ember/Meteora bonding curve), so GeckoTerminal stays the fallback, same as the bot already does |
| RugCheck `/v1/tokens/{mint}/report` | CCAT + a new pump.fun mint | 200. Has topHolders (20), creator, **creatorTokens (49 earlier launches by that dev)**, risks, insiderNetworks, LP lockers |
| RugCheck `/v1/stats/new_tokens` | new launches | 200 |
| Jupiter `lite-api.jup.ag/tokens/v2/search` | CCAT, tickers, up to 50 mints at once | 200. Has holderCount, dev, launchpad, audit (mint/freeze disabled, topHoldersPercentage, **devMints, devMigrations**), tags, organicScore. Accepts comma-separated mint lists |
| Jupiter `tokens/v2/recent` | new tokens | 200 |
| Jupiter `tokens/v2/dev/{dev}` | dev's tokens | 200 but returned `[]`. **Not usable**, so use RugCheck creatorTokens + Jupiter devMints instead |
| GoPlus Solana `token_security` | CCAT | 200. Token-2022 fields: transfer_fee, transfer_hook, closable, default_account_state, non_transferable, metadata_mutable, mintable, freezable |
| GoPlus `phishing_site` | jup.ag | 200. Free link/phishing check |
| GeckoTerminal token, pools, info, trending_pools, new_pools, OHLCV | CCAT | 200 |
| CoinGecko simple price | SOL | 200 (SOL $59.35) |
| Solana public RPC `getTokenSupply`, `getSignaturesForAddress`, `getTransaction`, `getTokenAccountsByOwner` (SPL + Token-2022) | various | 200 |
| Solana public RPC `getTokenLargestAccounts` | CCAT | **HTTP 429** twice ("Too many requests for a specific RPC call"). Don't rely on it; use RugCheck topHolders |
| Hyperliquid `POST api.hyperliquid.xyz/info` (metaAndAssetCtxs, clearinghouseState) | BTC perps, top wallet | 200 |
| Hyperliquid leaderboard `stats-data.hyperliquid.xyz/Mainnet/leaderboard` | all | 200, about 40 MB, 48,401 wallets |

**Proof the new checks work:**
- A fresh pump.fun mint's RugCheck report listed **49 earlier tokens from the same creator**, the risk "Creator history of rugged tokens", and Jupiter showed **devMints 10,469 / devMigrations 192** for that dev.
- The mint's oldest transaction (public RPC) showed the **launch buys**: the dev got the 1B supply and one wallet took about 99.8% in that same transaction.
- A real wallet's token accounts (public RPC): **282 SPL accounts, 87 of them empty** (locked rent), plus **202 Token-2022 accounts**, and 0 active delegates.
- Copycats: Jupiter's "CCAT" search returned **20 tokens, and the real Costco Cat was not among them**. DexScreener (30 pairs) and GeckoTerminal (20 pools) searches for "CCAT" also left out the real one. So a copycat checker has to pin our official CA itself (`EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH`) instead of trusting search ranking.

---

## 3. What X and the web are buzzing about (verified links)

**All-in-one "stop opening five tabs" scanners**
- Coworker (free, Dec 16): one report per CA covering risk, bundles/snipers, dev wallet and past launches, early buyers, fresh wallets, and a socials/domain check, plus a Telegram bot that answers any CA in a group. https://x.com/coworker_si/status/2133281032115831228 · https://coworkerapp.fun/
- CrawlHive (open source): mint authority, funding of top wallets, **copycat tickers**, first-block snipers, LP locks, dev history, Telegram bot. https://github.com/h100envy/crawl-hive · https://x.com/zostaff/status/2112217128891789520 (42 likes, 27 bookmarks) · https://x.com/diamai_/status/2110034347835191787
- "Tracking a Solana token used to mean three tabs… one site that puts it on one screen" (Dec 12): https://x.com/ny14co/status/2131846024675356696
- CrawlScan memecoin scanner: https://x.com/0x_Punisher/status/2112311045821747583
- Edgekit, open-source "80+ Solana tools" on a Cloudflare Worker: https://github.com/frz14/edgekit-open

**Bundles, snipers, dev history**
- Bundle checklist clip (Dec 17, 72 bookmarks): switch to the 1-minute chart, check holders, "% bundlers", holders map: https://x.com/adil_xbt/status/2133543098898694202
- @SolanaScann live bundle checks on fresh launches + daily "how many launches were bundled" report: https://x.com/SolanaScann/status/2129916988986167730
- DeFade: bundle checks beyond the launch block: https://x.com/DEFADE_/status/2114076543387566419
- "30 free tools you need in the trenches" (Dec 10, 255 likes, **452 bookmarks**). Top of the list: serial ruggers, hidden wallet clusters, block-0 bundle %, deployer history, dev funding trace: https://x.com/zettelkastten/status/2130965240816779498
- "23 free github repos memecoin traders use" (428 likes, **787 bookmarks**), including open-source Telegram wallet trackers and drainer blocklists: https://x.com/zettelkastten/status/2109016596861575451
- Open-source bundle/rug forensics on GitHub: https://github.com/blixtrade/solana-rug-checker · https://github.com/bobvasic/rughawk · https://github.com/arnold-nft/solana-bundle-forensics-skill · https://github.com/blake-guthrie/GLASS
- Reddit r/solana on spotting bundles (RugCheck, Bubblemaps, TrenchRadar): https://www.reddit.com/r/solana/comments/1lqvr2a/best_method_to_spot_bundles/

**Wallet safety**
- Solyx: scan a wallet, revoke risky permissions, Telegram alerts, 0–100 wallet Health Score: https://x.com/Solyx_sol/status/2119842871972893139
- Origin Scan wallet checker (wallet age, funding source, organic vs farm): https://x.com/Big_Cokes1/status/2132203699778781615
- Reclaiming locked rent from empty token accounts: https://x.com/DhaneeyP/status/2105935349339836695 · https://x.com/cryptoalkash420/status/2127155974859264158
- Free approval/delegate viewers (paste an address, no connect needed): https://soltidy.com/tools/revoke-token-delegations
- Warning that fake "reclaim rent" sites are drainers (domain 2 days old): https://x.com/1Web3Empire/status/2118991525472260237

**Copycats**
- Copycat-ticker warnings are a steady genre on X, e.g. https://x.com/Zack_Eastwood_/status/2131639638939025413
- Copycat detectors found by web search: https://vampalert.com/ · https://gennykit.com/tools/vamp-check/ · https://pumpfun.help/copycat-detector/ (vampalert and gennykit didn't respond to a direct fetch tonight, so I couldn't confirm they're up)

**Whale / Hyperliquid tracking, paper trading, PnL cards**
- Free Hyperliquid whale tracker: https://x.com/sasapadfun/status/2113279725397229889 · liquidation map: https://x.com/Myliquidbot/status/2110798715212660898
- Hyperliquid public info API walkthrough: https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals · https://dev.to/copytop/build-a-hyperliquid-wallet-tracker-from-the-public-info-endpoint-in-typescript-bp9
- Paper trading demand: https://x.com/fahhjekje3/status/2110284076787941669 · https://x.com/0xHumanID/status/2131679631787122850
- PnL cards: https://x.com/LaunchWithShip/status/2115742777241939986 · https://x.com/Checkmy_coin/status/2113696288160317544

---

## 4. Ranked shortlist (best ROI / easiest to ship first)

### Quick wins

**1. Dev Detective: show the dev's track record (upgrade `/check` + new `/dev <CA>`)**
- **For members:** "This coin's creator has launched 49 coins before, and RugCheck says they have a history of rugged tokens." It answers the #1 question in the popular checklists: who made this, and have they rugged before?
- **Where:** Telegram, 🔎 Contract Scans. First add a "Dev history" line to `/check`, then add `/dev <CA>` for the full list of earlier launches with dates and market caps.
- **Sources:** https://x.com/zettelkastten/status/2130965240816779498 · https://x.com/coworker_si/status/2133281032115831228 · https://github.com/h100envy/crawl-hive
- **Effort:** Quick win (about half a day). The first step is simply printing the RugCheck risk notes the code already collects.
- **Free APIs:** Yes. RugCheck report (`creator`, `creatorTokens`, `risks`) + Jupiter search audit (`devMints`, `devMigrations`). Tested tonight.

**2. Copycat Checker: `/twins <CA or $TICKER>` + "Which CCAT is real?" web page**
- **For members:** Type a ticker or paste a CA and see every Solana coin using that ticker or name, oldest first, with holders and liquidity. The official Costco Cat CA is pinned at the top with ✅. This protects Costco Cat itself, since 20 "CCAT" tokens showed up tonight and the real one wasn't in the search results.
- **Where:** Telegram Contract Scans, plus a costcocat.com page (good SEO fit with the existing post "Which CCAT Is Costco Cat? Verify the Contract").
- **Sources:** https://x.com/zostaff/status/2112217128891789520 (CrawlHive "searches for copycat tickers") · https://x.com/Zack_Eastwood_/status/2131639638939025413 · https://www.costcocat.com/post/which-ccat-is-costco-cat-verify-contract
- **Effort:** Quick win.
- **Free APIs:** Yes. Jupiter token search + DexScreener/GeckoTerminal search, with the official CA taken from the bot config.

**3. Token-2022 trap check + link/phishing check (small `/check` upgrade + `/link <url>`)**
- **For members:** Warns about hidden token traps: a transfer fee on every sale, a transfer hook, a permanent delegate that can move your tokens, tokens that can't be transferred, or accounts frozen by default. `/link` checks a website against GoPlus's phishing list before anyone connects a wallet.
- **Where:** Telegram Contract Scans (and Scam Watch for links).
- **Sources:** https://github.com/blixtrade/solana-rug-checker ("Token-2022 traps") · https://x.com/Kallias_X/status/2114129778907234459 (lists GoPlus as a free checker) · https://docs.gopluslabs.io/reference/solanatokensecurityusingget
- **Effort:** Quick win.
- **Free APIs:** Yes. GoPlus Solana token security + GoPlus phishing_site, both tested tonight.

**4. Wallet Health Check: `/wallet <public address>` + web page**
- **For members:** Paste a **public** address (never a seed phrase or private key) and see: SOL balance, how many token accounts are empty and how much SOL rent is locked in them (about 0.002 SOL each), any token approvals/delegates still active, and likely spam or dust tokens. It also gives safe how-to links. Read-only, no wallet connect.
- **Where:** Telegram (Scam Watch or Contract Scans) + costcocat.com.
- **Sources:** https://x.com/Solyx_sol/status/2119842871972893139 · https://x.com/DhaneeyP/status/2105935349339836695 · https://soltidy.com/tools/revoke-token-delegations · https://x.com/Big_Cokes1/status/2132203699778781615
- **Effort:** Quick win to medium (spam-token labeling needs tuning).
- **Free APIs:** Yes. Public RPC `getTokenAccountsByOwner` for SPL + Token-2022, plus Jupiter search for token tags. Tested tonight (282 accounts, 87 empty).
- **Safety note:** Always warn members that "reclaim your rent/SOL" sites can be drainers (see https://x.com/1Web3Empire/status/2118991525472260237). Only ever ask for a public address.

**5. Launch Bundle X-Ray: `/bundle <CA>`**
- **For members:** For newer coins, shows who bought in the very first transaction/blocks, what % of supply they took, and whether those wallets still hold. Tonight's test found a wallet taking about 99.8% of supply in the launch transaction.
- **Where:** Telegram Contract Scans; later a panel in the Safety Lab (below).
- **Sources:** https://x.com/SolanaScann/status/2129916988986167730 · https://x.com/adil_xbt/status/2133543098898694202 · https://x.com/DEFADE_/status/2114076543387566419 · https://github.com/bobvasic/rughawk
- **Effort:** Medium. Works well for young tokens. Old, busy tokens have long histories, and public RPC rate limits mean we should cache results and cap lookups.
- **Free APIs:** Yes, for young tokens. Public RPC `getSignaturesForAddress` + `getTransaction`, plus RugCheck insider networks.

### Ambitious standout builds (reasons to join Costco Cat)

**6. 🐱 Costco Cat Safety Lab: one free web page that checks everything about a coin**
- **For members:** Paste any Solana CA and get one clean report card: red flags (our existing engine), dev history, copycats, launch bundles, Token-2022 traps, holders, liquidity/LP lock, and socials. Each check is explained in plain English a 13-year-old could follow, with links to the matching Costco Cat lesson. There's a shareable result link and a "Try it in Telegram" button. **No wallet connect, ever.** The pitch: "the free safety check that doesn't ask for your wallet."
- **Where:** costcocat.com (new /tools or /safety-lab page, Wix embed or hosted static app), with the same engine powering the Telegram commands.
- **Sources:** https://x.com/coworker_si/status/2133281032115831228 · https://github.com/h100envy/crawl-hive · https://x.com/ny14co/status/2131846024675356696 · https://github.com/frz14/edgekit-open
- **Effort:** Medium to ambitious (a few build days). Items 1–3 and 5 become its panels, so building those first isn't wasted.
- **Free APIs:** Yes. DexScreener, GeckoTerminal, RugCheck, Jupiter, GoPlus, public RPC. Needs caching and per-IP rate limits to stay inside free limits.
- **Growth/SEO:** Targets searches like "solana token checker" / "rug check". Every report links back to the Telegram group.

**7. 📬 Costco Cat Watch Bot: free personal alerts in DM**
- **For members:** In a private chat with the bot: `/watch <CA>` alerts you if liquidity drops sharply, the dev or top wallets sell, or LP gets unlocked. `/watchwallet <public address>` alerts you when a wallet you follow buys or sells. `/unwatch` stops it. Open-source Telegram wallet trackers (like handi-cat) are among the most-bookmarked free tools on X.
- **Where:** Telegram bot DMs (keeps the group topics clean).
- **Sources:** https://x.com/zettelkastten/status/2109016596861575451 (handi-cat, insider-monitor) · https://x.com/coworker_si/status/2133281032115831228 (dev/bundle sell alerts) · https://x.com/zettelkastten/status/2111044972447195635
- **Effort:** Ambitious (polling loop, per-user lists, alert cooldowns, free-RPC limits). Start with price/liquidity alerts from DexScreener/GeckoTerminal, then add dev-sell detection.
- **Free APIs:** Yes, with limits. DexScreener/GeckoTerminal for price and liquidity, RugCheck for holders, public RPC `getSignaturesForAddress` for wallet activity. Poll slowly (e.g. every 2–5 min) and cap watches per user.

**8. 🎓 Scam Escape Room + Safety Certificate (Telegram Mini App / web game)**
- **For members:** A short interactive game for newcomers. You're shown realistic fake scenarios (a fake support DM, a "claim your airdrop" page, a copycat CCAT, a bundled launch, a drainer "connect wallet" popup) and you pick what to do. At the end you get a shareable "Costco Cat Safety Certified" card with the cat branding, which members can post. It teaches safety and doubles as free marketing when people share it.
- **Where:** Telegram Mini App button in the bot + costcocat.com page.
- **Sources:** Existing Costco Cat lessons and blog safety guides (e.g. https://www.costcocat.com/post/what-is-a-wallet-drainer-costco-cat, https://www.costcocat.com/post/how-to-spot-a-fake-airdrop-claim-costco-cat). Related X interest in beginner safety lists: https://x.com/zettelkastten/status/2130965240816779498. I didn't find a standout crypto "scam simulator" trending on X tonight, so this one is our own idea built on proven lesson content.
- **Effort:** Ambitious (game design, scenarios, certificate image generation). Mike's voice/art assets can be reused.
- **Free APIs:** Yes, none needed. It can optionally pull a real Red Flag case (already vetted) as a scenario.

### Also worth doing (next tier)
- **Hyperliquid Whale Board:** daily top-wallet positions and big liquidation levels from Hyperliquid's free public API. Good content for Whale Watch. Sources: https://x.com/sasapadfun/status/2113279725397229889 · https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals
- **Paper-trade PnL cards:** turn `/paper` results into a shareable cat-branded card. Source: https://x.com/LaunchWithShip/status/2115742777241939986
- **Daily "Bundle Report":** how many of today's new Solana launches were bundled (from launch watch + bundle X-ray). Source: https://x.com/SolanaScann/status/2129916988986167730

---

## 5. Suggested build order (paced, ambitious)
1. Dev history line in `/check` + `/dev` (quick)
2. `/twins` copycat checker (quick) → web page "Which CCAT is real?"
3. Token-2022 traps + `/link` (quick)
4. `/wallet` health check (quick to medium)
5. `/bundle` launch X-ray (medium)
6. Safety Lab web page combining 1–5 (ambitious)
7. Watch Bot DMs (ambitious)
8. Scam Escape Room + certificate (ambitious)

Any live change to the bot, Telegram or costcocat.com still needs Mike's 👍 first.

Blog posts to link from the new tools: which-ccat-is-costco-cat-verify-contract, how-to-check-top-holders-solana, how-to-check-liquidity-solana, how-to-check-if-liquidity-is-locked, mint-freeze-authority-check, how-to-revoke-solana-token-approval, how-to-avoid-unlimited-token-approvals, what-is-account-rent-on-solana, what-is-a-wallet-drainer, how-to-check-a-website-before-connecting.

## 6. Caveats
- X search can't filter by likes, so I ranked posts by the like/bookmark counts shown.
- Public RPC `getTokenLargestAccounts` is rate-limited (429). Use RugCheck topHolders for holder lists.
- Jupiter `tokens/v2/dev/{dev}` returned an empty list, so don't use it for dev history.
- Helius and Birdeye are out of quota. None of the tools above needs them.
