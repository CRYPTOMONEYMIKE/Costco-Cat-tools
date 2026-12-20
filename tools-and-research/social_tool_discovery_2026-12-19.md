# Costco Cat: Social Tool Discovery (X, GitHub, Reddit, security blogs) and Phase 11 Blueprint

Prepared Saturday, Dec 19, 2026, about 10:40 PM PT (UTC-7). This is research plus a build plan. Nothing was built, posted, deployed, emailed or sent.
Engagement numbers (L = likes, B = bookmarks) are what X showed when read tonight. Every link below was returned by a search or opened tonight. None were made up.

## 0. Duplicate guard: what already exists (so none of it is recommended again)

Read first: `/workspace/costco_cat_tools/BUILD_TRACKER.md`, `/workspace/costco_cat_tools/deep_research_next_tools_2026-12-19.md`, and the live command list in `/workspace/telegram/config.json` (read only).

| Phase | Already built or in flight |
|---|---|
| Pre-existing | /check, /score, /ascore, /caller, /paper, Whale Watch, Red Flags, Safety Quiz |
| 1–3 | /dev, /twins, Token-2022 traps, /link (493k blocklist + GoPlus + brand lookalikes), /wallet, /bundle, Watch Bot |
| 4–5 | Safety Lab web hub, Escape Room + Certificate, /scan, /watchwallet |
| 6 | Multi-chain /scan, PNG scan cards, /caller receipts, /wallet v2 exposure radar |
| 7A–7C | /fund, /map, /poison (address poisoning), dev-sell alerts, /launchcheck, /exit, /fresh |
| 8A–8D | /hype, /socials, Safety Track Record, Impersonation Watch, /early, /walletstory, /tx (landed signatures), /pegs, /funding, /fees (gas), /sandwich, Weekly Report, /report Deep Report |
| 9A | /tx plain-English explainer, /wrapped 2026 card, Telegram Mini App wrapper (patched after Kepler #2 review) |
| 9B (building now) | Market Safety Board (/pegs, /funding, /fees <CA> creator fees) |
| 10A/10B (Kepler #2) | /evm <0xAddress> cross-chain honeypot/tax scanner; Weekly "Scams Blocked & Safety Recap" |
| Extension | Read-only Chrome/Firefox v1.0.2 store kit (domain/path phishing + lookalike checks) |
| Lessons (Kepler #2) | Lesson 41 drainers & approvals/revoke, Lesson 42 fake airdrops, address poisoning, dusting |

Also noted: /wallet and /wrapped already count spam/dust tokens whose names contain links or "claim/airdrop" words, and /wallet lists active delegates. So "spam token with a link" is partly covered already.

## 1. What was searched

- **X (public read API, 6 rounds, 36 searches, posts from Jun–Dec 2026):** address poisoning / clipboard hijack, drainers on Solana/Phantom, fake admin / fake support on Telegram, pump.fun red-flag tools, compressed/spam NFTs, open-source scanners, revoke/approvals, airdrop/claim drainers, EIP-7702 sweepers, search-ad phishing, dust/spam tokens, Telegram safety bots, QR / blind signing, "wish there was a tool", creator fees, drain tracing, wash trading / bundles, LP locks, unicode lookalikes, fake wallet apps, dev sells, clone groups, pre-sign decoding, recovery scams, "is this legit" admin, serial deployers, EVM approvals, wrong-address sends, pasted transactions, drainer kits, shorteners, close authority.
- **GitHub (repository search API, 12 queries):** solana drainer detector, wallet drainer detection, crypto phishing extension, solana token scanner telegram, address poisoning, eip-7702 checker, telegram antispam crypto, solana wallet hygiene, honeypot detector, solana nft spam, telegram admin impersonation, plus web searches for transaction decoders and fund tracers.
- **Reddit:** Reddit's own search endpoint returned **HTTP 403** to the box, so Reddit was covered through web search (`site:reddit.com` and "reddit ..." queries). Threads found that way are cited below.
- **Security blogs / docs:** Phantom and Solflare help pages on spam NFTs, PhishDestroy, Targa and Chainfuel fake-admin guides, Solana Pulse tool guide, urlscan research.

### Free data sources tested tonight (Dec 19, ~10:30 PM PT)
| Source | Test | Result |
|---|---|---|
| Solana public RPC `simulateTransaction` | sent a bad payload | Endpoint answered (`failed to deserialize transaction`), so it accepts base64 transactions. Unsigned simulation with `sigVerify:false` still needs a real sample transaction during the build. |
| GoPlus `/api/v2/token_approval_security/1` | EVM address | `ok`, returned approved spenders (free, no key) |
| GoPlus `/api/v1/address_security/{addr}` | EVM address | `ok`, malicious-address flags (free) |
| Public EVM RPC `eth_getCode` (publicnode ETH + Base) | EOA and contract | Works. An EIP-7702 delegated wallet shows code starting `0xef0100`. |
| PhishDestroy `https://api.destroy.tools/v1/check?domain=` | 5 domains | Works with no key. **But `pumps.fan` returned "Not found in any blocklist"**, so blocklists alone miss fresh lookalikes. |
| honeypot.is | WETH | 404 "Token not found" for that address. Left to Kepler #2's /evm work. |

Local note: `solders`, `base58` and `nacl` are not installed. The bot already has a pure-Python `b58decode` in `safety_tools.py`, so an unsigned-transaction decoder can be written with the standard library only.

## 2. Live finding while checking duplicates

I ran the live `/link` checker (read only) on the fake pump.fun domain from a drain report:
- `/link https://pumps.fan` → 🟡 "No phishing or lookalike tricks found." Local 493k list: not listed. GoPlus: not listed.
- `/link pumpp.fun` → 🟡 "No phishing or lookalike tricks found."
- `/link pumpfun-claim.com` → 🚩 DANGER (caught by bait word "claim" + blocklists).
- `/link phantom-wallet-verify.com` → 🚩 DANGER (caught by the Phantom brand key).

Root cause: `BRAND_KEYS` in `safety_tools.py` has no "pump" entry, and the similarity check against `pump.fun` does not catch an added letter plus a changed ending (`pumps.fan`). This is the #2 candidate below.

## 3. Ranked new tool candidates (10)

Ranking weighs community demand seen on socials, anti-scam impact, shareability, and whether it runs on free public or local data.

### #1 Before-You-Sign Decoder: `/presign <base64 or base58 unsigned Solana transaction>`
- **Problem people talk about:** People want to know what a transaction will do *before* they sign it. Products built around this in 2026: GUARD "Know Before You Swap" (Aug 8, L64) https://x.com/NIMSON027/status/2086015470440722756 · SigRead "Understand Before You Sign" (Nov 11, L36) https://x.com/Sign_read/status/2120466599144771623 · Solana Pulse lists `check_tx` ("reads an unsigned transaction and tells you what it would do") as its "before you sign" step, and notes drainers work by getting you to sign: https://dev.to/timothymycompc/which-solana-safety-check-to-run-and-when-before-you-buy-send-or-sign-and-after-a-drain-8ek · Open-source pre-sign guard: https://github.com/mstevens843/solana-tx-guard · Decoder library: https://github.com/Sugusdaddy/solana-tx-decoder · Signature-phishing explainer (Jun 6, L36) https://x.com/wirexapp/status/2063199397391782049
- **Feature:** Member pastes the unsigned transaction a site or "support" asked them to sign (copied from a wallet's raw view or a shared payload). The bot decodes it locally and replies in plain English: what leaves the wallet, which programs run, and red flags: SPL/Token-2022 `Approve`/`ApproveChecked`, `SetAuthority` (account owner, close authority), `Assign`/`AssignWithSeed` (account takeover), System transfer of most of the SOL, durable nonce tricks, unknown programs. Optional second step: simulate with `sigVerify:false` on public RPC to show the balance changes it would cause. Never signs, never needs a key. Messages in DM are preferred, with a reminder that a real transaction payload is not a secret but a seed phrase is (reuse the Phase 9A seed/key detector).
- **Why not a duplicate:** `/tx` only explains transactions that already landed (by signature). Nothing reads a transaction *before* signing.
- **Free data:** Local decoding (stdlib + existing `b58decode`), public Solana RPC `simulateTransaction`, public RPC `getAccountInfo` to label accounts.
- **Effort:** Medium to deep (1–1.5 days) including legacy + v0 transactions and address lookup tables.

### #2 Lookalike hardening for /link + extension: catch `pumps.fan`-style fakes (search-ad drainers)
- **Problem people talk about:** "I searched 'pump fun' on Bing, clicked the top ad… The fake site: pumps[.]fan" (Nov 17, L61 / B25) https://x.com/TrynaOutTheHood/status/2122604587282514296 · Hyperliquid user lost about $550K through a Google search ad for a fake site (Aug 23) https://x.com/VettedLabs/status/2091524932060737617 · Lookalike sites drained $600K+ from a Solana neobank's users (Nov 2) https://x.com/VeraBuild/status/2117165149949681958
- **Feature:** Not a new command. Upgrade `/link` (and the extension's checker) with: (a) add pump.fun / pump to brand keys, plus Hyperliquid, Phantom download pages, Solflare, Backpack, major exchanges; (b) skeleton/confusable matching (UTS #39 style) on the registrable name; (c) "brand + plural/extra letter + different TLD" rule (`pumps.fan`, `pumpp.fun`); (d) newly registered domain (RDAP age < 30 days) raises yellow to "needs a look" instead of a clean yellow; (e) optional second blocklist: PhishDestroy free API. Keep the rule that "not listed" is never shown as safe.
- **Why not a duplicate:** It fixes a confirmed hole in an existing tool rather than adding a new one.
- **Free data:** Local rules, RDAP (already used by /socials), PhishDestroy free API (tested).
- **Effort:** Quick to medium (3–6 h) plus regression tests for the reported fakes.

### #3 Drain Trace: `/drain <public wallet or Solscan link>` ("Where did my SOL go?")
- **Problem people talk about:** "I got drained on my solflare wallet" (r/solana, Dec 15, 2026) http://ssl.reddit.com/r/solana/comments/1ylijp7/i_got_drained_on_my_solflare_wallet/ · "Just got my @phantom wallet drained from a scam link" (Sep 21) https://x.com/RA1NE99/status/2102142888243056679 · "My Solana just got drained… Do NOT message anyone for asset recovery" (Dec 9) https://x.com/dominic_berk/status/2130686421568561353 · Recovery scammers target past victims: https://x.com/USA_Stinger/status/2099546549651222828 and https://x.com/temple62182/status/2129686291092824396 · Drain-trace tools people share: https://traceme.dev/ · https://github.com/hrekokovgmmek-lab/solana-fund-tracer · https://github.com/FiXUnique/endpoint · A "Solana Wallet Drain Checker" page: https://drain-check-1021990235790.us-central1.run.app/
- **Feature:** Read-only. Lists the outgoing transfers that emptied the wallet (time in PT, amount, destination), follows each destination 1–2 hops, labels destinations that are programs/pools, and says honestly how far it traced. Always ends with: funds can't be reversed, anyone offering recovery for a fee is almost always a second scam, and how to save Solscan evidence for a police/report. Optional shareable "Drain Report" text (no PNG needed for v1).
- **Why not a duplicate:** `/wallet` shows current holdings and risks; `/tx` explains one transaction; `/poison` finds lookalike dust. None reconstruct a drain.
- **Free data:** Public Solana RPC `getSignaturesForAddress` + `getTransaction` (cap hops and transactions, report partial coverage on 429).
- **Effort:** Medium (1 day).

### #4 Fake Admin / DM Scam Checker: `/admincheck <pasted name, @username or DM text>` + automatic group guard
- **Problem people talk about:** Fake support on Telegram/X (Nov 10, L90) https://x.com/CryptoPatel/status/2120237558391361560 · "Fake admin scams are some of the most common attacks on Telegram and Discord crypto groups" (Nov 28) https://x.com/panther_bl65863/status/2126608873356173817 · ZachXBT linked fake hardware-wallet/exchange support to $5M+ (Aug 10, L72) https://x.com/CryptoPatel/status/2086852575530283051 · Unicode tricks to look identical to real admins: https://www.reddit.com/r/Scams/comments/1seezvs/psa_telegram_admin_impersonation_scams_are_using/ and https://www.reddit.com/r/OSINT/comments/1sedtje/techniques_for_detecting_telegram_admin · Guides: https://targa.dev/guides/fake-admin-scam · https://www.chainfuel.com/blog/how-to-stop-fake-admin-scams-telegram-crypto-group · Open source: https://github.com/ZenchainSoftware/telegram-bot-monitor · https://github.com/toastmanAu/ckb-antiscam · https://github.com/targaxyz/targa-lookalike-js · https://github.com/Allakulyyev/SilentGuard · DM text scoring idea: Bansun "Paste a DM, email or link… scores it from 0 to 100" https://x.com/bansun_ai/status/2108556802241577061
- **Feature:** (a) DM command: paste a display name, @username or the DM you got. The bot compares it with the real Costco Cat admins (cached `getChatAdministrators`), normalizes Unicode confusables and invisible characters, and scores DM text for red flags (asks for seed phrase, "verify wallet", "support portal", urgency, links, recovery offers). (b) Group guard: when someone joins or posts with a display name that imitates an admin but has a different user ID, flag it to admins privately (review only at first, no auto-ban until Mike approves).
- **Why not a duplicate:** Impersonation Watch watches fake *websites* for the Costco Cat brand. Nothing checks fake *people* or DM text.
- **Free data:** Telegram Bot API (already in use), local Unicode tables, local keyword rules.
- **Effort:** Medium (1 day).

### #5 Before-You-Send Address Check: `/sendcheck <address>`
- **Problem people talk about:** Address poisoning losses: "Someone just lost $2M by copying an address from their own transaction history" (Aug 23, L86) https://x.com/wyckoffweb/status/2091573559684452840 · r/CryptoCurrency: $50,059 lost Oct 28 https://www.reddit.com/r/CryptoCurrency/comments/1xij9z6/someone_lost_50059_to_address_poisoning_on_oct_28/ · Clipboard hijackers swap pasted addresses: https://nexflowscan.com/guides/clipboard-hijacker-malware/ · Kenning clipboard checker (★56): https://github.com/getkenning/kenning · SOL sent to a mint/token account gets stuck: https://solana.stackexchange.com/questions/9545/how-to-recover-sol-sent-to-a-token-mint-address-that-i-created · https://x.com/Soltools_site/status/2068959453563539723 · Solana Pulse `send_check`: "Money sent to the wrong kind of address can be stuck for good" (link in #1).
- **Feature:** Before sending, paste the destination. The bot says what the address is: normal wallet, token account (and whose), token mint, program/pool/PDA, off-curve address, or a known exchange deposit if labeled locally. It shows wallet age and activity, and flags if it is brand new or has only sent dust/poisoning transfers. Optional `/sendcheck <address> vs <address you trust>` compares first/last characters and highlights the differing characters (poisoning / clipper check).
- **Why not a duplicate:** `/poison <wallet>` scans *your own* history for planted lookalikes. This checks the *destination* and whether it can receive funds.
- **Free data:** Public Solana RPC `getAccountInfo`, `getSignaturesForAddress`; local label lists.
- **Effort:** Quick to medium (4–8 h).

### #6 EIP-7702 Sweeper Check (EVM wallets): `/sweeper <0x address>`
- **Problem people talk about:** "I just cancelled an EIP-7702 delegation in Rabby. My address was running a sweeper." (Sep 18) https://x.com/Smartecio/status/2101021289280610356 · Warning about 7702 sweeper bots across chains (Nov 11) https://x.com/agunverse/status/2120504158499504238 · BuidlGuidl recovery skill (Aug 15, L335 / B394) https://x.com/buidlguidl/status/2088641869119111470 · QuillAudits on the $1.5M 7702 delegation phishing wave: https://www.quillaudits.com/blog/web3-security/eip-7702-delegation-phishing-inside-the-1-5m-drainer-wave · Open-source checkers: https://github.com/cantstop113/sweepcheck · https://github.com/ottonielmorais2008-rgb/eip7702-delegation-checker
- **Feature:** Read-only. For ETH, Base, BSC, Arbitrum: is this wallet delegated (code starts `0xef0100`)? If yes, show the delegate contract, whether it is verified/known on GoPlus address security, and plain advice. Reports partial results per chain honestly.
- **Why not a duplicate:** Kepler #2's `/evm` checks *tokens* (honeypot/tax). This checks an *EVM wallet's* delegation state.
- **Free data:** Public EVM RPC `eth_getCode` (tested), GoPlus address security (tested).
- **Effort:** Quick (3–5 h).

### #7 EVM Approval Viewer: `/approvals <0x wallet>`
- **Problem people talk about:** "OLD ONCHAIN USERS, REVOKE YOUR TOKEN APPROVALS" (Dec 13, L47 / B12) https://x.com/xyzvikram102030/status/2131926326877516104 · Unlimited approvals drain wallets (Nov 6) https://x.com/Crypto_A_A/status/2118753095412851043 · "even vitalik.eth has 2,234 open approvals" (Nov 22) https://x.com/dealerdefi/status/2124583215687954907 · Revoke tool lists (L40 / B46) https://x.com/WY_mask/status/2091291574235693233
- **Feature:** Lists open ERC-20 / NFT approvals for a public EVM wallet on ETH/Base/BSC/Arbitrum, marks unlimited and risky spenders, and points to revoke.cash to revoke yourself (the bot never connects a wallet).
- **Why not a duplicate:** `/wallet` shows Solana delegates only.
- **Free data:** GoPlus `token_approval_security` (tested, free).
- **Effort:** Quick (3–5 h). Pairs naturally with #6 as one "EVM Wallet Safety" reply.

### #8 Spam NFT Link Check: upgrade `/wallet` / `/wrapped`
- **Problem people talk about:** Phantom: links in NFT descriptions are often drainer lures: https://help.phantom.com/articles/what-if-i-see-a-link-in-an-nfts-description-9799322825107 · Solflare airdrop scam guidance: https://help.solflare.com/en/articles/9267784-avoiding-scams-with-airdropped-nfts-and-tokens-in-solflare · Spam NFT explainer: https://soltidy.com/blog/what-to-do-with-spam-nfts-on-solana · Open-source spam NFT tools: https://github.com/Mankeylol/The_Burn_List · https://github.com/0xJosee/wallet-toolkit
- **Feature:** In the wallet check, list NFTs (supply 1, 0 decimals) whose name/URI contains a link or claim words, show the link defanged, and run it through `/link`. Say "hide it, don't open it".
- **Why not a duplicate:** Current spam detection looks at token names only, not NFT metadata links.
- **Free data:** Public Solana RPC + metadata URIs (fetch with the existing SSRF guard from /socials).
- **Effort:** Quick to medium (4–6 h). Lower demand signal on X tonight (few direct posts).

### #9 Scam Message Checker: `/scamcheck <pasted message>`
- **Problem people talk about:** Bansun scam check for pasted DMs/emails/links (Oct 9) https://x.com/bansun_ai/status/2108556802241577061 · Fake Google Form airdrop scam education (Oct 12) https://x.com/mcmacky5/status/2109545597300584630 · Fake recruiter "take-home assignment" repos that drain wallets (Aug 18, B15) https://x.com/0xfabs/status/2089783382909587732
- **Feature:** Paste a DM, email or post. Local rules score it 0–100 and list red flags: seed phrase request, "validate/verify wallet", recovery offer, guaranteed returns, urgency, links (each link run through `/link`), wallet addresses, requests to install software or run commands. Can merge into #4 as its text-scoring half.
- **Free data:** Local rules + `/link`.
- **Effort:** Quick (3–4 h).

### #10 Community Scam Link Board (private review feed)
- **Problem people talk about:** Members posting drain stories with the fake domain (e.g. the pumps.fan thread above); clone groups and channels: https://trenchscore.com/blog/crypto-telegram-scams
- **Feature:** Members DM `/reportscam <url>`; the bot runs `/link` (with #2 hardening), stores it in a review queue, and admins approve a weekly "scam links reported by members" list. Never auto-posts.
- **Why not a duplicate:** Adds member reports to the existing link checker; overlaps partly with the Phase 10B weekly recap, so it should feed that recap instead of becoming a separate post.
- **Free data:** Local DB + existing checkers.
- **Effort:** Quick to medium (4–6 h).

### Considered and not recommended
- **Copy trading, sniper bots, PnL leaderboards:** need keys or paid APIs, and they are trading tools rather than safety tools.
- **Token unlocks:** DefiLlama unlocks API is paid (found in the earlier research).
- **Burning/closing spam NFTs or reclaiming rent for users:** needs wallet signing. Keep read-only advice only.
- **Serial-rugger verdicts:** earlier study showed low precision (see previous research doc).
- **More blocklists alone:** PhishDestroy missed `pumps.fan`, so rules (#2) matter more than another list.

## 4. Immediate Next Build Plan (Phase 11)

Top 3 to start now: **#2 Lookalike hardening** (confirmed live hole, fast), **#1 Before-You-Sign Decoder** (biggest new safety gap), **#3 Drain Trace** (people asking right after losing funds). #4 Fake Admin checker is next in line.

Zero-overlap split:

| Owner | Builds | Does not touch |
|---|---|---|
| **Kepler #1** (live bot / web / extension) | **#2** patch `safety_tools.py` `/link` + extension checker (`browser_extension/lib/checker.js`) with pump/Hyperliquid brand keys, confusable skeleton matching, plural/extra-letter + TLD rule, RDAP new-domain "needs a look", regression tests for `pumps.fan`, `pumpp.fun`, `pumpfun-claim.com`. Then **wire** #1 `/presign` and #3 `/drain` into `bot.py`, `features.py` (Contract Scans topic + DM), `watch_bot.py`, `config.json` help, once Kepler #2's modules pass review. Also the live wiring for #5 `/sendcheck` later. | Kepler #2's standalone module files |
| **Kepler #2** (standalone Python module + unit tests) | **#1** `phase11_presign.py`: stdlib decoder for legacy + v0 unsigned transactions, plain-English risk rules (reuse Phase 9A drainer rules for Approve / SetAuthority / Assign), optional `simulateTransaction` with `sigVerify:false`, seed/key paste guard, tests with fixture transactions. **#3** `phase11_drain.py`: outgoing-transfer finder, 1–2 hop trace, recovery-scam warning, partial-coverage reporting, tests with mocked RPC. Later **#4** `phase11_admincheck.py` (Unicode confusable matching + DM text scoring + tests). | `/workspace/telegram/` live files, extension files |

Order:
1. #2 first (Kepler #1, a few hours), because real drain reports used exactly this kind of domain and the live checker currently says "no lookalike tricks found".
2. #1 and #3 modules in parallel by Kepler #2, then Kepler #1 wires them, full regression suite, restart, bundle, send to Kepler #2 for review (standing rule: every finished code build goes to Kepler #2).
3. Next wave: #4 Fake Admin / DM checker, #5 /sendcheck, #6 + #7 EVM wallet safety (/sweeper + /approvals), #8 spam NFT links, #9, #10.

Rules for every Phase 11 tool: free public or local data only; read-only and non-custodial; never ask for or accept seed phrases or private keys; plain 13-year-old English first with technical details below, in Mike's natural voice; "couldn't read" is never shown as safe; official $CCAT CA protected; PT timestamps; backup zip for the Omen.

## 5. Caveats
- Reddit search on reddit.com returned 403 from the box; Reddit threads are cited from web-search results.
- Some X results were image-only posts (text shown as a link), so their content could not be read.
- Unsigned-transaction simulation was not run on a real sample tonight; only endpoint reachability was checked.
- `/workspace/telegram/` was only read, never modified.
