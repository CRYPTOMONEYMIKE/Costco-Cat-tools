# costcocat.com: Top 5 Page-1 Target Categories (Dec 17, 2026)

Prepared Thu Dec 17, 2026, ~7:10 PM PT, after Mike approved the big SEO push (t4236u item 2: "lets do a big seo push... win I mean page 1. Bottom page 1 on a great category is better then #1 on a not so good category").
**Research only. No new posts were created or published for this plan.** The only live changes today were the 6 approved internal links (logged in seo_sweeps.md).

## How this was measured (and the limits)
- **Demand:** Google, Bing and DuckDuckGo autocomplete, pulled Dec 17 ~7:05 PM PT. Raw files: `/workspace/wix/seo_push_1217/research/ac1.json`, `ac2.json`. Autocomplete shows that people search a phrase. It does **not** give search volume.
- **SERP check:** the built-in WebSearch tool, which returns the **top ~5 results** per query. Raw files: `/workspace/wix/seo_push_1217/serp_batch1.txt` to `serp_batch3.txt`. So "positions 5–10" below means "the lower half of the results this tool returned, plus what kind of pages hold them". It is not a verified Google ranking.
- **Not measured:** Google rankings directly (google.com/search returns a JavaScript-only page to scripts), Bing rankings (Bing ignored the query words and returned generic Solana pages), DuckDuckGo (HTTP 202 bot challenge), Brave (HTTP 429), Search Console (not connected), and search volumes.
- **Existing coverage:** the 91 live posts in `blog-posts-sitemap.xml`, `seo_targets.md` (Oct 24 keyword research), `seo_audit_2026-12-16.md`, the REORDER v2 queue, and the local draft library in `extra_posts_2026-11-17/`.

## What costcocat.com already covers (topical authority)
The 91 live posts cluster into:
- **Token safety checks:** rug pull signs, mint/freeze authority, update authority, token age, liquidity and locked liquidity, top holders, fake token charts, meme coin chart reading, Solscan token page, block explorer.
- **Wallet and signing safety:** wallet drainer, unexpected prompts, simulation warning, unlimited approvals, revoke approvals, disconnect a site, check a website before connecting, fake wallet download, seed/backup, clipboard scams, address poisoning, fake airdrop claims, fake support, migration scams, giveaway scams.
- **Phantom and token lists:** add token in Phantom, hide spam tokens, hidden vs missing tokens, Phantom NFT not showing, switch to Solana.
- **Transactions and swaps:** swap quote, price impact, slippage, priority fees, transaction fee, failed transaction, confirm transaction, signature, activity list, swap vs transfer, burn vs transfer.
- **Brand and $COST rewards:** what is Costco Cat ($CCAT), contract verification, which CCAT, rewards explainers, transparency report, publicly named dev, EmberCurve.
This is a solid Solana safety base. The gaps are the **"checker" and "what to do after" searches**, where people look for a tool or a fix: rug/scam checkers, bundle checks, dev wallet checks, and a drained wallet.

## Ranking logic
Score = demand evidence (autocomplete) × category size × how weak the current lower results are × how well our existing posts support it. Tool-brand queries where the tool itself owns the top (for example "rugcheck xyz") are treated as long shots. The guides *about* using those tools are the openings.

---

## 1. Solana rug check / scam checker guides ("how to check if a token is safe")
**Why it's high-value and high-intent:** Google autocomplete offers "solana rug checker", "solana rug pull checker", "solana rug scanner", "solana rug detector", "rug checker solana", "rug check solana", "rugcheck solana", "solana scam checker", "solana scam coin checker", "solana scam detector", "meme coin scam checker", "meme coin legit checker" and "pump fun rug checker". These are people about to buy who want to check a token first. It is one of the biggest safety categories in Solana.

**SERP reality check:**
- "solana rug check" (tool intent): rugcheck.xyz ×3, rugsignal, navi, tekscanner, rugguard. The checker tools own this, so it is a long shot for a blog post.
- "how to check if a solana token is safe": catearmy.com, orcacrypto.io, rugcheck.xyz, walletmaster.tools, dexgrade. Positions 4–5 are small blog/tool sites.
- "how to spot a rug pull solana": madeonsol, memecoin.wiki, rich.tools, stratiumsol, rugguard. All small blogs or tool blogs.
- "how to use rugcheck": madeonsol, solbotrank, retardfindercoin, solscanner.org review, rugcheck.xyz.
- "how to read rugcheck report": solscanner.org, beforeitrugs, retardfindercoin, trenchables, a gitbook page.
- "solana scam checker": dexgrade, rugsignal, solfoundry, canarytape, solana-token-creator. All small tools.
- **Why we can compete:** the lower results are thin tool landing pages and small blogs. We already have 10+ live supporting checks (rug pull, mint/freeze, update authority, token age, liquidity, locked liquidity, top holders, Solscan page), so a pillar can link a real cluster. An existing local draft, `how-to-read-a-rugcheck-report-solana-costco-cat`, already targets "rugcheck solana".

**Pillar/cluster posts to publish next:**
1. **Pillar:** "Solana Rug Checker Guide: How to Check a Token Before You Buy: Costco Cat ($CCAT)". A manual checklist that uses free scanners as a starting point and says no checker guarantees safety.
2. "How to Read a RugCheck Report on Solana: Costco Cat ($CCAT)" (existing local draft; refresh and brand-check before publishing).
3. "Solana Scam Checker vs Manual Checks: What Each One Catches: Costco Cat ($CCAT)".
4. "How to Check a Pump.fun Token Before You Buy: Costco Cat ($CCAT)" (targets "pump fun rug checker").
5. "Meme Coin Scam Checker Checklist: 10 Questions Before You Buy: Costco Cat ($CCAT)".

---

## 2. Phantom wallet drained: what to do
**Why it's high-value and high-intent:** Google autocomplete offers "phantom wallet drained", "phantom wallet drained what to do", "phantom wallet got drained", "my phantom wallet got drained", "my solana wallet got drained", "my crypto wallet got drained" and "crypto wallet drained reddit". The searcher has an urgent problem and wants steps right away. Phantom is the main Solana wallet, so this is a big wallet-safety category.

**SERP reality check:**
- "phantom wallet drained reddit": **Reddit threads hold #1, #2, #3 and #5**; Phantom help is #4.
- "phantom wallet drained what to do": FBI IC3, Phantom help, ethereum.org, Phantom "sweeper bots", Phantom "malicious account".
- "phantom wallet scam": Phantom help ×4 plus sol-incinerator blog.
- **Why we can compete:** forum threads on the lower half of page 1 are exactly the weak, unstructured results Mike described. A clear, step-by-step guide (stop signing, move remaining funds to a new wallet, revoke approvals, disconnect sites, check for sweeper bots, report) can beat them. We already have live drain-related posts: wallet drainer, revoke approvals, disconnect a wallet site, unexpected prompts, simulation warning, fake support.
- Caution: recovery-scam warnings must be included, because "wallet recovery" services often target drained users.

**Pillar/cluster posts to publish next:**
1. **Pillar:** "Phantom Wallet Drained? What to Do Next: Costco Cat ($CCAT)" (existing local draft `phantom-wallet-drained-what-to-do-costco-cat`).
2. "Connected Phantom to a Scam Site? Steps to Take Right Away: Costco Cat ($CCAT)".
3. "What Is a Sweeper Bot on Solana? Costco Cat ($CCAT)".
4. "Crypto Recovery Scams Explained: Costco Cat ($CCAT)" (existing local draft).
5. "How to Check Which Apps Your Solana Wallet Is Connected To: Costco Cat ($CCAT)".

---

## 3. Bundled launches and bundle checkers on Solana
**Why it's high-value and high-intent:** Google autocomplete offers "solana bundle checker", "solana bundle check", "bundle checker solana", "bundle checker meme coins", "memecoin bundle checker" and "how to check if a meme coin is bundled". Meme coin buyers use this to spot launches where one group bought much of the supply at the start.

**SERP reality check:**
- "how to check if a meme coin is bundled": botsharper, solbundler, coinvote, blackroomalpha, glassdex. All small tool or blog sites.
- "what is a bundled launch solana": ripr, jumpbit, glassdex, coinufo, gorz. All small sites.
- "solana token bundles sniper check": five small bundle-checker tools.
- **Why we can compete:** every result is a small site, and none is a mega-authority domain. We have no live post on bundles yet, but the local drafts `what-is-a-bundled-launch-on-solana-costco-cat`, `what-is-a-sniper-bot-on-solana-costco-cat` and `what-are-jito-bundles-costco-cat` exist. Our live top holders, token age and rug pull posts support the cluster.

**Pillar/cluster posts to publish next:**
1. **Pillar:** "How to Check if a Meme Coin Is Bundled on Solana: Costco Cat ($CCAT)".
2. "What Is a Bundled Launch on Solana? Costco Cat ($CCAT)" (existing local draft).
3. "Solana Bundle Checker Tools: What They Show and What They Miss: Costco Cat ($CCAT)".
4. "What Is a Sniper Bot on Solana? Costco Cat ($CCAT)" (existing local draft).
5. "Bundled vs Sniped Launches: How to Tell the Difference: Costco Cat ($CCAT)".

---

## 4. Liquidity locked / LP locked meaning and checks
**Why it's high-value and high-intent:** Google autocomplete offers "liquidity locked meaning", "liquidity locked meaning crypto", "liquidity locked meme coin", "liquidity lock checker", "locked liquidity in crypto", "is locked liquidity good", "is liquidity locked on pump fun", "check if liquidity is locked solana" and "how to check if liquidity is locked". It is a common beginner question asked right before buying.

**SERP reality check:**
- "how to check if liquidity is locked solana": coinufo, soltidy, retardfindercoin, autocatsol, openliquid. All small blogs.
- "what does lp locked mean": Gate glossary, rich.tools, DEXTools news, zipmex, dyor glossary. Mixed, with some mid-size exchanges.
- "what does liquidity locked mean crypto": DEXTools glossary, chainsift, printhereum, UNCX ×2.
- **Why we can compete:** the Solana-specific "how to check" query is held by small blogs. We already have two live posts, `how-to-check-if-liquidity-is-locked-costco-cat` and `how-to-check-liquidity-solana-costco-cat`, which can become the cluster base. Local drafts: `what-does-lp-locked-mean-in-crypto-costco-cat`, `what-does-lp-unlocked-mean-costco-cat`, `fake-liquidity-lock-certificates-costco-cat`.

**Pillar/cluster posts to publish next:**
1. **Pillar:** refresh and expand the live "How to Check if Liquidity Is Locked: Costco Cat ($CCAT)" into the full guide (locked vs burned, where to look on Solscan, why locked is not the same as safe), and add internal links to it.
2. "What Does LP Locked Mean in Crypto? Costco Cat ($CCAT)" (existing local draft).
3. "LP Burned vs LP Locked on Solana: Costco Cat ($CCAT)".
4. "Fake Liquidity Lock Certificates: How to Spot Them: Costco Cat ($CCAT)" (existing local draft).
5. "Why the Liquidity Pool Shows Up as a Top Holder: Costco Cat ($CCAT)" (existing local draft).

---

## 5. Dev wallet checks on Solana meme coins
**Why it's high-value and high-intent:** Google autocomplete offers "dev wallet checker solana", "dev wallet checker", "dev wallet tracker", "dev wallet solana" and "dev wallet crypto". Buyers want to know whether the creator still holds or has sold.

**SERP reality check:**
- "dev wallet checker solana": solbundle, trenchbay, glassdex, halvion, a GitHub Pages demo. All small tools.
- "how to check dev wallet solana token": rich.tools, dexdata docs, Birdeye API docs, OKX API docs, **a Reddit r/solana thread at #5**.
- **Why we can compete:** small tools and docs pages, plus a forum thread. Our live publicly-named-dev, top holders and transparency posts fit naturally. Local drafts: `what-is-a-dev-wallet-in-crypto-costco-cat`, `a-dev-sold-what-does-it-mean-for-a-token-costco-cat`.

**Pillar/cluster posts to publish next:**
1. **Pillar:** "How to Check a Meme Coin Dev Wallet on Solana: Costco Cat ($CCAT)".
2. "What Is a Dev Wallet in Crypto? Costco Cat ($CCAT)" (existing local draft).
3. "A Dev Sold: What Does It Mean for a Token? Costco Cat ($CCAT)" (existing local draft).
4. "How to Find the Creator Wallet on Solscan: Costco Cat ($CCAT)".
5. "Publicly Named Dev vs Anonymous Dev: What to Check: Costco Cat ($CCAT)" (links the live publicly-named-dev posts).

---

## Considered but ranked lower
- **"Solana rug check" / "rugcheck" tool queries:** rugcheck.xyz and other checker tools own the top. Target the guides about them (category 1) instead.
- **Phantom security / "is phantom wallet safe":** Phantom's own help and security pages dominate.
- **Jupiter slippage / price impact:** Jupiter docs dominate. We already have live slippage and price impact posts.
- **Generic "what is slippage in crypto":** Kraken, Binance, Coinbase, Chainlink and Uniswap.
- **Address poisoning:** already live; the SERP has Solscan, Bitquery and Dune research pages.
- **Solana token account rent:** Solana developer docs dominate, and the intent is developer-focused.

## Recommended first moves (need Mike's 👍 before anything is published)
1. Publish/refresh the **category 1 pillar** "Solana Rug Checker Guide" plus the existing "How to Read a RugCheck Report" draft, and link them from the live rug pull, mint/freeze, liquidity and top holders posts.
2. Publish the **category 2 pillar** "Phantom Wallet Drained? What to Do Next" from the existing draft, linked from the wallet drainer and revoke posts.
3. Build the **category 3 bundle cluster** from the existing bundled-launch and sniper-bot drafts.
Keep the usual rules on every post: always "Costco Cat ($CCAT)", the "not affiliated with Costco Wholesale" line, "Warehouse" never "Kirkland", NFA, and no price predictions or promised returns.
