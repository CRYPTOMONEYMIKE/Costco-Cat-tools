# costcocat.com daily SEO sweeps

## 2026-10-23 (Fri) ~6:40 PM PT — sweep #1
Raw audit: /workspace/wix/sweep_1023/audit.txt (+ audit.json, links.json)

### Checked
- Sitemap index OK (5 child sitemaps): 7 posts, 6 portfolio projects, 1 collection, 3 pages; robots.txt OK. All 17 URLs return 200, self-canonical, no noindex.
- Homepage: title (56) + meta (152) good; Organization schema now has alternateName (Costco Pussy Cat, CCAT) + full sameAs incl. t.me/costcopussycat, founder Person schema; FAQPage schema live; all 13 images have alt text (alt-text plan DONE); Warehouse Cat lore fix DONE; rewards wording compliant.
- Homepage H1 still "COSTCO CAT: THE MEME-COIN STANDARD" (game plan keyword-H1 item NOT done).
- Posts: all have BlogPosting schema, H1 + H2s, CA + NFA on the 5 rewritten posts, internal links to Token Hub / Holder Rewards / How to Buy. Newest posts published Oct 22 (fresh).
- Old Sept posts "Join the Costco Cat Community" and "Build Trust" still have generic body text (Ethereum/Bitcoin, Dogecoin/Shiba case studies), no contract address. Low priority.
- Portfolio project pages: SSR body is empty apart from header/footer (project text renders client-side), and head title/description come from project name/description (see portfolio diagnosis). Token Hub title/description have no contract address. Holder Rewards meta says "trading fees are paid to holders in $COST automatically, plus a planned 15% supply airdrop at graduation" = off Mike's rewards wording rule.
- Links: 20 external links checked; only DexScreener 403 and LinkedIn 999 (bot blocks, not broken).
- PageSpeed Insights API: daily quota exceeded, not checked. Search Console: not reachable from this run (no connector), not checked.

### Suggestions sent to Mike (ranked)
1. Holder Rewards page description (project description, goes live instantly via API): 
   "How Costco Cat ($CCAT) holder rewards work: $COST from the 2% tax, paid by balance, plus 15% of supply to holders at bond. Not guaranteed. NFA." (143)
2. Token Hub page: name/title "Costco Cat ($CCAT) Contract Address and Token Hub" (49); description "Official Costco Cat ($CCAT) contract on Solana: EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH. Mint and freeze disabled. Verify before you buy. NFA." (147). Renaming changes the visible project name.
3. Homepage H1 (Editor): "COSTCO CAT: THE MEME-COIN STANDARD" -> "COSTCO CAT ($CCAT): SOLANA MEME COIN WITH $COST REWARDS".
- Next blog topic (game plan #2): "Which CCAT Is Costco Cat? How to Verify the Real Contract".
Status: awaiting Mike's answer.

### Mike's answer (~6:50 PM PT): "Do all recommended changes" — APPLIED ~6:55 PM PT (backup: /workspace/wix/seo1023/)
1. Holder Rewards (project 6b56961f, rev 5->6): description + SEO meta description -> "How Costco Cat ($CCAT) holder rewards work: $COST from the 2% tax, paid by balance, plus 15% of supply to holders at bond. Not guaranteed. NFA." Title unchanged. LIVE verified (meta description) at https://www.costcocat.com/portfolio-collections/portfolio/holder-rewards-system
2. Token Hub (project 8eba4adc, rev 5->6): title (= visible project name + head title) -> "Costco Cat ($CCAT) Contract Address and Token Hub"; description + SEO meta -> "Official Costco Cat ($CCAT) contract on Solana: EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH. Mint and freeze disabled. Verify before you buy. NFA." Slug unchanged (costco-cat-token-hub). LIVE verified (title + meta).
3. Homepage H1 -> NOT done here (handled separately in the Wix editor).
4. New blog post PUBLISHED (post id f6ea5c4e-ebd9-4f8f-ac60-b0fcbc53afcf, first published 2026-10-24T01:55Z = 6:55 PM PT):
   "Which CCAT Is Costco Cat? How to Verify the Real Contract" — https://www.costcocat.com/post/which-ccat-is-costco-cat-verify-contract
   SEO title "Which CCAT Is Costco Cat ($CCAT)? Verify the Contract"; meta/og desc "Several tokens use the CCAT ticker. How to verify the real Costco Cat ($CCAT) contract on Solana with Solscan and DexScreener, and spot lookalikes."; keyword "which CCAT is Costco Cat".
   Body: CA, token facts, Solscan + DexScreener steps, lookalike red flags, official sources, not-affiliated line x2, NFA. In-body image = existing blue check-shield icon (9d1798_d3771bb...png), alt "Blue shield with a check mark: verify the official Costco Cat ($CCAT) contract address on Solana" (live). No Kirkland, no Costco logo, no price talk.
   Live checks: 200, self-canonical, H1 + 7 H2, BlogPosting + HowTo schema, in blog-posts-sitemap, listed on /blog. SEO title/meta took ~1-2 min to appear after publish.
   Note: cover-media altText isn't stored by Wix (cover displayed=false anyway); in-body image alt is the one that renders.

## 2026-10-24 (Sat) ~6:40 PM PT — sweep #2
Raw audit: /workspace/wix/sweep_1024/run.log (+ audit.json, links.json)

### Checked
- Sitemap index OK: 8 posts, 6 projects, 1 collection, 3 pages; all 18 URLs 200, self-canonical, no noindex. New Oct 23 post is in the sitemap (lastmod 2026-10-24).
- Homepage H1 is now "COSTCO CAT ($CCAT): SOLANA MEME COIN WITH $COST REWARDS" (game plan H1 item DONE). Title/meta unchanged and good; 13/13 images have alt; Organization + FAQPage + WebSite schema live; CA + NFA + rewards "not guaranteed" wording present. "100%" flag is in page code only, not visible text.
- Token Hub + Holder Rewards metas from sweep #1 are live.
- NEW FINDING: og:image is missing on the 5 newest posts (meet-the-publicly-named-dev, which-ccat, what-is-costco-cat, solana-meme-coin-rewards, how-to-buy). Only the 3 older posts carry the logo og:image. twitter:card is summary_large_image, so shares of these posts on X/Telegram show no picture.
- Holder Rewards head title is "$CCAT Holder Rewards: Earn $COST" (32 chars), missing "Costco Cat".
- Freshness: last post Oct 24 01:55 UTC (Oct 23 6:55 PM PT), 1 day old. Content calendar done: #1, #2, #3, #6. Next due: #4 EmberCurve (week 2), #5 mint/freeze check.
- External links: only DexScreener 403 and LinkedIn 999 (bot blocks, not broken).
- PageSpeed Insights: daily API quota exceeded again, not checked. Search Console: no connector, not checked.
- Still open from sweep #1 (low priority, not re-suggested): old Sept posts "Join the Community" / "Build Trust" generic body, no CA.

### Suggestions sent to Mike (ranked)
1. Add a share image to the 5 newest posts via post SEO tags (no visible change): og:image + twitter:image = https://static.wixstatic.com/media/9d1798_23b4c2a7279c4d6d9ba22e47488592a8~mv2.jpg, og:image:alt "Costco Cat ($CCAT) logo, Solana meme coin".
2. Holder Rewards title (= visible project name): "$CCAT Holder Rewards: Earn $COST" -> "Costco Cat ($CCAT) Holder Rewards: Earn $COST" (45). Slug unchanged.
3. Blog post #4: "What Is EmberCurve? How Costco Cat ($CCAT) Launched" (51); meta "EmberCurve explained: how Costco Cat ($CCAT) launched on a Solana bonding curve, what graduating means for holders, and how to verify the contract. NFA." (152); keyword "EmberCurve tokens". Body: CA, rewards wording, not-affiliated line, NFA, links to Token Hub / Holder Rewards / How to Buy; facts sourced from the Ember token page only.
Status: awaiting Mike's answer.

### Mike's answer (t468u, ~6:40 PM PT Sat Oct 24): "Do all changes suggested" — APPLIED ~6:45–7:00 PM PT (backup + artifacts: /workspace/wix/seo1024/)
1. Share image on 5 newest posts (publicly named dev, which-ccat, what-is, solana-rewards, how-to-buy): added og:image = logo 9d1798_23b4c2a7...mv2.jpg + og:image:alt "Costco Cat ($CCAT) logo, Solana meme coin" via Item SEO Tags BLOG_POST (writes into each post's seoData; no content change). LIVE verified on all 5: og:image (w_2500,h_1330), og:image:alt, twitter:image. Which-CCAT previously resolved og:image to the shield icon (default pattern); now logo.
2. Holder Rewards project 6b56961f rev 6->7: title (visible name + head title + og:title) "$CCAT Holder Rewards: Earn $COST" -> "Costco Cat ($CCAT) Holder Rewards: Earn $COST". Slug unchanged (holder-rewards-system). LIVE verified <title>, og:title, canonical.
3. Blog post #4 created as DRAFT ONLY (status UNPUBLISHED), id 4953b6b7-390f-4a99-9855-7117aa5ac1d7, slug what-is-embercurve-how-costco-cat-launched (404 live, not on /blog). Text: /workspace/wix/embercurve_draft.md. Facts from Ember token page capture: seo1024/ember_token_page.txt + ember_about.txt.
FLAG: Ember says "The creator's own bag is excluded" from holder payouts; publicly-named-dev + earning posts say Mike's bag earns the same rewards. Needs Mike's call.
- ~6:55 PM PT Sat Oct 24: Mike confirmed every bag, including his, earns rewards. EmberCurve draft 4953b6b7 edited (still UNPUBLISHED, live URL 404): removed bullets "They go to the top 2,000 wallets holding at least 0.005% of supply, paid in COST." and "The creator's own bag is excluded." Nothing else changed; older posts untouched. Backup: seo1024/ember_draft_backup_before_bullet_removal_2026-10-24.json (+ embercurve_draft_md_backup_before_bullet_removal.md). embercurve_draft.md + build_ember_post.py updated to match.
- ~6:58 PM PT: Mike reversed (stay with Ember wording). EmberCurve draft 4953b6b7 RESTORED: both bullets re-inserted in original position; full draft text sha256 885b96e1... matches pre-edit backup exactly (4458 chars). Status UNPUBLISHED, firstPublishedDate null. embercurve_draft.md restored from seo1024/embercurve_draft_md_backup_before_bullet_removal.md; build_ember_post.py restored.
- ~7:05 PM PT: Mike approved (per parent, t481) aligning live dev-bag claims with Ember. Backup: seo1024/bagclaim_backup_posts_projects_2026-10-24.json (all 8 posts + 6 projects, scanned: only 2 posts had the claim; projects/home/blog clean).
  * meet-the-publicly-named-dev-behind-costco-cat: "Mike also holds a $CCAT bag himself, and it earns the same holder rewards as everyone else's, with no special treatment." -> "Mike also holds a $CCAT bag himself. Per Ember, the creator's own bag is excluded from holder payouts, which go to the top 2,000 wallets holding at least 0.005% of supply, paid in COST." Republished, LIVE verified.
  * earning-costco-holders-reap-real-rewards (FAQ "Does the dev get special treatment?"): "His bag earns the same holder rewards as yours, paid by balance like everyone else's." -> "Per Ember, the creator's own bag is excluded from holder payouts, which go to the top 2,000 wallets holding at least 0.005% of supply, paid in COST." Republished; LIVE verified in body AND FAQPage schema (Wix regenerated schema on publish). Heading and "No." opener unchanged.

## 2026-10-25 (Sun) ~6:40 PM PT — sweep #3
Raw audit: /workspace/wix/sweep_1025/run.log (+ audit.json, links.json)

### Checked
- All sitemap URLs 200, self-canonical, no noindex. Homepage title/meta/H1/schema unchanged and good; 13/13 homepage images have alt; CA + NFA present.
- Yesterday's changes LIVE: og:image on all posts, Holder Rewards title "Costco Cat ($CCAT) Holder Rewards: Earn $COST", dev-bag wording on publicly-named-dev + earning posts (Ember wording, also in FAQPage schema). No "no minimum" / Kirkland wording found in live text of home, rewards posts or Holder Rewards page.
- NEW FINDING: the 6 portfolio feature pages now server-render their image gallery (body was empty on Oct 23/24). Each shows the cover image 1x with alt (= page title) plus 12 copies with alt="" (holder-rewards, community, token-hub, publicly-named-dev, analytics, trading pages).
- Freshness: no new post since Oct 24 01:55 UTC (Oct 23 6:55 PM PT), 2 days. EmberCurve draft 4953b6b7 still UNPUBLISHED (live URL 404).
- PageSpeed / Search Console: not checked (no quota / no connector). SEO Game Plan canvas could not be opened from this run ("no canvas found"); compared against this log + seo_targets.md instead.
- Still open, low priority: old Sept posts "Join the Community" / "Build Trust" generic body, no CA.

### Suggestions sent to Mike (ranked)
1. Publish the EmberCurve draft as is (already written, uses Ember's holder-reward wording): "What Is EmberCurve? How Costco Cat ($CCAT) Launched"; meta "EmberCurve explained: how Costco Cat ($CCAT) launched on a Solana bonding curve, what graduating means for holders, and how to verify the contract. NFA." Target "embercurve" terms (WINNABLE SOON).
2. Alt text for the gallery images on the 6 feature pages (alt = page title): "Costco Cat ($CCAT) Holder Rewards: Earn $COST", "Costco Cat ($CCAT) Contract Address and Token Hub", "Costco Cat ($CCAT) Community: X and Telegram", "Publicly Named Dev Meme Coin: Meet the Costco Cat ($CCAT) Dev", "Costco Cat ($CCAT) Price Chart and Live Token Stats", "Buy Costco Cat ($CCAT): Direct Token Trading Interface".
3. Next post (draft only): "Solana Cat Meme Coins: Meet Costco Cat ($CCAT)" (46); meta "Solana cat meme coins explained, and what sets Costco Cat ($CCAT) apart: $COST rewards, a publicly named dev, and mint and freeze authority disabled. NFA." (146); keyword "cat meme coin solana". Body: CA, rewards = $COST from the 2% tax paid by balance + 15% of supply to holders at bond, not guaranteed, Ember eligibility wording, not-affiliated line, NFA, no other coins' or people's names, Telegram t.me/costcopussycat.
Status: awaiting Mike's answer.

### 2026-10-25 ~7:03 PM PT — EmberCurve post PUBLISHED (Mike approved daily auto-posting, t503u/t504u ~7:01 PM PT)
- Draft 4953b6b7-390f-4a99-9855-7117aa5ac1d7 published via Publish Draft Post; firstPublishedDate 2026-10-26T02:03:12Z (7:03 PM PT). No text edits: pre-publish read passed all brand checks (Costco Cat ($CCAT), not-affiliated line x2, no Kirkland, no price predictions, NFA, full CA, Ember reward wording incl. top 2,000 wallets / 0.005% / creator bag excluded / not guaranteed). Meta description already matched the approved text.
- LIVE https://www.costcocat.com/post/what-is-embercurve-how-costco-cat-launched -> 200 (first curl right after publish returned 404 from cache; 200 on retry seconds later). Verified <title>, meta description, self-canonical, og:image logo, no noindex; post listed on /blog. Snapshot: live_1025/embercurve.html.
- Logged in blog_autopost_log.md (first daily auto-post; target term "EmberCurve").

### 2026-10-25 ~7:25–7:40 PM PT — Mike "Do all suggestions" (t505u): items 2 + 3 (item 1 EmberCurve already published 7:03 PM)
**Item 2: gallery alt text, 6 portfolio feature pages** (Portfolio Project Items API, Bulk Update Project Items)
- Backup: seo1025/portfolio_items_backup_before_alt_2026-10-25.txt (all 36 items, altText empty). Plan: seo1025/alt_plan.json.
- Each project has 6 IMAGE items (same image as its cover). Set image.imageInfo.altText = page title on item 1, "<title> - image N" on items 2–6. Nothing else in the items changed (same media id/size/filename; no title/description/link).
  * holder-rewards-system (6b56961f): "Costco Cat ($CCAT) Holder Rewards: Earn $COST"
  * costco-cat-token-hub (8eba4adc): "Costco Cat ($CCAT) Contract Address and Token Hub"
  * community-marketing-center (1d3ee54c): "Costco Cat ($CCAT) Community: X and Telegram"
  * publicly-named-developer-showcase (89fc7179): "Publicly Named Dev Meme Coin: Meet the Costco Cat ($CCAT) Dev"
  * live-token-analytics-dashboard (0c7b8c86): "Costco Cat ($CCAT) Price Chart and Live Token Stats"
  * direct-token-trading-interface (ef01247b): "Buy Costco Cat ($CCAT): Direct Token Trading Interface"
- API: 36/36 success; read-back via List Project Items shows all 36 altText values stored.
- LIVE: NOT yet rendering. Fresh SSR (cf age 0) and a headless-Chrome client render still show the 12 gallery <img> per page with alt="" (cover img alt = title as before). Tried one no-op re-save of the Holder Rewards project (same title; rev 7->8, all fields identical; before/after in seo1025/holder_rewards_project_noop_resave.txt) to nudge a refresh: no change. Did NOT publish the site (could push other unpublished editor changes; needs Mike's OK). Wix Help says Portfolio alt text is set in Dashboard > Portfolio > Edit project > SEO & Social > "Add alt text to images" — open that dialog to confirm it shows the API values; Apply/site publish likely needed. Re-check live in next sweep.
**Item 3: new post DRAFT (not published)**
- "Solana Cat Meme Coins: Meet Costco Cat ($CCAT)", draft id f74a4e1e-1a09-4ad8-8b41-38a058c0d590, status UNPUBLISHED, firstPublishedDate null, slug /post/solana-cat-meme-coins-meet-costco-cat (will 404 until published). 880 words, FAQ (6 Qs, H3s), focus keyword "cat meme coin solana", SEO title = post title (46), meta (146) = approved text, og:image + og:image:alt.
- Cover + in-body image: new AI illustration (cartoon orange cat in plain red vest, blank badge, paw-print coin, generic warehouse; no text/logos), uploaded to Media Manager 9d1798_8bf8d8e876134db6840674714c0bf129~mv2.jpg; in-body alt "Cartoon Costco Cat ($CCAT) mascot in a red vest holding a gold paw-print coin in a Warehouse aisle". Local: seo1025/solana-cat-meme-coins-cover.jpg.
- Internal links: EmberCurve post, what-is, publicly-named-dev, how-to-buy, which-ccat, rewards post, Token Hub, Holder Rewards, Community page; Telegram + X.
- Brand checks passed: Costco Cat ($CCAT) throughout, not-affiliated line x3, "Warehouse" (no Kirkland), full CA x2, no price predictions, no other coins/people named, NFA close. Reward wording copied from Ember's token page text (seo1024/ember_token_page.txt): pro-rata by balance every 15 min once pot $2.00, top 2,000 wallets >=0.005% supply, paid in COST, creator's own bag excluded, "15% airdrop at graduation". Did NOT use "synthetic", "snapshots" or "early bonding-curve participants" (not in Ember's captured text).
- Text: seo1025/solana_cat_draft.md; builder seo1025/build_solana_cat_post.py; payload seo1025/solana_cat_post_payload.json.
- Duplication check: 9 published posts, 0 other drafts; closest are "What Is Costco Cat ($CCAT)?" and "Solana Meme Coins That Pay Rewards"; new post angle = cat-coin explainer + buyer checklist, linking to those.

### 2026-10-26 ~1:05 AM PT — Site publish (Mike: "Publish the site", relayed by parent) for gallery alt text
- Publish Site API (POST site-publisher/v1/site/publish) -> 200 {}. Solana draft f74a4e1e checked before + after: still UNPUBLISHED, firstPublishedDate null; /post/solana-cat-meme-coins-meet-costco-cat still 404.
- Verified ~3 min later (render age 181s = post-publish), plus a headless-Chrome render: all 6 feature pages 200, but gallery images STILL alt="" (12 per page); cover img alt = title as before. Publish did NOT make the API-stored altText render.
- Side effects: none seen. Home 200 (text identical to pre-publish snapshot seo1026/pre_home.html, 65 lines, 0 diffs), /blog 200, /portfolio 200, EmberCurve post 200.
- Conclusion: the project gallery widget doesn't render Project Items image.imageInfo.altText (API values remain stored, 36/36). Next step needs the dashboard: Portfolio > Edit project > SEO & Social > "Add alt text to images" > Apply (Mike or a browser session), then re-check. Don't set item titles as a workaround: titles show visibly in the gallery.

### 2026-10-26 10:14 AM PT — Daily blog auto-post
- Published draft f74a4e1e (Solana Cat Meme Coins: Meet Costco Cat ($CCAT)), firstPublishedDate 2026-10-26T17:14:47Z. Live https://www.costcocat.com/post/solana-cat-meme-coins-meet-costco-cat 200 (404 on first fetch, 200 seconds later). No drafts left; next run must write a new post.

## 2026-10-26 (Mon) ~6:40 PM PT — sweep #4
Raw audit: /workspace/wix/sweep_1026/run.log (+ audit.json, links.json)

### Checked
- All sitemap URLs 200, self-canonical, no noindex; 10 posts in blog sitemap (newest: Solana Cat post, lastmod Oct 26). Homepage title (56)/meta (152)/H1/Organization+FAQPage+WebSite schema unchanged and good; 13/13 home images have alt; CA + NFA present. /faq is 404 (no separate FAQ page; FAQ lives on homepage + FAQPage schema), not linked anywhere, fine.
- External links: EmberCurve, Solscan, pump.fun, Telegram 200; DexScreener 403 to curl (bot block, not broken).
- Freshness: good (posts Oct 25 7:03 PM PT and Oct 26 10:14 AM PT). No drafts; tomorrow's auto-post must write a new one using the new CCAT art (see blog_autopost_log.md note).
- Still open: 6 feature-page galleries render 12 images each with alt="" (API altText stored, doesn't render; needs dashboard Portfolio > Edit project > SEO & Social > alt text > Apply).
- NEW: /portfolio-collections/portfolio title is only 27 chars ("Costco Cat ($CCAT) Features") and duplicates /portfolio (same 6 features/images; both self-canonical, both in sitemaps).
- Old Sept posts "Join the Community" + "Build Trust" still have no CA in body (carried over, low priority).
- PageSpeed / Search Console: not checked (no connector). Game Plan canvas not opened this run; compared against this log + seo_targets.md.

### Suggestions sent to Mike (ranked)
1. Next post (tomorrow's auto-post, new CCAT art as cover): "Is There a Costco Meme Coin? Meet Costco Cat ($CCAT)" (52); meta "Searching for a Costco meme coin? Costco Cat ($CCAT) is a community Solana meme coin with $COST rewards. Not affiliated with Costco Wholesale. NFA." (147); target "costco meme coin" (we're #7, WINNABLE SOON w/ trademark caution).
2. Collection page /portfolio-collections/portfolio: SEO title -> "Costco Cat ($CCAT) Features: Token Hub, Rewards and Dev" (55) and canonical -> https://www.costcocat.com/portfolio to stop it competing with /portfolio.
3. Add to the two old Sept posts a closing line: "Costco Cat ($CCAT) official contract on Solana: EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH. Always verify before you buy, join us at t.me/costcopussycat, and read How to Buy Costco Cat ($CCAT) on Solana. Costco Cat is not affiliated with Costco Wholesale. NFA." (with link to the how-to-buy post).
- Plus: gallery alt text still needs the dashboard step; offered to do it via browser.
Status: awaiting Mike's answer.

### 2026-10-26 ~11:12–11:20 PM PT — Mike "Do all suggestions" (t554u, 11:10 PM PT): items 1–3 + gallery alt text
Artifacts: /workspace/wix/seo1026b/ (API results + live snapshots); backups in /workspace/wix/backups/.
**Item 1: tomorrow's topic pinned (NOT published)**
- Created /workspace/wix/next_blog_topic.md: status: unused; "Is There a Costco Meme Coin? Meet Costco Cat ($CCAT)"; approved meta; target "costco meme coin"; cover = new CCAT art 9d1798_19910a3fb3484c078bf6d13975accb01~mv2.jpg (https://static.wixstatic.com/media/9d1798_19910a3fb3484c078bf6d13975accb01~mv2.jpg, 200 OK) + alt text + backup art id; brand checklist. For the Oct 27 10 AM auto-post.
**Item 2: Features collection page /portfolio-collections/portfolio (collection 2431d2bf-a616-45ae-85e9-27921bb6e640)**
- Backup: seo1026b/collection_seo_get_set_result.txt (before tags: title "Costco Cat ($CCAT) Features" + meta description) and seo1026b/pre_collection.html.
- Item SEO Tags API (PATCH promote/seo/v1/item-seo-tags/PORTFOLIO_COLLECTIONS/{id}, Get-then-full-Set): title -> "Costco Cat ($CCAT) Features: Token Hub, Rewards and Dev"; meta description unchanged; added link rel=canonical href=https://www.costcocat.com/portfolio. resolvedTags all TAG_SOURCE_ITEM, publishStatus PUBLISHED. Same values now in the collection's seoData (Portfolio API, rev 5). Collection title/H1 unchanged ("Costco Cat ($CCAT) Features").
- LIVE (cache MISS, also as Googlebot): <title> = new title ✅. Canonical ❌ still self-referencing (https://www.costcocat.com/portfolio-collections/portfolio): the Portfolio collection renderer ignores the stored canonical. Tried re-saving it as an Advanced/custom tag -> 400 TAG_ALREADY_EXISTS (nothing saved). og:title still "Costco Cat ($CCAT) Features" (not in scope).
- Canonical needs the editor/dashboard: Editor > Pages & Menu > Portfolio Pages > Collection page > ⋯ > SEO basics > Advanced SEO > Additional Tags > canonical > Edit > Tag Value https://www.costcocat.com/portfolio > Apply > Publish (or SEO Dashboard > Go to SEO Settings > Portfolio Collections). The API value may already show there; still needs a save + publish, then re-check live. Fallback (needs Mike's OK, NOT done): 301 /portfolio-collections/portfolio -> /portfolio via the Redirects API.
**Item 3: closing line on the two Sept posts (Update Draft Post, action UPDATE_PUBLISH)**
- Backup of original rich content: backups/sept_posts_richcontent_backup_2026-10-26.json (both posts, full draftPost incl. richContent).
- "Build Trust: The Future of Meme-Coin Investing" (8fd739b1-7224-4435-8a1c-b81fc22a0413) 82 -> 84 nodes; "Join the Costco Cat Community: Transparency in Crypto" (4b771ba6-9a87-4f93-84e3-5c63921293cb) 81 -> 83 nodes. Appended an empty paragraph + the approved closing paragraph at the end; nothing else touched. Links: "t.me/costcopussycat" -> https://t.me/costcopussycat (new tab); "How to Buy Costco Cat ($CCAT) on Solana" -> https://www.costcocat.com/post/how-to-buy-costco-cat-ccat-on-solana. Both status PUBLISHED, hasUnpublishedChanges false.
- LIVE ✅ https://www.costcocat.com/post/build-trust-the-future-of-meme-coin-investing and https://www.costcocat.com/post/join-the-costco-cat-community-transparency-in-crypto: full CA line, Telegram link, how-to-buy link, "not affiliated with Costco Wholesale. NFA." present; original conclusion text still present. CA now in 2 more posts (fine under the ~1-in-4 rule per Mike's OK on this suggestion).
**Gallery alt text (6 feature pages): still NOT fixable via API**
- Re-read all 36 Project Items: image.imageInfo.altText still stored (title / "title - image N"); items have no title/description. Live holder-rewards page: cover img alt = title, 12 gallery <img> alt="" (unchanged).
- Wix Help (Portfolio SEO FAQ): "If you don't add alt text to a project item, the alt text is automatically taken from the Title field ... then Description." The project-page gallery isn't reading the API altText; no other API field for gallery alt exists. Possible API workaround = set item titles (alt fallback) but titles may show visibly in the gallery -> NOT done; needs Mike's OK + visual check.
- Dashboard steps for a browser task: manage.wix.com > Costco Cat site > Portfolio (dashboard/{metaSiteId}/portfolio) > hover each project > Edit > "SEO & Social" section > "Add alt text to images" > for each of the 6 images enter (or confirm prefilled) alt text > "Apply Alt Text" > Save the project. Do for all 6 projects (holder-rewards-system, costco-cat-token-hub, community-marketing-center, publicly-named-developer-showcase, live-token-analytics-dashboard, direct-token-trading-interface) with the values from sweep #3 item 2. Then re-check live gallery <img alt>; if still empty, publish the site from the editor.

## 2026-10-27 (Tue) ~6:40 PM PT — sweep #5
Raw audit: /workspace/wix/sweep_1027/run.log (+ audit.json, links.json, newpost.html)

### Wix health check
- Home, /blog, /portfolio, /portfolio-collections/portfolio, all 11 posts and all 6 feature pages: HTTP 200, no Wix error / not-published pages. sitemap.xml 200. /faq 404 (expected: FAQ lives on homepage + FAQPage schema, not linked anywhere).
- Today's auto-post LIVE and good: /post/is-there-a-costco-meme-coin-costco-cat, title 52, meta 147, self-canonical, og:image = new CCAT art (19910a3f), ~1,000 words, CA + NFA + "not affiliated with Costco Wholesale" present, no Kirkland, no visible "100%". Shows in "Recent posts" on the other posts and /blog.
- Sweep #4 applied changes still live: Features collection title "Costco Cat ($CCAT) Features: Token Hub, Rewards and Dev"; CA closing line on both Sept posts (CA present on all 11 posts).
- Still broken (carried over): 6 feature-page galleries render 12 images each with alt="" (needs dashboard step, see sweep #4). Collection canonical still self-referencing (needs editor).
- Wix connector: needs re-authentication (CallWixSiteAPI returned "requires authentication"); draft-post check skipped. Connect card is in Mike's chat.
- PageSpeed / Search Console: not checked (no connector).

### SEO findings
- Titles/metas all 44–58 chars / 131–154 chars, all self-canonical, no noindex, 0 empty alt on home/blog/posts.
- NEW: homepage links to zero blog posts (only /blog, /portfolio, socials, DEX links). How-to-buy and Which-CCAT get no homepage link equity.
- Minor note (not suggested): today's post says rewards go by "holdings at each snapshot"; earlier posts avoided "snapshot" because it isn't in Ember's captured wording.
- Freshness: good (posts Oct 26 + Oct 27). No pinned topic for Wed's auto-post (next_blog_topic.md Topic 1 used).

### Suggestions sent to Mike (ranked)
1. Wed auto-post (content calendar #5): "Mint and Freeze Authority: How to Check Costco Cat ($CCAT)" (58); meta "What mint and freeze authority mean on Solana, why they matter for meme coins, and how to check Costco Cat ($CCAT) yourself on Solscan. NFA." (140). Body: CA, Solscan steps, not-affiliated line, NFA, links to Which CCAT + How to Buy + Token Hub.
2. Homepage (Editor change, under Secure Acquisition): "New to Costco Cat ($CCAT)? Start with How to Buy Costco Cat ($CCAT) on Solana, then check the real contract with Which CCAT Is Costco Cat? Costco Cat is not affiliated with Costco Wholesale. NFA." with links to /post/how-to-buy-costco-cat-ccat-on-solana and /post/which-ccat-is-costco-cat-verify-contract.
- Carry-over: gallery alt text via dashboard (offered browser run).
Status: awaiting Mike's answer.

### 2026-10-27 ~7:30–7:45 PM PT — Mike "Do All of the above seo suggestions you have" + "And any more you have" (chat, ~7:29 PM PT)
**Item 1: Wed Oct 28 auto-post topic PINNED (not published)**
- next_blog_topic.md: added "## Topic 2" status: unused — "Mint and Freeze Authority: How to Check Costco Cat ($CCAT)", approved meta (140), suggested slug mint-freeze-authority-check-costco-cat-ccat (404 now, no clash), required body (full CA, Solscan steps, not-affiliated line top + end, NFA), required links to Which CCAT, How to Buy, Token Hub (all 3 return 200), cover = backup CCAT art 9d1798_7328f6b4...mv2.jpg (200) + alt, brand checklist. Header now says "use the first topic whose status is unused" (the routine read Topic 1 and marked it used today; same format). Backup: backups/next_blog_topic_before_topic2_2026-10-27.md.
- On-chain facts for the post checked via Solana RPC getAccountInfo (7:33 PM PT): SPL Token program, mintAuthority null, freezeAuthority null, decimals 6, supply 1,000,000,000. Re-check command is in the topic.
- Blog draft list (List Draft Posts): 0 unpublished drafts, so no duplicate topic waiting.
**Unapplied earlier suggestions, re-checked live (7:30 PM PT)**
- Sweep #1–#2 items, Oct 22 homepage editor items A1–A5, B (Warehouse lore), C (both JOIN links), D (FAQ buy link), Sept-post CA closers, Features title: all LIVE, nothing to do.
- Sweep #4 collection canonical: superseded. /portfolio-collections/portfolio now 301 -> /portfolio (live). It's still listed in portfolio-collections-sitemap.xml (optional browser task T6).
- Sweep #3/#4 gallery alt text: still alt="" x12 on all 6 feature pages -> browser task T2 (new descriptive alt written from the real images).
- Oct 22 alt plan optional item (logo alt "logo", 2 per page site-wide): still "logo" -> browser task T3.
- New: Lead Dev portrait alt "Lead Dev Portrait" -> T4; mission image alt lacks "($CCAT)" -> T5.
- Nothing left that the API can apply (homepage text/alt = Editor; gallery alt = API values don't render). No site changes made in this pass.
**Browser task list written:** /workspace/wix/browser_seo_tasks.md (T1 homepage blog-guide line = sweep #5 item 2; T2 gallery alt = item 3; T3 logo alt; T4 lead dev alt; T5 mission alt; T6 optional sitemap). Includes the Portfolio setup-wizard warning, publish warning, and per-task live verification.
**Flags for Mike (not done):** F1 publicly-named-dev feature page image is a stock silhouette, not Mike; F2 today's post uses "at each snapshot" reward wording (suggest "by balance").

### 2026-10-27 ~7:47 PM PT — "by balance" wording fix (Mike t646u "do what you suggest")
- Post 54e584db-86a7-4893-83c1-e45a220380be, https://www.costcocat.com/post/is-there-a-costco-meme-coin-costco-cat
- Replaced " at each snapshot" -> ", paid by balance" (3 spots: list item, FAQ answer paragraph, FAQPage JSON-LD in seoData). Update Draft Post action UPDATE_PUBLISH (post only, no site publish).
- Backup: backups/is-there-a-costco-meme-coin_draftpost_before_bybalance_2026-10-27.json (+ live_before html). After: bybalance_1027/live_after.html
- Verified live (cache-busted): snapshot 0, "paid by balance" 3; only other diffs = dateModified + "Updated" stamp. Title/meta/slug/firstPublishedDate unchanged. Plain URL may serve CDN-cached old copy briefly.

## 2026-10-28 (Wed) ~6:45 PM PT — sweep #6
Raw audit: /workspace/wix/sweep_1028/run.log (+ home.html, bt1.html)

### Wix health check
- Home, /blog, /portfolio, /portfolio-collections/portfolio (200, canonical -> /portfolio), all 12 posts, all 6 feature pages: HTTP 200, no Wix error / not-published pages. sitemap.xml 200. /faq 404 (expected).
- "Build Trust" post returned an empty 395 KB page once (transient); 2 retries 200 with full page, new title "Meme Coin Trust Checks: Costco Cat ($CCAT)".
- Today's auto-post LIVE and good: /post/mint-freeze-authority-check-costco-cat-ccat (title 58, meta 140, CA + NFA, self-canonical).
- Wix connector WORKS again (List Draft Posts OK): 0 unpublished drafts.
- NEW since sweep #5 (not made by me; likely Kepler #2's Symphony session or Mike): homepage title changed "Costco Cat ($CCAT) | Solana Meme Coin With $COST Rewards" (56) -> "Costco Cat ($CCAT): Solana Meme Coin" (36); meta 152 -> "Costco Cat ($CCAT) is a Solana meme coin with a publicly named lead developer. Verify the contract yourself. NFA." (113). Homepage T1 blog-guide line ("New to Costco Cat ($CCAT)? Start with...") is LIVE with links to how-to-buy + which-ccat. Lead Dev alt now "Mike Graham, publicly named lead developer of Costco Cat ($CCAT)" (T4 done). Build Trust post retitled.
- Still broken: 6 feature-page galleries, 12 images each alt="" (T2).
- PageSpeed / Search Console: not checked (no connector).

### Suggestions sent to Mike (ranked)
1. Homepage SEO title -> "Costco Cat ($CCAT): Solana Meme Coin With $COST Rewards" (55); meta -> "Costco Cat ($CCAT) is a Solana meme coin with $COST rewards for holders and a publicly named lead dev. Verify the contract yourself. NFA." (137). Asked whether today's shorter version was deliberate.
2. Thu auto-post topic (none pinned): "Solana Wallet Safety for Costco Cat ($CCAT) Holders" (51); meta "How to keep Costco Cat ($CCAT) safe in a Solana wallet: seed phrase rules, fake-token and drainer red flags, and how to check the real contract. NFA." (149).
3. Carry-over: gallery alt text (T2) via browser.
Status: awaiting Mike's answer.

### Oct 28 ~6:50 PM PT: applied Mike's approval ("Suggestions", t669u, ~6:43 PM PT)
1. Homepage SEO (STATIC_PAGE c1dmp) via Wix Set Item SEO Tags, publish true; full tag set resent, only title + meta description changed (og/schema untouched). Backup: backups/home_seo_pre_1028_1845.json.
   - title: "Costco Cat ($CCAT): Solana Meme Coin With $COST Rewards"
   - meta: "Costco Cat ($CCAT) is a Solana meme coin with $COST rewards for holders and a publicly named lead dev. Verify the contract yourself. NFA."
   - VERIFIED LIVE: curl https://www.costcocat.com shows both exactly (sweep_1028/home_post_seo.html).
   - Note: og:description still the old text ("renounced mint and freeze authority, a publicly named dev...") and FAQ schema still says "publicly named". Not changed (not in scope); suggest later.
2. next_blog_topic.md: Topic 3 "Solana Wallet Safety for Costco Cat ($CCAT) Holders" pinned, status unused, for Thu Oct 29 10 AM PT auto-post (CA, not-affiliated line, How to Buy + Which CCAT links required).
3. browser_seo_tasks.md T2: marked approved by Mike Oct 28, run after reset. Not started.

### 2026-10-28 ~8:20 PM PT: post-reset re-check (no site changes)
- Live curl (cache-busted) + Portfolio API read-only (List Projects / List Project Items). Artifacts: sweep_1028b/.
- Browser tasks: T1, T3, T4, T5 and F1 are LIVE (not done by me in this pass; source not logged). T2 open on 5 projects (12x alt="" each). publicly-named-developer-showcase: cover = Mike portrait, 0 gallery items. T6 optional still open.
- "publicly named" still on site: homepage (8 hits incl. og:description, FAQ schema, Lead Dev alt), publicly-named-dev project title/slug/cover alt. NOT changed, awaiting Mike.
- No approved non-browser SEO items pending. Topic 3 (Wallet Safety) pinned for Thu Oct 29 10 AM auto-post.
- Backups of these notes: backups/browser_seo_tasks_before_status_*.md, backups/seo_sweeps_before_*.md.

## 2026-10-29 (Thu) ~6:45 PM PT — sweep #7
Raw audit: /workspace/wix/sweep_1029/run.log (+ audit.json, links.json)

### Wix health check
- Home, /blog, /portfolio, /portfolio-collections/portfolio (canonical -> /portfolio), all 13 posts, all 6 feature pages: HTTP 200, no Wix error / not-published pages. sitemap.xml 200.
- Today's auto-post LIVE and good: /post/solana-wallet-safety-costco-cat-ccat (title 51, meta 149, self-canonical, og:image = CCAT art 19910a3f, CA + NFA, HowTo + FAQPage schema). Shows on /blog and in other posts' Recent posts.
- Sweep #6 homepage title/meta still LIVE ("Costco Cat ($CCAT): Solana Meme Coin With $COST Rewards" / 137-char meta). H1 now matches the title.
- Wix connector OK: List Draft Posts (UNPUBLISHED) = 0 drafts.
- Still open: 5 feature pages render 12 gallery images each with alt="" (T2, approved Oct 28, browser run not done). publicly-named-dev page has no gallery (fine).
- PageSpeed / Search Console: not checked (no connector).

### SEO findings
- Titles 40–58, metas 109–152, all self-canonical, no noindex, 0 empty alt on home/blog/posts.
- NEW: Trading Links feature page (direct-token-trading-interface, title "Buy Costco Cat ($CCAT) on Solana: Trading Links") body is one sentence ("A simple trading interface ... built for ease of use and security"), no contract address even though it's buy content, no link to the How to Buy guide. Other feature pages without CA in body: community, holder rewards, analytics, publicly-named-dev (not buy content, lower priority).
- No unused topic left in next_blog_topic.md (Topic 3 used today), so Fri Oct 30 auto-post has nothing pinned.
- Old Sept posts (Join Community, Build Trust) still generic body (carried, low priority).

### Suggestions sent to Mike (ranked)
1. Fri auto-post topic: "What Does Publicly Named Dev Mean in Crypto? Costco Cat ($CCAT)" (55); meta "What a publicly named dev means in crypto, why a publicly named developer matters for meme coins, and what it can't promise. With Costco Cat ($CCAT). NFA." (146); slug what-does-publicly-named-dev-mean-in-crypto (404, free). Target "what does publicly named dev mean in crypto" / "publicly named dev meaning" (seo_targets.md website item 4). Links to Meet the Publicly Named Dev, Which CCAT, How to Buy.
2. Trading Links feature page description -> "Buy Costco Cat ($CCAT) on Solana through its official EmberCurve token page. Before you trade, check the full contract address character by character: EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH. New to Solana? Follow our step-by-step guide, How to Buy Costco Cat ($CCAT) on Solana. Costco Cat ($CCAT) is not affiliated with Costco Wholesale. Crypto is high risk. NFA."
3. Carry-over: T2 gallery alt text (approved) still needs the browser run.
Status: awaiting Mike's answer.

## 2026-10-30 (Fri) ~8:10-8:25 AM PT: Mike approved "Yes do it all. All suggestions" (8:05 AM PT)
- Sweep #7 item 1 LIVE: /post/what-does-publicly-named-dev-mean-in-crypto ("What Does a Publicly Named Dev Mean in Crypto? Costco Cat ($CCAT)"), today's daily post. 200, title/meta/og:image/canonical/CA/NFA verified; 0 "publicly named"/"KYC" in visible text.
- Sweep #7 item 2 LIVE: Trading Links description = approved text; + 4 details links (rev 14 -> 15). Live 200, CA present, old sentence gone.
- Internal links LIVE: 11 posts got a "Related guides" list (UPDATE_PUBLISH); 5 feature pages got link details. All verified on live HTML.
- Binance hack safety post saved as DRAFT eb3910b4 (not published).
- Four waiting drafts: none exist in Wix (0 drafts). Asked parent to clarify.
- Plan for Sat: plan/seo_rampup_1030.md

## 2026-10-30 (Fri) ~6:45 PM PT — sweep #8
Raw audit: /workspace/wix/sweep_1030/run.log (+ audit.json, links.json)

### Wix health check
- Home, /blog, /portfolio, /portfolio-collections/portfolio (canonical -> /portfolio), all 14 posts, all 6 feature pages: HTTP 200, no Wix error / not-published pages. sitemap.xml 200, robots.txt 200. /faq 404 (expected). 23 internal links checked, 0 broken.
- This morning's changes still LIVE: Topic 4 post /post/what-does-publicly-named-dev-mean-in-crypto (title 57, meta 136, self-canonical, CA + NFA); Trading Links page rewrite (CA present); "Related guides" block spot-checked on 3 posts (present).
- Homepage title/meta from sweep #6 still live. 0 empty alt on home, blog, all posts.
- Wix connector OK (siteId = metaSiteId b9b91998-...; the 58c24cf6 id 404s). Drafts: 1 UNPUBLISHED = Binance hack post eb3910b4 (expected, awaiting Mike).
- Still open: 5 feature pages render 12 gallery images each with alt="" (T2, approved Oct 28, browser run not done).
- PageSpeed / Search Console: not checked (no connector; Sat plan item 3).

### SEO findings
- Titles 40–58, metas 109–152, all self-canonical, no noindex. Freshness good (posts Oct 28, 29, 30).
- No topic pinned for Sat Oct 31 auto-post (only candidate = Binance draft, needs Mike's OK + fact re-check).
- Homepage FAQ has no "Is it on Binance?" entry, which fits the current Binance scam wave (Sat plan item 1).

### Suggestions sent to Mike (ranked)
1. Sat Oct 31 post: publish the Binance hack draft (re-check figures first), OR new topic "How to Spot a Rug Pull on Solana: Costco Cat ($CCAT) Guide" (58); meta "Simple checks to spot a rug pull on Solana: mint and freeze authority, liquidity, top holders and lookalike contracts. With Costco Cat ($CCAT). NFA."; slug how-to-spot-a-rug-pull-solana (404, free). Targets "how to spot a rug pull meme coin" / "rug pull check solana" (seo_targets.md).
2. Homepage FAQ entry (Editor): Q "Is Costco Cat ($CCAT) on Binance?" A "No. Costco Cat ($CCAT) launched on EmberCurve and trades on Solana. It isn't listed on Binance, so treat any "Binance listing" or "refund" message about $CCAT as a scam. Always check the contract: EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH. Costco Cat ($CCAT) is not affiliated with Costco Wholesale. NFA." (Mike to confirm no exchange listing.)
3. Carry-over: T2 gallery alt text (approved) still needs the browser run.
Status: awaiting Mike's answer.

## 2026-10-31 (Sat) ~6:35 PM PT — sweep #9
Raw audit: /workspace/wix/sweep_1031/run.log (+ audit.json, links.json, rug*.html)

### Wix health check
- Home, /blog, /portfolio, /portfolio-collections/portfolio (canonical -> /portfolio), all 15 posts, all 6 feature pages: HTTP 200, no Wix error / not-published pages. sitemap.xml 200, robots.txt 200. /faq 404 (expected). 23 internal links, 0 broken.
- Today's auto-post /post/how-to-spot-a-rug-pull-solana returned 404 ONCE on the first pass (transient/CDN); 3 cache-busted retries + second full pass all 200. Title 53, meta 148, self-canonical, CA present, 0 empty alt, top of /blog, in blog-posts sitemap. OK.
- Earlier changes still live (homepage title/meta from sweep #6, Trading Links rewrite, Related guides).
- Wix connector OK: 2 UNPUBLISHED drafts, both expected: NFT landing review copy 030e5bb8 (do not auto-publish) and Binance hack post eb3910b4 (awaiting Mike).
- Still open: 5 feature pages, 12 gallery images each alt="" (T2, approved Oct 28, browser run not done).
- PageSpeed / Search Console: not checked (no connector).

### SEO findings
- Titles 40–59, metas 109–152, all self-canonical, no noindex, 0 empty alt on home/blog/posts. Freshness good (posts Oct 29, 30, 31).
- Homepage og:description (social share text) still old: "...renounced mint and freeze authority, a publicly named dev and $COST rewards for holders. Verify the contract here." Doesn't match the approved meta.
- No NFT content live yet (only the unpublished draft). No topic pinned for Sun Nov 1.

### Suggestions sent to Mike (ranked)
1. Sun Nov 1 post (NFT keyword "meme coin vs nft"): "Meme Coin vs NFT: What's the Difference? Costco Cat ($CCAT)" (59); meta "Meme coin vs NFT in plain words: one is a token you trade, the other is a one-of-a-kind collectible. Plus the Costco Cat ($CCAT) NFT plan. NFA."; slug meme-coin-vs-nft-costco-cat-ccat (404, free). Mint date "announced soon", no mint link/price.
2. Homepage og:description -> same as approved meta: "Costco Cat ($CCAT) is a Solana meme coin with $COST rewards for holders and a publicly named lead dev. Verify the contract yourself. NFA." (137)
3. Carry-over: T2 gallery alt text (approved) still needs the browser run.
Status: awaiting Mike's answer.

## 2026-10-31 (Sat) ~7:20-7:45 PM PT: Mike approved "Do all seo ideas" (t820u, 7:19 PM PT), sweep #9 items 1-3
Raw: /workspace/wix/sweep_1031b/ (cache-busted live HTML). Backups: backups/next_blog_topic_before_1031b.md, backups/seo_sweeps_before_1031b.md; homepage tags before the change are in this entry (only og:description differed).
- Item 1 PINNED: Topic 6 "Meme Coin vs NFT: What's the Difference? Costco Cat ($CCAT)" in next_blog_topic.md for the Sun Nov 1, 10 AM PT auto-post. Slug meme-coin-vs-nft-costco-cat-ccat still free (404). Not published.
- Item 2 LIVE: homepage (STATIC_PAGE c1dmp) og:description set via Item SEO Tags API (GET, then PATCH with full tag set, only og:description changed, publish:true). Old: "...renounced mint and freeze authority, a publicly named dev and $COST rewards for holders. Verify the contract here." Live source verified: og:description = new text exactly; twitter:description mirrors it. og:title / twitter:title = "Costco Cat ($CCAT): Solana Meme Coin With $COST Rewards" (no "publicly named").
  - NOT changed, report only: the homepage still says "publicly named" 5-6 times outside the share tags: FAQ JSON-LD answer "lead developer is publicly named", body copy "a publicly named dev, disabled mint and freeze authority", "Our publicly named dev shows up every day", and lead dev image alt "Mike Graham, publicly named lead developer of Costco Cat ($CCAT)".
- Item 3 NO API CHANGE: the Portfolio items API shows all 30 gallery items (5 projects x 6) already have the approved altText. The live pages still render 12 <img alt=""> each (Pro Gallery blurred server-rendered images ignore item alt). Browser plan: gallery_alt_plan.md (a site publish may be needed and needs Mike's OK).

## 2026-10-31 (Sat) ~7:35-7:50 PM PT: homepage "publicly named" cleanup (Mike "Yes", 7:31 PM PT; full publish OK'd 7:32 PM PT, parent runs it)
Backups: backups/home_seo_tags_before_publicly_named_fix_1031.txt (full c1dmp SEO tags), backups/home_live_before_publicly_named_fix_1031.html (live HTML before).
- FAQ JSON-LD answer: CHANGED + LIVE via the Item SEO Tags API (GET, then PATCH with the full tag set, only that answer changed, publish:true on page tags only, no site publish). New: "Costco Cat ($CCAT) has a publicly named lead developer, Mike Graham, a crypto developer with 12 years of experience who is in his fourth market cycle. His X, YouTube, TikTok and LinkedIn accounts are linked in the site footer." API read-back: 0 "publicly named" in tags; the new text is in the live HTML.
- Body line 1 ("a publicly named dev, disabled mint..."), body line 2 ("Our publicly named dev shows up every day"), and lead dev photo alt ("Mike Graham, publicly named lead developer of Costco Cat ($CCAT)"): NOT changed. These are Editor elements with no REST API (Wix docs only offer alt *suggestions*, Pro Gallery and Portfolio item APIs; nothing for Editor text or image elements). They're not saved anywhere yet, so a publish alone won't fix them. Steps: homepage_publicly_named_editor_plan.md.
- Live cache-busted curl after the change: 5 case-insensitive "publicly named" left (was 6): body 1 x1, body 2 x1, photo alt x2 (img alt + page data JSON), and 1 in the VISIBLE FAQ text box (Editor, same old answer text). Total Editor spots: 4 (see plan).
- Site publish API exists: POST https://www.wixapis.com/site-publisher/v1/site/publish (site scope, no body). Docs warn it can fail with SITE_IS_NOT_DEFINED_AS_PUBLISHABLE for non-template/non-headless sites, so it may not work on this Editor site. Not called.

## 2026-11-01 (Sun) ~6:40 PM PT — sweep #10
Raw audit: /workspace/wix/sweep_1101/run.log (+ audit.json, links.json, home.html, nft.html)

### Wix health check
- Home, /blog, /portfolio, /portfolio-collections/portfolio (canonical -> /portfolio), all 16 posts, all 6 feature pages, NEW /nft-collection: HTTP 200, no Wix error / not-published pages. sitemap.xml 200 (pages-sitemap now lists /nft-collection), robots.txt 200. /faq 404 (expected). Internal links: 0 broken.
- Today's auto-post /post/meme-coin-vs-nft-costco-cat-ccat LIVE: title 61 ("...? | Costco Cat ($CCAT)"), meta 143, self-canonical, CA + NFA, 0 empty alt, cover alt OK.
- NEW since sweep #9 (not done by me; Mike/Editor): /nft-collection static page LIVE ("Costco Cat ($CCAT) NFT: 250-Piece Solana Cat PFP Collection", 59; meta 147; self-canonical; in nav menu; "mint date announced soon", no date/price number; not-affiliated + NFA present; links to Telegram, X, How to Buy, Wallet Safety, What Is). Issues: 5 of 6 NFT image alts start with leftover layout labels ("GOLD CROWN CAT (top left):\n...", "DIAMOND PARTY HAT CAT (top right):", "SUNGLASSES ORANGE CAT (bottom left):", "LASER EYES TOQUE CAT (bottom middle):", "SOLANA GLASSES CAT (bottom right):"); no link to the Meme Coin vs NFT post; no JSON-LD; H1 has stray zero-width characters.
- Homepage "publicly named" cleanup now fully LIVE: 0 "publicly named" on homepage (cache-busted); lead dev alt = "Mike Graham, publicly named lead developer of Costco Cat ($CCAT)".
- T2 gallery alt now RESOLVED live: all 5 feature pages render 15 imgs, 0 empty alt (alt = project title, repeated).
- Sweep #9 og:description still live.
- Wix connector OK: 2 UNPUBLISHED drafts, both expected: NFT review copy 030e5bb8 (now superseded by the live /nft-collection page; keep unpublished to avoid duplicate content) and Binance hack eb3910b4 (awaiting Mike).
- PageSpeed / Search Console: not checked (no connector).

### SEO findings
- Titles 40–61, metas 109–152, all self-canonical, no noindex. Freshness good (posts Oct 30, 31, Nov 1).
- Still "publicly named" (previously flagged, awaiting Mike, not re-suggested): /portfolio meta "publicly named developer profile", publicly-named-developer-showcase title/slug, Solana Cat post meta, Meet the Publicly Named Dev post.
- No topic pinned for Mon Nov 2.

### Suggestions sent to Mike (ranked)
1. Mon Nov 2 post (NFT hype, terms "phantom wallet nft not showing" / "how to buy nft on phantom wallet" from kw_nft): "How to Find NFTs in Phantom Wallet: Costco Cat ($CCAT)" (54); meta "Phantom wallet NFT not showing? How to find, hide and protect Solana NFTs safely, and how to spot fake airdrops. With Costco Cat ($CCAT). NFA." (142); slug phantom-wallet-nft-guide-costco-cat-ccat (404, free). Link /nft-collection, Wallet Safety, Which CCAT. Mint date "announced soon", no date/price/mint link.
2. /nft-collection image alts: drop the leftover labels so each alt starts "Costco Cat ($CCAT) NFT #..." (Editor; 5 images).
3. /nft-collection: add a line "New to NFTs? Read Meme Coin vs NFT: What's the Difference?" linking /post/meme-coin-vs-nft-costco-cat-ccat.
Status: awaiting Mike's answer.

## 2026-11-05 (Wed) ~6:40 PM PT — sweep #11
Raw audit: /workspace/wix/sweep_1105/ (home.html, nft.html, hr.html, port.html, sitemap xmls)
Note: no sweep entries logged for Nov 2–4 (gap after #10 on Nov 1); live state below.

### Wix health check
- Home, /blog, /portfolio, /portfolio-collections/portfolio, /nft-collection, all 18 posts, all 6 feature pages: HTTP 200, no Wix error / not-published pages. sitemap.xml 200 (5 child sitemaps: 18 posts, 6 projects, 1 collection, 4 pages incl. /nft-collection), robots.txt 200. /faq 404 (expected).
- False positive: grepping page HTML for "error" flagged home/portfolio/blog once; explicit unpublished/error-page strings = 0.
- Today's auto-post LIVE and good: /post/what-is-a-ccat-meme-coin-costco-cat (firstPublished 2026-11-05T17:16Z ≈ 9:16 AM PT; title 48, meta ~140 truncated at "Costc", self-canonical, CA + NFA + not-affiliated, 0 empty alt). Also live since last logged sweep: /post/phantom-wallet-nft-guide-costco-cat-ccat (Nov 2).
- Sweep #10 NFT fixes now LIVE: /nft-collection alts all start "Costco Cat ($CCAT) NFT #…" (no leftover GOLD CROWN / position labels in alt); meme-coin-vs-nft internal link present; title "Costco Cat ($CCAT) NFT: Hand-Drawn Solana Cat PFP Collection"; H1 clean. No CollectionPage JSON-LD yet (low priority).
- Feature-page galleries: 0 empty alt on all 6 projects (T2 still resolved).
- Homepage "publicly named" cleanup still LIVE (0 "publicly named" on home).
- NEW REGRESSION (site pages lastmod 2026-11-03; not made by this sweep): homepage <title> changed from approved "Costco Cat ($CCAT): Solana Meme Coin With $COST Rewards" (55) → "Costco Cat ($CCAT) | Solana Cat Meme Coin & NFTs" (48). Meta description changed from approved 137-char NFA/$COST text → "Costco Cat is a community-built Solana cat meme coin with an NFT collection, built on trust by a public dev. Join $CCAT today." (126) — missing "($CCAT)", $COST, not-affiliated, and NFA; soft CTA "Join $CCAT today." og:description + twitter:description still the good approved text.
- Wix connector OK (siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb). Drafts: 2 UNPUBLISHED, both expected — NFT review copy 030e5bb8 (superseded by live /nft-collection; keep unpublished) and Binance hack eb3910b4 (awaiting Mike).
- PageSpeed / Search Console: not checked (no connector).
- Freshness: good (posts Nov 1, 2, 5). No unused topic pinned for Thu Nov 6 auto-post.

### SEO findings
- Titles/metas mostly 40–61 / ~109–152; all checked URLs self-canonical, no noindex; 0 empty alt on home, blog posts, feature pages, NFT page.
- Portfolio /portfolio meta still says "publicly named developer profile" (carried; previously flagged, not re-pushed hard until now). publicly-named-developer-showcase project title/slug and a few older posts still use "publicly named" in titles (awaiting Mike; not re-suggested as a bulk rename).
- Content calendar remaining (game plan): #7 rewards-in-another-token, #8 reflection vs tax-funded rewards, #9 Mike cycles, #11 graduation, #12 transparency report.
- Brand check on new homepage meta: fails Mike's rules (no ($CCAT) spelling, no NFA, no not-affiliated line).

### Suggestions sent to Mike (ranked)
1. Homepage SEO title + meta (API Item SEO Tags on STATIC_PAGE c1dmp; keeps the NFT angle from the Nov 3 edit, restores brand rules):
   - title: "Costco Cat ($CCAT): Solana Cat Meme Coin and NFTs" (49)
   - meta: "Costco Cat ($CCAT): Solana cat meme coin with $COST rewards and NFTs. Publicly named lead dev. Not affiliated with Costco Wholesale. NFA." (118)
2. Thu Nov 6 auto-post topic (game plan #8, pin only): "Reflection Tokens vs Tax-Funded Rewards: Costco Cat ($CCAT)" (58); meta "Reflection tokens vs tax-funded rewards on Solana, and how Costco Cat ($CCAT) pays $COST from the 2% tax by balance. Not guaranteed. NFA." (133); slug reflection-tokens-vs-tax-rewards-costco-cat (404, free). Body: CA, Ember reward wording (top 2,000 / 0.005% / creator bag excluded / not guaranteed), not-affiliated, NFA; links to Holder Rewards + Solana Meme Coin Rewards post + Token Hub.
3. /portfolio meta: replace "publicly named developer profile" → "publicly named lead developer profile" (exact proposed meta: "Everything built for Costco Cat ($CCAT) holders: the token hub, holder rewards, live analytics, trading links and the publicly named lead developer profile.").
Status: awaiting Mike's answer.

### 2026-11-05 ~7:46–7:48 PM PT: Mike approved "Do all changes" (t1246u / ~7:45 PM PT), sweep #11 items 1–3
Raw: /workspace/wix/sweep_1105_apply/ (live home.html, port.html, slug_check.html, apply_summary.json). Backups: backups/next_blog_topic_before_1105_apply.md, backups/seo_sweeps_before_1105_apply.md.

1. Homepage SEO LIVE (STATIC_PAGE c1dmp via Item SEO Tags API: GET then PATCH full tag set, only title + meta description changed; publish:true). og:description left as the already-good approved text.
   - Before title: "Costco Cat ($CCAT) | Solana Cat Meme Coin & NFTs"
   - Before meta: "Costco Cat is a community-built Solana cat meme coin with an NFT collection, built on trust by a public dev. Join $CCAT today."
   - After title: "Costco Cat ($CCAT): Solana Cat Meme Coin and NFTs"
   - After meta: "Costco Cat ($CCAT): Solana cat meme coin with $COST rewards and NFTs. Publicly named lead dev. Not affiliated with Costco Wholesale. NFA."
   - LIVE verified (cache-busted + Googlebot): title + meta exact; og:description still the good text; "Join $CCAT today" gone; not-affiliated present. Organization + FAQ JSON-LD untouched.

2. Topic 9 PINNED only (not published): "Reflection Tokens vs Tax-Funded Rewards: Costco Cat ($CCAT)" in next_blog_topic.md for Fri Nov 6, 10 AM PT auto-post. Meta + slug reflection-tokens-vs-tax-rewards-costco-cat (404 now, free). Required body: CA, Ember reward wording (top 2,000 / 0.005% / creator bag excluded / by balance / not guaranteed), not-affiliated top+end, NFA; links to Holder Rewards + Token Hub. Sitemap newest post still /post/what-is-a-ccat-meme-coin-costco-cat (Nov 5); no reflection post live.

3. /portfolio meta LIVE (STATIC_PAGE aerot via Item SEO Tags API: GET then PATCH full tag set; publish:true). Title unchanged. Meta "publicly named developer profile" → "publicly named lead developer profile". og:description had the identical publicly named phrase, so it was updated to the same new meta (otherwise share tags would still say publicly named).
   - After meta: "Everything built for Costco Cat ($CCAT) holders: the token hub, holder rewards, live analytics, trading links and the publicly named lead developer profile."
   - LIVE verified (cache-busted + Googlebot): meta + og:description exact; title unchanged. Other "publicly named" on /portfolio HTML remains from the publicly-named-developer-showcase project card/title (out of scope; not renamed).

No new blog post published tonight. No site-wide publish beyond the two page SEO publishes above.

## 2026-11-06 (Fri) ~6:45 PM PT — sweep #12
Raw audit: /workspace/wix/sweep_1106/ (REPORT.md, seo_extract.json, health.json, drafts.json, suggestions.json, curl_*.body, sitemap_*.xml)

### Wix health check
- Home, /blog, /portfolio, /portfolio-collections/portfolio (301→/portfolio), /nft-collection, all 19 posts, all 6 feature pages: HTTP 200, no Wix error / not-published pages. sitemap.xml 200 (5 child sitemaps: 19 posts, 6 projects, 1 collection, 4 pages), robots.txt 200. /faq 404 (expected).
- Today's auto-post LIVE and good: /post/reflection-tokens-vs-tax-rewards-costco-cat (firstPublished 2026-11-06T17:22Z ≈ 10:22 AM PT; title 59, meta 137, self-canonical, CA + NFA + not-affiliated, 0 empty alt).
- Sweep #11 applied changes still LIVE exact: homepage title "Costco Cat ($CCAT): Solana Cat Meme Coin and NFTs" (49); homepage meta "Costco Cat ($CCAT): Solana cat meme coin with $COST rewards and NFTs. Publicly named lead dev. Not affiliated with Costco Wholesale. NFA." (137); og:description still the good approved text; /portfolio meta "publicly named lead developer profile" (no "publicly named developer profile" in meta).
- Homepage: 0 "publicly named", 0 Kirkland, 0 "100% of creator", H1 "COSTCO CAT ($CCAT): SOLANA MEME COIN WITH $COST REWARDS", 0/13 empty alt.
- Feature-page galleries: 0 empty alt on all 6 projects.
- Wix connector OK (siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb). Drafts: 2 UNPUBLISHED, both expected — NFT review copy 030e5bb8 (superseded by live /nft-collection; keep unpublished) and Binance hack eb3910b4 (awaiting Mike). Reflection is PUBLISHED (not a draft).
- PageSpeed / Search Console: not checked (no connector).
- Freshness: good (posts Nov 2, 5, 6). No unused topic pinned for Sat Nov 7 auto-post.

### SEO findings
- Titles/metas mostly good; all checked URLs self-canonical, no noindex; 0 empty alt on home, blog, posts, feature pages, NFT page.
- Remaining visible "publicly named": publicly-named-developer-showcase project title ("Publicly Named Dev Meme Coin: Meet the Costco Cat ($CCAT) Dev") + portfolio collection description still says "the publicly named developer" (meta already fixed in #11). Slug left as search-term pattern (same as the publicly-named-dev blog post).
- Phantom post title live is 63 chars ("Phantom Wallet NFT Not Showing? Find Yours | Costco Cat ($CCAT)") — slightly long; not prioritized tonight.
- Content calendar remaining (game plan): #7 rewards-in-another-token, #9 Mike cycles, #11 graduation, #12 transparency report. #8 reflection DONE today.

### Suggestions sent to Mike (ranked)
1. Sat Nov 7 auto-post topic (game plan #9, pin only): "Four Market Cycles, Publicly Named Dev: Costco Cat ($CCAT)" (58); meta "What four crypto market cycles mean for meme coins, via Costco Cat ($CCAT)'s publicly named lead developer. NFA." (112); slug four-market-cycles-costco-cat-ccat (404, free). Body: CA, publicly named (never publicly-named/KYC in copy), not-affiliated, NFA; links to What Does a Publicly Named Dev Mean + Dev showcase + Rug Pull guide.
2. Publicly Named feature cleanup: project title "Publicly Named Dev Meme Coin: Meet the Costco Cat ($CCAT) Dev" → "Meet the Publicly Named Lead Dev of Costco Cat ($CCAT)" (54); slug unchanged. Collection description → "Explore Costco Cat ($CCAT) features: the token hub, $COST holder rewards, live price stats, trading links, community channels and the publicly named lead developer." (164).
3. Queue game plan #7 (after #9): "Why Rewards in Another Token? Costco Cat ($CCAT) and $COST" (58); meta "Why Costco Cat ($CCAT) pays $COST rewards from the 2% tax instead of reflecting the same token. Paid by balance. Not guaranteed. NFA." (133); slug rewards-paid-in-another-token-costco-cat (404, free). Complements today's reflection post; Ember wording; never "100% of creator tax…".
Status: awaiting Mike's answer.

### 2026-11-06 ~7:15–7:25 PM PT: Mike approved "Do all seo changes suggested" (t1355u), sweep #12 items 1–3
Raw: /workspace/wix/seo1106_apply/ (backup_before.txt = API state before; live html after). Drafts: /workspace/wix/blog1107/. Backups: backups/next_blog_topic_before_1106_apply.md, backups/seo_sweeps_before_1106_apply.md.
2. APPLIED LIVE (Portfolio API, GET then PATCH with revision): project 89fc7179-589c-453d-bc71-768a72fdef43 title + SEO title tag "Publicly Named Dev Meme Coin: Meet the Costco Cat ($CCAT) Dev" -> "Meet the Publicly Named Lead Dev of Costco Cat ($CCAT)" (rev 9->10; slug publicly-named-developer-showcase, description, cover, details unchanged). Collection 2431d2bf-a616-45ae-85e9-27921bb6e640 description + SEO meta description -> "...community channels and the publicly named lead developer." (rev 5->6; title/slug/canonical unchanged). Live verified (Googlebot, cache-busted): project <title> new text; /portfolio contains new collection description.
1. DRAFT (UNPUBLISHED): abe3f7e9-10e6-432e-84ec-9cdf180e9dcf "Four Market Cycles, Publicly Named Dev: Costco Cat ($CCAT)", slug four-market-cycles-costco-cat-ccat. Queued as Topic 10 (next priority, Sat Nov 7).
3. DRAFT (UNPUBLISHED): 1de5b8cb-c049-4893-af72-04ab3545b9fc "Why Rewards in Another Token? Costco Cat ($CCAT) and $COST", slug rewards-paid-in-another-token-costco-cat. Queued as Topic 11.
NFT 030e5bb8 and Binance eb3910b4 untouched, still UNPUBLISHED. Nothing published to the blog.

## 2026-11-07 (Sat) ~6:45 PM PT — sweep #13
Raw audit: /workspace/wix/sweep_1107/ (seo_extract.json, curl_*.body/hdr, sitemap_*.xml)

### Wix health check
- Home, /blog, /portfolio, /portfolio-collections/portfolio (canonical → /portfolio), /nft-collection, all 20 posts, all 6 feature pages: HTTP 200, no Wix error / not-published pages. sitemap.xml 200 (5 child sitemaps: 20 posts, 6 projects, 1 collection, 4 pages incl. /nft-collection), robots.txt 200. /faq 404 (expected). All 32 sitemap URLs 200.
- Today's auto-post LIVE and good: /post/four-market-cycles-costco-cat-ccat (firstPublished 2026-11-07T17:22:56Z ≈ 10:23 AM PT; title 58, meta 112 exact approved text including NFA, self-canonical, CA + NFA + not-affiliated, og:image + og:image:alt present, listed on /blog, in blog-posts sitemap). First uncached-looking fetch returned a stale Cloudflare 404 (cf-cache-status UPDATING, age 84722s, x-wix-custom-error-page); cache-bust, Googlebot, and a later plain HEAD were all 200. Same transient CDN pattern as earlier new posts; not a live outage.
- Sweep #12 applied changes still LIVE exact: homepage title "Costco Cat ($CCAT): Solana Cat Meme Coin and NFTs" (49); homepage meta the approved 137-char NFA/$COST/not-affiliated text; og:description still the good approved text; /portfolio meta "publicly named lead developer profile"; collection description "…community channels and the publicly named lead developer."; publicly-named-developer-showcase title "Meet the Publicly Named Lead Dev of Costco Cat ($CCAT)" (54, slug unchanged).
- Homepage: 0 "publicly named", 0 Kirkland, 0 "100% of creator", H1 "COSTCO CAT ($CCAT): SOLANA MEME COIN WITH $COST REWARDS", 13/13 images have alt (0 empty). Organization + FAQPage + WebSite schema live.
- Feature-page galleries: no empty alt found on checked pages. NFT page alts still start "Costco Cat ($CCAT) NFT #…" (no leftover layout labels); no CollectionPage JSON-LD (low priority, carried).
- Wix connector OK (siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb). 20 published posts. Drafts: 3 UNPUBLISHED — Topic 11 rewards draft 1de5b8cb-c049-4893-af72-04ab3545b9fc (approved Nov 6, unused, queued for the next auto-post); NFT review copy 030e5bb8 (superseded by live /nft-collection; keep unpublished); Binance hack eb3910b4 (awaiting Mike).
- PageSpeed / Search Console: not checked (no connector).
- Freshness: good (posts Nov 5, 6, 7). Topic 11 draft is the unused next auto-post (Sun Nov 8). No topic pinned yet for Mon Nov 9.

### SEO findings
- Titles/metas mostly 40–60 / ~112–156; all checked live URLs self-canonical, no noindex. Phantom post title still 63 chars ("Phantom Wallet NFT Not Showing? Find Yours | Costco Cat ($CCAT)").
- NEW: /blog has no H1 (title/meta otherwise good).
- Remaining "publicly named" is in older slugs/internal links (meet-the-publicly-named-dev, what-does-publicly-named-dev-mean-in-crypto, publicly-named-developer-showcase) used as search-term slugs; not re-suggested as a bulk rename.
- Content calendar remaining (game plan): #7 rewards-in-another-token (draft ready, next auto-post), #11 graduation (only when near graduation; not suggested), #12 transparency report.

### Suggestions sent to Mike (ranked)
1. Mon Nov 9 auto-post topic (game plan #12, pin only): "Costco Cat ($CCAT) Transparency Report: On-Chain Checks" (55); meta "How to check Costco Cat ($CCAT) yourself: the Solana contract, mint and freeze authority, and $COST holder rewards. Not guaranteed. NFA." (136); slug costco-cat-transparency-report-on-chain (404, free). Body: CA, Ember reward wording (top 2,000 / 0.005% / creator bag excluded / by balance / 15% at bond / not guaranteed), publicly named (never publicly-named/KYC in copy), not-affiliated, NFA; links to Token Hub, Which CCAT, Mint and Freeze, Holder Rewards, Rug Pull guide.
2. /blog H1 (Editor; page currently has none): "Costco Cat ($CCAT) Blog: News, Guides and Updates" (49), matching the existing title.
3. Phantom post title (63 → 50): "Phantom Wallet NFT Not Showing? Find Yours | Costco Cat ($CCAT)" → "Phantom Wallet NFT Not Showing? Costco Cat ($CCAT)". Slug unchanged.
- Note to Mike: Sun Nov 8 10 AM auto-post should publish the already-approved Topic 11 draft "Why Rewards in Another Token? Costco Cat ($CCAT) and $COST" (1de5b8cb); no new approval needed.
Status: awaiting Mike's answer.

## 2026-11-07 approved execution follow-up (America/Dawson_Creek UTC-7)
Approval: Mike t1522u, “All of them in the order”, 6:55 PM.
1. DONE: Topic 12 appended once to next_blog_topic.md as Monday Nov 9 PIN ONLY, exact approved title/meta. No Wix draft created or published. Full original file retained as exact prefix; Topic 11 unchanged and still first unused. Backup: backups/next_blog_topic_before_1107_approved.md; proof: sweep_1107/pin_apply_proof.json. Live read confirms Sunday draft 1de5b8cb-c049-4893-af72-04ab3545b9fc remains UNPUBLISHED with exact title and meta; editedDate corresponds to Nov 6 7:14 PM America/Dawson_Creek, so no change today.
2. PENDING EDITOR: actual visible /blog H1. Connector search found heading suggestions only, not an Editor element mutation. Site context confirms existing Odeditor site, not headless. Needs parent desktop Editor: select Blog page, add visible Heading 1 above feed, exact text “Costco Cat ($CCAT) Blog: News, Guides and Updates”; check desktop/mobile, publish only scoped change, verify exactly one nonblank H1 live. Official steps: https://support.wix.com/en/article/managing-your-pages-heading-tags . Fresh prechange public HTML saved as sweep_1107/blog_before_approved_h1.html.
3. HELD, not edited: Phantom title until item 2 completed, to preserve requested order. Exact target “Phantom Wallet NFT Not Showing? Costco Cat ($CCAT)”; preserve slug/body/other metadata. No live mutations made.

### Bounded H1 route research follow-up (Nov 7, America/Dawson_Creek UTC-7)
Completed unblock-research: memory + prior local workflows; 3 searches total (2 web, 1 public X); 3 public page reads. No supported connector method found for actual existing Odeditor page-body H1 insertion. Official Item SEO Tags introduction confirms metadata scope, not visible body. Official Editor SDK setProp example requires editor.host() and an existing myElement; it is not a REST endpoint or a capability exposed by the connected tools. General Grok Bot/Wix guide defers capabilities to current connector; X results provided no reproducible H1 method. Prior homepage note explicitly says static text/buttons need Editor, and prior browser task warns Editor publishing pushes other staged changes.
Sources: https://dev.wix.com/docs/api-reference/business-management/seo/item-seo-tags-v1/introduction ; https://dev.wix.com/docs/sdk/host-modules/editor/elements/element/set-prop ; https://botdemolab.com/connectors/wix/ ; https://x.com/VeganReignmaker/status/2114860909646454968 (generic marketing only, no method).
No browser fallback attempted under current connector-use rules. No switch to Harmony, site rebuild, Velo enablement, app installation, injected script, or undocumented/internal API. H1 remains pending and Phantom title held to preserve order; parent must resolve an allowed Editor route or obtain user's decision to defer H1/change order. Earlier Editor preparation is not a claim that browser fallback is permitted. Monday pin remains complete, Sunday unchanged.

## 2026-11-08 (Sun) ~6:45 PM PT — sweep #14
### Wix health check
- 200: /, /portfolio, /blog, sitemap.xml, blog-posts-sitemap.xml (21 posts). /faq is 404 as expected (FAQ lives on the homepage with FAQPage schema; no standalone FAQ page). No breakage.
- Sunday auto-post LIVE: /post/rewards-paid-in-another-token-costco-cat (200, title "Why Rewards in Another Token? Costco Cat ($CCAT) and $COST", meta 133, self-canonical, 1 H1, 8/8 img alt, BlogPosting+FAQPage schema, full CA, not-affiliated present, 0 Kirkland, 0 "100% of creator").
- /blog H1 now LIVE (1 H1): "Costco Cat ($CCAT) Blog: News, Guides and updates" (lowercase "updates" vs approved "Updates"). Pending Editor item from Nov 7 follow-up is DONE. Phantom title hold is now released.
- Homepage: title "Costco Cat ($CCAT): Solana Cat Meme Coin and NFTs", meta 137, 1 H1, 13/13 alt, Organization/Person/FAQPage/WebSite schema, canonical OK. /portfolio: 1 H1, 14/14 alt, meta 156.
- Wix connector: drafts list shows 2 UNPUBLISHED (NFT review copy 030e5bb8 keep unpublished; Binance hack eb3910b4 awaiting Mike). Topic 11 draft now published.
- PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily posts through Nov 8). Mon Nov 9 = Topic 12 transparency report (pinned). Nothing queued for Tue Nov 10.
### Suggestions sent to Mike (ranked)
1. Phantom post title (63 -> 50, slug unchanged): "Phantom Wallet NFT Not Showing? Costco Cat ($CCAT)" (approved Nov 7, was held for H1 order; now unblocked).
2. Tue Nov 10 blog topic (pin only): title "How to See Your $COST Rewards: Costco Cat ($CCAT) Guide" (55); meta "Hold Costco Cat ($CCAT)? How to find $COST rewards in your Solana wallet, paid from the 2% tax by balance. Not guaranteed. NFA." (127); slug how-to-see-cost-rewards-costco-cat-ccat (404, free). Links: Holder Rewards, Phantom guide, Wallet Safety, How to Buy (with full CA).
3. /blog H1 capitalization: "...News, Guides and updates" -> "...News, Guides and Updates" (Editor, tiny).
Status: awaiting Mike's answer.

## 2026-11-09 (Mon) ~6:50 PM PT — sweep #15
Raw audit: /workspace/wix/sweep_1109/ (audit.txt, p*.html, posts.xml)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, sitemap.xml, blog-posts-sitemap.xml, robots.txt, and all 23 sitemap posts (26/26 pages 200). /faq 404 as expected (FAQ lives on homepage with FAQPage schema). No breakage.
- Today's auto-post LIVE: /post/costco-cat-transparency-report-on-chain (title 55, meta 136 exact approved, self-canonical, 1 H1, 6/6 alt, BlogPosting+FAQPage+HowTo schema, full CA, not-affiliated, 0 Kirkland, 0 "100% of creator", 0 publicly named).
- Homepage unchanged and good (title 49, meta 137, 1 H1, 13/13 alt, Org/Person/FAQPage/WebSite schema). /portfolio good. /blog H1 still "...News, Guides and updates" (lowercase u).
- All pages: 0 empty alt, 0 noindex, all self-canonical, 0 Kirkland, 0 "100% of creator".
- Wix connector: 2 UNPUBLISHED drafts, both expected (NFT review copy 030e5bb8 keep; Binance hack eb3910b4 awaiting Mike).
- PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily posts through Nov 9). NOTHING pinned for Tue Nov 10 10 AM auto-post (no Topic 13 in next_blog_topic.md).
### SEO findings
- Sweep #14 suggestions still unanswered: Phantom title still 63 chars; Tue topic not pinned; /blog H1 caps.
- NEW: /post/stay-safe-costco-cat-scam-wallet-safety-guide meta is 163 chars and ends "Not affiliated with Costco." (brand rule wants "Costco Wholesale").
- meme-coin-vs-nft title 61 (minor, not suggested).
### Suggestions sent to Mike (ranked)
1. Tue Nov 10 topic pin (carried from #14): "How to See Your $COST Rewards: Costco Cat ($CCAT) Guide" (55); meta "Hold Costco Cat ($CCAT)? How to find $COST rewards in your Solana wallet, paid from the 2% tax by balance. Not guaranteed. NFA." (127); slug how-to-see-cost-rewards-costco-cat-ccat (404, free).
2. Phantom title -> "Phantom Wallet NFT Not Showing? Costco Cat ($CCAT)" (50; approved Nov 7, hold released; slug unchanged).
3. Wallet safety meta -> "Costco Cat ($CCAT) wallet safety: never share your seed phrase, ignore DMs, use official links, verify the contract. Not affiliated with Costco Wholesale." (154).
- Tiny extra: /blog H1 "updates" -> "Updates" (Editor).
Status: Mike approved all suggestions (t1896u, 6:48 PM PT). Apply results below.

### 2026-11-09 ~6:52–7:00 PM PT: Mike approved "Do all suggestions" (t1896u), sweep #15 items 1–3; item 4 (H1 caps) skipped as instructed
Backups: backups/next_blog_topic_before_1109_sweep15_apply.md, backups/seo_sweeps_before_1109_sweep15_apply.md. Live HTML after apply: sweep_1109/apply/.
1. PIN ONLY (not published): Topic 13 appended to next_blog_topic.md for the Tue Nov 10 10 AM PT daily auto-post. Title "How to See Your $COST Rewards: Costco Cat ($CCAT) Guide" (55); meta "Hold Costco Cat ($CCAT)? How to find $COST rewards in your Solana wallet, paid from the 2% tax by balance. Not guaranteed. NFA." (127); slug how-to-see-cost-rewards-costco-cat-ccat (still 404 after pin). No Wix draft created or published.
2. APPLIED LIVE (Item SEO Tags, BLOG_POST Get then Bulk Set with revision-safe full tag merge, publish:true): post 2b635f67-17fb-4c41-81ca-60bfbcf05527 SEO title "Phantom Wallet NFT Not Showing? Find Yours | Costco Cat ($CCAT)" (63) -> "Phantom Wallet NFT Not Showing? Costco Cat ($CCAT)" (50). Slug /post/phantom-wallet-nft-guide-costco-cat-ccat unchanged; body/H1 "How to Find NFTs in Phantom Wallet: Costco Cat ($CCAT)" and other tags preserved. Live verified (cache-busted plain + Googlebot, HTTP 200, self-canonical): <title> exact new text; og:title followed the new title; meta description unchanged.
3. APPLIED LIVE (same Bulk Set, other entry): post daff5304-814c-427f-9239-553aff635cdc SEO meta description "Five rules to stay safe with Costco Cat ($CCAT): never share your seed phrase, ignore DMs, use official links, and verify the contract. Not affiliated with Costco." (163) -> "Costco Cat ($CCAT) wallet safety: never share your seed phrase, ignore DMs, use official links, verify the contract. Not affiliated with Costco Wholesale." (154). Slug /post/stay-safe-costco-cat-scam-wallet-safety-guide unchanged; title/H1 and body untouched. Live verified (cache-busted plain + Googlebot, HTTP 200, self-canonical): <meta name="description"> exact new text. Note: existing og:description override was left unchanged (still the old 163-char text) because only the SEO meta description was requested.
4. NOT DONE: /blog H1 "...updates" -> "Updates" (Editor item; skipped per task).
Aaaa Genetics site was not selected or changed. Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb.

## 2026-11-10 (Tue) ~6:50 PM PT — sweep #16
Raw audit: /workspace/wix/sweep_1110/ (urls.txt, p*.html, sitemap.xml)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, sitemap.xml, blog-posts-sitemap.xml and all 35 sitemap URLs. /faq 404 as expected (FAQ on homepage). No breakage. All pages 1 H1, 0 missing alt, all self-canonical (portfolio-collections/portfolio canonicals to /portfolio as before), 0 Kirkland, 0 "100% of creator".
- Today's auto-post LIVE: /post/how-to-see-cost-rewards-costco-cat-ccat (published 10:16 AM PT; title 55, meta 127 exact approved, full CA, Costco Wholesale not-affiliated, NFA, not guaranteed, BlogPosting+FAQPage schema).
- Sweep #15 applies still LIVE: Phantom title (50) and wallet-safety meta (154). /blog H1 now "...News, Guides and Updates" (capital U fixed by someone in Editor).
- Wix connector drafts not re-checked this run (public crawl clean). PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily posts through Nov 10). NOTHING pinned for Wed Nov 11 auto-post (Topic 13 used).
### Suggestions sent to Mike (ranked)
1. Wed Nov 11 topic pin (Topic 14): "How to Read a Meme Coin Chart: Costco Cat ($CCAT) Basics" (56); meta "New to charts? Learn price, volume, market cap and holders using Costco Cat ($CCAT) on Solana as the example. No price predictions. NFA." (136); slug how-to-read-a-meme-coin-chart-costco-cat (404, free). Links: Chart and Token Stats page, How to Buy (full CA), Which CCAT, Rug Pull guide.
2. Wallet-safety post og:description (share text) still old 163-char "...Not affiliated with Costco." -> match live meta: "Costco Cat ($CCAT) wallet safety: never share your seed phrase, ignore DMs, use official links, verify the contract. Not affiliated with Costco Wholesale." (154).
3. Meme coin vs NFT title 61 -> "Meme Coin vs NFT: What's the Difference? Costco Cat ($CCAT)" (59), slug unchanged.
Status: Mike approved all suggestions (t2038u, 7:24 PM PT). Apply results below.

### 2026-11-10 ~7:27 PM PT: Mike approved "Do all" (t2038u), sweep #16 items 1–3
Backups: backups/next_blog_topic_before_1110_sweep16_apply.md, backups/seo_sweeps_before_1110_sweep16_apply.md. Live HTML after apply: sweep_1110/apply/.
1. PIN ONLY (not published): Topic 14 appended to next_blog_topic.md for the Wed Nov 11 10 AM PT daily auto-post. Title "How to Read a Meme Coin Chart: Costco Cat ($CCAT) Basics" (56); meta "New to charts? Learn price, volume, market cap and holders using Costco Cat ($CCAT) on Solana as the example. No price predictions. NFA." (136); slug how-to-read-a-meme-coin-chart-costco-cat (still HTTP 404 after pin, title "Post | Costco Cat"). No Wix draft created or published.
2. APPLIED LIVE (Item SEO Tags, BLOG_POST Get then Set with full tag merge, publish:true): post daff5304-814c-427f-9239-553aff635cdc og:description "Five rules to stay safe with Costco Cat ($CCAT): never share your seed phrase, ignore DMs, use official links, and verify the contract. Not affiliated with Costco." (163) -> "Costco Cat ($CCAT) wallet safety: never share your seed phrase, ignore DMs, use official links, verify the contract. Not affiliated with Costco Wholesale." (154). Slug /post/stay-safe-costco-cat-scam-wallet-safety-guide unchanged; title/H1, meta description, og:image, HowTo schema and body untouched. Live verified (cache-busted plain + Googlebot, final HTTP 200, self-canonical): <meta property="og:description"> exact new text; <meta name="description"> still the matching 154-char text. Note: twitter:description had no item override and was inheriting the old og:description; it now resolves to the same new 154-char text (source TAG_SOURCE_ITEM).
3. APPLIED LIVE (same Get-then-Set, other post): post c85a768d-b604-4ce0-a12f-ba9dfa884f76 SEO title "Meme Coin vs NFT: What's the Difference? | Costco Cat ($CCAT)" (61) -> "Meme Coin vs NFT: What's the Difference? Costco Cat ($CCAT)" (59). Slug /post/meme-coin-vs-nft-costco-cat-ccat unchanged; H1 already used the 59-char wording; meta/og:description, og:image, FAQ schema and body untouched. Live verified (cache-busted plain + Googlebot, final HTTP 200, self-canonical): <title> exact new text; og:title and twitter:title followed the new title (they were not separate overrides).
Aaaa Genetics site was not selected or changed. Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb.


## 2026-11-11 (Wed) ~6:45 PM PT — sweep #17
Raw audit: /workspace/wix/sweep_1111/ (urls.txt, status.txt, p*.html, sitemap.xml, posts.xml)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml and all 44 sitemap URLs except /portfolio-collections/portfolio, which now 301-redirects to /portfolio (was a canonical before; fine, not breakage). /faq not checked separately (FAQ lives on homepage, FAQPage schema).
- All pages: 1 H1, 0 missing/empty alt, all self-canonical, 0 noindex, 0 Kirkland, 0 "100% of creator".
- Today's auto-post LIVE: /post/how-to-read-a-meme-coin-chart-costco-cat (title 56, meta 136 approved). Sitemap lastmod 2026-11-11.
- Sweep #16 applies still LIVE: wallet-safety meta 154, meme-coin-vs-NFT title 59.
- Wix side: the evening leftover-usage push (seo_push_2026-11-11.md) created many UNPUBLISHED gap-filler drafts (3 from Nov 10 + #4-#19 tonight), all verified UNPUBLISHED/404 by that run; NFT 030e5bb8 and Binance eb3910b4 still unpublished. Not re-queried via connector this run (push verified them minutes earlier). PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily posts through Nov 11). NOTHING pinned for Thu Nov 12 (Topic 15 only recommended, not pinned).
### SEO findings
- /post/what-is-a-ccat-meme-coin-costco-cat meta (147) ends "Not affiliated with Costco." (brand rule wants "Costco Wholesale"); also shows in /blog JSON.
- /post/which-ccat-is-costco-cat-verify-contract body line: "Costco Cat ($CCAT) is not affiliated with Costco." (same rule).
- Short metas (not suggested): four-market-cycles 112, solana-meme-coin-rewards 109, build-trust 118.
### Suggestions sent to Mike (ranked)
1. Pin Topic 15 for Thu Nov 12 10 AM PT: "What Is a Solana Rewards Token? Costco Cat ($CCAT)" (50); meta "What a Solana rewards token is, and how Costco Cat ($CCAT) pays $COST from the 2% tax by balance. Rewards are not guaranteed. NFA." (130); slug what-is-a-solana-rewards-token-costco-cat (404, free at 6:45 PM PT).
2. CCAT meme coin post meta -> "Searching for a CCAT meme coin? Costco Cat ($CCAT) is a Solana meme coin. Verify the contract, skip lookalikes. Not affiliated with Costco Wholesale. NFA." (154).
3. Which-CCAT post body line -> "Anyone claiming a token is the official Costco token. Costco Cat ($CCAT) is not affiliated with Costco Wholesale."
Also pending from push: whether/how to space out publishing the unpublished gap-filler drafts.
Status: awaiting Mike's answer.


### 2026-11-11 ~7:18 PM PT: Mike approved "Do all suggestions you think is best" (t2113u), sweep #17 items 1–3 plus the spaced explainer plan
Backups: backups/next_blog_topic_before_1111_sweep17_apply.md, backups/seo_sweeps_before_1111_sweep17_apply.md. Live HTML after apply: sweep_1111/apply/.
1. PIN ONLY (not published): Topic 15 appended to next_blog_topic.md for the Thu Nov 12 10 AM PT daily auto-post. Title "What Is a Solana Rewards Token? Costco Cat ($CCAT)" (50); meta "What a Solana rewards token is, and how Costco Cat ($CCAT) pays $COST from the 2% tax by balance. Rewards are not guaranteed. NFA." (130); slug what-is-a-solana-rewards-token-costco-cat (still HTTP 404 after pin, title "Post | Costco Cat" on a cache-busted plain fetch; Googlebot 404 title "404 Error: Page Not Found"). No Wix article or draft created or published. EmberCurve reward wording reserved in the pin for the morning routine: 2% tax, $COST by balance, top 2,000 wallets holding at least 0.005% of supply, creator's bag excluded, 15% airdrop at graduation, not guaranteed.
2. APPLIED LIVE (Item SEO Tags, BLOG_POST Get then Set with full tag merge, publish:true): post 0db23568-839b-4cc6-b97f-79c0d92f2102 SEO meta description "Searching for a CCAT meme coin? Costco Cat ($CCAT) is a Solana meme coin. Verify the contract and skip lookalikes. Not affiliated with Costco. NFA." (147) -> "Searching for a CCAT meme coin? Costco Cat ($CCAT) is a Solana meme coin. Verify the contract, skip lookalikes. Not affiliated with Costco Wholesale. NFA." (154). Slug /post/what-is-a-ccat-meme-coin-costco-cat unchanged; title/H1, og:image, HowTo/FAQ schema and body untouched. Live verified (cache-busted plain + Googlebot, HTTP 200, self-canonical): <meta name="description"> exact new text. Note: existing og:description and twitter:description overrides were left unchanged (still the old 147-char text) because only the SEO meta description was requested.
3. APPLIED LIVE (Draft Posts Get with RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH; one exact text-node swap): post f6ea5c4e-ebd9-4f8f-ac60-b0fcbc53afcf body line "Anyone claiming a token is the official Costco token. Costco Cat ($CCAT) is not affiliated with Costco." -> "Anyone claiming a token is the official Costco token. Costco Cat ($CCAT) is not affiliated with Costco Wholesale." Slug /post/which-ccat-is-costco-cat-verify-contract unchanged; title/H1, SEO meta, and other body content untouched. hasUnpublishedChanges was false before the write. Live verified via Get Post CONTENT_TEXT and cache-busted plain + Googlebot HTML (HTTP 200, self-canonical): new line present once, old weaker line absent.
Explainer queue (not published tonight): /workspace/wix/explainer_publish_queue_2026-11-11.md — 78 unpublished drafts (3 from Nov 10 + 75 from Nov 11), one per day at about 10 AM Pacific starting Fri Nov 13, 2026 (Thu Nov 12 left for Topic 15). First week: Nov 13 liquidity, Nov 14 slippage, Nov 15 Phantom, Nov 16 SOL in wallet, Nov 17 top holders, Nov 18 official links, Nov 19 fake charts. NFT draft 030e5bb8 and Binance draft eb3910b4 were not edited and remain unpublished.
Aaaa Genetics site was not selected or changed. Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb.

## 2026-11-12 (Thu) ~6:50 PM PT — sweep #18
Raw audit: /workspace/wix/sweep_1112/ (audit.py, audit.txt, p*.html, sitemap.xml, posts.xml)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps) and all 39 crawled URLs. /portfolio-collections/portfolio canonicals to /portfolio (as before). /faq not separate (FAQ on homepage, FAQPage schema). No breakage.
- All pages: exactly 1 H1, 0 images missing alt, self-canonical, 0 noindex, 0 Kirkland, 0 "100% of creator". "publicly named" hits are only older slugs/links (known, not re-suggested).
- Today's Topic 15 auto-post LIVE: /post/what-is-a-solana-rewards-token-costco-cat (title 50, meta 130 approved, full CA, Costco Wholesale x3, BlogPosting+FAQPage schema, 0 em dashes, 7 internal post links). Posts sitemap lastmod 2026-11-12.
- Sweep #17 applies still LIVE (CCAT meme coin meta 154; which-CCAT body line). Tomorrow's queued explainer slug how-to-check-liquidity-solana-costco-cat still 404 (unpublished, as expected for Fri Nov 13 10 AM PT).
- Wix connector not queried this run (public crawl clean). PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily posts through Nov 12; 78-explainer queue starts Fri Nov 13).
### SEO findings
- /post/what-is-a-ccat-meme-coin-costco-cat og:description and twitter:description overrides still old 147-char text ending "Not affiliated with Costco." (left unchanged Nov 11 by scope).
- Short meta: /post/solana-meme-coin-rewards-how-ccat-earns-cost 109 chars.
- New Topic 15 post not yet linked from "Why Rewards in Another Token?" or How to Buy.
### Suggestions sent to Mike (ranked)
1. CCAT meme coin post share text (og + twitter description) -> "Searching for a CCAT meme coin? Costco Cat ($CCAT) is a Solana meme coin. Verify the contract, skip lookalikes. Not affiliated with Costco Wholesale. NFA." (154, matches live meta).
2. Solana meme coin rewards post meta 109 -> "How Costco Cat ($CCAT) holders get $COST on Solana: paid from the 2% tax by balance, plus 15% of supply to holders at bond. Not guaranteed. NFA." (144).
3. Internal link: add to /post/rewards-paid-in-another-token-costco-cat, near the top: "New to rewards tokens? Start with What Is a Solana Rewards Token? Costco Cat ($CCAT)." linking /post/what-is-a-solana-rewards-token-costco-cat.
Status: awaiting Mike's answer.

### 2026-11-12 ~8:30–8:35 PM (UTC-7, box clock): Mike approved "Apply all three" (sweep #18 widget), items 1–3
Backups: backups/seo_sweeps_before_1112_sweep18_apply.md; pre-write Wix state in sweep_1112/backup/ (before.json, meme_seo_before_1112.json, solana_seo_before_1112.json, rewards_draft_before_1112.json). Live HTML after apply: sweep_1112/apply/ (plain + Googlebot, cache-busted).
1. NO WRITE NEEDED (already live): post 0db23568-839b-4cc6-b97f-79c0d92f2102 /post/what-is-a-ccat-meme-coin-costco-cat. Item SEO Tags Get at ~8:29 PM already showed the og:description override = "Searching for a CCAT meme coin? Costco Cat ($CCAT) is a Solana meme coin. Verify the contract, skip lookalikes. Not affiliated with Costco Wholesale. NFA." (154); twitter:description resolves to the same (TAG_SOURCE_ITEM, no separate override). The sweep crawl at 6:42 PM (sweep_1112/p28.html) still had the old 147-char text, so it was changed by another writer between 6:42 and 8:29 PM (not by this run). Live verified (plain + Googlebot, HTTP 200, self-canonical): description, og:description and twitter:description all the exact 154-char text. Title/meta/og:image untouched.
2. APPLIED LIVE (Item SEO Tags BLOG_POST Get then Set, full 6-tag merge, fieldMask tags, publish:true): post 6b76d273-e8e7-401a-bfa0-39b8d2801dfd /post/solana-meme-coin-rewards-how-ccat-earns-cost meta description (109) "How the $COST rewards linked to Costco Cat ($CCAT) work on Solana, and what to check first. No promises. NFA." -> "How Costco Cat ($CCAT) holders get $COST on Solana: paid from the 2% tax by balance, plus 15% of supply to holders at bond. Not guaranteed. NFA." (144). Other 5 tags byte-identical after Set. og:description/twitter:description left unchanged: they are a separate 152-char override ("How Costco Cat ($CCAT), a Solana meme coin with rewards, pays holders in $COST: ...trading fees and payouts."), not the short 109 text. Live verified (plain + Googlebot, HTTP 200, self-canonical): <meta name="description"> exact new text; title "Solana Meme Coins With Rewards: Costco Cat ($CCAT)" unchanged.
3. APPLIED LIVE (Draft Posts Get RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH; one paragraph + one spacer inserted, all other nodes untouched, 43 -> 45 nodes): post 1de5b8cb-c049-4893-af72-04ab3545b9fc /post/rewards-paid-in-another-token-costco-cat. hasUnpublishedChanges was false and status PUBLISHED before the write (still false/PUBLISHED after). New paragraph placed after the intro + "not affiliated with Costco Wholesale" line, before the first H2: "New to rewards tokens? Start with What Is a Solana Rewards Token? Costco Cat ($CCAT)." with the title phrase linked to https://www.costcocat.com/post/what-is-a-solana-rewards-token-costco-cat (target SELF, same-site; same absolute costcocat.com format as the post's existing internal links). Live verified (plain + Googlebot, HTTP 200, self-canonical): line present, anchor href and text correct; existing Reflection-vs-Tax link still present; title/meta unchanged.
No drafts published, no topics pinned/unpinned, tomorrow's queued liquidity explainer untouched. Aaaa Genetics site was not selected or changed. Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb.

## 2026-11-13 (Fri) ~6:50 PM PT — sweep #19
Raw audit: /workspace/wix/sweep_1113/ (audit.txt, posts_audit.txt, p*.html, post*.html, sitemap.xml, posts.xml)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml, all 4 indexed sub-sitemaps, and all 27 blog posts. /portfolio-collections/portfolio canonicals to /portfolio (as before). No breakage.
- Notes: blog-posts-sitemap.xml returned 429 (rate limit) once, then 200 on retry. Sitemap index no longer lists portfolio-projects-sitemap.xml, but that file still loads (200) and the portfolio project pages load (200) — watch, not breakage. A first fetch of /post/how-to-see-cost-rewards-costco-cat-ccat came back truncated (0 H1/0 img); cache-busted recheck was full (1 H1, 957 KB) — fine.
- All posts: 1 H1, 0 images missing alt, self-canonical, 0 noindex, 0 Kirkland, 0 "100% of creator", 0 "not affiliated with Costco.".
- Today's first queued explainer LIVE: /post/how-to-check-liquidity-solana-costco-cat (title 52, meta 107, full CA x4, Costco Wholesale x3, NFA, BlogPosting+FAQPage). Posts sitemap lastmod 2026-11-13.
- Sweep #18 applies still LIVE: solana-meme-coin-rewards meta 144; what-is-a-ccat meta 154.
- Wix connector not queried this run (public crawl clean; usage saving). PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily; explainer queue continues Sat Nov 14 with slippage).
### Suggestions sent to Mike (ranked)
1. Liquidity post meta 107 -> "What liquidity means on a Solana meme coin, why it matters, and how to check it for Costco Cat ($CCAT) step by step. No price predictions. NFA." (143)
2. Four market cycles post meta 112 -> "What a crypto market cycle is, why cycles matter for meme coins, and how to protect yourself in any cycle, with Costco Cat ($CCAT). NFA." (136)
3. Meme coin trust checks post meta 118 -> "A plain guide to checking any meme coin before you buy, step by step, with the checks Costco Cat ($CCAT) publishes. Not advice. NFA."
Status: awaiting Mike's answer.

### 2026-11-13 ~7:10 PM (UTC-7, Pacific / Vancouver time): Mike approved "Apply all three SEO descriptions" (sweep #19 widget), items 1–3
Backups: backups/seo_sweeps_before_1113_sweep19_apply.md; pre-write Wix state in sweep_1113/backup/ (seo_tags_before_1113.json and per-post *_seo_before.json). Live HTML after apply: sweep_1113/apply/ (plain + Googlebot, cache-busted).
1. APPLIED LIVE (Item SEO Tags BLOG_POST Get then Set, full 7-tag merge, fieldMask tags, publish:true): post 77444648-73d9-41c7-9822-90f728bd3d31 /post/how-to-check-liquidity-solana-costco-cat meta description (107) "How to read liquidity on a Solana meme coin and check it for Costco Cat ($CCAT). No price predictions. NFA." -> "What liquidity means on a Solana meme coin, why it matters, and how to check it for Costco Cat ($CCAT) step by step. No price predictions. NFA." (143). Existing og:description override updated to the same 143-char text; twitter:description is not its own override and resolved from the item og:description to the same text. Title/H1, og:image, og:image:alt, HowTo/FAQ schema and body untouched (7 tags before and after). API re-read + live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): <meta name="description">, og:description and twitter:description all the exact new text.
2. APPLIED LIVE (Item SEO Tags BLOG_POST Get then Set, full 7-tag merge, fieldMask tags, publish:true): post abe3f7e9-10e6-432e-84ec-9cdf180e9dcf /post/four-market-cycles-costco-cat-ccat meta description (112) "What four crypto market cycles mean for meme coins, via Costco Cat ($CCAT)'s publicly named lead developer. NFA." -> "What a crypto market cycle is, why cycles matter for meme coins, and how to protect yourself in any cycle, with Costco Cat ($CCAT). NFA." (136). Existing og:description override updated to the same 136-char text; twitter:description resolved from the item og:description to the same text. Title/H1, og:image, og:image:alt, HowTo/FAQ schema and body untouched (7 tags before and after). API re-read + live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): description, og:description and twitter:description all the exact new text.
3. APPLIED LIVE (Item SEO Tags BLOG_POST Get then Set, full 5-tag merge, fieldMask tags, publish:true): post 8fd739b1-7224-4435-8a1c-b81fc22a0413 /post/build-trust-the-future-of-meme-coin-investing meta description (118) "A plain guide to checking any meme coin before you buy, with the checks Costco Cat ($CCAT) publishes. Not advice. NFA." -> "A plain guide to checking any meme coin before you buy, step by step, with the checks Costco Cat ($CCAT) publishes. Not advice. NFA." (132). Existing og:description and twitter:description overrides (154, old share text that included "publicly named dev") were updated to the same 132-char text so they match the meta, per the earlier-sweep rule. SEO title "Meme Coin Trust Checks: Costco Cat ($CCAT)" (42), og:image, and body untouched (5 tags before and after; publish status still PUBLISHED). API re-read + live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): description, og:description and twitter:description all the exact new text.
No drafts published, no titles or body edits, no topics pinned/unpinned. Aaaa Genetics site was not selected or changed. Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb.
## 2026-11-14 (Sat) ~6:45 PM PT — sweep #20
Raw audit: /workspace/wix/sweep_1114/ (audit.py, audit.txt, posts_audit.py, posts_audit.txt, p*.html, post*.html, sitemap.xml, posts.xml)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps; portfolio-projects-sitemap is back in the index), all portfolio pages and all 28 blog posts. /portfolio-collections/portfolio canonicals to /portfolio (as before). No breakage.
- Note: blog-posts-sitemap.xml was rate-limited/empty during the first pass, then 200 with 28 posts on retry (same as Nov 13; watch only).
- All posts: 1 H1, 0 images missing alt, self-canonical, full CA, BlogPosting+FAQPage schema, 0 noindex, 0 Kirkland, 0 "100% of creator", 0 "not affiliated with Costco.".
- Today's queued explainer LIVE: /post/what-is-slippage-on-solana-costco-cat (title 52, meta 103, og/twitter same 103 text). Posts sitemap lastmod 2026-11-14.
- Sweep #19 applies still LIVE: liquidity meta 143, four-market-cycles meta 136, build-trust meta 132.
- Wix connector not queried (public crawl clean). PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily; explainer queue continues Sun Nov 15 with Phantom).
### Suggestions sent to Mike (ranked)
1. Slippage post meta + og/twitter description (103) -> "What slippage means on Solana swaps, how to set it safely, and how to avoid bad fills when you buy Costco Cat ($CCAT). No price predictions. NFA." (140)
2. Internal link in /post/how-to-buy-costco-cat-ccat-on-solana body, at the swap step (only a recent-posts widget links slippage now): "Not sure what slippage setting to use? Read What Is Slippage on Solana? Costco Cat ($CCAT) Guide." linking /post/what-is-slippage-on-solana-costco-cat
3. Internal link in /post/how-to-check-liquidity-solana-costco-cat body, after the section explaining low liquidity: "Low liquidity and slippage go hand in hand. See What Is Slippage on Solana? Costco Cat ($CCAT) Guide." linking /post/what-is-slippage-on-solana-costco-cat
Status: awaiting Mike's answer.

### 2026-11-15 ~10:07 AM (UTC-7, Pacific / Vancouver time): Mike approved "do all seo suggestions" (t2301u), sweep #20 items 1–3
Backups: backups/seo_sweeps_before_1114_sweep20_apply.md; pre-write Wix state in sweep_1114/backup/ (before.json, what-is-slippage-on-solana-costco-cat_seo_before.json, how-to-buy-costco-cat-ccat-on-solana_draft_before.json, how-to-check-liquidity-solana-costco-cat_draft_before.json). Live HTML after apply: sweep_1114/apply/ (plain + Googlebot, cache-busted) and live_verify.json.
1. APPLIED LIVE (Item SEO Tags BLOG_POST Get then Set, full 7-tag merge, fieldMask tags, publish:true): post 9d204c5e-daea-4189-8467-768ed7b7ab38 /post/what-is-slippage-on-solana-costco-cat meta description (103) "What slippage means on Solana swaps, how to set it, and what to watch for with Costco Cat ($CCAT). NFA." -> "What slippage means on Solana swaps, how to set it safely, and how to avoid bad fills when you buy Costco Cat ($CCAT). No price predictions. NFA." (145; the sweep note had counted this approved string as 140). Existing og:description override updated to the same 145-char text; twitter:description is not its own override and resolved from the item og:description to the same text. Title/H1, og:image, og:image:alt, HowTo/FAQ schema and body untouched (7 tags before and after). API re-read + live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): <meta name="description">, og:description and twitter:description all the exact new text. Full CA still present (x3); one H1.
2. APPLIED LIVE (Draft Posts Get RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH; one paragraph inserted, all other nodes untouched, 37 -> 38 nodes): post b0405108-5c57-4112-8908-5a0f1f54ddb9 /post/how-to-buy-costco-cat-ccat-on-solana. hasUnpublishedChanges was false and status PUBLISHED before the write (still false/PUBLISHED after). New paragraph placed at the swap step, after "Connect your wallet, enter the amount you want, review the details and fees, then approve the transaction in your wallet." and before the existing spacer + Step 6: "Not sure what slippage setting to use? Read What Is Slippage on Solana? Costco Cat ($CCAT) Guide." with the title phrase linked to https://www.costcocat.com/post/what-is-slippage-on-solana-costco-cat (target SELF, same-site; same absolute costcocat.com format as the post's existing internal links). Title/H1, SEO meta, HowTo/BlogPosting schema and other body content untouched. Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): line present once, anchor href and text correct; full CA still present (x4); one H1. (The guide title also still appears once in the recent-posts widget, as before.)
3. APPLIED LIVE (Draft Posts Get RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH; one paragraph inserted, all other nodes untouched, 60 -> 61 nodes): post 77444648-73d9-41c7-9822-90f728bd3d31 /post/how-to-check-liquidity-solana-costco-cat. hasUnpublishedChanges was false and status PUBLISHED before the write (still false/PUBLISHED after). New paragraph placed after the low-liquidity / thin-pool section ("If the pool looks thin, be careful with swap settings and double-check the contract before you sign anything.") and before the existing spacer + "Stay safe while checking charts": "Low liquidity and slippage go hand in hand. See What Is Slippage on Solana? Costco Cat ($CCAT) Guide." with the title phrase linked to https://www.costcocat.com/post/what-is-slippage-on-solana-costco-cat (target SELF). Title/H1, SEO meta (still the approved 143-char sweep #19 text), HowTo/FAQ schema and other body content untouched. Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): line present once, anchor href and text correct; full CA still present (x4); one H1.
No drafts published, no other pages or tags changed, no topics pinned/unpinned. Aaaa Genetics site was not selected or changed. Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb.

## 2026-11-15 (Sun) ~6:50 PM PT — sweep #21
Raw audit: /workspace/wix/sweep_1115/ (audit.txt, posts_audit.txt, p*.html, post*.html, phantom.html, sitemap.xml, posts.xml)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps, 42 URLs), all portfolio pages and all 29 blog posts. /portfolio-collections/portfolio canonicals to /portfolio (as before). No breakage.
- All posts: 1 H1, 0 images missing alt, self-canonical, full CA, BlogPosting+FAQPage schema, 0 noindex, 0 Kirkland, 0 "100% of creator", 0 "not affiliated with Costco.".
- Today's queued explainer LIVE: /post/how-to-add-token-in-phantom-costco-cat (title 49, meta 103, og/twitter same 103 text). Posts sitemap lastmod 2026-11-15.
- Sweep #20 applies still LIVE: slippage meta 145; buy-guide and liquidity posts lastmod 2026-11-15 after the slippage-link inserts.
- Wix connector not queried (public crawl clean). PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily; explainer queue continues Mon Nov 16 Day 4, SOL in wallet).
### Suggestions sent to Mike (ranked)
1. Phantom post meta + og/twitter description (103) -> "How to add a custom token in Phantom wallet using the real Costco Cat ($CCAT) contract, step by step, and how to avoid lookalike tickers. NFA." (142)
2. Internal link in /post/how-to-buy-costco-cat-ccat-on-solana body, at the wallet/after-buy step (only the recent-posts widget links the Phantom post now): "Don't see Costco Cat ($CCAT) in your wallet? Read How to Add a Token in Phantom: Costco Cat ($CCAT)." linking /post/how-to-add-token-in-phantom-costco-cat
3. Internal link in /post/how-to-see-cost-rewards-costco-cat-ccat body, in the "not showing" section: "Token not showing in Phantom? See How to Add a Token in Phantom: Costco Cat ($CCAT)." linking /post/how-to-add-token-in-phantom-costco-cat
Status: awaiting Mike's answer.


### 2026-11-15 ~9:45 PM (UTC-7, Pacific / Vancouver time): Mike approved "Yes do all" (t2374u), sweep #21 items 1–3
Backups: backups/seo_sweeps_before_1115_sweep21_apply.md; pre-write Wix state in sweep_1115/backup/ (before.json, how-to-add-token-in-phantom-costco-cat_seo_before.json). Live HTML after apply: sweep_1115/apply/ (plain + Googlebot, cache-busted) and live_verify.json.
1. APPLIED LIVE (Item SEO Tags BLOG_POST Get then Set, full 7-tag merge, fieldMask tags, publish:true): post dc807def-fa66-4a9f-9f98-3309191e4282 /post/how-to-add-token-in-phantom-costco-cat meta description (103) "Add a custom token in Phantom using the real Costco Cat ($CCAT) contract. Avoid lookalike tickers. NFA." -> "How to add a custom token in Phantom wallet using the real Costco Cat ($CCAT) contract, step by step, and how to avoid lookalike tickers. NFA." (142). Existing og:description override updated to the same 142-char text; twitter:description is not its own override and resolved from the item og:description to the same text (TAG_SOURCE_ITEM). Title/H1, og:image, og:image:alt, HowTo/FAQ schema and body untouched (7 tags before and after). API re-read + live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): <meta name="description">, og:description and twitter:description all the exact new text. Full CA still present (x5); one H1.
2. APPLIED LIVE (Draft Posts Get RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH; one paragraph inserted, all other nodes untouched, 38 -> 39 nodes): post b0405108-5c57-4112-8908-5a0f1f54ddb9 /post/how-to-buy-costco-cat-ccat-on-solana. hasUnpublishedChanges was false and status PUBLISHED before the write (still PUBLISHED after; Get Post CONTENT_TEXT already showed the new line). New paragraph placed at the wallet/after-buy step, after "Once the transaction confirms, $CCAT shows up in your wallet. You can also look up the contract address on any Solana explorer to see the token, its supply and its holders." and before the existing spacer + Safety tips: "Don't see Costco Cat ($CCAT) in your wallet? Read How to Add a Token in Phantom: Costco Cat ($CCAT)." with the title phrase linked to https://www.costcocat.com/post/how-to-add-token-in-phantom-costco-cat (target SELF, same-site; same absolute costcocat.com format as the post's existing internal links). Title/H1, SEO meta, HowTo/BlogPosting schema and other body content untouched. Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): line present once, anchor href and text correct; full CA still present (x4); one H1. (The guide title also still appears once in the recent-posts widget, as before.)
3. APPLIED LIVE (Draft Posts Get RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH; one paragraph inserted, all other nodes untouched, 55 -> 56 nodes): post abdca89d-68d5-447b-b6c4-7b1bd3c0baba /post/how-to-see-cost-rewards-costco-cat-ccat. hasUnpublishedChanges was false and status PUBLISHED before the write (still PUBLISHED after). New paragraph placed in the "not showing" section, after the checklist that includes the hidden/spam-token note, and before "Before you interact with any token, confirm its details against the official Holder Rewards page.": "Token not showing in Phantom? See How to Add a Token in Phantom: Costco Cat ($CCAT)." with the title phrase linked to https://www.costcocat.com/post/how-to-add-token-in-phantom-costco-cat (target SELF). Title/H1, SEO meta (still the approved 127-char Topic 13 text), FAQ schema and other body content untouched. Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): line present once, anchor href and text correct; full CA still present (x2); one H1.
No drafts published, no other pages or tags changed, no topics pinned/unpinned. Aaaa Genetics site was not selected or changed. Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb.
## 2026-11-16 (Mon) ~6:45 PM PT — sweep #22
Raw audit: /workspace/wix/sweep_1116/ (audit.py, audit.txt, posts_audit.py, posts_audit.txt, p*.html, post*.html, sitemap.xml, posts.xml)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps), all portfolio pages and all 30 blog posts. /portfolio-collections/portfolio canonicals to /portfolio (as before). No breakage.
- Note: blog-posts-sitemap.xml came back empty on the first pass again, then 200 with 30 posts on retry (same as Nov 13/14; watch only).
- All posts: 1 H1, 0 images missing alt, self-canonical, full CA, BlogPosting+FAQPage schema, 0 noindex, 0 Kirkland, 0 "100% of creator", 0 "not affiliated with Costco.".
- Today's queued explainer LIVE: /post/why-you-need-sol-in-your-wallet-costco-cat (title 51, meta 130, og/twitter same text; body links out to buy guide, Phantom, slippage, liquidity, verify-contract, wallet safety). Posts sitemap lastmod 2026-11-16.
- Sweep #21 applies still LIVE: Phantom meta 142; buy-guide "Don't see Costco Cat ($CCAT) in your wallet?" line and rewards "Token not showing in Phantom?" line both present.
- Wix connector not queried (public crawl clean). PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily; queue continues Tue Nov 17 with "How to Recognize Official Costco Cat ($CCAT) Links").
### Suggestions sent to Mike (ranked)
1. Internal link in /post/how-to-buy-costco-cat-ccat-on-solana body, right after "Add SOL to cover network fees, plus the funds you plan to trade with..." (only the recent-posts widget links the SOL post now): "New to Solana fees? Read Why You Need SOL in Your Wallet: Costco Cat ($CCAT)." linking /post/why-you-need-sol-in-your-wallet-costco-cat
2. Internal link in /post/what-is-slippage-on-solana-costco-cat body, right after "Slippage is also not the same as the network fee..." paragraph: "Network fees are paid in SOL. See Why You Need SOL in Your Wallet: Costco Cat ($CCAT)." linking /post/why-you-need-sol-in-your-wallet-costco-cat
Status: awaiting Mike's answer.

## 2026-11-17 (Tue) ~6:50 PM PT — sweep #23
Raw audit: /workspace/wix/sweep_1117/ (audit.txt, posts_audit.txt, p*.html, post*.html, sitemap.xml, posts.xml)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 subs, 44 URLs), all portfolio pages and all 31 blog posts. /portfolio-collections/portfolio canonicals to /portfolio (as before). No breakage.
- All posts: 1 H1, 0 images missing alt, self-canonical, full CA, BlogPosting+FAQPage schema, 0 noindex, 0 Kirkland, 0 "100% of creator", 0 "not affiliated with Costco.".
- Today's queued explainer LIVE: /post/how-to-recognize-official-costco-cat-links (title 50, meta 121, og same; CA x3, Telegram link present; body links to 8 posts). Only the recent-posts widget links to it from other posts.
- Sweep #22 items 1-2 (SOL links in buy guide + slippage) NOT applied (no answer logged) — re-raised.
- Wix connector not queried (public crawl clean). PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily; next queued Wed Nov 18 "How to Read a Swap Quote on Solana: Costco Cat ($CCAT)").
### Suggestions sent to Mike (ranked)
1. (Re-raise sweep #22) SOL links: buy guide after "Add SOL to cover network fees..." -> "New to Solana fees? Read Why You Need SOL in Your Wallet: Costco Cat ($CCAT)."; slippage post after the network-fee paragraph -> "Network fees are paid in SOL. See Why You Need SOL in Your Wallet: Costco Cat ($CCAT)." both linking /post/why-you-need-sol-in-your-wallet-costco-cat
2. Official-links post meta + og (121) -> "How to recognize the official Costco Cat ($CCAT) website, Telegram t.me/costcopussycat and contract address, and how to avoid lookalike pages. NFA." (147)
3. Internal link in /post/which-ccat-is-costco-cat-verify-contract body near the end: "Want every official page in one place? See How to Recognize Official Costco Cat ($CCAT) Links." linking /post/how-to-recognize-official-costco-cat-links
Status: Mike approved all 3 suggestions (t2510u, 6:47 PM Pacific, "Do All seo fixes"). Apply results below.

### 2026-11-17 ~6:52 PM Pacific: Mike approved "Do All seo fixes" (t2510u), sweep #23 items 1–3
Backups: backups/seo_sweeps_before_1117_sweep23_apply.md. Live HTML after apply: sweep_1117/apply/. API result: sweep_1117/apply/api_apply_result.json. Live verify: sweep_1117/apply/live_verify.json.
1. APPLIED LIVE (Draft Posts Get RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH; one paragraph inserted, all other nodes untouched, 39 -> 40 nodes): post b0405108-5c57-4112-8908-5a0f1f54ddb9 /post/how-to-buy-costco-cat-ccat-on-solana. hasUnpublishedChanges was false and status PUBLISHED before the write (still PUBLISHED after). New paragraph placed after "Add SOL to cover network fees, plus the funds you plan to trade with. On Ember, CCAT trades on a Meteora bonding curve paired with COST, so check the trade screen to see exactly what you will pay with before you confirm." and before the existing spacer + Step 3 heading: "New to Solana fees? Read Why You Need SOL in Your Wallet: Costco Cat ($CCAT)." with the title phrase linked to https://www.costcocat.com/post/why-you-need-sol-in-your-wallet-costco-cat (target SELF, same-site; same absolute costcocat.com format as the post's existing internal links). Title/H1, SEO meta, and other body content untouched. Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): line present once, immediately after the fund-wallet paragraph; anchor href and text correct; full CA still present (x4); one H1.
2. APPLIED LIVE (same Draft Posts Get / Update Draft Post UPDATE_PUBLISH method; one paragraph inserted, 55 -> 56 nodes): post 9d204c5e-daea-4189-8467-768ed7b7ab38 /post/what-is-slippage-on-solana-costco-cat. hasUnpublishedChanges was false and status PUBLISHED before and after. New paragraph placed after "Slippage is also not the same as the network fee... Read both numbers on the confirmation screen." and before the existing spacer + "There is no universal correct percentage..." paragraph: "Network fees are paid in SOL. See Why You Need SOL in Your Wallet: Costco Cat ($CCAT)." linking the title to https://www.costcocat.com/post/why-you-need-sol-in-your-wallet-costco-cat (target SELF). Title/H1, SEO meta, and other body content untouched. Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): line present once; anchor href and text correct; full CA still present (x3); one H1.
3. APPLIED LIVE (Item SEO Tags BLOG_POST Get then Set, full 6-tag merge, fieldMask tags, publish:true): post 1cc52350-ccf9-438a-9825-064b3702eb17 /post/how-to-recognize-official-costco-cat-links meta description + og:description (121) "How to recognize official Costco Cat ($CCAT) website, Telegram and contract links, and how to avoid lookalike pages. NFA." -> "How to recognize the official Costco Cat ($CCAT) website, Telegram t.me/costcopussycat and contract address, and how to avoid lookalike pages. NFA." (147). Other 4 tags byte-identical after Set (title, og:image, og:image:alt, FAQPage JSON-LD). twitter:description was not stored as its own tag; it resolved from the item and followed the new og/description text. Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): <title> unchanged (50); <meta name="description">, og:description, and twitter:description all exact new 147-char text; old 121-char text absent.
4. APPLIED LIVE (Draft Posts Get RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH; one paragraph inserted, 43 -> 44 nodes): post f6ea5c4e-ebd9-4f8f-ac60-b0fcbc53afcf /post/which-ccat-is-costco-cat-verify-contract. hasUnpublishedChanges was false and status PUBLISHED before and after. New paragraph placed near the end, after "Read next: Stay Safe: Costco Cat ($CCAT) Scam and Wallet Safety Guide." and before the existing spacers + NFA disclaimer: "Want every official page in one place? See How to Recognize Official Costco Cat ($CCAT) Links." with the title phrase linked to https://www.costcocat.com/post/how-to-recognize-official-costco-cat-links (target SELF). Title/H1, SEO meta, and other body content untouched. Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): line present once in the article body (the recent-posts widget still also links that title, as before); anchor href and text correct; full CA still present (x5); one H1.
Aaaa Genetics site was not selected or changed. Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb.


## 2026-11-18 (Wed) ~6:50 PM PT — sweep #24
Raw audit: /workspace/wix/sweep_1118/ (audit.py, audit.txt, post html)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, sitemap.xml (5 subs, 44 URLs), all portfolio pages and all blog posts. /faq is 404 as always (no FAQ page; FAQ lives as FAQPage schema + FAQ sections in posts). /portfolio-collections/portfolio canonicals to /portfolio (as before).
- All posts: 1 H1, 0 images missing alt, self-canonical, full CA, FAQPage schema, 0 Kirkland, 0 "100% of creator". (First crawl flagged stay-safe + which-ccat as h1=0/noCA; re-fetch plain + Googlebot = 200, h1=1, CA present -> transient fetch glitch, not breakage.)
- Sweep #23 items 1-4 still LIVE (SOL links in buy guide + slippage, official-links meta 147, which-ccat link).
- Today's auto-post LIVE (autopost log said fetch err/cache lag): /post/how-to-read-a-swap-quote-on-solana-costco-cat — title 54, meta 129, og:image:alt ok, 1 H1, CA x4, Telegram link, body links to 6 posts. Only the recent-posts widget links to it from other posts.
- Wix connector not queried (public crawl clean). PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily; next queued Thu Nov 19 10 AM "How to Confirm You Copied the Full Mint: Costco Cat ($CCAT)").
### Suggestions sent to Mike (ranked)
1. Slippage post /post/what-is-slippage-on-solana-costco-cat: new line right after the "Network fees are paid in SOL..." line: "Want to read the whole confirmation screen? See How to Read a Swap Quote on Solana: Costco Cat ($CCAT)." linking /post/how-to-read-a-swap-quote-on-solana-costco-cat
2. Buy guide /post/how-to-buy-costco-cat-ccat-on-solana: new line at the end of Step 5 (just before the "Step 6: Confirm the purchase" heading): "Before you tap confirm, read How to Read a Swap Quote on Solana: Costco Cat ($CCAT). NFA." linking same post
Status: awaiting Mike's answer.

### 2026-11-18 ~8:23 PM Pacific: Mike approved "Add both links" (t2541s10758), sweep #24 items 1–2
Backups: sweep_1118/apply/backup/. Live HTML after apply: sweep_1118/apply/. API result: sweep_1118/apply/api_apply_result.json. Live verify: sweep_1118/apply/live_verify_raw.json.
1. APPLIED LIVE (Draft Posts Get RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH; one paragraph inserted, all other nodes untouched, 56 -> 57 nodes): post 9d204c5e-daea-4189-8467-768ed7b7ab38 /post/what-is-slippage-on-solana-costco-cat. hasUnpublishedChanges was false and status PUBLISHED before and after. New paragraph placed after "Network fees are paid in SOL. See Why You Need SOL in Your Wallet: Costco Cat ($CCAT)." and before the existing spacer + "There is no universal correct percentage..." paragraph: "Want to read the whole confirmation screen? See How to Read a Swap Quote on Solana: Costco Cat ($CCAT)." with the title phrase linked to https://www.costcocat.com/post/how-to-read-a-swap-quote-on-solana-costco-cat (target SELF, same-site). Title/H1, SEO meta, and other body content untouched. Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): line present once in the article body (the recent-posts widget still also links that title, as before); anchor href and text correct; full CA still present (x3); one H1.
2. APPLIED LIVE (same Draft Posts Get / Update Draft Post UPDATE_PUBLISH method; one paragraph inserted, 40 -> 41 nodes): post b0405108-5c57-4112-8908-5a0f1f54ddb9 /post/how-to-buy-costco-cat-ccat-on-solana. hasUnpublishedChanges was false and status PUBLISHED before and after. New paragraph placed at the end of Step 5, after "Not sure what slippage setting to use? Read What Is Slippage on Solana? Costco Cat ($CCAT) Guide." and before the existing spacer + "Step 6: Confirm the purchase" heading: "Before you tap confirm, read How to Read a Swap Quote on Solana: Costco Cat ($CCAT). NFA." with the title phrase linked to https://www.costcocat.com/post/how-to-read-a-swap-quote-on-solana-costco-cat (target SELF). Title/H1, SEO meta, and other body content untouched. Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): line present once in the article body (the recent-posts widget still also links that title, as before); anchor href and text correct; full CA still present (x4); one H1.
Aaaa Genetics site was not selected or changed. Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb.

## 2026-11-19 (Thu) ~6:45 PM PT — sweep #25
Raw audit: /workspace/wix/sweep_1119/ (audit.py, audit.txt, new.html)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, sitemap.xml (45 URLs, 33 posts), all portfolio pages and all blog posts. /faq 404 as always (no FAQ page). /portfolio-collections/portfolio canonicals to /portfolio (as before).
- All posts: 0 images missing alt, self-canonical, full CA, FAQPage schema, 0 Kirkland, 0 "100% of creator". First crawl flagged 4 posts h1=0 (rug-pull, why-sol, swap-quote, four-cycles); re-fetch plain + Googlebot = 200, h1=1 -> transient, same as yesterday.
- Sweep #24 items (swap-quote links in slippage + buy guide) still live.
- Today's auto-post LIVE: /post/how-to-confirm-you-copied-the-full-mint-costco-cat, title 60, meta 138, og:image:alt ok, 1 H1, CA x3, Telegram link.
- BREAKAGE: today's post links to 2 unpublished drafts -> 404: /post/how-to-avoid-fake-token-charts-costco-cat (v2 #9, Mon Nov 23 4 PM if traffic holds) and /post/how-to-avoid-clipboard-address-scams-costco-cat (v2 #14, Thu Nov 26). Only broken internal links site-wide.
- Upcoming risk: local draft file for v2 #8 what-is-a-failed-solana-transaction-costco-cat (Mon Nov 23) links unpublished how-to-confirm-solana-transaction-costco-cat and what-are-transaction-confirmations-costco-cat. v2 #5-7 drafts clean.
- Wix connector not queried (public crawl sufficient). PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily; next Fri Nov 20 10 AM "What Is Price Impact on a Solana Swap? Costco Cat ($CCAT)").
### Suggestions sent to Mike (ranked)
1. Fix 2 broken links in full-mint post (repoint to live posts):
   a. "For lookalike charts and contracts, see How to Avoid Fake Token Charts: Costco Cat ($CCAT)." -> "For lookalike contracts, see Which CCAT Is Costco Cat? How to Verify the Real Contract." linking /post/which-ccat-is-costco-cat-verify-contract
   b. "See How to Avoid Clipboard Address Scams: Costco Cat ($CCAT)." -> "See Stay Safe: Costco Cat ($CCAT) Scam and Wallet Safety Guide." linking /post/stay-safe-costco-cat-scam-wallet-safety-guide
   (Can switch the links back once those two posts go live.)
2. Add a broken-link check to the 10 AM auto-post: before publish, every costcocat.com/post/ link in the draft must return 200; any link to an unpublished post is unlinked (plain text) or repointed to a live related post, and logged. Protects Mon Nov 23 failed-transaction post.
Status: Fix #1 approved and applied; Fix #2 not applied in this pass.

### 2026-11-19 ~6:49 PM Pacific: Mike approved sweep #25 Fix #1 (repoint the 2 broken full-mint links to live posts)
1. APPLIED LIVE (Draft Posts Get RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH; two in-place text-and-link swaps, all other nodes untouched, 34 -> 34 nodes): post 5b7ce69a-a8c2-4744-9488-7c0dcbb95690 /post/how-to-confirm-you-copied-the-full-mint-costco-cat. hasUnpublishedChanges was false and status PUBLISHED before the write (still PUBLISHED after). Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb. Aaaa Genetics was not selected or changed.
   a. In the lookalike paragraph, "For lookalike charts and contracts, see How to Avoid Fake Token Charts: Costco Cat ($CCAT)." -> "For lookalike contracts, see Which CCAT Is Costco Cat? How to Verify the Real Contract." with the title phrase linked to https://www.costcocat.com/post/which-ccat-is-costco-cat-verify-contract (target SELF, same-site; same absolute costcocat.com format as the post's existing internal links). The existing official-links sentence in that paragraph was left untouched.
   b. In the paste-check paragraph, "See How to Avoid Clipboard Address Scams: Costco Cat ($CCAT)." -> "See Stay Safe: Costco Cat ($CCAT) Scam and Wallet Safety Guide." with the title phrase linked to https://www.costcocat.com/post/stay-safe-costco-cat-scam-wallet-safety-guide (target SELF). Other links in that paragraph (How to Buy, Chart and Token Stats, Telegram) were left untouched.
   Title/H1, SEO meta, and other body content untouched. Destination URLs verified live first (plain, HTTP 200, self-canonical, real H1). Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): both new sentences and anchors present; old unpublished slugs and the old "lookalike charts and contracts" wording absent; full CA still present (x3); one H1. Every remaining internal /post/ link on the live article also returns HTTP 200 with a real title and H1 (no leftover 404s). Note: switch these two links back to /post/how-to-avoid-fake-token-charts-costco-cat and /post/how-to-avoid-clipboard-address-scams-costco-cat once those scheduled posts publish (v2 #9 Mon Nov 23 and v2 #14 Thu Nov 26, if traffic holds).

## 2026-11-20 (Fri) ~6:45 PM PT — sweep #26
Raw audit: /workspace/wix/sweep_1120/ (audit.py, audit.txt, meta.json, *.html)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps, 46 URLs, 34 posts), all portfolio pages and all blog posts. /faq 404 as always (no FAQ page, by design). /portfolio-collections/portfolio canonicals to /portfolio (as before). No breakage.
- All pages: exactly 1 H1 (no transient h1=0 this time), 0 images missing alt, self-canonical, 0 noindex, 0 Kirkland, 0 "100% of creator", 0 "Not affiliated with Costco."; all posts have full CA and FAQPage schema. No meta <120 or >160, no title >60.
- Every internal /post/ link on every live post returns 200 (0 broken links site-wide).
- Today's auto-post LIVE: /post/what-is-price-impact-on-a-solana-swap-costco-cat (title 57, meta 126, og:image:alt ok, 1 H1, CA x3, Costco Wholesale x3, NFA, Telegram link, 8 internal post links all 200). Posts sitemap lastmod 2026-11-20.
- Sweep #25 fix still LIVE on full-mint post: "For lookalike contracts, see Which CCAT Is Costco Cat?..." and "See Stay Safe: Costco Cat ($CCAT) Scam and Wallet Safety Guide." present; old 404 slugs absent.
- Pending switch-back: how-to-avoid-fake-token-charts-costco-cat (v2 #9, Mon Nov 23 4 PM if traffic holds) and how-to-avoid-clipboard-address-scams-costco-cat (v2 #14, Thu Nov 26) both still 404 (unpublished, as expected). Switch the full-mint links back after they publish.
- Upcoming local drafts (extra_posts_2026-11-11/): v2 #6 Sat Nov 21 fake-support-accounts and v2 #7 Sun Nov 22 switch-to-solana clean (only self-link 404). v2 #8 Mon Nov 23 failed-transaction still links unpublished how-to-confirm-solana-transaction-costco-cat (v2 #21, Nov 29) and what-are-transaction-confirmations-costco-cat (v2 #57, Dec 17); v2 #10 Tue Nov 24 signing-prompts links unpublished how-to-revoke-solana-token-approval-costco-cat (v2 #36, Dec 7). The 10 AM routine's link check (approved Nov 19; ran today: "6 internal links verified") should unlink/swap these at publish; watch Monday's log.
- Wix connector not queried (public crawl sufficient). PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily; next Sat Nov 21 10 AM "How to Spot Fake Support Accounts: Costco Cat ($CCAT)").
### Suggestions sent to Mike (ranked)
1. Link the new price-impact post from its two closest live posts (neither body links it yet; only the Recent Posts widget does):
   a. /post/what-is-slippage-on-solana-costco-cat, section "How slippage settings usually work", new sentence right after "Want to read the whole confirmation screen? See How to Read a Swap Quote on Solana: Costco Cat ($CCAT).": "Price impact is a different number from slippage. See What Is Price Impact on a Solana Swap? Costco Cat ($CCAT)." (title phrase linked to /post/what-is-price-impact-on-a-solana-swap-costco-cat)
   b. /post/how-to-read-a-swap-quote-on-solana-costco-cat, section "Fees, slippage, and price impact are not the same", new sentence right after "Price impact is how much the trade itself may move the quoted price in the pool.": "For a full explainer, see What Is Price Impact on a Solana Swap? Costco Cat ($CCAT)." (title phrase linked to /post/what-is-price-impact-on-a-solana-swap-costco-cat)
Status: awaiting Mike's answer.

## 2026-11-21 (Sat) ~6:45 PM PT — sweep #27
Raw audit: /workspace/wix/sweep_1121/ (audit.py, audit.txt, meta.json, sitemap.xml, new_*.html, posts/*.html)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps, 51 URLs, 39 posts), all portfolio pages and all 39 blog posts. /faq 404 as always (by design). /portfolio-collections/portfolio canonicals to /portfolio (as before). No breakage.
- All pages: 1 H1, 0 images missing alt, self-canonical, no noindex, no banned strings (Kirkland / "100% of creator" / "Not affiliated with Costco."), every post has the full CA and FAQPage schema, no meta <120 or >160. Every internal /post/ link on every live post is in the sitemap and returns 200 (0 broken).
- Note: first fetch of sitemap.xml returned only 3 sub-sitemaps (blog-posts + blog-categories missing); retries seconds later (plain + Googlebot) all listed all 5. Transient cache, watch only. audit.py now retries the index.
- Today's 10 AM auto-post LIVE: /post/how-to-spot-fake-support-accounts-costco-cat (datePublished 10:00 AM PT; title 53, meta 128; CA x3; Telegram link; NFA; "not affiliated with Costco Wholesale"; 1 H1; FAQPage). All 8 outlinks (+ self) 200. Posts-sitemap lastmod 2026-11-21. Body inlinks from other posts: 0 (only the Recent Posts widget).
- NEW, not in local logs: 4 more posts went live today at ~7:56 AM PT (datePublished 14:56 UTC), outside the 10 AM routine and not in blog_autopost_log.md: /post/costco-pussy-cat-vs-costco-cat-ccat (title 58, meta 141), /post/how-to-buy-costco-cat-on-embercurve (43/147), /post/how-to-buy-costco-cat-on-jupiter-raydium-phantom (60/135), /post/how-to-spot-fake-embercurve-swap-page-costco-cat (title 62 = over 60, meta 151). All 200, full CA, FAQPage, NFA, Costco Wholesale disclaimer, rewards wording "not guaranteed", no price predictions. Also ~4:56 PM PT today 26 posts gained a "Related guides" section (dateModified 23:56 UTC) linking these new posts; most posts' sitemap lastmod is now 2026-11-21. Who made these changes isn't recorded here; flagging so Mike knows.
- Sweep #25 fix still live on /post/how-to-confirm-you-copied-the-full-mint-costco-cat ("For lookalike contracts, see Which CCAT..." and "See Stay Safe: ..."; no 404 slugs; CA x4; 1 H1; new Related guides section added today). Pending switch-back slugs how-to-avoid-fake-token-charts-costco-cat and how-to-avoid-clipboard-address-scams-costco-cat still 404 (unpublished, expected).
- Sweep #26 price-impact suggestion NOT applied: /post/what-is-slippage-on-solana-costco-cat and /post/how-to-read-a-swap-quote-on-solana-costco-cat still have no link to /post/what-is-price-impact-on-a-solana-swap-costco-cat (0 body inlinks).
- Upcoming local drafts (extra_posts_2026-11-11/, local files only; Wix drafts not queried): v2 #7 Sun Nov 22 switch-to-solana clean (only self-link 404). v2 #8 Mon Nov 23 failed-transaction still links unpublished how-to-confirm-solana-transaction-costco-cat and what-are-transaction-confirmations-costco-cat (404). v2 #9 Mon Nov 23 4 PM fake-token-charts (if traffic holds) clean (only self-link). The 10 AM link check should unlink/swap at publish; watch Monday.
- Posts with 0 body inlinks (widget only): how-to-check-liquidity, build-trust, what-is-a-ccat-meme-coin, price-impact, fake-support-accounts, four-market-cycles, is-there-a-costco-meme-coin, confirm-full-mint, read-a-meme-coin-chart, join-the-community, transparency-report.
- Wix connector not queried (public crawl sufficient). PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily + 4 extra posts today; next Sun Nov 22 10 AM "How to Switch to Solana in Your Wallet: Costco Cat ($CCAT)").
### Suggestions sent to Mike (ranked)
1. Link today's fake-support post from its 3 closest live posts (0 body inlinks now). Title phrase linked to /post/how-to-spot-fake-support-accounts-costco-cat in each:
   a. /post/solana-wallet-safety-costco-cat-ccat, section "We will never DM you first", new sentence right after "If you need help, ask in the public Costco Cat ($CCAT) Telegram where everyone can see the answer.": "To learn the common tells, read How to Spot Fake Support Accounts: Costco Cat ($CCAT)."
   b. /post/stay-safe-costco-cat-scam-wallet-safety-guide, section "Common scams to watch for", new sentence right after the bullet list (after "Urgent "limited time" prompts that you didn't expect to sign."): "For the full list of fake support tells, see How to Spot Fake Support Accounts: Costco Cat ($CCAT)."
   c. /post/how-to-recognize-official-costco-cat-links, section "What official does not look like", new sentence right after "For broader scam patterns, see Solana Wallet Safety for Costco Cat ($CCAT) Holders and the Stay Safe: Costco Cat ($CCAT) Scam and Wallet Safety Guide.": "If an account messages you first and says it is support, see How to Spot Fake Support Accounts: Costco Cat ($CCAT)."
2. STILL PENDING from sweep #26 (carried forward, unchanged): link the price-impact post from the slippage post ("How slippage settings usually work", after the swap-quote sentence: "Price impact is a different number from slippage. See What Is Price Impact on a Solana Swap? Costco Cat ($CCAT).") and the swap-quote post ("Fees, slippage, and price impact are not the same", after "Price impact is how much the trade itself may move the quoted price in the pool.": "For a full explainer, see What Is Price Impact on a Solana Swap? Costco Cat ($CCAT).").
3. Shorten the SEO title of /post/how-to-spot-fake-embercurve-swap-page-costco-cat (62, Google may cut it): "How to Spot a Fake EmberCurve or Swap Page: Costco Cat ($CCAT)" -> "Spot a Fake EmberCurve or Swap Page: Costco Cat ($CCAT)" (55). SEO title tag only; H1, slug and meta unchanged.
Status: applied Sun Nov 22 2:10 PM PT (Mike approved all three suggestions). Backups: /workspace/wix/sweep_1122/apply/backup/. Live verify: /workspace/wix/sweep_1122/apply/live_verify.json plus cache-busted curl (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS).
1. APPLIED LIVE (Draft Posts Get with URL+RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH; one new paragraph after the named anchor on each post). Title/H1, SEO meta, Related guides, CA, FAQPage, and NFA left in place.
   a. post c5b8534a-ddf7-4333-bd6e-fb7e12607fc9 /post/solana-wallet-safety-costco-cat-ccat (58 -> 59 nodes). New sentence after "If you need help, ask in the public Costco Cat ($CCAT) Telegram where everyone can see the answer.": "To learn the common tells, read How to Spot Fake Support Accounts: Costco Cat ($CCAT)." Title phrase linked to https://www.costcocat.com/post/how-to-spot-fake-support-accounts-costco-cat (target SELF).
   b. post daff5304-814c-427f-9239-553aff635cdc /post/stay-safe-costco-cat-scam-wallet-safety-guide (37 -> 38 nodes). New sentence after the "Common scams to watch for" bullet list: "For the full list of fake support tells, see How to Spot Fake Support Accounts: Costco Cat ($CCAT)." Same destination link (target SELF).
   c. post 1cc52350-ccf9-438a-9825-064b3702eb17 /post/how-to-recognize-official-costco-cat-links (46 -> 47 nodes). New sentence after "For broader scam patterns, see Solana Wallet Safety for Costco Cat ($CCAT) Holders and the Stay Safe: Costco Cat ($CCAT) Scam and Wallet Safety Guide.": "If an account messages you first and says it is support, see How to Spot Fake Support Accounts: Costco Cat ($CCAT)." Same destination link (target SELF).
2. APPLIED LIVE (same Get / UPDATE_PUBLISH method; also closes the leftover sweep #26 price-impact request). Title/H1, SEO meta, CA, FAQPage, and NFA left in place. These two posts did not have a body "Related guides" section before or after.
   a. post 9d204c5e-daea-4189-8467-768ed7b7ab38 /post/what-is-slippage-on-solana-costco-cat (57 -> 58 nodes). New sentence after "Want to read the whole confirmation screen? See How to Read a Swap Quote on Solana: Costco Cat ($CCAT).": "Price impact is a different number from slippage. See What Is Price Impact on a Solana Swap? Costco Cat ($CCAT)." Title phrase linked to https://www.costcocat.com/post/what-is-price-impact-on-a-solana-swap-costco-cat (target SELF).
   b. post cbbbf810-b4f0-4bfa-8c00-8dff852c3264 /post/how-to-read-a-swap-quote-on-solana-costco-cat (still 37 nodes). New sentence spliced into the existing "Fees, slippage, and price impact are not the same" paragraph, immediately after "Price impact is how much the trade itself may move the quoted price in the pool.": "For a full explainer, see What Is Price Impact on a Solana Swap? Costco Cat ($CCAT)." Same destination link (target SELF).
3. APPLIED LIVE (Item SEO Tags, BLOG_POST Get then Set Item SEO Tags with fieldMask "tags", full tag merge). post 9e5787f4-212e-4c0b-97fd-3c2769dc0dac SEO title "How to Spot a Fake EmberCurve or Swap Page: Costco Cat ($CCAT)" (62) -> "Spot a Fake EmberCurve or Swap Page: Costco Cat ($CCAT)" (55). Slug /post/how-to-spot-fake-embercurve-swap-page-costco-cat unchanged; body/H1 still "How to Spot a Fake EmberCurve or Swap Page: Costco Cat ($CCAT)"; meta description and HowTo schema name/steps unchanged (3 tags before and after). Live og:title followed the new title tag. publishStatus PUBLISH_STATUS_PUBLISHED; resolved title source TAG_SOURCE_ITEM.
Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): each new sentence prefix present once in the article body with the correct web-link href and title-phrase anchor text (the Recent Posts widget may also link the same titles, as before); destination URLs HTTP 200 with one real H1; one H1 on every edited post; full CA still present; FAQPage still present; NFA still present; Related guides still present on the three fake-support posts that already had it. EmberCurve <title> is the exact 55-character new text; H1 unchanged. No failed live checks.

## 2026-11-22 (Sun) ~6:40 PM PT — sweep #28
Raw audit: /workspace/wix/sweep_1122/audit/ (audit.py, audit.txt, meta.json, pages.json, sitemap.xml, *.html, draft_216d.txt)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps, 52 URLs, 40 posts), all portfolio pages and all 40 blog posts. /faq 404 as always (by design). /portfolio-collections/portfolio canonicals to /portfolio (as before). No breakage, no Wix error / "site not published" text.
- All pages: 1 H1, 0 images missing alt, self-canonical, no noindex, no banned strings; every post has the full CA and FAQPage schema; no meta <120 or >160; no title >60. Every internal /post/ link on every live post is in the sitemap and returns 200 (0 broken). First sitemap index fetch again lacked blog-posts-sitemap; retry listed all 5 (same transient as sweep #27).
- Today's 2:10 PM applied changes still LIVE (each sentence present once, 1 H1): wallet-safety, stay-safe and official-links fake-support sentences; slippage "Price impact is a different number from slippage..."; swap-quote "For a full explainer, see..."; EmberCurve <title> = "Spot a Fake EmberCurve or Swap Page: Costco Cat ($CCAT)" (55).
- Today's 10 AM auto-post LIVE: /post/how-to-switch-to-solana-in-your-wallet-costco-cat (title 58, meta 135, og:image + og:image:alt ok, 1 H1, CA x3, Costco Wholesale disclaimer, NFA, Telegram link; 8 outlinks all 200; posts-sitemap lastmod 2026-11-22). Body inlinks from other posts: 0 (Recent Posts widget only).
- NEW FINDING: the 4 posts published Sat Nov 21 ~7:56 AM PT have NO og:image / og:image:alt / twitter:image (twitter:card is summary_large_image, so X/Telegram shares show no picture): how-to-buy-costco-cat-on-embercurve, how-to-buy-costco-cat-on-jupiter-raydium-phantom, costco-pussy-cat-vs-costco-cat-ccat, how-to-spot-fake-embercurve-swap-page-costco-cat. (3 old Sept posts have og:image but no og:image:alt; low priority.)
- Wix connector (read-only GET draft 216d3573, v2 #8 Mon Nov 23 10 AM "What Is a Failed Solana Transaction? Costco Cat ($CCAT)"): status UNPUBLISHED, hasUnpublishedChanges false; still links 2 unpublished posts (404): /post/what-are-transaction-confirmations-costco-cat and /post/how-to-confirm-solana-transaction-costco-cat (one paragraph, under "Failed is not the same as sent"). Other 4 links 200. The 10 AM link check should catch it; pre-fix offered below.
- Posts with 0 body inlinks (widget only): how-to-check-liquidity, join-the-community, transparency-report, read-a-meme-coin-chart, what-is-a-ccat-meme-coin, is-there-a-costco-meme-coin, switch-to-solana (today), build-trust, four-market-cycles, confirm-full-mint.
- PageSpeed / Search Console: not checked (no connector).
- Freshness: good (daily; next Mon Nov 23 10 AM failed-transaction, 4 PM fake-token-charts only if traffic holds).
### Suggestions sent to Mike (ranked)
1. Link today's switch-to-Solana post from its 2 closest live posts (title phrase linked to https://www.costcocat.com/post/how-to-switch-to-solana-in-your-wallet-costco-cat, target SELF):
   a. /post/how-to-add-token-in-phantom-costco-cat, section "If the token does not show", new sentence right after the bullet list (after "Look up your public wallet address on Solscan..."), before "Adding a custom token is not the same as connecting Phantom...": "Not sure your wallet is on Solana? See How to Switch to Solana in Your Wallet: Costco Cat ($CCAT)."
   b. /post/why-you-need-sol-in-your-wallet-costco-cat, section "How to check, without unsafe shortcuts", new sentence right after the numbered list (after "...review conditions on the official Chart and Token Stats page."), before "If a site or a person in a DM offers to...": "If your wallet is set to another network, see How to Switch to Solana in Your Wallet: Costco Cat ($CCAT)."
2. Add a share image to the 4 Nov 21 posts via Item SEO Tags (no visible change; same method as sweep #2): og:image + twitter:image = https://static.wixstatic.com/media/9d1798_7328f6b4e18f4ee0938adaa5450e62a9~mv2.jpg (mascot image already used as og:image on the fake-support post; HTTP 200), og:image:alt "Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, surrounded by gold coins". Posts: how-to-buy-costco-cat-on-embercurve, how-to-buy-costco-cat-on-jupiter-raydium-phantom, costco-pussy-cat-vs-costco-cat-ccat, how-to-spot-fake-embercurve-swap-page-costco-cat.
3. Pre-fix Monday's draft 216d3573 (before 10 AM Mon Nov 23) so it can't publish with 404 links: in the "Failed is not the same as sent" paragraph, replace "For status labels, see What Are Transaction Confirmations? Costco Cat ($CCAT) and How to Confirm a Solana Transaction: Costco Cat ($CCAT)." -> "To rule out a fee problem first, see Why You Need SOL in Your Wallet: Costco Cat ($CCAT)." (title phrase linked to /post/why-you-need-sol-in-your-wallet-costco-cat). Draft stays unpublished; switch back once those posts go live (how-to-confirm-solana-transaction v2 #21 ~Nov 29; what-are-transaction-confirmations v2 #57 ~Dec 17, per sweep #26 notes).
Status: applied Sun Nov 22 ~6:47 PM PT (Mike approved "All seo fixes" at 6:41 PM PT). Backups: /workspace/wix/backups/seo_sweeps_before_1122_sweep28_apply.md. Live verify: /workspace/wix/sweep_1122/apply28/live_verify_v2.json plus cache-busted curl (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS; Monday draft public URL still 404). Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb. Aaaa Genetics was not selected or changed.
3. APPLIED TO DRAFT ONLY (most time-sensitive; Draft Posts Get with URL+RICH_CONTENT, then Update Draft Post action UPDATE, not UPDATE_PUBLISH). post 216d3573-84ae-439e-8c00-2b4930fc0ed6 /post/what-is-a-failed-solana-transaction-costco-cat stayed UNPUBLISHED (scheduledPublishDate null; hasUnpublishedChanges false before and after; public URL still 404). In the "Failed is not the same as sent" paragraph, replaced "For status labels, see What Are Transaction Confirmations? Costco Cat ($CCAT) and How to Confirm a Solana Transaction: Costco Cat ($CCAT)." (links to the still-unpublished /post/what-are-transaction-confirmations-costco-cat and /post/how-to-confirm-solana-transaction-costco-cat) with "To rule out a fee problem first, see Why You Need SOL in Your Wallet: Costco Cat ($CCAT)." Title phrase linked to https://www.costcocat.com/post/why-you-need-sol-in-your-wallet-costco-cat (target SELF). Node count stayed 36; title/H1, SEO meta, and the rest of the paragraph left in place. API re-read: new sentence present, old dead-link sentence absent.
   RESTORE LATER: once both destination posts are live, put the original "For status labels, see..." sentence and its two SELF links back in this paragraph (how-to-confirm-solana-transaction v2 #21 ~Nov 29; what-are-transaction-confirmations v2 #57 ~Dec 17, per sweep #26 notes). Those two slugs still 404 as of this apply.
1. APPLIED LIVE (Draft Posts Get with URL+RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH; one new paragraph after the list spacer and before the named next sentence). Title/H1, SEO meta, CA, FAQPage, and NFA left in place. hasUnpublishedChanges was false before the write (still false after; status stayed PUBLISHED).
   a. post dc807def-fa66-4a9f-9f98-3309191e4282 /post/how-to-add-token-in-phantom-costco-cat (60 -> 61 nodes). New sentence in "If the token does not show", after the bullet list ending "Look up your public wallet address on Solscan..." and before "Adding a custom token is not the same as connecting Phantom...": "Not sure your wallet is on Solana? See How to Switch to Solana in Your Wallet: Costco Cat ($CCAT)." Title phrase linked to https://www.costcocat.com/post/how-to-switch-to-solana-in-your-wallet-costco-cat (target SELF).
   b. post da2686de-8ba0-458d-8bf9-63d68f80246a /post/why-you-need-sol-in-your-wallet-costco-cat (48 -> 49 nodes). New sentence in "How to check, without unsafe shortcuts", after the list ending "...review conditions on the official Chart and Token Stats page." and before "If a site or a person in a DM offers to...": "If your wallet is set to another network, see How to Switch to Solana in Your Wallet: Costco Cat ($CCAT)." Same destination link (target SELF).
2. APPLIED LIVE (Item SEO Tags, BLOG_POST Get then Set Item SEO Tags with fieldMask "tags", full tag merge, publish:true). Added og:image + twitter:image https://static.wixstatic.com/media/9d1798_7328f6b4e18f4ee0938adaa5450e62a9~mv2.jpg (same mascot image already used on the fake-support / switch-to-Solana posts; image HTTP 200) and og:image:alt "Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, surrounded by gold coins". Existing title, meta description, and HowTo tags kept (3 -> 6 tags on each post). Body/H1 unchanged; EmberCurve SEO title remains the sweep #27 55-character text. publishStatus PUBLISH_STATUS_PUBLISHED.
   a. post 8784d1e5-ea0c-4ec9-994c-4dcc93650d26 /post/how-to-buy-costco-cat-on-embercurve
   b. post aca8b718-b3bd-44eb-9620-ac4f462e78e4 /post/how-to-buy-costco-cat-on-jupiter-raydium-phantom
   c. post 472beed5-d94c-47dd-8c69-8a430e7d447e /post/costco-pussy-cat-vs-costco-cat-ccat
   d. post 9e5787f4-212e-4c0b-97fd-3c2769dc0dac /post/how-to-spot-fake-embercurve-swap-page-costco-cat
Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): each new sentence present once in the article body (not only the Recent Posts widget) with the correct href and title-phrase anchor text; destination /post/how-to-switch-to-solana-in-your-wallet-costco-cat HTTP 200 with one real H1; one H1 on every edited live post; FAQPage still present. All four Nov 21 posts render og:image, og:image:alt (exact alt text), and twitter:image with media id 9d1798_7328f6b4e18f4ee0938adaa5450e62a9. EmberCurve <title> still "Spot a Fake EmberCurve or Swap Page: Costco Cat ($CCAT)" (55). Monday draft remains unpublished (public 404). No failed live checks.

## 2026-11-25 ~7:26 PM Pacific — NFT collection SEO push (usage cap before reset)

Usage-limited push for Mike, focused on the Costco Cat NFT collection. Drafts only. Nothing published. Live pages were not edited. Aaaa Genetics was not selected or changed. Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb. Hard stop before 7:50 PM Pacific (ahead of the 7:57 PM reset). Files: `/workspace/wix/seo_push_2026-11-25/`.

### Checked (no redo)
- `/nft-collection` already in good shape: title 60, meta 151, H1 uses "Hand-Drawn" (250/350 counts not in visible text, as intended after the Nov 3 count removal), image alts already start with "Costco Cat ($CCAT) NFT #...", CollectionPage + Organization JSON-LD present, og:image + alt present, "Not affiliated with Costco" and NFA present, internal link to Meme Coin vs NFT present.
- Existing live NFT posts left alone: `/post/meme-coin-vs-nft-costco-cat-ccat` and `/post/phantom-wallet-nft-guide-costco-cat-ccat`. Older unpublished NFT review copy 030e5bb8 left unpublished.
- Keyword gap still open: "how to spot fake nft mint" / fake Solana NFT mint (public slug was 404).
- Genesis 350 plan exists at `/workspace/nfts/genesis_350_plan_2026-11-22.md` but is plan-only and not public; 350 / KOL-gift details were not added to any public-facing draft.

### Made (unpublished)
1. UNPUBLISHED Wix blog draft, id `5bafe1ad-dfcd-4403-934c-685c3a4ab29b`, slug `how-to-spot-a-fake-solana-nft-mint-costco-cat`. Title (54) "How to Spot a Fake Solana NFT Mint: Costco Cat ($CCAT)"; meta/excerpt (142) "How to spot a fake Solana NFT mint, avoid scam links and lookalike collections, and where Costco Cat ($CCAT) will announce the real mint. NFA."; keyword "how to spot fake nft mint". Status UNPUBLISHED, firstPublishedDate null, public URL HTTP 404. Body includes not-affiliated line (top+end), NFA, token CA, official mint-announcement sources, fake-mint warning signs, links to `/nft-collection`, Meme Coin vs NFT, Phantom NFT guide, wallet safety, official-links, Which CCAT, fake support, How to Buy, and Token Hub. No 350/KOL details, no mint date/price/link. Cover/in-body image `9d1798_fe19ba9667f444a296f026468ab55b59~mv2.jpg`, alt "Costco Cat ($CCAT) NFT: orange tabby cat in a warehouse vest". SEO tags (title, meta, og, twitter:image, FAQPage JSON-LD) saved on the draft via Update Draft Post action UPDATE only (Item SEO Tags returned ITEM_NOT_FOUND for this unpublished draft, so tags were not written through that API). Markdown copy: `/workspace/wix/seo_push_2026-11-25/how-to-spot-a-fake-solana-nft-mint-costco-cat.md`.
2. Proposed `/nft-collection` add-ons after the draft is published (not applied): `/workspace/wix/seo_push_2026-11-25/nft-collection-proposed-additions.md` — one internal link plus an optional FAQ that no mint link is live yet.
3. HOLD file only (not a Wix draft): `/workspace/wix/seo_push_2026-11-25/genesis_350_page_update_HOLD.md` — reminder to update `/nft-collection` for Genesis 350 only after Mike says that plan is public.

Status: awaiting Mike's approval to publish the fake-mint draft. No live SEO changes tonight.

## 2026-11-26 4 PM temp link swaps
Post bc470f05 (unexpected prompts): link to how-to-revoke-solana-token-approval-costco-cat (v2 #36 ~Dec 7) swapped to solana-wallet-safety-costco-cat-ccat; link to how-to-spot-a-rug-pull-solana (not live) swapped to how-to-avoid-fake-token-charts-costco-cat. Restore revoke link once live.

## 2026-11-26 (Thu) ~6:55 PM PT — sweep #29
Raw audit: /workspace/wix/sweep_1126/ (audit.py, audit.txt, ftc.html, usp.html). (No daily sweep logged Nov 23–25; usage cap / NFT push.)
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps, 55 URLs, 43 posts), all portfolio pages and all 43 posts. /faq 404 as always (by design). /portfolio-collections/portfolio canonicals to /portfolio (as before). No Wix error / "site not published" text. No breakage.
- All pages: 1 H1, 0 images missing alt, self-canonical, no noindex, no banned strings, full CA on every post, no meta <120 or >160, no title >60, 0 broken internal /post/ links. Every post has og:image.
- New since sweep #28, all LIVE: failed-transaction (Nov 23 10:05 AM PT), how-to-avoid-fake-token-charts (today 10:01 AM PT), how-to-avoid-signing-unexpected-prompts (today 4:01 PM PT; live <title> correct; note blog_autopost_log line shows "Costco Cat ()" = shell-escaping typo in the log only).
- Nov 22 applied changes and Nov 21 og:image tags still live. NFT fake-mint draft 5bafe1ad still unpublished (public 404, expected).
- CORRECTION: audit.py's FAQPage check was a false positive. Wix pages used to carry the feature-flag string "deduplicateFAQPageStructuredData", which matched "FAQPage". Wix dropped that flag, so the real picture shows: 14 of 43 posts have NO FAQPage JSON-LD (what-is-costco-cat-ccat, solana-meme-coin-rewards, build-trust, meet-the-publicly-named-dev, buy-on-embercurve, buy-on-jupiter-raydium-phantom, what-is-embercurve, fake-token-charts, fake-embercurve-swap-page, join-the-community, which-ccat, how-to-buy-on-solana, stay-safe, pussy-cat-vs-costco-cat). 10 of them have HowTo schema. Only fake-token-charts (today) has a visible FAQ section (4 Qs) without matching FAQPage; join-the-community has 4 question H3s. Earlier "every post has FAQPage" lines in sweeps #27/#28 were wrong. audit.py needs a stricter check ('"@type":"FAQPage"').
- Today's 4 PM temp swap note said how-to-spot-a-rug-pull-solana was "not live", but it IS live (HTTP 200, published Oct 31, title "How to Spot a Rug Pull on Solana | Costco Cat ($CCAT)"). Unexpected-prompts post now has 0 rug-pull links. Revoke slug still 404 (expected, ~Dec 7).
- Wix connector not queried (public crawl sufficient). PageSpeed / Search Console: not checked (no connector).
- Freshness: good (2 posts today).
### Suggestions sent to Mike (ranked)
1. Add FAQPage JSON-LD to /post/how-to-avoid-fake-token-charts-costco-cat (post f7702134), via Item SEO Tags, matching its visible FAQ word-for-word (4 Q&As: "Where is the official Costco Cat ($CCAT) chart?" / "A friend sent me a chart link. Is that safe to open?" / "The ticker says CCAT. Isn't that enough?" / "Do I need to connect a wallet to view the official chart?"). Keep existing HowTo.
2. Restore a rug-pull link in /post/how-to-avoid-signing-unexpected-prompts-costco-cat (post bc470f05): new sentence right after "If a site or mint looks off, use How to Avoid Fake Token Charts: Costco Cat ($CCAT).": "For more warning signs, see How to Spot a Rug Pull on Solana." linked to /post/how-to-spot-a-rug-pull-solana (target SELF).
3. Still awaiting a yes from the Nov 25 NFT push: publish draft 5bafe1ad "How to Spot a Fake Solana NFT Mint: Costco Cat ($CCAT)", then add the /nft-collection link from nft-collection-proposed-additions.md.

## 2026-11-26 ~9:16 PM Pacific — sweep #29 apply (Mike: "do all seo suggestions")

Mike approved all three sweep #29 suggestions in chat at 9:11 PM Pacific. Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb. Aaaa Genetics was not selected or changed. Live pages were only changed as listed below. Artifacts: `/workspace/wix/sweep_1126/apply29/` (live_verify.json, plain + Googlebot HTML). Backup: `/workspace/wix/backups/seo_sweeps_before_1126_sweep29_apply.md`.

1. Fake Token Charts (post f7702134-47dc-458f-b9b3-2a3195dbd466) /post/how-to-avoid-fake-token-charts-costco-cat — already live, no write.
   Item SEO Tags already had hasOverride true, publishStatus PUBLISH_STATUS_PUBLISHED, 7 tags including HowTo and FAQPage JSON-LD. Visible FAQ (4 Q&As) already matched the schema word-for-word. HowTo was already present. A second FAQPage tag was not added, to avoid duplicate schema. Tonight's sweep #29 audit had listed this post as missing FAQPage; live source and the Item SEO Tags API both show it is present (one FAQPage, one HowTo).
   Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): <title> unchanged; one H1; FAQPage questions/answers exact; HowTo kept.

2. APPLIED LIVE (Draft Posts Get with URL+RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH). Post bc470f05-1185-4c00-ab9a-88848adba964 /post/how-to-avoid-signing-unexpected-prompts-costco-cat. hasUnpublishedChanges was false before the write (still false after; status stayed PUBLISHED). Title/H1, SEO meta, FAQPage, and HowTo left in place. After the existing sentence "If a site or mint looks off, use How to Avoid Fake Token Charts: Costco Cat ($CCAT)." a new sentence was added in the same paragraph: "For more warning signs, see How to Spot a Rug Pull on Solana." with that title linked to https://www.costcocat.com/post/how-to-spot-a-rug-pull-solana (target SELF). Node count stayed 39.
   Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): new sentence present once in the article body, immediately after the Fake Token Charts sentence and before the "Stay safe" heading; one href to /post/how-to-spot-a-rug-pull-solana; destination HTTP 200 with one real H1; one H1 on the edited post; FAQPage and HowTo still present.

3. PUBLISHED after brand check (Publish Draft Post). Draft 5bafe1ad-dfcd-4403-934c-685c3a4ab29b "How to Spot a Fake Solana NFT Mint: Costco Cat ($CCAT)", slug how-to-spot-a-fake-solana-nft-mint-costco-cat. Brand check passed: "Not affiliated with Costco" and NFA present; no 250, no 350, no numeric price, no sale date. (The body still mentions the already-public NFT page line that $CCAT holders and early-list members get a lower holder price at mint, with no dollar amount.) firstPublishedDate 2026-11-27T04:15:59.498Z = 9:15:59 PM Pacific (America/Vancouver). Status PUBLISHED.
   Live verified (plain + Googlebot, HTTP 200, self-canonical, cf-cache MISS): https://www.costcocat.com/post/how-to-spot-a-fake-solana-nft-mint-costco-cat — title 54, one H1, FAQPage present, not-affiliated + NFA present, no 250/350.

### /nft-collection follow-up — not applied (Editor only)
No public Wix REST API was found that can edit the visible body of a classic Editor static page. FAQPage schema was not added on its own, because the new FAQ is not visible on the page yet (Google wants visible Q&As to match). Genesis 350 remains on hold (`/workspace/wix/seo_push_2026-11-25/genesis_350_page_update_HOLD.md`). Exact Editor copy still waiting, from `/workspace/wix/seo_push_2026-11-25/nft-collection-proposed-additions.md`:

1. After the intro safety paragraph that says the only official mint link will be posted on costcocat.com, add: "Want the warning signs first? Read How to Spot a Fake Solana NFT Mint: Costco Cat ($CCAT)." Link the title to https://www.costcocat.com/post/how-to-spot-a-fake-solana-nft-mint-costco-cat
2. Optional FAQ (no count, no sale date, no price): Q: "Is any Costco Cat ($CCAT) NFT mint link live right now?" A: "No. The mint date will be announced soon on costcocat.com. Any mint link you see before that is not official."

Live /nft-collection still HTTP 200, unchanged, and does not yet link to the new post.
- 2026-11-27 TEMP LINK SWAP in address-poisoning post: activity-list, public-wallet-address, send-costco-cat-between-wallets-safely links point to related live posts; restore when live.

## 2026-11-27 (Fri) ~6:50 PM PT — sweep #30
Raw audit: /workspace/wix/sweep_1127/ (audit.py with stricter '"@type":"FAQPage"' check, audit.txt, p_*.html for all 46 posts).
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps, 58 URLs, 46 posts) and every post/portfolio page. /faq 404 as always (by design). /portfolio-collections/portfolio canonical -> /portfolio (as before). No Wix error / "site not published" text. No breakage.
- All pages: 1 H1, 0 images missing alt, self-canonical, no noindex, no banned strings, full CA on every post, no meta <120 or >160, no title >60, 0 broken internal /post/ links.
- Sweep #29 applies still live: rug-pull link in unexpected-prompts post; fake-NFT-mint post live (in sitemap, lastmod 11-27, FAQPage, 1 H1).
- New today, live: how-to-spot-address-poisoning-on-solana-costco-cat (10:03 AM PT, FAQPage), what-are-priority-fees-on-solana-costco-cat (3:59 PM PT, FAQPage; linked from 25 pages incl. Recent Posts widget). how-to-confirm-you-copied-the-full-mint-costco-cat returns 200.
- 13 older posts lack FAQPage JSON-LD (same list as #29; most carry HowTo). Not re-suggested.
- ORPHANS (0 in-body links from any post, home or /blog): is-there-a-costco-meme-coin-costco-cat, what-is-a-ccat-meme-coin-costco-cat, how-to-check-liquidity-solana-costco-cat.
- Wix connector not queried (public crawl sufficient). PageSpeed / Search Console: not checked.
- Freshness: good (2 posts today).
### Suggestions sent to Mike (ranked)
1. which-ccat-is-costco-cat-verify-contract, Related guides list: add "Is There a Costco Meme Coin? Meet Costco Cat ($CCAT)" -> /post/is-there-a-costco-meme-coin-costco-cat and "What Is a CCAT Meme Coin? Costco Cat ($CCAT) Explained" -> /post/what-is-a-ccat-meme-coin-costco-cat.
2. costco-pussy-cat-vs-costco-cat-ccat, Related guides list: add "Is There a Costco Meme Coin? Meet Costco Cat ($CCAT)" -> /post/is-there-a-costco-meme-coin-costco-cat.
3. how-to-avoid-fake-token-charts-costco-cat, end of the Stay safe section: add "Before you size a trade, read How to Check Liquidity on Solana: Costco Cat ($CCAT)." linked to /post/how-to-check-liquidity-solana-costco-cat.
Still pending from #29: /nft-collection Editor link + optional FAQ (Editor-only).

- 2026-11-28 swapped unpublished links in tx-fee post: how-to-find-a-transaction-signature->how-to-confirm-you-copied-the-full-mint; what-is-a-solana-block-explorer->how-to-read-a-swap-quote-on-solana; what-is-sol-vs-an-spl-token->how-to-add-token-in-phantom. Restore once originals go live.
- 2026-11-28 clipboard-scams post: swapped unpublished links what-is-a-public-wallet-address-costco-cat->solana-wallet-safety-costco-cat-ccat; how-to-send-costco-cat-between-wallets-safely->how-to-confirm-you-copied-the-full-mint-costco-cat. Restore once originals go live.

## 2026-11-28 (Sat) ~6:55 PM PT — sweep #31
Raw audit: /workspace/wix/sweep_1128/ (audit.py, audit.txt, pages.json, sitemap.xml).
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps, 60 URLs, 48 posts) and every post/portfolio page. /faq 404 (by design). /portfolio-collections/portfolio canonical -> /portfolio (as before). No Wix error / "site not published" text. No breakage. 0 broken internal /post/ links, no title >60, no meta <120 or >160.
- New today, live and in sitemap (lastmod 11-28): how-to-check-a-solana-transaction-fee-costco-cat (~10:05 AM PT) and how-to-avoid-clipboard-address-scams-costco-cat (~4:00 PM PT). Both 1 H1, full CA, not-affiliated line, NFA, FAQPage + HowTo confirmed by direct fetch (audit's noFAQschema flag on these two was a false positive; 13 older posts still lack FAQPage, not re-suggested).
- Today's temp link swaps in both new posts resolve to live (200) pages.
- Sweep #30 suggestions NOT applied yet: is-there-a-costco-meme-coin, what-is-a-ccat-meme-coin, how-to-check-liquidity still have 0 in-body inlinks. Both new posts also have 0 in-body inlinks (only /blog list).
- Wix connector not queried (public crawl sufficient). PageSpeed / Search Console: not checked.
- Freshness: good (2 posts today).
### Suggestions sent to Mike (ranked)
1. how-to-spot-address-poisoning-on-solana-costco-cat, end of the "How this differs"/safety section: add "If the address changes the moment you paste it, that is a different trick. See How to Avoid Clipboard Address Scams: Costco Cat ($CCAT)." linked to /post/how-to-avoid-clipboard-address-scams-costco-cat.
2. what-are-priority-fees-on-solana-costco-cat, end of body before Stay safe: add "To see what a finished swap actually cost, read How to Check a Solana Transaction Fee: Costco Cat ($CCAT)." linked to /post/how-to-check-a-solana-transaction-fee-costco-cat.
3. Still waiting from #30: the 3 orphan-fix links (which-ccat + pussy-cat-vs Related guides; liquidity line in fake-token-charts). Also still pending from #29: /nft-collection Editor link + optional FAQ.


## 2026-11-28 (Sat) ~9:51 PM Pacific — sweep #30/#31 apply (Mike: "Make all suggestions")

Mike approved all remaining sweep #30 and #31 on-site link suggestions in chat at 9:44 PM Pacific ("Make all suggestions"). Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb. Aaaa Genetics was not selected or changed. Live pages were only changed as listed below. Method: Draft Posts Get with URL+RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH, then live fetch. Artifacts: `/workspace/wix/sweep_1128/apply31/` (execute_apply.js, outlines, live_verify.json, plain HTML). Backup: `/workspace/wix/backups/seo_sweeps_before_1128_sweep31_apply.md`. Brand check: "Not affiliated with Costco Wholesale" wording left unchanged on every edited post; no logos added.

1. APPLIED LIVE. Post 61a4fc41-03a6-4ed6-83d6-98639080fe5c /post/how-to-spot-address-poisoning-on-solana-costco-cat. hasUnpublishedChanges was false before the write; status stayed PUBLISHED. Title/H1, SEO meta, and the affiliation line left in place. At the end of the Stay safe section, after "If a mint or a destination looks wrong, use How to Spot a Rug Pull on Solana: Costco Cat ($CCAT) Guide." and before FAQ, a new paragraph was added: "If the address changes the moment you paste it, that is a different trick. See How to Avoid Clipboard Address Scams: Costco Cat ($CCAT)." with that title linked to https://www.costcocat.com/post/how-to-avoid-clipboard-address-scams-costco-cat (target SELF). Node count 34 → 35.
   Live verified (plain, HTTP 200, cf-cache MISS): new sentence present once in the article body, immediately after the Stay safe paragraph and before the FAQ heading; one in-body href to /post/how-to-avoid-clipboard-address-scams-costco-cat; destination HTTP 200 with one real H1; one H1 on the edited post; affiliation line unchanged.

2. APPLIED LIVE. Post acd8311e-2a52-439b-bc3d-7073bc473ada /post/what-are-priority-fees-on-solana-costco-cat. hasUnpublishedChanges was false; status stayed PUBLISHED. This post has no "Stay safe" heading. The new sentence was added at the end of the body, after the last "Watch for fee-related scams" paragraph ("If a failed swap also involved a lookalike token or a thin pool, use the Rug Pull guide before you try again.") and immediately before FAQ: "To see what a finished swap actually cost, read How to Check a Solana Transaction Fee: Costco Cat ($CCAT)." with that title linked to https://www.costcocat.com/post/how-to-check-a-solana-transaction-fee-costco-cat (target SELF). Node count 41 → 42.
   Live verified (plain, HTTP 200, cf-cache MISS): new sentence present once in the article body, immediately before FAQ; one in-body href to /post/how-to-check-a-solana-transaction-fee-costco-cat; destination HTTP 200 with one real H1; one H1 on the edited post; affiliation line unchanged.

3. APPLIED LIVE (sweep #30 orphan fixes).
   a. Post f6ea5c4e-ebd9-4f8f-ac60-b0fcbc53afcf /post/which-ccat-is-costco-cat-verify-contract. Related guides bulleted list gained two items, after the existing four: "Is There a Costco Meme Coin? Meet Costco Cat ($CCAT)" → https://www.costcocat.com/post/is-there-a-costco-meme-coin-costco-cat and "What Is a CCAT Meme Coin? Costco Cat ($CCAT) Explained" → https://www.costcocat.com/post/what-is-a-ccat-meme-coin-costco-cat (target SELF). List 4 → 6 items. Node count stayed 44. (The second anchor uses the exact sweep #30 wording; the destination H1 is "What Is a CCAT Meme Coin? Meet Costco Cat ($CCAT)".)
   b. Post 472beed5-d94c-47dd-8c69-8a430e7d447e /post/costco-pussy-cat-vs-costco-cat-ccat. Related guides list (paragraph links) gained "Is There a Costco Meme Coin? Meet Costco Cat ($CCAT)" after "How to spot a fake EmberCurve or swap page," linked to https://www.costcocat.com/post/is-there-a-costco-meme-coin-costco-cat (target SELF). Node count 33 → 34.
   c. Post f7702134-47dc-458f-b9b3-2a3195dbd466 /post/how-to-avoid-fake-token-charts-costco-cat. This post has no "Stay safe" heading. At the end of Official links only (the last pre-FAQ safety section), after "No official team member will DM you first with a chart, a wallet sync, or a chance to catch up on a price move." and before FAQ, a new paragraph was added: "Before you size a trade, read How to Check Liquidity on Solana: Costco Cat ($CCAT)." with that title linked to https://www.costcocat.com/post/how-to-check-liquidity-solana-costco-cat (target SELF). Node count 46 → 47.
   Live verified (plain, HTTP 200, cf-cache MISS) for all three: new link text present once in the article body; hrefs point at the live destination URLs above; each destination HTTP 200 with one real H1; one H1 on each edited post; affiliation lines unchanged.

### /nft-collection follow-up — not applied (Editor only)
No public Wix REST API was used or attempted for this classic Editor static page, per the brief. Exact Editor copy still waiting, unchanged from `/workspace/wix/seo_push_2026-11-25/nft-collection-proposed-additions.md` and the 2026-11-26 sweep #29 apply log:

1. Page: https://www.costcocat.com/nft-collection
   Location: after the intro safety paragraph that says the only official mint link will be posted on costcocat.com.
   Add: "Want the warning signs first? Read How to Spot a Fake Solana NFT Mint: Costco Cat ($CCAT)."
   Link the title "How to Spot a Fake Solana NFT Mint: Costco Cat ($CCAT)" to https://www.costcocat.com/post/how-to-spot-a-fake-solana-nft-mint-costco-cat
2. Optional FAQ (no count, no sale date, no price): Q: "Is any Costco Cat ($CCAT) NFT mint link live right now?" A: "No. The mint date will be announced soon on costcocat.com. Any mint link you see before that is not official."

Live /nft-collection was not edited tonight.
- 2026-11-29 fake-airdrop post: swapped unpublished link how-to-hide-spam-tokens-phantom-costco-cat->how-to-add-token-in-phantom-costco-cat. Restore once original goes live.
- 2026-11-29 swap in d0b91e9a draft: verify-contract->recognize-official-links; buy-on-solana->buy-on-embercurve; restore when originals go live

## 2026-11-29 (Sun) ~6:50 PM PT — sweep #32
Raw audit: /workspace/wix/sweep_1129/ (audit.py, audit.txt, pages.json, sitemap.xml).
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps, 62 URLs, 50 posts) and every post/portfolio page. /faq 404 (by design). /portfolio-collections/portfolio canonical -> /portfolio (as before). No Wix error / "site not published" text. No breakage. 0 broken internal /post/ links, no title >60, no meta <120 or >160, 0 images missing alt, 1 H1 everywhere.
- New today, live: how-to-check-a-website-before-connecting-costco-cat (title 60, meta 136) and how-to-spot-a-fake-airdrop-claim-costco-cat (title 52, meta 138). Both 1 H1, full CA, FAQPage, ~30 inlinks (Recent Posts widget). Temp link swaps resolve to 200 pages.
- Sweep #30/#31 applies all still live (orphans now 1+ inlinks each).
- /nft-collection Editor link is now LIVE: "Want the warning signs first? Read How to Spot a Fake Solana NFT Mint: Costco Cat ($CCAT)." Optional mint-link FAQ still not added.
- Same 13 older posts lack FAQPage (not re-suggested).
- Remaining 0 in-body inlinks: costco-cat-transparency-report-on-chain, four-market-cycles-costco-cat-ccat, build-trust-the-future-of-meme-coin-investing, join-the-costco-cat-community-transparency-in-crypto.
- Wix connector not queried (public crawl sufficient). PageSpeed / Search Console: not checked.
- Freshness: good (2 posts today).
### Suggestions sent to Mike (ranked)
1. meet-the-publicly-named-dev-behind-costco-cat, Related guides list: add "Four Market Cycles, Publicly Named Dev: Costco Cat ($CCAT)" -> /post/four-market-cycles-costco-cat-ccat and "Costco Cat ($CCAT) Transparency Report: On-Chain Checks" -> /post/costco-cat-transparency-report-on-chain.
2. how-to-spot-a-rug-pull-solana, end of Quick rug pull checklist (after the Token Hub sentence, before FAQ): add "Want a plain checklist for any meme coin? Read Meme Coin Trust Checks: Costco Cat ($CCAT) Guide." linked to /post/build-trust-the-future-of-meme-coin-investing.
3. how-to-spot-fake-support-accounts-costco-cat, Related guides: add "Join the Costco Cat ($CCAT) Community on X and Telegram" -> /post/join-the-costco-cat-community-transparency-in-crypto.
Still optional from #29: /nft-collection FAQ (Editor-only).


## 2026-11-29 (Sun) ~7:44 PM Pacific — sweep #32 apply (Mike: "All three plus the NFT FAQ"; NFT FAQ left for the Editor)

Mike approved all three sweep #32 on-site link suggestions in chat at 7:39 PM Pacific ("All three plus the NFT FAQ"). The /nft-collection FAQ was not applied here (Editor-only; left for a later Editor pass). Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb. Aaaa Genetics and Symphony were not selected or changed. Live pages were only changed as listed below. Method: Draft Posts Get with URL+RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH, then live fetch. Artifacts: `/workspace/wix/sweep_1129/apply32/` (execute_apply.js, drafts_before.json, live_verify.json, Googlebot HTML). Backups: `/workspace/wix/backups/seo_sweeps_before_1129_sweep32_apply.md` and `/workspace/wix/backups/*_draft_before_sweep32_2026-11-29.json`. Brand check: "Not affiliated with Costco Wholesale" wording left unchanged on every edited post; no images added.

1. APPLIED LIVE (sweep #32 item 1). Post b04f3b40-b45d-432e-aa9f-6fd580c20ae1 /post/meet-the-publicly-named-dev-behind-costco-cat. Related guides bulleted list gained two items, after the existing four: "Four Market Cycles, Publicly Named Dev: Costco Cat ($CCAT)" → https://www.costcocat.com/post/four-market-cycles-costco-cat-ccat and "Costco Cat ($CCAT) Transparency Report: On-Chain Checks" → https://www.costcocat.com/post/costco-cat-transparency-report-on-chain (target SELF). List 4 → 6 items. Node count stayed 21.

2. APPLIED LIVE (sweep #32 item 2). Post f0840b88-14ef-4625-82b2-445dd5d70f5a /post/how-to-spot-a-rug-pull-solana. After the Token Hub sentence at the end of the Quick rug pull checklist, and before FAQ, added: "Want a plain checklist for any meme coin? Read Meme Coin Trust Checks: Costco Cat ($CCAT) Guide." with the title linked to https://www.costcocat.com/post/build-trust-the-future-of-meme-coin-investing (target SELF). Node count 55 → 56.

3. APPLIED LIVE (sweep #32 item 3). Post 2b41d1cf-b04e-490f-ac75-c4ddfc81cd84 /post/how-to-spot-fake-support-accounts-costco-cat. Related guides (paragraph links) gained "Join the Costco Cat ($CCAT) Community on X and Telegram" after "Why Costco Cat ($CCAT) is called Costco Pussy Cat on-chain," linked to https://www.costcocat.com/post/join-the-costco-cat-community-transparency-in-crypto (target SELF). The existing three Related guides links on this post still use target BLANK; only the new item uses SELF, matching earlier internal-link applies. Node count 46 → 47.

Live verified (Googlebot UA, HTTP 200; one H1 each; cf-cache EXPIRED/MISS): each new title-phrase is present once in the article body with the correct web-link href and anchor text; destination URLs HTTP 200 with one real H1; full CA / NFA / "not affiliated with Costco Wholesale" wording still present on the edited posts. A plain browser UA from this network received Cloudflare's "Checking Your Request" interstitial (403), so live HTML was confirmed with the Googlebot UA used in prior sweeps. Title/H1, SEO meta, and FAQPage were left in place. The /nft-collection FAQ was not changed.
- 2026-11-30 link swap: post what-is-a-wallet-drainer-costco-cat: how-to-revoke-solana-token-approval-costco-cat -> solana-wallet-safety-costco-cat-ccat (restore when original is live)
- 2026-11-30: temp link swap in fake-wallet-download post: back-up-a-solana-wallet -> solana-wallet-safety; restore when live

## 2026-11-30 (Mon) ~6:55 PM PT — sweep #33
Raw audit: /workspace/wix/sweep_1130/ (audit.py, audit.txt, pages.json, meta.json, sitemap.xml).
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps, 64 URLs, 52 posts) and every post/portfolio page. /faq 404 (by design). /portfolio-collections/portfolio canonical -> /portfolio (as before). No Wix error / "site not published" text. No breakage. 0 broken internal /post/ links, no title >60, no meta <120 or >160, 0 images missing alt, 1 H1 everywhere.
- New today, live: how-to-spot-a-fake-wallet-download-costco-cat (title 54, meta 130) and what-is-a-wallet-drainer-costco-cat (title 51, meta 122). Both 1 H1, full CA, FAQPage. Temp link swaps resolve to 200 pages; originals (revoke-approval, back-up-a-solana-wallet, hide-spam-tokens, public-wallet-address) still 404 -> keep swaps.
- Sweep #32 applies all LIVE (meet-the-publicly-named-dev Related guides links to four-market-cycles + transparency-report; rug-pull -> build-trust; fake-support -> join-the-community). Note: first audit fetch of meet-the-publicly-named-dev was a stale render without them; cache-busted refetch (plain + Googlebot, cf MISS) confirmed both links.
- Same 13 older posts lack FAQPage (not re-suggested).
- 0 in-body inlinks (only the rotating Recent Posts widget): how-to-spot-a-fake-airdrop-claim-costco-cat, how-to-spot-a-fake-wallet-download-costco-cat, what-is-a-wallet-drainer-costco-cat. fake-solana-nft-mint linked only from /nft-collection.
- Wix connector not queried (public crawl sufficient). PageSpeed / Search Console: not checked.
- Freshness: good (2 posts today).
### Suggestions sent to Mike (ranked)
1. stay-safe-costco-cat-scam-wallet-safety-guide, "Common scams to watch for", right after "For the full list of fake support tells, see How to Spot Fake Support Accounts: Costco Cat ($CCAT).": add "For fake \"claim\" pages, read How to Spot a Fake Airdrop Claim: Costco Cat ($CCAT). For fake app files, read How to Spot a Fake Wallet Download: Costco Cat ($CCAT)." (titles linked to their /post/ URLs).
2. how-to-avoid-signing-unexpected-prompts-costco-cat, Stay safe, after its first sentence: add "To see how one signature can empty a wallet, read What Is a Wallet Drainer? Costco Cat ($CCAT) Safety." -> /post/what-is-a-wallet-drainer-costco-cat.
3. solana-wallet-safety-costco-cat-ccat, Related guides list: add "What Is a Wallet Drainer? Costco Cat ($CCAT) Safety" -> /post/what-is-a-wallet-drainer-costco-cat and "How to Spot a Fake Wallet Download: Costco Cat ($CCAT)" -> /post/how-to-spot-a-fake-wallet-download-costco-cat.
Still optional from #29: /nft-collection FAQ (Editor-only).


## 2026-11-30 (Mon) ~7:15 PM MST — sweep #33 apply (Mike: "Apply all")

Mike approved all three sweep #33 on-site link suggestions in chat ("Apply all"). Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb. Aaaa Genetics and Symphony were not selected or changed. Live pages were only changed as listed below. Method: Draft Posts Get with URL+RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH, then live fetch. Artifacts: `/workspace/wix/sweep_1130/apply33/` (execute_apply.js, drafts_before.json, live_verify.json, Googlebot HTML). Backups: `/workspace/wix/backups/seo_sweeps_before_1130_sweep33_apply.md` and `/workspace/wix/backups/*_draft_before_sweep33_2026-11-30.json`. Brand check: "Not affiliated with Costco Wholesale" wording left unchanged on every edited post; no images added.

1. APPLIED LIVE (sweep #33 item 1). Post daff5304-814c-427f-9239-553aff635cdc /post/stay-safe-costco-cat-scam-wallet-safety-guide. In "Common scams to watch for", right after "For the full list of fake support tells, see How to Spot Fake Support Accounts: Costco Cat ($CCAT).", added: "For fake \"claim\" pages, read How to Spot a Fake Airdrop Claim: Costco Cat ($CCAT). For fake app files, read How to Spot a Fake Wallet Download: Costco Cat ($CCAT)." with each title linked to its live post (target SELF): https://www.costcocat.com/post/how-to-spot-a-fake-airdrop-claim-costco-cat and https://www.costcocat.com/post/how-to-spot-a-fake-wallet-download-costco-cat. Node count 38 → 39.

2. APPLIED LIVE (sweep #33 item 2). Post bc470f05-1185-4c00-ab9a-88848adba964 /post/how-to-avoid-signing-unexpected-prompts-costco-cat. In "Stay safe", after the opening paragraph, added: "To see how one signature can empty a wallet, read What Is a Wallet Drainer? Costco Cat ($CCAT) Safety." with the title linked to https://www.costcocat.com/post/what-is-a-wallet-drainer-costco-cat (target SELF). Node count 39 → 40.

3. APPLIED LIVE (sweep #33 item 3). Post c5b8534a-ddf7-4333-bd6e-fb7e12607fc9 /post/solana-wallet-safety-costco-cat-ccat. Related guides bulleted list gained two items, after the existing two: "What Is a Wallet Drainer? Costco Cat ($CCAT) Safety" → https://www.costcocat.com/post/what-is-a-wallet-drainer-costco-cat and "How to Spot a Fake Wallet Download: Costco Cat ($CCAT)" → https://www.costcocat.com/post/how-to-spot-a-fake-wallet-download-costco-cat (target SELF). List 2 → 4 items. Node count stayed 59.

Live verified (Googlebot UA, HTTP 200; one H1 each; cf-cache MISS/EXPIRED): each new title-phrase is present in the article body with the correct web-link href, anchor text, and target _self; destination URLs HTTP 200 with one real H1; full CA / NFA / "not affiliated with Costco Wholesale" wording still present on the edited posts. Title/H1, SEO meta, and FAQPage were left in place.
- 2026-12-01 temp link swap in how-to-receive-costco-cat-in-a-solana-wallet: public-wallet-address and hide-spam-tokens-phantom links -> solana-wallet-safety-costco-cat-ccat; restore when those posts go live.

## 2026-12-01 (Tue) ~6:50 PM PT — sweep #34
Raw audit: /workspace/wix/sweep_1201/ (audit.py, audit.txt, pages.json, meta.json, sitemap.xml, new.py, txt.py).
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (blog-posts sub-sitemap 55 posts, 66 URLs total) and every post/portfolio page. /faq 404 (by design). blog-categories-sitemap gave a one-off 429 in the batch, 200 on recheck. No Wix error / "site not published" text. No breakage. 0 broken internal /post/ links, no title >60, no meta <120 or >160, 0 images missing alt, 1 H1 everywhere.
- New today, live and in sitemap: how-to-send-costco-cat-between-wallets-safely (title 53, meta 125), how-to-receive-costco-cat-in-a-solana-wallet (title 52, meta 134), remembering-warren-buffett-1930-2026 (title 54, meta 153; no CA/FAQPage, fine for a non-buy tribute). All 1 H1, Wholesale disclaimer + NFA present.
- Sweep #33 applies all LIVE: airdrop-claim + fake-wallet-download now linked from stay-safe guide; wallet-drainer linked from avoid-signing-prompts and solana-wallet-safety; fake-wallet-download also from solana-wallet-safety.
- Same 13 older posts lack FAQPage (not re-suggested). Temp link swaps still needed (public-wallet-address, sol-vs-spl, revoke-approval, back-up, hide-spam still unpublished).
- 0 in-body inlinks: send-between-wallets, receive-in-a-solana-wallet, remembering-warren-buffett, fake-solana-nft-mint (only /nft-collection).
- Wix connector not queried (public crawl sufficient). PageSpeed / Search Console: not checked.
- Freshness: excellent (3 posts today).
### Suggestions sent to Mike (ranked)
1. how-to-send-costco-cat-between-wallets-safely: (a) "Check the destination address in full", after "Checking only the first and last few characters is not enough.": add "To see why, read How to Spot Address Poisoning on Solana: Costco Cat ($CCAT)." -> /post/how-to-spot-address-poisoning-on-solana-costco-cat. (b) "Read the prompt, then pay the fee in SOL", before "If you are buying rather than sending...": add "If you are the one receiving, follow How to Receive Costco Cat ($CCAT) in a Solana Wallet." -> /post/how-to-receive-costco-cat-in-a-solana-wallet.
2. how-to-receive-costco-cat-in-a-solana-wallet: (a) "Share a public address, never a seed phrase", after "...even if your address is correct.": add "If you are the sender, follow How to Send Costco Cat ($CCAT) Between Wallets Safely." -> /post/how-to-send-costco-cat-between-wallets-safely. (b) "Confirm it landed, then ignore spam", after "Spam tokens sometimes appear in a wallet just to get you to click or sign.": add "For fake \"claim\" pages tied to those tokens, read How to Spot a Fake Airdrop Claim: Costco Cat ($CCAT)." -> /post/how-to-spot-a-fake-airdrop-claim-costco-cat.
3. how-to-recognize-official-costco-cat-links, "What official does not look like", after "If an account messages you first and says it is support, see How to Spot Fake Support Accounts: Costco Cat ($CCAT).": add "If someone sends you an NFT mint link, read How to Spot a Fake Solana NFT Mint: Costco Cat ($CCAT) first." -> /post/how-to-spot-a-fake-solana-nft-mint-costco-cat.
Still optional from #29: /nft-collection FAQ (Editor-only).

## 2026-12-02 (Wed) ~6:50 PM PT — sweep #35
Raw audit: /workspace/wix/sweep_1202/ (audit.py, audit.txt, pages.json, meta.json, sitemap.xml).
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (blog-posts sub-sitemap 61 posts, 73 URLs total) and every post/portfolio page. /faq 404 (by design). No Wix error / "site not published" text. No breakage. 0 broken internal /post/ links, no title >60, no meta <120 or >160, 0 images missing alt, 1 H1 everywhere. /portfolio-collections/portfolio canonical -> /portfolio (expected).
- New today, live and in sitemap (6): how-to-confirm-solana-transaction-costco-cat (title 55, meta 128, CA+FAQPage; autopost log noted a first live 404, now 200), plus 5 KEP-72 value-first posts with CA stripped on purpose: ccat-test-vs-costco-cat-ccat-coin, is-costco-cat-a-share-of-costco-wholesale, is-costco-cat-affiliated-with-costco-wholesale, what-are-meme-coin-creator-rewards-costco-cat, why-solana-rewards-token-search-results-are-mixed. All titles 50-55, metas 128-153, 1 H1, Wholesale disclaimer + NFA + FAQPage present.
- All 6 new posts have 0 in-body inlinks. fake-solana-nft-mint still 0.
- Sweep #34 suggestions NOT applied (no reply from Mike found); still pending, not re-sent in full.
- Same 13 older posts lack FAQPage (not re-suggested). Wix connector not queried (public crawl sufficient). PageSpeed / Search Console: not checked.
- Freshness: excellent (6 posts today).
### Suggestions sent to Mike (ranked)
1. is-there-a-costco-meme-coin-costco-cat, "Why the name doesn't make it official", after "If you ever see a token or a post claiming to be an official Costco coin, treat that as a red flag.": add "For the full answer, read Is Costco Cat ($CCAT) Affiliated With Costco Wholesale? and Is Costco Cat ($CCAT) a Share of Costco Wholesale?" -> /post/is-costco-cat-affiliated-with-costco-wholesale and /post/is-costco-cat-a-share-of-costco-wholesale.
2. which-ccat-is-costco-cat-verify-contract, Related guides list, new last item: "CCAT Test vs Costco Cat ($CCAT): How to Tell Them Apart" -> /post/ccat-test-vs-costco-cat-ccat-coin; and after "Shortcut: open Costco Cat ($CCAT) on Solscan." add "After you buy or send, How to Confirm a Solana Transaction: Costco Cat ($CCAT) shows how to check it landed." -> /post/how-to-confirm-solana-transaction-costco-cat.
3. what-is-a-solana-rewards-token-costco-cat, after "Rewards depend on trading activity and on the rules staying as published, so they are never guaranteed.": add "Not every \"rewards\" search result means holder rewards. See Why Solana Rewards Token Search Results Look Mixed and What Are Meme Coin Creator Rewards? Costco Cat ($CCAT)." -> /post/why-solana-rewards-token-search-results-are-mixed and /post/what-are-meme-coin-creator-rewards-costco-cat.
Still pending: sweep #34 items 1-3. Still optional from #29: /nft-collection FAQ (Editor-only).


## 2026-12-02 (Wed) ~7:40 PM PT — sweep #34 and #35 apply (Mike: "Apply all links ads suggested")
Mike approved all remaining sweep #34 and all sweep #35 on-site link suggestions in chat at 7:33 PM Pacific ("Apply all links ads suggested"). Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb. Aaaa Genetics and Symphony were not selected or changed. Live pages were only changed as listed below. Method: Draft Posts Get with URL+RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH, then live fetch. Artifacts: `/workspace/wix/sweep_1202/apply35/` (execute_apply.js, apply_result.json, live_verify.json, Googlebot HTML). Backups: `/workspace/wix/backups/seo_sweeps_before_1202_sweep34_35_apply.md`. Brand check: "Not affiliated with Costco Wholesale" wording left unchanged on every edited post; no images added. Full before/after log: `/workspace/seo/seo_pass_2026-12-02.md`.

1. APPLIED LIVE (sweep #34 item 1). Post ae5ab4b4-1864-4a8a-a704-d6c1ae6346e1 /post/how-to-send-costco-cat-between-wallets-safely. After "Checking only the first and last few characters is not enough.", added: "To see why, read How to Spot Address Poisoning on Solana: Costco Cat ($CCAT)." → https://www.costcocat.com/post/how-to-spot-address-poisoning-on-solana-costco-cat (target SELF). Before "If you are buying rather than sending...", added: "If you are the one receiving, follow How to Receive Costco Cat ($CCAT) in a Solana Wallet." → https://www.costcocat.com/post/how-to-receive-costco-cat-in-a-solana-wallet (target SELF). Node count 39 → 41.

2. APPLIED LIVE (sweep #34 item 2). Post 30881581-3d78-46c0-bb39-ed3c7f413f0c /post/how-to-receive-costco-cat-in-a-solana-wallet. After "even if your address is correct.", added: "If you are the sender, follow How to Send Costco Cat ($CCAT) Between Wallets Safely." → https://www.costcocat.com/post/how-to-send-costco-cat-between-wallets-safely (target SELF). After "Spam tokens sometimes appear in a wallet just to get you to click or sign.", added: "For fake \"claim\" pages tied to those tokens, read How to Spot a Fake Airdrop Claim: Costco Cat ($CCAT)." → https://www.costcocat.com/post/how-to-spot-a-fake-airdrop-claim-costco-cat (target SELF). Node count 36 → 38.

3. APPLIED LIVE (sweep #34 item 3). Post 1cc52350-ccf9-438a-9825-064b3702eb17 /post/how-to-recognize-official-costco-cat-links. After "If an account messages you first and says it is support, see How to Spot Fake Support Accounts: Costco Cat ($CCAT).", added: "If someone sends you an NFT mint link, read How to Spot a Fake Solana NFT Mint: Costco Cat ($CCAT) first." → https://www.costcocat.com/post/how-to-spot-a-fake-solana-nft-mint-costco-cat (target SELF). Node count 47 → 48.

4. APPLIED LIVE (sweep #35 item 1). Post 54e584db-86a7-4893-83c1-e45a220380be /post/is-there-a-costco-meme-coin-costco-cat. After "If you ever see a token or a post claiming to be an official Costco coin, treat that as a red flag.", added: "For the full answer, read Is Costco Cat ($CCAT) Affiliated With Costco Wholesale? and Is Costco Cat ($CCAT) a Share of Costco Wholesale?" → https://www.costcocat.com/post/is-costco-cat-affiliated-with-costco-wholesale and https://www.costcocat.com/post/is-costco-cat-a-share-of-costco-wholesale (target SELF). Node count 63 → 64.

5. APPLIED LIVE (sweep #35 item 2). Post f6ea5c4e-ebd9-4f8f-ac60-b0fcbc53afcf /post/which-ccat-is-costco-cat-verify-contract. Related guides bulleted list gained one item, after the existing six: "CCAT Test vs Costco Cat ($CCAT): How to Tell Them Apart" → https://www.costcocat.com/post/ccat-test-vs-costco-cat-ccat-coin (target SELF). After "Shortcut: open Costco Cat ($CCAT) on Solscan.", added: "After you buy or send, How to Confirm a Solana Transaction: Costco Cat ($CCAT) shows how to check it landed." → https://www.costcocat.com/post/how-to-confirm-solana-transaction-costco-cat (target SELF). List 6 → 7 items. Node count 44 → 45.

6. APPLIED LIVE (sweep #35 item 3). Post e12699bf-d94a-4e68-8e61-8d9f01d30517 /post/what-is-a-solana-rewards-token-costco-cat. After "Rewards depend on trading activity and on the rules staying as published, so they are never guaranteed.", added: "Not every \"rewards\" search result means holder rewards. See Why Solana Rewards Token Search Results Look Mixed and What Are Meme Coin Creator Rewards? Costco Cat ($CCAT)." → https://www.costcocat.com/post/why-solana-rewards-token-search-results-are-mixed and https://www.costcocat.com/post/what-are-meme-coin-creator-rewards-costco-cat (target SELF). Node count 47 → 48.

Live verified (Googlebot UA, HTTP 200; one H1 each; cf-cache MISS): each new title-phrase is present in the article body with the correct web-link href, anchor text, and target _self; destination URLs HTTP 200 with one real H1; full CA / NFA / "not affiliated with Costco Wholesale" wording still present on the edited posts. Title/H1, SEO meta, and FAQPage were left in place. The /nft-collection FAQ was not changed.
Still optional from #29: /nft-collection FAQ (Editor-only). Temp link swaps still needed until public-wallet-address, sol-vs-spl, revoke-approval, back-up, and hide-spam are live.
- 2026-12-03: back-up-a-solana-wallet: what-is-a-public-wallet-address-costco-cat -> solana-wallet-safety-costco-cat-ccat (restore when live)
- 2026-12-03: removed link to how-to-revoke-solana-token-approval-costco-cat in how-to-avoid-unlimited-token-approvals-costco-cat; restore once that post goes live

## 2026-12-03 (Thu) ~6:55 PM PT — sweep #36
Raw audit: /workspace/wix/sweep_1203/ (audit.py, audit.txt, gb.py, gb_pages.json, posts_now.txt, sent.py).
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (blog-posts sub-sitemap 63 posts, 75 URLs total) and every post/portfolio page. /faq 404 (by design). No Wix error / "site not published" text. No breakage. 0 broken internal /post/ links, no title >60, no meta <120 or >160, 0 images missing alt, 1 H1 everywhere.
- Note: plain-curl fetches return a stale cached copy (and a bare "Mozilla/5.0" UA with cache-buster got 403 bot-block); Googlebot UA gets fresh HTML (cf-cache MISS). Use Googlebot UA for live verification and inlink counts.
- Sweep #34/#35 applies (7 link edits) all LIVE on Googlebot fetch (send/receive, recognize-official-links, is-there-a-costco-meme-coin, which-ccat, rewards-token).
- New since last sweep, live and in sitemap (2): how-to-avoid-unlimited-token-approvals-costco-cat (title 58, meta 123) and how-to-back-up-a-solana-wallet-costco-cat (title 50, meta 131). Both 1 H1, CA x3, FAQPage, NFA, Wholesale disclaimer, Telegram. Both 0 in-body inlinks.
- how-to-back-up-a-solana-wallet now LIVE (temp swap list: back-up done). Still 404: what-is-a-public-wallet-address, sol-vs-spl-token, how-to-revoke-solana-token-approval, how-to-hide-spam-tokens (keep temp swaps).
- Wix connector (read-only List Draft Posts, status UNPUBLISHED): 22 unpublished drafts queued (autopost pipeline backlog, e.g. Solana cat coins apart, DexScreener, .sol domain, LP token, free SOL giveaway scams). Not breakage.
- PageSpeed / Search Console: not checked. Freshness: excellent.
### Suggestions sent to Mike (ranked)
1. Back-up post links. (a) how-to-spot-a-fake-wallet-download-costco-cat, paragraph "If a newly installed wallet asks you to type an existing seed phrase...": turn the existing text "How to Back Up a Solana Wallet: Costco Cat ($CCAT)" into a link -> /post/how-to-back-up-a-solana-wallet-costco-cat (no wording change). (b) solana-wallet-safety-costco-cat-ccat, "Rule one", after "...there is no undo button on the blockchain.": add "To store it safely offline, follow How to Back Up a Solana Wallet: Costco Cat ($CCAT)." -> same URL.
2. how-to-avoid-signing-unexpected-prompts-costco-cat, "Read the wallet screen, not the website", after "A site can say 'verify wallet' while the prompt moves tokens or grants a spending approval.": add "Before you approve any spending limit, read How to Avoid Unlimited Token Approvals: Costco Cat ($CCAT)." -> /post/how-to-avoid-unlimited-token-approvals-costco-cat.
3. what-is-a-wallet-drainer-costco-cat, "The trap is the signature, not the logo", after "...How to Check a Website Before Connecting: Costco Cat ($CCAT).": add "To keep any approval you do grant small, read How to Avoid Unlimited Token Approvals: Costco Cat ($CCAT)." -> same URL.
Next fresh topic suggested: "What Is a Public Wallet Address? Costco Cat ($CCAT)" (lets us restore the temp link swaps). Still optional from #29: /nft-collection FAQ (Editor-only).

## 2026-12-04 (Fri) ~6:55 PM PT — sweep #37
Raw audit: /workspace/wix/sweep_1204/ (audit.py, audit.txt, gb.py, inlinks.json, posts_now.txt).
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (blog-posts sub-sitemap 65 posts, 77 URLs) and every post/portfolio page (Googlebot UA). /faq 404 (by design). No Wix error / "site not published" text. No breakage. No title >60, no meta <120 or >160, 0 images missing alt, 1 H1 everywhere, 0 Kirkland, 0 "100% of creator". Known older-post noCA/noFAQschema flags unchanged (not re-suggested).
- New since last sweep, live and in sitemap (lastmod 12-04): how-to-check-top-holders-solana-costco-cat (title 54, meta 151, CA x5) and how-to-check-if-liquidity-is-locked-costco-cat (title 55, meta 136, CA x3). Both 1 H1, FAQPage, NFA, Wholesale disclaimer, Telegram, 0 in-body inlinks.
- Sweep #36 suggestions were not answered (question card skipped) and are NOT applied: back-up post and unlimited-approvals post still 0 in-body inlinks.
- Still 404 (keep temp swaps): what-is-a-public-wallet-address, sol-vs-spl-token, how-to-revoke-solana-token-approval, how-to-hide-spam-tokens.
- Wix connector (read-only List Draft Posts, UNPUBLISHED): 59 drafts (up from 22 on Dec 3) — autopost pipeline backlog, not breakage.
- PageSpeed / Search Console: not checked. Freshness: excellent (2 posts Dec 4).
### Suggestions sent to Mike (ranked)
1. how-to-spot-a-rug-pull-solana: (a) after "Thin liquidity means even small sells can move the price a lot." add "To check whether that liquidity is locked, and what a lock does not prove, read How to Check if Liquidity Is Locked: Costco Cat ($CCAT)." -> /post/how-to-check-if-liquidity-is-locked-costco-cat. (b) after "...so check what each big wallet is before drawing conclusions." add "For a step-by-step walkthrough, see How to Check Top Holders on Solana: Costco Cat ($CCAT)." -> /post/how-to-check-top-holders-solana-costco-cat.
2. Re-bump #36 item 1 (Back Up post links from fake-wallet-download and solana-wallet-safety).
3. Re-bump #36 items 2+3 (Unlimited Approvals links from avoid-signing-unexpected-prompts and wallet-drainer).
Next fresh topic still: "What Is a Public Wallet Address? Costco Cat ($CCAT)".


## 2026-12-04 (Fri) ~7:03 PM PT — sweep #37 apply (Mike: "Do all suggestions")
Mike approved all sweep #37 on-site link suggestions in chat at 6:57 PM Pacific ("Do all suggestions", t3221u), including the re-bumped sweep #36 back-up and unlimited-approvals links. Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb. Aaaa Genetics and Symphony were not selected or changed. Live pages were only changed as listed below. Method: Draft Posts Get with URL+RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH, then live fetch. Artifacts: `/workspace/wix/sweep_1204/apply37/` (execute_apply.js, drafts_before.json, apply_result.json, live_verify.json, plain + Googlebot HTML, unpublished_drafts.txt). Backups: `/workspace/wix/backups/seo_sweeps_before_1204_sweep37_apply.md` and `/workspace/wix/backups/*_draft_before_sweep37_2026-12-04.json`. Brand check: "Not affiliated with Costco Wholesale" wording left unchanged on every edited post; no images added.

1. APPLIED LIVE (sweep #37 item 1). Post f0840b88-14ef-4625-82b2-445dd5d70f5a /post/how-to-spot-a-rug-pull-solana. After "Thin liquidity means even small sells can move the price a lot.", added: "To check whether that liquidity is locked, and what a lock does not prove, read How to Check if Liquidity Is Locked: Costco Cat ($CCAT)." → https://www.costcocat.com/post/how-to-check-if-liquidity-is-locked-costco-cat (target SELF). After "so check what each big wallet is before drawing conclusions.", added: "For a step-by-step walkthrough, see How to Check Top Holders on Solana: Costco Cat ($CCAT)." → https://www.costcocat.com/post/how-to-check-top-holders-solana-costco-cat (target SELF). Node count 56 → 58. Live verify (plain + Googlebot, HTTP 200, cf-cache MISS): both new sentences and both links present. Both destinations HTTP 200.

2. APPLIED LIVE (sweep #37 item 2a / re-bump #36 item 1a). Post 552a2610-af24-4a0a-8d2e-9a07078611f7 /post/how-to-spot-a-fake-wallet-download-costco-cat. No wording change. The existing text "How to Back Up a Solana Wallet: Costco Cat ($CCAT)" was already a link, but it pointed at the wrong URL (https://www.costcocat.com/post/solana-wallet-safety-costco-cat-ccat, the same target as the following "Solana Wallet Safety..." link). Retargeted that one link to https://www.costcocat.com/post/how-to-back-up-a-solana-wallet-costco-cat (target SELF). The wallet-safety link was left unchanged. Node count 36 → 36. Live verify (plain + Googlebot, HTTP 200, cf-cache MISS): backup-wallet title now points at the backup post; destination HTTP 200.

3. APPLIED LIVE (sweep #37 item 2b / re-bump #36 item 1b). Post c5b8534a-ddf7-4333-bd6e-fb7e12607fc9 /post/solana-wallet-safety-costco-cat-ccat. After "there is no undo button on the blockchain.", added: "To store it safely offline, follow How to Back Up a Solana Wallet: Costco Cat ($CCAT)." → https://www.costcocat.com/post/how-to-back-up-a-solana-wallet-costco-cat (target SELF). Node count 59 → 60. Live verify (plain + Googlebot, HTTP 200, cf-cache MISS): new sentence and link present; destination HTTP 200.

4. APPLIED LIVE (sweep #37 item 3a / re-bump #36 item 2). Post bc470f05-1185-4c00-ab9a-88848adba964 /post/how-to-avoid-signing-unexpected-prompts-costco-cat. After "A site can say 'verify wallet' while the prompt moves tokens or grants a spending approval.", added: "Before you approve any spending limit, read How to Avoid Unlimited Token Approvals: Costco Cat ($CCAT)." → https://www.costcocat.com/post/how-to-avoid-unlimited-token-approvals-costco-cat (target SELF). Node count 40 → 41. Live verify (plain + Googlebot, HTTP 200, cf-cache MISS): new sentence and link present; destination HTTP 200.

5. APPLIED LIVE (sweep #37 item 3b / re-bump #36 item 3). Post bb6417a1-a204-49ca-b017-e03384fd3d33 /post/what-is-a-wallet-drainer-costco-cat. After "How to Check a Website Before Connecting: Costco Cat ($CCAT).", added: "To keep any approval you do grant small, read How to Avoid Unlimited Token Approvals: Costco Cat ($CCAT)." → https://www.costcocat.com/post/how-to-avoid-unlimited-token-approvals-costco-cat (target SELF). Node count 36 → 37. Live verify (plain + Googlebot, HTTP 200, cf-cache MISS): new sentence and link present; destination HTTP 200.

### Unpublished drafts investigation (22 → 59)
List Draft Posts with status=UNPUBLISHED, paging.limit=100, offset pagination: 59 unpublished drafts on Costco Cat. None were deleted. Full inventory: `/workspace/wix/sweep_1204/apply37/unpublished_drafts.txt`.

- No drafts were created on Dec 3 or Dec 4. Created-date breakdown (Pacific): 2 on Oct 30, 50 on Nov 11, 4 on Nov 21, 3 on Dec 2.
- No duplicate titles or slugs among the 59. None of the 59 slugs appear in the current live blog sitemap / posts list.
- These are the existing autopost / explainer-queue backlog, not a new flood: the Nov 11 explainer batch (50 still unpublished), the Nov 21 extra drafts (DexScreener, $COST on EmberCurve, EmberCurve graduation, NFT "Official Links Only"), the Dec 2 value-first drafts (vs other Costco meme coins, why CCAT searches show other tokens, how to tell Solana cat meme coins apart), plus the two older held drafts from Oct 30 (Binance Hack; NFT "Solana Cat PFP Collection").
- The jump from the Dec 3 sweep #36 count of 22 is an undercount in that earlier list, not 37 new drafts overnight. Daily auto-publish on Dec 3–4 actually removed drafts from the unpublished pile (backup-wallet, unlimited-approvals, top-holders, liquidity-locked all went live). A complete List Draft Posts page must use limit up to 100 and keep paging until the page is short; a partial list will undercount this backlog.

Near-duplicates (not exact copies; do not delete without Mike): two unpublished NFT teasers with different slugs (Oct 30 `costco-cat-ccat-nft-collection` and Nov 21 `costco-cat-nfts-coming-soon-official-links`). The Dec 2 draft `how-to-tell-solana-cat-meme-coins-apart-costco-cat` was already held because it overlaps the live "Solana Cat Meme Coins: Meet Costco Cat" topic.

Recommendation: do not delete any drafts. Keep publishing from the existing queue. Treat 59 as the real unpublished count going forward, and keep the queue file in sync with this inventory so later sweeps do not report a partial number. Optionally, Mike can later decide whether to keep or merge the two NFT teasers, and whether the Dec 2 "tell cat coins apart" draft should stay held.


## 2026-12-05 (Sat) ~6:45 PM PT — sweep #38
Raw audit: /workspace/wix/sweep_1205/ (audit.py, audit.txt, paras.py, posts_now.json).
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps, 79 URLs, 67 posts) and every post/portfolio page (Googlebot UA). /faq 404 (by design). /portfolio-collections/portfolio canonical -> /portfolio (expected). No Wix error / "site not published" text. No breakage. 0 broken internal /post/ links, no title >60, no meta <120 or >160, 0 images missing alt, 1 H1 everywhere, 0 Kirkland, 0 "100% of creator".
- Sweep #37 apply (5 link edits, Dec 4) verified still live: rug-pull -> liquidity-locked + top-holders; fake-wallet-download -> back-up; solana-wallet-safety -> back-up; avoid-signing-unexpected-prompts -> unlimited-approvals; wallet-drainer -> unlimited-approvals. All true.
- New since last sweep, live and in sitemap (lastmod 12-05): how-to-bookmark-official-costco-cat-pages-safely (title 56, meta 133, CA x3) and how-to-spot-official-costco-cat-telegram-chats (title 54, meta 131, CA x3). Both 1 H1, FAQPage, NFA, Wholesale disclaimer, Telegram, 0 in-body inlinks.
- Still 0 inlinks (older, not re-suggested): remembering-warren-buffett-1930-2026.
- Wix connector (read-only List Draft Posts UNPUBLISHED): response truncated at ~50 KB (22 titles visible); use the Dec 4 full inventory (59) as the real backlog. "What Is a Public Wallet Address? Costco Cat ($CCAT)" (draft f6295126-f162-4646-adb6-bef0460dc7d7) still not live (404).
- PageSpeed / Search Console: not checked. Freshness: excellent (2 posts Dec 5).
### Suggestions sent to Mike (ranked)
1. Telegram chats post inlinks: (a) how-to-recognize-official-costco-cat-links, after "Official chat is the Costco Cat ($CCAT) Telegram." add "To tell the real chat from lookalikes, read How to Spot Official Costco Cat ($CCAT) Telegram Chats." (b) how-to-spot-fake-support-accounts-costco-cat, after "...use the official Telegram, and do not trust a private chat that started unsolicited." add "To make sure you are in the real chat, see How to Spot Official Costco Cat ($CCAT) Telegram Chats." -> /post/how-to-spot-official-costco-cat-telegram-chats
2. Bookmark post inlinks: (a) how-to-check-a-website-before-connecting-costco-cat, after "Type that address yourself, or use a bookmark you created after checking it." add "For a quick walkthrough, see How to Bookmark Official Costco Cat ($CCAT) Pages Safely." (b) how-to-recognize-official-costco-cat-links, after "If you are unsure, type costcocat.com yourself rather than tapping a saved or shared link." add "To save official pages the safe way, read How to Bookmark Official Costco Cat ($CCAT) Pages Safely." -> /post/how-to-bookmark-official-costco-cat-pages-safely
3. Publish the existing draft "What Is a Public Wallet Address? Costco Cat ($CCAT)" next (also fixes the long-running temp-swap 404 target), then link it from how-to-receive-costco-cat-in-a-solana-wallet.
- 2026-12-06 temp swap: how-to-disconnect-a-wallet-site-costco-cat link to how-to-revoke-solana-token-approval-costco-cat removed (plain text); restore once revoke post is live (v2 #36).

## 2026-12-06 (Sun) ~6:50 PM PT — sweep #39
Raw audit: /workspace/wix/sweep_1206/ (audit.py, audit.txt, paras.py).
### Wix health check
- 200: /, /blog, /portfolio, /nft-collection, robots.txt, sitemap.xml (5 sub-sitemaps, 82 URLs, 70 posts) and every post/portfolio page (Googlebot UA). /faq 404 (by design). Only flag: /portfolio-collections/portfolio canonical -> /portfolio (expected). No Wix error / "site not published" text. No breakage. 0 broken internal /post/ links, no title >60, no bad meta length, 0 images missing alt, 1 H1 everywhere.
- Sweep #37 apply links still live (all 5 True). Sweep #38 suggestions now live: Telegram-chats post has inlinks from recognize-official-links + fake-support-accounts; bookmark post has inlinks from check-a-website + recognize-official-links; what-is-a-public-wallet-address-costco-cat now LIVE (200) and linked from how-to-receive-costco-cat-in-a-solana-wallet.
- New live since last sweep (lastmod 12-06): how-to-avoid-free-sol-giveaway-scams-costco-cat (title 56, meta 137, CA x3, FAQ, NFA) and how-to-disconnect-a-wallet-site-costco-cat (title 51, meta 150, CA x1). Both 0 in-body inlinks.
- Still 404 (expected ~Dec 7 autopublish v2 #36): how-to-revoke-solana-token-approval-costco-cat (draft a5060d76-bf46-465d-99f0-db7b8b4d7bda). Temp swaps to restore when live: unexpected-prompts (bc470f05), wallet-drainer, unlimited-approvals, disconnect-a-wallet-site.
- Minor: what-is-a-public-wallet-address-costco-cat has 0 full CA mentions (not buy content; not suggested).
- Wix connector draft listing not re-run (truncates; Dec 4 full inventory remains the reference). PageSpeed / Search Console: not checked. Freshness: excellent (2 posts Dec 6).
### Suggestions sent to Mike (ranked)
1. Free SOL giveaway post inlinks -> /post/how-to-avoid-free-sol-giveaway-scams-costco-cat: (a) what-is-a-wallet-drainer-costco-cat, after "It often hides behind a familiar ticker, a giveaway, or a 'verify wallet' button." add "For the giveaway version of this trick, read How to Avoid Free SOL Giveaway Scams: Costco Cat ($CCAT)." (b) how-to-spot-fake-support-accounts-costco-cat, after "If that happens, it is not official support." add "Fake 'free SOL' offers work the same way; see How to Avoid Free SOL Giveaway Scams: Costco Cat ($CCAT)."
2. Disconnect post inlinks -> /post/how-to-disconnect-a-wallet-site-costco-cat: (a) how-to-avoid-signing-unexpected-prompts-costco-cat bullet "Disconnect a site when you are done, and close unused wallet connections." append "Steps are in How to Disconnect a Wallet Site: Costco Cat ($CCAT)." (b) what-is-a-wallet-drainer-costco-cat FAQ answer "...It does not reverse a transfer that already succeeded." append "For the steps, see How to Disconnect a Wallet Site: Costco Cat ($CCAT)."
3. Once the revoke post goes live (~Dec 7), restore the 4 temp-swapped links to /post/how-to-revoke-solana-token-approval-costco-cat (unexpected-prompts, wallet-drainer, unlimited-approvals, disconnect-a-wallet-site), linking the existing title text "How to Revoke a Solana Token Approval: Costco Cat ($CCAT)".


## 2026-12-06 (Sun) ~7:06 PM PT — sweep #39 apply (Mike: "Apply all changes")
Mike approved all sweep #39 on-site link suggestions in chat at about 6:59 PM Pacific ("Apply all changes"). Site used: Costco Cat, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb. Aaaa Genetics and Symphony were not selected or changed. Live pages were only changed as listed below. Method: Draft Posts Get with URL+RICH_CONTENT, then Update Draft Post action UPDATE_PUBLISH, then live fetch (plain + Googlebot). Artifacts: `/workspace/wix/sweep_1206/apply39/` (drafts_before.json, live HTML, live_verify.json). Backups: `/workspace/wix/backups/seo_sweeps_before_1206_sweep39_apply.md` and `/workspace/wix/backups/*_draft_before_sweep39_2026-12-06.json`. Brand check: "Not affiliated with Costco Wholesale" wording left unchanged on every edited post; no images added.

1. APPLIED LIVE (sweep #39 item 1a). Post bb6417a1-a204-49ca-b017-e03384fd3d33 /post/what-is-a-wallet-drainer-costco-cat. After "It often hides behind a familiar ticker, a giveaway, or a 'verify wallet' button.", added: "For the giveaway version of this trick, read How to Avoid Free SOL Giveaway Scams: Costco Cat ($CCAT)." → https://www.costcocat.com/post/how-to-avoid-free-sol-giveaway-scams-costco-cat (target SELF). Node count stayed 37 (sentence inserted in the existing intro paragraph).

2. APPLIED LIVE (sweep #39 item 1b). Post 2b41d1cf-b04e-490f-ac75-c4ddfc81cd84 /post/how-to-spot-fake-support-accounts-costco-cat. After "If that happens, it is not official support.", added: "Fake 'free SOL' offers work the same way; see How to Avoid Free SOL Giveaway Scams: Costco Cat ($CCAT)." → https://www.costcocat.com/post/how-to-avoid-free-sol-giveaway-scams-costco-cat (target SELF). Node count 47 → 48.

3. APPLIED LIVE (sweep #39 item 2a). Post bc470f05-1185-4c00-ab9a-88848adba964 /post/how-to-avoid-signing-unexpected-prompts-costco-cat. Appended to the bullet "Disconnect a site when you are done, and close unused wallet connections.": "Steps are in How to Disconnect a Wallet Site: Costco Cat ($CCAT)." → https://www.costcocat.com/post/how-to-disconnect-a-wallet-site-costco-cat (target SELF). Node count stayed 41.

4. APPLIED LIVE (sweep #39 item 2b). Post bb6417a1-a204-49ca-b017-e03384fd3d33 /post/what-is-a-wallet-drainer-costco-cat. Appended to the FAQ answer "No. Disconnecting stops new prompts from that connection. It does not reverse a transfer that already succeeded.": "For the steps, see How to Disconnect a Wallet Site: Costco Cat ($CCAT)." → https://www.costcocat.com/post/how-to-disconnect-a-wallet-site-costco-cat (target SELF).

Live verify (plain + Googlebot, HTTP 200, cf-cache MISS): all four new sentences and all four new links are present. Both destination posts HTTP 200.

5. NOT APPLIED YET (sweep #39 item 3). The revoke post is still not live: https://www.costcocat.com/post/how-to-revoke-solana-token-approval-costco-cat HTTP 404; draft a5060d76-bf46-465d-99f0-db7b8b4d7bda remains UNPUBLISHED (expected auto-publish ~Dec 7). Mike already approved this item. Do not ask again. Machine-readable copy: `/workspace/wix/approved_pending.json` and `/workspace/wix/sweep_1206/approved_pending.json`.

## APPROVED PENDING — apply automatically, do not re-ask Mike
Source of truth for open approved work the Daily SEO sweep should apply as soon as the condition is met. File: `/workspace/wix/approved_pending.json`.

### sweep39-item3-restore-revoke-links (approved 2026-12-06 ~6:59 PM PT, "Apply all changes")
Apply when https://www.costcocat.com/post/how-to-revoke-solana-token-approval-costco-cat returns HTTP 200 (expected ~Dec 7 auto-publish, v2 #36; draft a5060d76-bf46-465d-99f0-db7b8b4d7bda). Link the title text "How to Revoke a Solana Token Approval: Costco Cat ($CCAT)" to that URL, target SELF.

1. /post/what-is-a-wallet-drainer-costco-cat (bb6417a1-a204-49ca-b017-e03384fd3d33): retarget the existing title-text link from https://www.costcocat.com/post/solana-wallet-safety-costco-cat-ccat to the revoke post. Do not change the nearby "Solana Wallet Safety..." or "Stay Safe..." links in the same paragraph.

2. /post/how-to-avoid-unlimited-token-approvals-costco-cat: wrap the existing plain-text (currently unlinked) title in a link to the revoke post. Current sentence: "If you need the revoke walkthrough, use How to Revoke a Solana Token Approval: Costco Cat ($CCAT)."

3. /post/how-to-disconnect-a-wallet-site-costco-cat (0e19ae8e-4213-404b-bfd4-37afd81ae88d): wrap the existing plain-text (currently unlinked) title in a link to the revoke post. Current sentence: "If you granted a spending approval, see How to Revoke a Solana Token Approval: Costco Cat ($CCAT)."

4. /post/how-to-avoid-signing-unexpected-prompts-costco-cat (bc470f05-1185-4c00-ab9a-88848adba964): the exact title text is not currently on this post. In the "Read the wallet screen, not the website headline" paragraph, the current temp-swap ending is: "If you cannot tell what the prompt does, cancel. For more on keeping your wallet safe, see Solana Wallet Safety for Costco Cat ($CCAT) Holders." Restore the original wording: "If you cannot tell what the prompt does, cancel. For approvals you already granted, see How to Revoke a Solana Token Approval: Costco Cat ($CCAT)." with the title linked to the revoke post. Do not retarget the later genuine wallet-safety link in the buying paragraph.
- 2026-12-07 blog autopost: TEMP LINK SWAP in how-to-spot-a-token-migration-scam-costco-cat: what-is-a-burn-vs-a-transfer-on-solana-costco-cat (unpublished, row 68) -> how-to-confirm-solana-transaction-costco-cat (link text changed to "How to Confirm a Solana Transaction: Costco Cat ($CCAT)"); restore once the burn-vs-transfer post goes live.
- 2026-12-08 blog autopost: TEMP LINK REMOVAL in browse-official-pages-without-connecting-costco-cat (6385f751-c368-4bd9-b8d9-fdb470db69c2): link to unpublished what-is-a-solana-block-explorer-costco-cat removed (plain text "What Is a Solana Block Explorer? Costco Cat ($CCAT)"); restore the link once the block-explorer post goes live (REORDER v2 row 56).

## 2026-12-08 (Tue) ~6:50 PM PT — sweep #40
### Wix health check
- 200: homepage, /portfolio, /blog, sitemap.xml, blog-posts-sitemap.xml (72 URLs) and every post page (Googlebot UA, 0 errors). /faq 404 (by design). No Wix error / "site not published" text. 0 broken internal /post/ links, 0 images missing alt on home + checked posts, homepage 1 H1 (Googlebot render), canonicals self-referencing.
- Sweep #39 apply links still live (in-body inlinks: free-SOL post from fake-support + wallet-drainer; disconnect post from unexpected-prompts + wallet-drainer).
- New since #39: how-to-spot-a-token-migration-scam-costco-cat (Dec 7; title 54, meta 140, CA x3) and browse-official-pages-without-connecting-costco-cat (Dec 8; title 60, meta 122, CA x3). Both 0 in-body inlinks. remembering-warren-buffett-1930-2026 also 0 in-body inlinks (not suggested).
- FLAG: revoke post still 404; Wix draft a5060d76-bf46-465d-99f0-db7b8b4d7bda status UNPUBLISHED (was expected ~Dec 7). APPROVED PENDING sweep39-item3 stays pending. Also still 404 (temp swaps waiting): what-is-a-burn-vs-a-transfer-on-solana-costco-cat, what-is-a-solana-block-explorer-costco-cat.
- PageSpeed / Search Console: not checked. Freshness: excellent (posts Dec 7 and Dec 8).
### Suggestions sent to Mike (ranked)
1. Migration-scam post inlinks -> /post/how-to-spot-a-token-migration-scam-costco-cat: (a) how-to-spot-fake-support-accounts-costco-cat FAQ "They sent a new contract to 'migrate' my tokens..." after "Compare it with costcocat.com." add "For the full warning signs, see How to Spot a Token Migration Scam: Costco Cat ($CCAT)." (b) which-ccat-is-costco-cat-verify-contract bullet "Messages or DMs offering a "new", "V2" or "migrated" CCAT, or an airdrop you need to claim through a link." append "Learn the signs in How to Spot a Token Migration Scam: Costco Cat ($CCAT)."
2. Browse-official-pages post inlinks -> /post/browse-official-pages-without-connecting-costco-cat: (a) how-to-check-a-website-before-connecting-costco-cat "Stay safe" sentence "You can read official pages and public explorers without connecting a wallet." append "See Browse Official Pages Without Connecting: Costco Cat ($CCAT)." (b) same post FAQ answer "No. Official pages and public explorers can be read without a connection." append "Here is how: Browse Official Pages Without Connecting: Costco Cat ($CCAT)."
3. Publish (or reschedule) the revoke draft so the 4 approved link restores can go live automatically.

## 2026-12-09 (Wed) ~11:55 AM PT — approved items applied (Mike, "Do all suggestions", 11:26 AM PT)
- Revoke post published (draft a5060d76-bf46-465d-99f0-db7b8b4d7bda): https://www.costcocat.com/post/how-to-revoke-solana-token-approval-costco-cat HTTP 200. APPLIED sweep39-item3-restore-revoke-links (4 posts: wallet-drainer retargeted, unlimited-approvals and disconnect-a-wallet-site wrapped, unexpected-prompts restored).
- APPLIED sweep #40 suggestion 1 (migration-scam inlinks) in how-to-spot-fake-support-accounts-costco-cat and which-ccat-is-costco-cat-verify-contract; APPLIED suggestion 2 (browse-official inlinks) x2 in how-to-check-a-website-before-connecting-costco-cat. Details in blog_autopost_log.md. Backups and live HTML in /workspace/wix/sweep_1209/.

## 2026-12-09 (Wed) ~6:50 PM PT — sweep #41
### Wix health check
- 200: homepage, /portfolio, /blog, /nft-collection, sitemap.xml + 5 sub-sitemaps (blog-posts 74 URLs), robots.txt, all posts. /faq 404 (by design). Homepage, /blog, /portfolio: 1 H1, 0 images missing alt, self-canonical, no noindex. 0 broken /post/ links. No long titles or out-of-range metas. (Burst Googlebot fetches hit HTTP 429 rate limit; slow re-check all 200, not a site issue.)
- Today's applied items verified live: revoke post 200 and linked from wallet-drainer, unlimited-approvals, disconnect, unexpected-prompts; migration-scam inlinks live in fake-support + which-ccat; browse-official inlinks live x2 in check-a-website.
- New since #40: what-is-sol-vs-an-spl-token-costco-cat (Dec 9; title 51, meta 123, CA x3, FAQPage, NFA, Wholesale, Telegram). 0 in-body inlinks.
- Still 404 (temp swaps waiting): what-is-a-burn-vs-a-transfer-on-solana-costco-cat, what-is-a-solana-block-explorer-costco-cat, how-to-hide-spam-tokens-phantom-costco-cat.
- FOUND: leftover temp swaps whose link TEXT already names the original post but HREF still points to the substitute (originals now live):
  - how-to-send-costco-cat-between-wallets-safely: "What Is a Public Wallet Address? Costco Cat ($CCAT)" -> solana-wallet-safety-costco-cat-ccat (should be what-is-a-public-wallet-address-costco-cat); "What Is SOL Versus an SPL Token? Costco Cat ($CCAT)" -> how-to-buy-costco-cat-on-embercurve (should be what-is-sol-vs-an-spl-token-costco-cat).
  - how-to-check-a-website-before-connecting-costco-cat: "Which CCAT Is Costco Cat? How to Verify the Real Contract" -> how-to-recognize-official-costco-cat-links (should be which-ccat-is-costco-cat-verify-contract); "How to Buy Costco Cat ($CCAT) on Solana" -> how-to-buy-costco-cat-on-embercurve (should be how-to-buy-costco-cat-ccat-on-solana).
- PageSpeed / Search Console: not checked. Freshness: excellent (post Dec 9).
### Suggestions sent to Mike (ranked)
1. Retarget the 2 mislinked titles in how-to-send-costco-cat-between-wallets-safely (text unchanged, hrefs only) — also gives the new SOL vs SPL post its first in-body link.
2. Retarget the 2 mislinked titles in how-to-check-a-website-before-connecting-costco-cat (text unchanged, hrefs only).
3. Next fresh topic suggestion: publish the queued burn-vs-transfer post so its temp swap in the migration-scam post can be restored.

### Sweep #41 results — APPLIED (Mike approved Dec 9 6:54 PM PT, "Do what you suggest first", t3728u) — done ~6:59–7:00 PM PT
- Method: Wix MCP ExecuteWixAPI. Draft Posts Get (URL+RICH_CONTENT), then Update Draft Post with action UPDATE_PUBLISH (site b9b91998-58ae-4af4-8eb6-8ee821d1fbdb). The burn draft was published with Publish Draft Post. Backups (draft JSON + live HTML before) are in /workspace/wix/backups/sweep41/. Live HTML after is in /workspace/wix/sweep_1209b_s41/.
- Pre-check: the 4 target URLs for items 1–2 (what-is-a-public-wallet-address-costco-cat, what-is-sol-vs-an-spl-token-costco-cat, which-ccat-is-costco-cat-verify-contract, how-to-buy-costco-cat-ccat-on-solana) all returned 200. None of the 3 edited drafts had unpublished changes before the edit.
- 1. APPLIED, how-to-send-costco-cat-between-wallets-safely (href only, text unchanged): "What Is a Public Wallet Address? Costco Cat ($CCAT)" changed from solana-wallet-safety-costco-cat-ccat to /post/what-is-a-public-wallet-address-costco-cat. "What Is SOL Versus an SPL Token? Costco Cat ($CCAT)" changed from how-to-buy-costco-cat-on-embercurve to /post/what-is-sol-vs-an-spl-token-costco-cat. The live body text is identical to the backup.
- 2. APPLIED, how-to-check-a-website-before-connecting-costco-cat (href only, text unchanged): "Which CCAT Is Costco Cat? How to Verify the Real Contract" changed from how-to-recognize-official-costco-cat-links to /post/which-ccat-is-costco-cat-verify-contract. "How to Buy Costco Cat ($CCAT) on Solana" changed from how-to-buy-costco-cat-on-embercurve to /post/how-to-buy-costco-cat-ccat-on-solana. The live body text is identical to the backup.
- 3a. PUBLISHED the queued draft "What Is a Burn vs a Transfer on Solana? Costco Cat ($CCAT)" (draft/post id 6e062654-7a9e-4c89-98e7-25bcc6ea0869) at 6:59 PM PT. Brand check passed: full CA x2, NFA, "not affiliated with Costco Wholesale", Telegram link t.me/costcopussycat, in-body image with alt text. Live 200, self-canonical, no noindex, listed in blog-posts-sitemap.xml.
- 3b. RESTORED in how-to-spot-a-token-migration-scam-costco-cat: the temp swap ("How to Confirm a Solana Transaction: Costco Cat ($CCAT)" -> how-to-confirm-solana-transaction-costco-cat) is back to the original [What Is a Burn vs a Transfer on Solana? Costco Cat ($CCAT)] -> /post/what-is-a-burn-vs-a-transfer-on-solana-costco-cat. The Dec 7 swap had changed the anchor text as well as the href, so the restore put back both the original anchor text and the original href, matching the pre-swap source (extra_posts_2026-11-11/60-how-to-spot-a-token-migration-scam-costco-cat.md). This is the one wording change in this pass, and it was needed to undo that swap.
- Verify: all 4 changed/new pages returned 200 live. All 19 distinct in-body links across them returned 200. The drafts are PUBLISHED with hasUnpublishedChanges=false.
- Still pending temp swaps (not in scope): what-is-a-solana-block-explorer-costco-cat (browse-official post, plain text) and how-to-hide-spam-tokens-phantom-costco-cat, both still unpublished.

## 2026-12-10 (Thu) ~6:50 PM PT — sweep #42
### Wix health check
- 200 (Googlebot UA): homepage, /blog, /portfolio, sitemap.xml, blog-posts-sitemap.xml (76 URLs) and all 76 posts. /faq 404 (by design). No Wix error / "site not published" text. All 76 posts: 1 H1, title <=60, meta 70–160, self-canonical, no noindex, 0 images missing alt, 0 broken internal /post/ links. (Plain burst fetch hit 1 HTTP 429 rate limit; slow re-check 200, not a site issue.)
- Sweep #41 applied items verified live: burn-vs-transfer post 200 + in sitemap; send-between-wallets and check-a-website now updated (lastmod 12-10); migration-scam restore live.
- New since #41: how-to-read-a-wallet-receive-qr-code-costco-cat (Dec 10 ~9:54 AM; title 56, meta 132, CA x2, NFA, Wholesale, Telegram). 0 in-body inlinks (only Recent Posts widget).
- Still unpublished (temp swaps waiting): what-is-a-solana-block-explorer-costco-cat, how-to-hide-spam-tokens-phantom-costco-cat.
- PageSpeed / Search Console: not checked. Freshness: excellent (post Dec 10).
### Suggestions sent to Mike (ranked)
1. how-to-receive-costco-cat-in-a-solana-wallet: after "For the difference, see What Is a Public Wallet Address? Costco Cat ($CCAT)." add "If someone asks you to scan a QR code to receive, read How to Read a Wallet Receive QR Code: Costco Cat ($CCAT) first." -> /post/how-to-read-a-wallet-receive-qr-code-costco-cat
2. how-to-send-costco-cat-between-wallets-safely: (a) after "Checking only the first and last few characters is not enough." add "If the recipient shared a QR code, see How to Read a Wallet Receive QR Code: Costco Cat ($CCAT) before you sign." (b) after "A transfer on Solana generally cannot be pulled back." add "To see how a transfer differs from a burn, read What Is a Burn vs a Transfer on Solana? Costco Cat ($CCAT)." -> /post/what-is-a-burn-vs-a-transfer-on-solana-costco-cat
3. Fresh content: publish queued draft What Is a Solana Block Explorer? Costco Cat ($CCAT) (after brand check), then restore its plain-text mention in browse-official-pages-without-connecting-costco-cat as a link.

### Sweep #42 results — APPLIED (Mike approved Dec 11, "Apply suggestions", t3813u) — done ~9:35–9:38 AM PT
- Method: same as sweep #41. Wix MCP ExecuteWixAPI: Draft Posts Get (URL+RICH_CONTENT), then Update Draft Post with action UPDATE_PUBLISH (site b9b91998-58ae-4af4-8eb6-8ee821d1fbdb). Each update had a guard that aborted if the draft's editedDate had changed since the backup or it had unpublished changes; none aborted. Backups (draft JSON + live HTML before, plus seo_sweeps.md before) are in /workspace/wix/backups/sweep42/. Live HTML after and link checks are in /workspace/wix/sweep_1211_s42/.
- 1. APPLIED, how-to-receive-costco-cat-in-a-solana-wallet: right after "For the difference, see What Is a Public Wallet Address? Costco Cat ($CCAT)." added "If someone asks you to scan a QR code to receive, read [How to Read a Wallet Receive QR Code: Costco Cat ($CCAT)] -> /post/how-to-read-a-wallet-receive-qr-code-costco-cat first." Live 200, verified.
- 2. APPLIED, how-to-send-costco-cat-between-wallets-safely: (a) after "Checking only the first and last few characters is not enough." added "If the recipient shared a QR code, see [How to Read a Wallet Receive QR Code: Costco Cat ($CCAT)] -> /post/how-to-read-a-wallet-receive-qr-code-costco-cat before you sign." (b) after "A transfer on Solana generally cannot be pulled back." added "To see how a transfer differs from a burn, read [What Is a Burn vs a Transfer on Solana? Costco Cat ($CCAT)] -> /post/what-is-a-burn-vs-a-transfer-on-solana-costco-cat." Live 200, verified. (Right after the update the draft briefly showed hasUnpublishedChanges=true; a re-check showed PUBLISHED, hasUnpublishedChanges=false, and the live page has both sentences.)
- 3a. PUBLISHED the queued draft "What Is a Solana Block Explorer? Costco Cat ($CCAT)" (draft/post id 681de089-dba4-48db-bece-98777ce3922f) at ~9:36 AM PT: https://www.costcocat.com/post/what-is-a-solana-block-explorer-costco-cat live 200, self-canonical, no noindex, 1 H1, title 51, in blog-posts-sitemap.xml (now 77 URLs). Brand check passed: standard CCAT mascot cover (no Costco logo), clean CCAT tone, accurate, CA x2, NFA, "not affiliated with Costco Wholesale", Telegram link.
  - Issue found in brand/link check: the draft linked "How to Read a Solscan Token Page: Costco Cat ($CCAT)" -> /post/how-to-read-solscan-token-page-costco-cat, which is still an UNPUBLISHED draft (404). Before publishing, that one link was turned into plain text (anchor text kept), the same temp treatment used for the block-explorer mention on Dec 8. RESTORE the link once the Solscan token page post goes live.
- 3b. RESTORED in browse-official-pages-without-connecting-costco-cat: the plain-text "What Is a Solana Block Explorer? Costco Cat ($CCAT)" is now a link -> /post/what-is-a-solana-block-explorer-costco-cat. Body text unchanged. Live 200, verified.
- Verify: body diffs before/after show only the approved sentences in items 1–2 and no text change in browse. All 19 distinct in-body costcocat.com links across the 4 changed pages return 200.
- Still unpublished (not in scope): how-to-hide-spam-tokens-phantom-costco-cat, how-to-read-solscan-token-page-costco-cat.

## 2026-12-11 (Fri) ~6:50 PM PT — sweep #43
### Wix health check
- 200: homepage, /blog, /portfolio, sitemap.xml, blog-posts-sitemap.xml (78 URLs) and all 78 posts (Googlebot UA). /faq 404 (by design). No Wix error / "site not published" text. All 78 posts: 1 H1, title <=65, meta 70–160, self-canonical, no noindex, 0 images missing alt. Homepage 1 H1, 0 imgs missing alt, JSON-LD present; /portfolio 14 imgs, 0 missing alt.
- Sweep #42 applied items verified live (lastmod 12-11): receive-wallet + send-between-wallets QR/burn sentences, block-explorer post live, browse-official link restored.
- New since #42: how-to-read-solscan-token-page-costco-cat (published Dec 11 ~4:00 PM PT; title 51, meta ok, CA x7, NFA, Wholesale, Telegram, no Kirkland; all 11 outlinks 200). 0 in-body inlinks (only Recent Posts widget).
- Pending restore: in what-is-a-solana-block-explorer-costco-cat the "How to Read a Solscan Token Page: Costco Cat ($CCAT)" mention is still plain text (temp treatment from Dec 11) — no in-body link yet.
- Wix connector (read-only List Draft Posts): 46 UNPUBLISHED drafts (down from 59 on Dec 4), 0 SCHEDULED, 0 drafts with a scheduled date -> no missed auto-publishes. how-to-hide-spam-tokens-phantom-costco-cat still 404 (temp swap waiting).
- PageSpeed / Search Console: not checked. Freshness: excellent (post Dec 11).
### Suggestions sent to Mike (ranked)
1. what-is-a-solana-block-explorer-costco-cat: turn the plain-text "How to Read a Solscan Token Page: Costco Cat ($CCAT)" (after "For a Solscan-specific walkthrough, see") back into a link -> /post/how-to-read-solscan-token-page-costco-cat. No text change.
2. mint-freeze-authority-check-costco-cat-ccat: after "You can confirm it yourself on Solscan." add "For a full tour of that page, see How to Read a Solscan Token Page: Costco Cat ($CCAT)." (link). how-to-check-top-holders-solana-costco-cat: at end of the Step 1 paragraph add "New to Solscan? How to Read a Solscan Token Page: Costco Cat ($CCAT) walks through each section first." (link).
3. Fresh content: publish queued draft How to Hide Spam Tokens in Phantom (how-to-hide-spam-tokens-phantom-costco-cat) after brand check, then restore its temp-swap mention as a link.


## 2026-12-12 (Sat) ~6:50 PM PT — sweep #44
### Wix health check
- 200: homepage, /blog, /portfolio, sitemap.xml, blog-posts-sitemap.xml (79 URLs) and all 79 posts (Googlebot UA; a few first hits got Wix 429 rate limits, and all were 200 on a slower re-check). /faq 404 (by design). No Wix error / "site not published" text. All posts: 1 H1, title <=60, meta 120–160, self-canonical, no noindex, 0 images missing alt. Only flag: /portfolio-collections/portfolio canonical (known, not new).
- ISSUE: the sitemap index https://www.costcocat.com/sitemap.xml now lists only portfolio-projects, portfolio-collections and pages sitemaps. blog-posts-sitemap.xml is NOT listed (on Dec 11 it was). The blog-posts sitemap itself still loads directly (200, 79 URLs). Re-checked after 2 republishes tonight: still missing. Flagged to Mike. Re-check next sweep.
- New since #43: how-to-hide-spam-tokens-phantom-costco-cat published Dec 12 10:02 AM PT (title 54, meta ok, CA x3, NFA, Wholesale x3, Telegram, no Kirkland).
- Wix connector (read-only list draft posts): 45 UNPUBLISHED, 0 SCHEDULED, 0 with a scheduled date -> no missed auto-publishes.
- PageSpeed / Search Console: not checked. Freshness: excellent (post Dec 12).
### Link-only auto-fixes (Dec 12 standing approval, no wording changes) — done ~6:44–6:47 PM PT
- what-is-a-solana-block-explorer-costco-cat (id 681de089-...): plain-text "How to Read a Solscan Token Page: Costco Cat ($CCAT)" turned back into a link -> /post/how-to-read-solscan-token-page-costco-cat. Guarded UPDATE_PUBLISH (editedDate check), matchesIntended=true, live verified. Backup: backups/sweep44_block_explorer_draft_before.json. (Closes #43 item 1.)
- how-to-spot-a-fake-airdrop-claim-costco-cat (id c2b67fef-...): leftover Nov 29 temp swap. The anchor already read "How to Hide Spam Tokens in Phantom: Costco Cat ($CCAT)" but its href pointed at how-to-add-token-in-phantom-costco-cat. The href now points to /post/how-to-hide-spam-tokens-phantom-costco-cat. Text unchanged, matchesIntended=true, live verified (2 hrefs to hide-spam, 0 to add-token).
- NOT auto-fixed (wording): the Dec 1 temp swap in how-to-receive-costco-cat-in-a-solana-wallet changed the anchor text to "Solana Wallet Safety for Costco Cat ($CCAT) Holders", so restoring it changes wording -> suggestion 1.
### Suggestions sent to Mike (ranked)
1. how-to-receive-costco-cat-in-a-solana-wallet: change "If a token is hidden or looks unrecognized, review Solana Wallet Safety for Costco Cat ($CCAT) Holders if you use Phantom." to "If a token is hidden or looks unrecognized, review How to Hide Spam Tokens in Phantom: Costco Cat ($CCAT) if you use Phantom." (link -> /post/how-to-hide-spam-tokens-phantom-costco-cat). This puts back the Dec 1 original.
2. (repeat of #43 item 2, still open) mint-freeze-authority-check-costco-cat-ccat: after "You can confirm it yourself on Solscan." add "For a full tour of that page, see How to Read a Solscan Token Page: Costco Cat ($CCAT)." how-to-check-top-holders-solana-costco-cat: at end of Step 1 paragraph add "New to Solscan? How to Read a Solscan Token Page: Costco Cat ($CCAT) walks through each section first." (both linked)
3. Sitemap: get blog-posts-sitemap.xml back in the sitemap index (check the Wix SEO/sitemap settings, or submit https://www.costcocat.com/blog-posts-sitemap.xml directly in Google Search Console). Next fresh post in queue: How to Find a Transaction Signature: Costco Cat ($CCAT) (row 37, unpublished).

- 2026-12-13: transaction-signature post: removed link to how-to-read-solana-activity-list-costco-cat (plain text), restore once live.

## 2026-12-13 (Sun) ~6:55 PM PT — sweep #45
### Wix health check
- 200: homepage, /blog, /portfolio, /nft-collection, sitemap.xml and all 82 posts (Googlebot UA; ~21 first hits were Wix 429 rate limits, all 200 on slower re-check). /faq 404 (by design). No Wix error / "site not published" text.
- Sitemap index now lists 5 sub-sitemaps INCLUDING blog-posts-sitemap.xml (Dec 12 issue resolved, confirmed again).
- All posts: 1 H1, self-canonical, no noindex, 0 imgs missing alt, no Kirkland / "100% of creator". Only known flag: /portfolio-collections/portfolio canonical.
- New since #44 (all live 200): how-to-find-a-transaction-signature-costco-cat (10:05 AM; title 55, meta 139, CA x4, NFA, Wholesale x3, TG), what-your-crypto-app-really-charges-costco-cat (NO meta description tag; og:description exists; NFA, Wholesale x2, TG, CA 0), costco-cat-builder-log-everything-built-and-tested (title 66 chars >60; meta 134; 0 in-body inlinks).
- #44 auto-fixes still live (lastmod 12-13 on block-explorer + fake-airdrop).
- Wix connector (read-only list draft posts, paged by 10): 44 UNPUBLISHED, 0 SCHEDULED, 0 with scheduled date -> no missed auto-publishes. "How to Read Your Solana Activity List" still unpublished (transaction-signature post mention left plain text until it goes live).
- Link-only auto-fixes: none needed (no plain-text mentions of published post titles found in any post body).
- PageSpeed / Search Console: not checked. Freshness: excellent (3 posts Dec 13).
### Suggestions sent to Mike (ranked)
1. what-your-crypto-app-really-charges-costco-cat: add SEO meta description: "What a crypto buy and sell really costs on popular apps, with $20, $100 and $1,000 examples and liquidation explained. Costco Cat ($CCAT). NFA." (143 chars)
2. costco-cat-builder-log-everything-built-and-tested: SEO title -> "Costco Cat ($CCAT) Builder Log: What We've Built & Tested" (57); post title/body unchanged. Add an inlink at end of join-the-costco-cat-community-transparency-in-crypto: "See what we've shipped so far in the Costco Cat Builder Log: Everything We've Built & Tested So Far." (link)
3. Still open from #44: receive-wallet anchor restore to How to Hide Spam Tokens in Phantom; Solscan-page links in mint-freeze + top-holders posts. Next fresh post: publish draft "How to Read Your Solana Activity List: Costco Cat ($CCAT)" after brand check, then relink it from the transaction-signature post (link-only).

### Sweep #45 approved fixes — APPLIED (Mike approved Dec 13 ~6:50 PM PT, "Do all seo", t4002u) — done ~6:53–6:56 PM PT
- Site used: Costco Cat only, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb. Aaaa Genetics was not touched.
- Method: Wix MCP ExecuteWixAPI. Draft Posts Get (URL+RICH_CONTENT) for backups; body edits via Update Draft Post with action UPDATE_PUBLISH, guarded by an editedDate check plus hasUnpublishedChanges=false (none aborted; every read-back had matchesIntended=true). SEO title/description via Item SEO Tags BLOG_POST (Get, then Set of the full merged tag list). The activity-list draft was published with Publish Draft Post.
- Backups: /workspace/wix/backups/sweep45/ (8 draft JSONs, 7 live HTML before, seo_sweeps.md before). Live HTML after, body diffs and checks: /workspace/wix/sweep_1213_apply45/ (live_verify.json).

1. APPLIED, what-your-crypto-app-really-charges-costco-cat (ae45bc9e-...): the post had no item SEO tags. Added meta description "What a crypto buy and sell really costs on popular apps, with $20, $100 and $1,000 examples and liquidation explained. Costco Cat ($CCAT). NFA." (143). Live: <meta name="description"> present with that exact text; title unchanged (59).
   - FLAG (not changed, not in scope): the live post's first paragraph is an internal note: "Costco Cat blog. DRAFT, not published. Needs Mike's 👍. Charts to embed: chart1, chart2, chart3." Needs Mike's decision.
2. APPLIED, costco-cat-builder-log-everything-built-and-tested (ed32764d-...): SEO title changed from "Costco Cat Builder Log: Everything We've Built & Tested So Far" to "Costco Cat ($CCAT) Builder Log: What We've Built & Tested" (57). The other 4 item tags and the focus keywords are unchanged. Live <title> is the new text; H1/on-page title unchanged.
   APPLIED, join-the-costco-cat-community-transparency-in-crypto (4b771ba6-...): appended after the final contract/Telegram paragraph a blank line plus the paragraph "See what we've shipped so far in the [Costco Cat Builder Log: Everything We've Built & Tested So Far]." -> /post/costco-cat-builder-log-everything-built-and-tested (target SELF). Nodes 86 -> 88. Live verified.
3. APPLIED, how-to-receive-costco-cat-in-a-solana-wallet (30881581-...): "If a token is hidden or looks unrecognized, review [Solana Wallet Safety for Costco Cat ($CCAT) Holders] if you use Phantom." now reads "... review [How to Hide Spam Tokens in Phantom: Costco Cat ($CCAT)] if you use Phantom." -> /post/how-to-hide-spam-tokens-phantom-costco-cat. The separate genuine wallet-safety link in "Stay safe" was left alone. The draft briefly showed hasUnpublishedChanges=true right after the update; a re-check showed false, and the change is live.
4. APPLIED, mint-freeze-authority-check-costco-cat-ccat (d99f9d55-...): after "You can confirm it yourself on Solscan." (FAQ answer) added " For a full tour of that page, see [How to Read a Solscan Token Page: Costco Cat ($CCAT)]." -> /post/how-to-read-solscan-token-page-costco-cat. Live in the body, and the FAQPage JSON-LD reflects the same text.
   APPLIED, how-to-check-top-holders-solana-costco-cat (bda2280c-...): at the end of the Step 1 paragraph added " New to Solscan? [How to Read a Solscan Token Page: Costco Cat ($CCAT)] walks through each section first." Live in the body and in the HowTo JSON-LD.
5. PUBLISHED, draft "How to Read Your Solana Activity List: Costco Cat ($CCAT)" (f9ccadb8-...), as written, at ~6:54 PM PT: https://www.costcocat.com/post/how-to-read-solana-activity-list-costco-cat. Brand check passed: CA x3, NFA, "not affiliated with Costco Wholesale" x2, Telegram link, no Kirkland, no "100% of creator", no price prediction / mint date / price / supply claims, SEO title 57, meta 121. The only "scam" is the existing post title "Stay Safe: Costco Cat ($CCAT) Scam and Wallet Safety Guide" used as link text. All 8 internal links returned 200. Live 200, self-canonical, no noindex, and listed in blog-posts-sitemap.xml.
   APPLIED (link-only), how-to-find-a-transaction-signature-costco-cat (fd288198-...): the plain-text "How to Read Your Solana Activity List: Costco Cat ($CCAT)" after "For how activity lists look, see " is now a link -> /post/how-to-read-solana-activity-list-costco-cat. Body text unchanged.

Verify: all 8 pages returned HTTP 200 (Googlebot UA). Body diffs before/after show only the approved edits. All link targets returned 200. No social posts were made.

### Dec 13 ~6:57 PM PT — Crypto App Charges draft note removed (Mike approved, "Yes, remove the draft note from that post")
- Post ae45bc9e-891f-4538-9cc9-c227aa68311c /post/what-your-crypto-app-really-charges-costco-cat (Costco Cat site only).
- Backup: /workspace/wix/backups/charges_draftnote/ (draft JSON, live HTML before, seo_sweeps.md before). Artifacts: /workspace/wix/sweep_1213_draftnote/.
- Change: removed only the first paragraph, the internal note "Costco Cat blog. DRAFT, not published. Needs Mike's 👍. Charts to embed: chart1, chart2, chart3." (italic). Nodes 27 -> 26. Guarded UPDATE_PUBLISH (editedDate check), read-back matchesIntended=true, status PUBLISHED, hasUnpublishedChanges=false.
- Other internal/placeholder text: none found. The note's chart1/chart2/chart3 are already embedded as the 3 in-body images (bar chart of buy+sell costs, hidden-fees stacked bar, perps/liquidation chart). No charts added.
- Live verify (Googlebot UA, HTTP 200): note gone; body text diff shows only that paragraph removed; 3 images before and after; links unchanged; title unchanged; meta description from sweep #45 still present.
- 2026-12-14 ~10:08 AM PT | TEMP LINK REMOVAL in how-to-close-an-empty-token-account-costco-cat: plain-text (no link) for what-is-a-solana-token-account-costco-cat and what-is-account-rent-on-solana-costco-cat; restore once those go live.

## 2026-12-14 (Mon) ~6:50 PM PT — sweep #46
### Wix health check
- 200 (Googlebot UA; Wix 429s on first pass, all 200 on slow re-check): homepage, /blog, /portfolio, /nft-collection, all 6 portfolio project pages, sitemap.xml + 5 sub-sitemaps (blog-posts-sitemap still listed), all 84 posts. /faq 404 (by design). No Wix error / "site not published" text.
- Every rechecked page: 1 H1, self-canonical, no noindex, 0 imgs missing alt, meta present, no Kirkland / "100% of creator". Only known flag: /portfolio-collections/portfolio canonical -> /portfolio.
- New since #45: how-to-close-an-empty-token-account-costco-cat (live 200, title "How to Close an Empty Token Account: Costco Cat ($CCAT)" correct — the "()" in blog_autopost_log is a log typo only; CA x3, NFA, Wholesale x2, TG; 0 in-body inlinks). #45 fixes still live (builder-log inlink in join post confirmed).
- Wix connector: 42 UNPUBLISHED drafts, 0 SCHEDULED, no scheduled dates -> no missed auto-publishes.
- Pending temp link removals: close-empty post plain text for what-is-a-solana-token-account-costco-cat and what-is-account-rent-on-solana-costco-cat (both still 404/unpublished).
### Link-only AUTO-FIXES (standing Dec 12 approval) — applied ~6:48 PM PT
- Scan: anchor text = a published post title but href pointed at a different post. Found 4, all fixed (href only, text unchanged; guarded UPDATE_PUBLISH, editedDate + hasUnpublishedChanges checks, read-back matches=true, live verified 200).
  - how-to-check-a-solana-transaction-fee-costco-cat (283ec631-...): "How to Find a Transaction Signature..." how-to-confirm-you-copied-the-full-mint -> how-to-find-a-transaction-signature-costco-cat; "What Is a Solana Block Explorer?..." how-to-read-a-swap-quote-on-solana -> what-is-a-solana-block-explorer-costco-cat; "What Is SOL Versus an SPL Token?..." how-to-add-token-in-phantom -> what-is-sol-vs-an-spl-token-costco-cat.
  - how-to-back-up-a-solana-wallet-costco-cat (e9497b3c-...): "What Is a Public Wallet Address?..." solana-wallet-safety-costco-cat-ccat -> what-is-a-public-wallet-address-costco-cat (closes Dec 3 temp swap).
- Backup: /workspace/wix/backups/sweep46/drafts_before.json. Artifacts: /workspace/wix/sweep_1214/.
- PageSpeed / Search Console: not checked. Freshness: good (new post Dec 14).
### Suggestions sent to Mike (ranked)
1. how-to-hide-spam-tokens-phantom-costco-cat: after the paragraph starting "Hiding a token usually only changes what your wallet list shows." add "If a token's balance is already zero and you want it gone for good, see How to Close an Empty Token Account: Costco Cat ($CCAT)." (link) — first inlink to the new post.
2. how-to-hide-spam-tokens-phantom-costco-cat: after the "Unsolicited NFTs are a related problem... For collectibles, see ..." sentence add "Before you mint anything, read How to Spot a Fake Solana NFT Mint: Costco Cat ($CCAT)." (link; that post has 0 inlinks).
3. Next fresh posts: publish drafts "What Is a Solana Token Account?" and "What Is Account Rent on Solana?" (brand check first), then restore their 2 links in the close-empty post (link-only).

### Sweep #46 approved suggestions — APPLIED (Mike approved Dec 14, "Do all suggestions", pt4062u) — done ~6:49–6:54 PM PT
- Site used: Costco Cat only, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb.
- Method: same guarded method as sweep #45. Wix MCP ExecuteWixAPI: Draft Posts Get (URL+RICH_CONTENT) for backups; body edits via Update Draft Post with action UPDATE_PUBLISH, guarded by an editedDate check plus status PUBLISHED and hasUnpublishedChanges=false (none aborted; both read-backs had matchesIntended=true, status PUBLISHED, hasUnpublishedChanges=false, seoData unchanged). The two drafts were published with Publish Draft Post (POST /blog/v3/draft-posts/{id}/publish), guarded by an editedDate check.
- Backups: /workspace/wix/backups/sweep46_apply/ (4 draft JSONs, 2 live HTML before, seo_sweeps.md before). New rich content, build scripts, live HTML after and live_verify.json: /workspace/wix/sweep_1214_apply46/.
1. APPLIED, how-to-hide-spam-tokens-phantom-costco-cat (4f2bd93b-...): right after the paragraph "Hiding a token usually only changes what your wallet list shows. ..." added a new paragraph "If a token's balance is already zero and you want it gone for good, see [How to Close an Empty Token Account: Costco Cat ($CCAT)]." -> /post/how-to-close-an-empty-token-account-costco-cat (target SELF). Nodes 41 -> 42.
2. APPLIED, same post: right after "...For collectibles, see How to Find NFTs in Phantom Wallet: Costco Cat ($CCAT)." added " Before you mint anything, read [How to Spot a Fake Solana NFT Mint: Costco Cat ($CCAT)]." -> /post/how-to-spot-a-fake-solana-nft-mint-costco-cat (target SELF). Live body diff shows only these two insertions.
3a. PUBLISHED draft "What Is a Solana Token Account? Costco Cat ($CCAT)" (0c722c4c-278b-4765-8058-f82d4dd0225b) as written, ~6:52 PM PT: https://www.costcocat.com/post/what-is-a-solana-token-account-costco-cat. Brand check passed: CA x2, NFA, "not affiliated with Costco Wholesale" x2, Telegram link, in-body image with alt text, no Kirkland / "100% of creator", no price/supply/date claims, no internal notes, SEO title 50, meta 137, all 8 body links 200.
3b. PUBLISHED draft "What Is Account Rent on Solana? Costco Cat ($CCAT)" (4c453c96-5c37-414e-8a01-a8af186c3bcc) as written, ~6:52 PM PT: https://www.costcocat.com/post/what-is-account-rent-on-solana-costco-cat. Brand check passed: CA x2, NFA, "not affiliated with Costco Wholesale" x2, Telegram link, in-body image with alt text, no Kirkland / "100% of creator", no internal notes, SEO title 50, meta 127, all 8 body links 200. The "2% tax" mention matches the established holder-rewards wording.
3c. APPLIED (link-only), how-to-close-an-empty-token-account-costco-cat (55750b5f-...): the plain-text "What Is a Solana Token Account? Costco Cat ($CCAT)" and "What Is Account Rent on Solana? Costco Cat ($CCAT)" after "For the account basics, see " are now links to their posts (closes the Dec 14 10:08 AM PT temp link removal). Body text unchanged (live body diff empty).
- Verify (Googlebot UA): all 4 pages HTTP 200, self-canonical, no noindex, 1 H1, 0 body images missing alt; all 14 distinct in-body links across them return 200. blog-posts-sitemap.xml lists all 4 (86 post URLs).
- Queue note: these two drafts were queued for Dec 15 10 AM (REORDER v2 row 53) and Dec 21 10 AM (row 67) in explainer_publish_queue_2026-11-11.md; they are now live, so the daily auto-post should skip them.

## 2026-12-15 (Tue) ~6:55 PM PT — sweep #47
### Wix health check
- 200 (Googlebot UA): homepage, /blog, /portfolio, sitemap.xml + 4/5 sub-sitemaps (blog-categories-sitemap 429 rate-limit on that pass only), blog-posts-sitemap (87 post URLs), all 87 posts. /faq 404 (by design). No Wix error / "site not published" text.
- All pages: 1 H1, self-canonical, no noindex, 0 imgs missing alt, meta present & 120–160, no Kirkland / "100% of creator". Only known flag: /portfolio-collections/portfolio canonical -> /portfolio. Builder-log title flagged 61 only because "&amp;" is counted; real length 57 (fine).
- New since #46: hidden-vs-missing-tokens-in-a-wallet-costco-cat (Dec 15 autopost) live 200, in sitemap; title 56, meta 129; CA x3, NFA, Wholesale x2, TG, no Kirkland; 8 outbound internal links all known posts; 0 in-body inlinks. Sweep #46 applied fixes (2 new posts, close-empty links, hide-spam inlinks) still live.
- Wix connector (list draft posts, paged by 20): 39 UNPUBLISHED, 0 SCHEDULED, 0 with scheduled date -> no missed auto-publishes. 0 published posts with unpublished changes.
### Link-only AUTO-FIXES
- Scan (anchor text = published title but wrong href; plain-text published titles in body, JSON-LD excluded): none found. No broken internal post links. Nothing changed.
- PageSpeed / Search Console: not checked. Freshness: good (new post Dec 15).
### Suggestions sent to Mike (ranked) — all first inlinks to hidden-vs-missing-tokens-in-a-wallet-costco-cat
1. what-is-a-solana-token-account-costco-cat FAQ answer "Not necessarily. Check hidden lists, the network, and your public address on an explorer. Compare the mint with EYwSS8...": append "For a step-by-step check, see [Hidden vs Missing Tokens in a Wallet: Costco Cat ($CCAT)]."
2. how-to-hide-spam-tokens-phantom-costco-cat, paragraph ending "...or it may need to be added by contract.": append "To tell which it is, see [Hidden vs Missing Tokens in a Wallet: Costco Cat ($CCAT)]."
3. how-to-switch-to-solana-in-your-wallet-costco-cat, after "If the token is missing after you switch, it may be hidden, or you may not hold it in that account.": append "See [Hidden vs Missing Tokens in a Wallet: Costco Cat ($CCAT)]."
- Artifacts: /workspace/wix/sweep_1215/.


### Sweep #47 approved suggestions — APPLIED (Mike approved Dec 15 ~6:52 PM PT, "Do all seo suggestions", pt4119u) — done ~6:53–6:58 PM PT
- Site used: Costco Cat only, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb. Aaaa Genetics and other sites were not touched. Nothing posted socially.
- Method: same guarded method as sweep #45/#46. Wix MCP ExecuteWixAPI: Draft Posts Get (URL+RICH_CONTENT) for backups; body edits via Update Draft Post with action UPDATE_PUBLISH, guarded by an editedDate check plus status PUBLISHED and hasUnpublishedChanges=false (none aborted). Each read-back had matchesIntended=true (exact), status PUBLISHED, title/excerpt/seoData/media/seoSlug unchanged; hasUnpublishedChanges briefly true right after the update on 2 posts, false on the follow-up re-check (recheck matchesIntended=true for all 3).
- Backups: /workspace/wix/backups/sweep47_apply/ (3 draft JSONs, 4 live HTML before incl. the target post, seo_sweeps.md before). New rich content, build/verify scripts, update results, recheck, live HTML after and live_verify.json: /workspace/wix/sweep_1215_apply47/.
- Link target for all 3: https://www.costcocat.com/post/hidden-vs-missing-tokens-in-a-wallet-costco-cat, link text "Hidden vs Missing Tokens in a Wallet: Costco Cat ($CCAT)", target SELF (live target="_self").
1. APPLIED, what-is-a-solana-token-account-costco-cat (0c722c4c-...): at the end of the FAQ answer "Not necessarily. Check hidden lists, the network, and your public address on an explorer. Compare the mint with EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH." added " For a step-by-step check, see [Hidden vs Missing Tokens in a Wallet: Costco Cat ($CCAT)]." Nodes 46 -> 46. The live FAQPage JSON-LD now carries the same appended text.
2. APPLIED, how-to-hide-spam-tokens-phantom-costco-cat (4f2bd93b-...): at the end of the paragraph ending "...or it may need to be added by contract." added " To tell which it is, see [Hidden vs Missing Tokens in a Wallet: Costco Cat ($CCAT)]." Nodes 42 -> 42.
3. APPLIED, how-to-switch-to-solana-in-your-wallet-costco-cat (418dbdb8-...): right after "If the token is missing after you switch, it may be hidden, or you may not hold it in that account." added " See [Hidden vs Missing Tokens in a Wallet: Costco Cat ($CCAT)]." Nodes 41 -> 41.
- Verify (Googlebot UA): all 3 pages plus the target post HTTP 200, self-canonical, no noindex, 1 H1, 0 body images missing alt; <title>, meta description and canonical identical to before. Live body diff on each of the 3 shows only the one inserted sentence; body links +1 each, none removed; target post body unchanged. All 16 distinct in-body links across the 4 pages return 200, including the new link. blog-posts-sitemap.xml lists all 4 (87 post URLs). hidden-vs-missing-tokens-in-a-wallet-costco-cat now has 3 in-body inlinks.
- 2026-12-16 ~10:05 AM PT | TEMP LINK REMOVAL in how-to-check-token-update-authority-costco-cat (3381ded8-9649-43f7-96e4-b8bc43fd113e, published by daily auto-post, REORDER v2 row 41): "For metadata fields, see What Is Token Metadata on Solana? Costco Cat ($CCAT)." left as plain text (link removed) because what-is-token-metadata-on-solana-costco-cat (1ee512c7-..., REORDER v2 row 55) was unpublished. Restore the link once that post goes live. Draft backup: /workspace/wix/autopost_1216/update_authority_draft_before.json

## 2026-12-16 (Wed) ~6:55 PM PT — sweep #48
### Wix health check
- 200 (Googlebot UA): homepage, /blog, /portfolio, /nft-collection, sitemap.xml + all 5 sub-sitemaps; blog-posts-sitemap 89 post URLs, all 89 posts 200. /faq 404 (by design). No Wix error / "site not published" text.
- All pages: 1 H1, self-canonical, no noindex, 0 imgs missing alt, meta present & 120–160, no Kirkland / "100% of creator". Only known flags: /portfolio-collections/portfolio canonical -> /portfolio; builder-log title 61 (counts "&amp;", real 57).
- New since #47: how-to-check-token-update-authority-costco-cat (Dec 16 10 AM autopost) and how-to-check-token-age-on-solana-costco-cat (Dec 16 4 PM autopost) both live 200, in sitemap; titles 55/56, metas 136/126; CA x4/x3, NFA, Wholesale x3, TG, no Kirkland. 0 in-body inlinks each. Sweep #47 applied links (3 inlinks to hidden-vs-missing) still live.
- Wix connector (List Draft Posts, paged by 20, deduped by id; status query param is not honored so counted in code): 104 drafts all UNPUBLISHED, 0 SCHEDULED, 0 with scheduledPublishDate -> no missed auto-publishes. 0 published posts with unpublished changes. (Count differs from #47's 39 because of method; not a breakage.)
### Link-only AUTO-FIXES
- Scan (anchor = published title but wrong href; plain-text published titles in body): none. No broken internal post links. Old temp swaps (revoke post, public-wallet-address) confirmed restored. Pending: what-is-token-metadata-on-solana-costco-cat still 404 (unpublished), so the plain-text mention in how-to-check-token-update-authority stays unlinked until it goes live. Nothing changed.
- PageSpeed / Search Console: not checked. Freshness: good (2 new posts Dec 16).
### Suggestions sent to Mike (ranked) — first inlinks to the 2 new posts
1. mint-freeze-authority-check-costco-cat-ccat, after "Disabled mint and freeze authority rule out both of those specific tricks." append: " A token's name, symbol and image are controlled by a separate key; see [How to Check Token Update Authority: Costco Cat ($CCAT)]."
2. how-to-spot-a-rug-pull-solana, FAQ "Is there a free rug pull checker for Solana?" answer ending "...always confirm the key facts on the explorer yourself." append: " To see how long a token has existed, see [How to Check a Token's Age on Solana: Costco Cat ($CCAT)]."
3. how-to-read-solscan-token-page-costco-cat, "What a Solscan page does not prove" paragraph ending "...it does not make a meme coin risk-free." append: " To see who can still change a token's name, symbol or image, see [How to Check Token Update Authority: Costco Cat ($CCAT)]."
- Artifacts: /workspace/wix/sweep_1216/.

## 2026-12-17 (Thu) ~6:48 PM PT — sweep #49
### Wix health check
- 200 (Googlebot UA): homepage, /blog, /portfolio, /nft-collection, sitemap.xml + all 5 sub-sitemaps; blog-posts-sitemap 91 post URLs (lastmod 2026-12-17), all 91 posts 200. /faq 404 (by design; FAQ + FAQPage schema on homepage). No Wix error / "site not published" text.
- Core pages & all 91 posts: 1 H1 each, self-canonical, no noindex, 0 imgs missing alt (homepage 13, /blog 24, /portfolio 14, /nft-collection 8, all 91 post bodies 0 missing alt), all post titles <=60 chars, all post metas 120–160 chars, 0 Kirkland mentions.
- New since #48: what-is-a-simulation-warning-in-a-wallet-costco-cat (Dec 17 10 AM autopost) and how-to-tell-a-swap-from-a-transfer-costco-cat (Dec 17 4 PM autopost) both live 200, in sitemap; titles 60/54, metas 127/135; 2 imgs each (0 missing alt); CA, NFA, not affiliated with Costco Wholesale present; 0 in-body inlinks each. Dec 16 posts (how-to-check-token-update-authority-costco-cat and how-to-check-token-age-on-solana-costco-cat) still live 200 with 0 inlinks (sweep #48 suggestions still pending Mike's 👍).
- Wix connector (List Draft Posts, paged by 20, deduped by id): 112 drafts all UNPUBLISHED, 0 SCHEDULED, 0 with scheduledPublishDate -> no missed auto-publishes. 0 published posts with hasUnpublishedChanges.
### Link-only AUTO-FIXES
- Scan across all 91 live posts (broken /post/ links, anchor = published title with wrong href, plain-text unlinked published titles): none. 0 broken internal post links. Pending temp link removal in how-to-check-token-update-authority-costco-cat still waiting because what-is-token-metadata-on-solana-costco-cat is still unpublished (not in sitemap). Nothing changed.
- PageSpeed / Search Console: not checked. Freshness: good (2 new posts Dec 17).
### Suggestions sent to Mike (ranked) — first inlinks to today's 2 new posts
1. how-to-avoid-signing-unexpected-prompts-costco-cat, under "Read the wallet screen, not the website headline", after "If you cannot tell what the prompt does, cancel." append: " If your wallet flags the preview before you sign, see [What Is a Simulation Warning in a Wallet? Costco Cat ($CCAT)]."
2. how-to-read-solana-activity-list-costco-cat, opening paragraph, after "That list is a useful way to see what your wallet has signed, including Costco Cat ($CCAT) swaps and transfers." append: " To spot the difference between the two in your history, see [How to Tell a Swap from a Transfer: Costco Cat ($CCAT)]."
3. what-is-a-failed-solana-transaction-costco-cat, under "How to check a failed Costco Cat ($CCAT) request", after "Those are explanations, not advice to change a setting in any particular way." append: " If your wallet warned you before the request even sent, see [What Is a Simulation Warning in a Wallet? Costco Cat ($CCAT)]."
- Artifacts: /workspace/wix/sweep_1217/.

### Sweep #48 + #49 approved suggestions — APPLIED (Mike approved Dec 17 ~6:57 PM PT, t4236u item 2 "Yes lets do a big seo push", pt4236u) — done ~7:00 PM PT
- Site used: Costco Cat only, siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb. Nothing posted socially.
- Method: same guarded method as sweeps #45–#47. Wix MCP ExecuteWixAPI: Draft Posts Get (URL+RICH_CONTENT) for backups; body edits via Update Draft Post (PATCH /blog/v3/draft-posts/{id}) with action UPDATE_PUBLISH, guarded by editedDate unchanged + status PUBLISHED + hasUnpublishedChanges=false (none aborted). All 6 read-backs: update 200, matchesIntended exact=true, status PUBLISHED, hasUnpublishedChanges=false, title/excerpt/seoData/media/seoSlug/categoryIds/tagIds unchanged, node count unchanged (sentence inserted inside an existing paragraph).
- Backups: /workspace/wix/seo_push_1217/backups/ (6 draft JSONs, 10 live HTML before incl. the 4 target posts, seo_sweeps.md before). Build script, intended rich content, execute code, update results, live HTML after, live_verify.json: /workspace/wix/seo_push_1217/apply/.
- Sweep #49 (Dec 17) suggestions:
  1. APPLIED, how-to-avoid-signing-unexpected-prompts-costco-cat (bc470f05-...): right after "If you cannot tell what the prompt does, cancel." inserted " If your wallet flags the preview before you sign, see [What Is a Simulation Warning in a Wallet? Costco Cat ($CCAT)]." -> /post/what-is-a-simulation-warning-in-a-wallet-costco-cat
  2. APPLIED, how-to-read-solana-activity-list-costco-cat (f9ccadb8-...): right after "...including Costco Cat ($CCAT) swaps and transfers." inserted " To spot the difference between the two in your history, see [How to Tell a Swap from a Transfer: Costco Cat ($CCAT)]." -> /post/how-to-tell-a-swap-from-a-transfer-costco-cat
  3. APPLIED, what-is-a-failed-solana-transaction-costco-cat (216d3573-...): right after "Those are explanations, not advice to change a setting in any particular way." inserted " If your wallet warned you before the request even sent, see [What Is a Simulation Warning in a Wallet? Costco Cat ($CCAT)]." -> /post/what-is-a-simulation-warning-in-a-wallet-costco-cat
- Sweep #48 (Dec 16) suggestions:
  4. APPLIED, mint-freeze-authority-check-costco-cat-ccat (d99f9d55-...): appended after "Disabled mint and freeze authority rule out both of those specific tricks." -> " A token's name, symbol and image are controlled by a separate key; see [How to Check Token Update Authority: Costco Cat ($CCAT)]." -> /post/how-to-check-token-update-authority-costco-cat
  5. APPLIED, how-to-spot-a-rug-pull-solana (f0840b88-...), FAQ "Is there a free rug pull checker for Solana?": appended after "...always confirm the key facts on the explorer yourself." -> " To see how long a token has existed, see [How to Check a Token's Age on Solana: Costco Cat ($CCAT)]." -> /post/how-to-check-token-age-on-solana-costco-cat
  6. APPLIED, how-to-read-solscan-token-page-costco-cat (2476c9c0-...): appended after "...it does not make a meme coin risk-free." -> " To see who can still change a token's name, symbol or image, see [How to Check Token Update Authority: Costco Cat ($CCAT)]." -> /post/how-to-check-token-update-authority-costco-cat
- All links target SELF. Brand check: every added sentence uses "Costco Cat ($CCAT)"; no Kirkland; no price/return claims.
- Live verify (Googlebot UA, cache-busted): all 6 edited pages + 4 target posts HTTP 200, self-canonical, no noindex, 1 H1, 0 body images missing alt, CA/NFA/not-affiliated line present, no Kirkland. Each edited page's live body diff vs before shows only the one inserted sentence; in-body links +1 each, none removed; each new link present in live HTML with the exact target-post title as anchor. Target posts unchanged. All costcocat.com in-body links across the 10 pages return 200 (only non-200: external solscan.io token link 403 to bots, pre-existing). blog-posts-sitemap.xml lists all 10 (91 posts). In-body inlinks now: Simulation Warning 2, Swap vs Transfer 1, Update Authority 2, Token Age 1.
- Page 1 category plan: /workspace/wix/page1_category_push_2026-12-17.md

## 2026-12-18 (Fri) ~6:50 PM PT — sweep #50
### Wix health check
- 200 (Googlebot UA): homepage, /blog, /portfolio, /nft-collection, sitemap.xml + all 5 sub-sitemaps; blog-posts-sitemap 93 post URLs (lastmod 2026-12-18), all 93 posts 200. /faq 404 (by design; FAQ + FAQPage JSON-LD on homepage). No Wix error / "site not published" text.
- Core pages & all 93 posts: 1 H1 each, self-canonical, no noindex, 0 imgs missing alt (homepage 13, /blog 24, /portfolio 14, /nft-collection 8, all 93 post bodies 0 missing alt), all post titles <=60 chars, all post metas 120–160 chars, 0 Kirkland / "100% of creator" mentions.
- Dec 17 applied changes verified: all 6 internal links applied Dec 17 ~7:00 PM PT (sweeps #48 + #49) confirmed live in published HTML.
- New since #49: what-is-a-mint-address-on-solana-costco-cat (Dec 18 autopost) and what-is-a-self-custodial-wallet-costco-cat (Dec 18 autopost) both live 200, in sitemap; titles 52/51, metas 128/134; 2 imgs each (0 missing alt); CA (x2/x1), NFA, "not affiliated with Costco Wholesale" (x2 each), Telegram link present; 6 outbound links each; 0 in-body inlinks each.
- Wix connector (List Draft Posts, paged by 20, deduped by id): 110 drafts all UNPUBLISHED, 0 SCHEDULED, 0 with scheduledPublishDate -> no missed auto-publishes. 0 published posts with hasUnpublishedChanges.
### Link-only AUTO-FIXES
- Scan across all 93 live posts (broken /post/ links, anchor = published title with wrong href, plain-text unlinked published titles): none. 0 broken internal post links. Pending temp link removal in how-to-check-token-update-authority-costco-cat still waiting because what-is-token-metadata-on-solana-costco-cat is still unpublished. Nothing changed.
- PageSpeed / Search Console: not connected/checked. Freshness: good (2 new posts Dec 18).
### Suggestions sent to Mike (ranked) — first inlinks to today's 2 new posts
1. how-to-confirm-you-copied-the-full-mint-costco-cat, opening paragraph, after "This guide shows how to confirm you copied the full contract. It does not predict prices." append: " If you want a quick primer on how mint addresses work first, see [What Is a Mint Address on Solana? Costco Cat ($CCAT)]." -> /post/what-is-a-mint-address-on-solana-costco-cat
2. how-to-back-up-a-solana-wallet-costco-cat, opening paragraph, after "This guide covers safer backup habits. It does not predict prices, and it does not tell you where you should store tokens." append: " If you are still getting familiar with how self-custody works, see [What Is a Self-Custodial Wallet? Costco Cat ($CCAT)]." -> /post/what-is-a-self-custodial-wallet-costco-cat
3. which-ccat-is-costco-cat-verify-contract, after "If a token doesn't match this full address, character for character, it is not Costco Cat." append: " For why Solana uses a mint address instead of a ticker to identify tokens, see [What Is a Mint Address on Solana? Costco Cat ($CCAT)]." -> /post/what-is-a-mint-address-on-solana-costco-cat
- Artifacts: /workspace/wix/sweep_1218/live_posts.json.

## 2026-12-19 (Sat) ~6:40 PM PT — sweep #51
### Wix health check
- 200 (Googlebot UA): homepage, /blog, /portfolio, /nft-collection, sitemap.xml + all 5 sub-sitemaps; blog-posts-sitemap 95 post URLs (up from 93), all 95 posts 200. /faq 404 (by design; FAQ + FAQPage JSON-LD live on homepage). No Wix error / "site not published" text.
- Core pages & all 95 posts: 1 H1 each, self-canonical, no noindex, 0 imgs missing alt (homepage 13, /blog 24, /portfolio 14, /nft-collection 8, all 95 posts 0 missing alt), 0 Kirkland / "100% of creator" mentions.
- New since #50 (both published Dec 19 ~2:08 AM PT):
  - solana-wallet-health-check-costco-cat: live 200, in sitemap; title 62 chars (>60), meta 177 chars (>160); 4 imgs (0 missing alt); BlogPosting + HowTo JSON-LD; CA x1, NFA x1, not-affiliated x1; 7 outbound /post/ links; 0 in-body inlinks.
  - which-ccat-is-real-costco-cat: live 200, in sitemap; title 64 chars (>60), meta 151 chars; 4 imgs (0 missing alt); BlogPosting + HowTo JSON-LD; CA x3, NFA x1, not-affiliated x1, TG x1; 4 outbound /post/ links; 0 in-body inlinks.
- All 93 prior posts: titles <=60 chars, metas 120–160 chars.
- Wix connector (posts/query + draft-posts paged by 10, deduped by id): 95 published posts (0 with hasUnpublishedChanges); 110 drafts all UNPUBLISHED, 0 SCHEDULED, 0 with scheduledPublishDate -> no missed auto-publishes.
### Link-only AUTO-FIXES
- Scan across all 95 live posts (broken /post/ links, anchor = published title with wrong href, plain-text unlinked published titles): 0 broken internal post links, 0 wrong-href links. (2 plain-text matches of "Is Costco Cat ($CCAT) affiliated with Costco Wholesale?" are H3 FAQ headings, not dropped links.) Pending temp link removal in how-to-check-token-update-authority-costco-cat still waiting because what-is-token-metadata-on-solana-costco-cat is not published. Nothing changed.
- PageSpeed / Search Console: not connected/checked. Freshness: great (2 new posts Dec 19).
### Suggestions sent to Mike (ranked) — fix over-length SERP tags & first inlinks on today's 2 new posts
1. Trim over-length SEO tags on today's 2 new Dec 19 posts:
   - solana-wallet-health-check-costco-cat SEO title (62 -> 58 chars): "Solana Wallet Health Check: Free Tool | Costco Cat ($CCAT)" | meta (177 -> 153 chars): "Free read-only Solana wallet health check from Costco Cat ($CCAT): SOL balance, empty token accounts, active approvals, and spam tokens. No connect. NFA."
   - which-ccat-is-real-costco-cat SEO title (64 -> 57 chars, also differentiates from which-ccat-is-costco-cat-verify-contract): "Which CCAT Is Real? Costco Cat ($CCAT) Contract & Checker"
2. First inlink to solana-wallet-health-check-costco-cat (0 inlinks): in solana-wallet-safety-costco-cat-ccat opening paragraph, after "This guide covers the habits that keep your Costco Cat ($CCAT) and the rest of your Solana wallet safe." append: " Want a quick read-only scan of your public address for locked rent, active approvals, and spam tokens first? Try our [Solana Wallet Health Check: Free, Read-Only, No Wallet Connect]." -> /post/solana-wallet-health-check-costco-cat
3. First inlink to which-ccat-is-real-costco-cat (0 inlinks): in which-ccat-is-costco-cat-verify-contract opening paragraph, after "This guide shows you how to check you have the real one before you buy, using Solscan and DexScreener." append: " If you want the fast version with our free Telegram checker too, see [Which CCAT Is Real? Official Costco Cat ($CCAT) Contract Address]." -> /post/which-ccat-is-real-costco-cat
- Artifacts: /workspace/wix/sweep_1219/live_posts.json.
### Page 1 pillar set + sweep #50/#51 suggestions — APPLIED (Mike approved Dec 19 ~7:05 PM PT, "Go ahead on all my tasks", t4426u) — done ~7:09–7:20 PM PT
- Duplicate check before creating: none of the 7 slugs/titles existed as a draft or published post; all 7 slugs 404 live.
- Published 7 posts (created as drafts, read back text/links/images matching the prepared Markdown, body H1 dropped so each page keeps 1 H1, then Publish Draft Post). Wix generated slugs from titles (…-costco-cat-ccat); each was set to the planned slug via Update Draft Post seoSlug right after publishing.
  - Solana Rug Checker Guide: How to Check a Token Before You Buy: Costco Cat ($CCAT) — /post/solana-rug-checker-guide-how-to-check-a-token-before-you-buy-costco-cat (51f71cd4)
  - How to Read a RugCheck Report on Solana: Costco Cat ($CCAT) — /post/how-to-read-a-rugcheck-report-solana-costco-cat (f2a601af)
  - Phantom Wallet Drained? What to Do Next: Costco Cat ($CCAT) — /post/phantom-wallet-drained-what-to-do-costco-cat (1640d49e)
  - How to Check if a Meme Coin Is Bundled on Solana: Costco Cat ($CCAT) — /post/how-to-check-if-a-meme-coin-is-bundled-on-solana-costco-cat (bdf5018d)
  - What Is a Bundled Launch on Solana? Costco Cat ($CCAT) — /post/what-is-a-bundled-launch-on-solana-costco-cat (34ace1a7)
  - What Does LP Locked Mean in Crypto? Costco Cat ($CCAT) — /post/what-does-lp-locked-mean-in-crypto-costco-cat (e029dbc7)
  - How to Check a Meme Coin Dev Wallet on Solana: Costco Cat ($CCAT) — /post/how-to-check-a-meme-coin-dev-wallet-on-solana-costco-cat (49bebff4)
- LP expansion applied to live /post/how-to-check-if-liquidity-is-locked-costco-cat (19df2be7): 3 new H2 sections, 2 new bullets, 2 new FAQ Q&As; existing lists left as-is (the diff's list-split hunks were text-copy artifacts). SEO title -> "Check if Liquidity Is Locked on Solana | Costco Cat ($CCAT)", meta -> proposed text (via draft seoData; Item SEO Tags rejected title tags for BLOG_POST).
- Sweep #51: health check SEO title/meta trimmed (58/153); which-ccat-is-real SEO title -> "Which CCAT Is Real? Costco Cat ($CCAT) Contract & Checker" (57).
- Internal links: insertions across 20 posts (Page 1 reciprocal plan, sweep #50 x3, sweep #51 x2, reciprocal links among new posts). LP explainer already linked the liquidity-lock post, so no change there.
- Verified: all touched URLs 200, 1 H1, self-canonical, every expected new link present, all /post/ links on touched pages 200; sitemap 102 posts (95 + 7).
- Files/backups: /workspace/wix/seo_push_1219_apply/ (drafts, backups/, live_after/, live_verify.json, link_results_*.json).
