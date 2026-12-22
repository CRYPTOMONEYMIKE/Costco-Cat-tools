# costcocat.com: SEO tasks that need a browser (Wix Editor / Dashboard)

STATUS RE-CHECK 2026-10-28 ~8:20 PM PT (live curl + Portfolio API read, sweep_1028b/):
- T1 DONE (live: "New to Costco Cat ($CCAT)? Start with..." + both links).
- T3 DONE (no alt="logo" left; logos read "Costco Cat ($CCAT) logo").
- T4 DONE but uses "publicly named" (alt "Mike Graham, publicly named lead developer of Costco Cat ($CCAT)"). Conflicts with the Oct 28 rule (use "publicly named lead developer"). Part of the publicly named decision awaiting Mike. Do NOT change until he answers.
- T5 DONE ("Costco Cat ($CCAT) robot mascot in a high-tech lab").
- F1 DONE: publicly-named-developer-showcase cover = Mike portrait 9d1798_96348937..., project now has 0 gallery items (no empty alts). Cover alt also says "publicly named" (same pending decision).
- T2 STILL OPEN for 5 projects (not publicly-named-developer-showcase): each 12 gallery <img alt="">. Cover alts already descriptive via API.
- T6 still open (optional): portfolio-collections-sitemap.xml still lists /portfolio-collections/portfolio.
- Who did T1/T3/T4/T5/F1 is not logged here (likely Kepler #2's Symphony session or Mike on Oct 27-28).

Written 2026-10-27 ~7:40 PM PT. Approved by Mike: "Do All of the above seo suggestions you have" + "And any more you have" (chat, Oct 27 ~7:29 PM PT).
Site: costcocat.com (metaSiteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb). Do them in this order. Change ONLY what is listed; touch nothing else.

## Before you start (read once)
- Brand rules for any text you type: always "Costco Cat ($CCAT)"; "not affiliated with Costco Wholesale"; "Warehouse", never Kirkland; no Costco logos; no price predictions; NFA.
- Editor publish: the homepage tasks (T1, T3, T4, T5) need one Publish at the end. Publishing pushes every unsaved/unpublished Editor change on the site, so before you publish, look for anything changed in the Editor that isn't on this list. If you find any, stop and ask Mike first. (The 1:05 AM Oct 26 API publish showed no hidden changes, but Kepler #2 has Wix Symphony access until Wed Oct 28 5:41 PM PT and may have staged edits.)
- Lockout / sign-in: if Wix asks for a login, password or 2FA code, stop and hand it to Mike. Never type credentials.
- Coordinate: Kepler #2's Symphony plan (Oct 26 email) included "portfolio alt text without the wizard". Ask Kepler #2 (via Mike) whether it already did T2 before you start T2.
- Snapshot live pages first (curl to /workspace/wix/browser_1028/pre_*.html) so you can diff after.

---------------------------------------------------------------------
## T1. Homepage: blog-guide line under SECURE ACQUISITION (sweep #5 item 2)
Where: Editor > Home page > TRADER HUB section > SECURE ACQUISITION card. The existing paragraph (leave it unchanged) is:
  "Hold $CCAT to earn $COST token rewards automatically. Rewards come from the 2% tax, paid by balance, and EmberCurve distributes 15% of supply to holders at bond. Rewards depend on trading activity and are not guaranteed."
Do: add a NEW text line directly under that paragraph (same text style; either a new paragraph at the end of the same text box, or a duplicated text box placed below it; make sure it doesn't overlap the PumpFun / EmberCurve cards, and check mobile view too). Exact text:
  New to Costco Cat ($CCAT)? Start with How to Buy Costco Cat ($CCAT) on Solana, then check the real contract with Which CCAT Is Costco Cat? Costco Cat is not affiliated with Costco Wholesale. NFA.
Links (select just the title words > Link > Web address, open in SAME tab):
  - "How to Buy Costco Cat ($CCAT) on Solana" -> https://www.costcocat.com/post/how-to-buy-costco-cat-ccat-on-solana
  - "Which CCAT Is Costco Cat?" -> https://www.costcocat.com/post/which-ccat-is-costco-cat-verify-contract
Verify after publish: curl https://www.costcocat.com/ and confirm (a) the exact sentence is in the text, (b) <a href> to both post URLs exists, (c) the old SECURE ACQUISITION paragraph is unchanged, (d) H1, title, meta and FAQ unchanged. Both target URLs return 200 (checked 7:30 PM PT Oct 27).

---------------------------------------------------------------------
## T2. Gallery alt text on the 6 feature (portfolio project) pages (sweep #3 item 2, carried over)
STATUS: APPROVED by Mike on Oct 28 ("Suggestions", t669u, ~6:43 PM PT). Run AFTER the 7:57 PM PT usage reset. Not started.
Problem: each page shows the project image 12x in its gallery with alt="" (cover img already has alt = page title). Each project has 6 IMAGE items, all the SAME picture as its cover. The API altText values (stored Oct 25, 36/36) do not render, and a site publish didn't help.
WARNING (Oct 26 2:40 PM PT): the Editor's and Mike's Dashboard "Portfolio" link opened only the "Turn your work into a portfolio" setup wizard. DO NOT run that wizard (it can create a second portfolio). If you land on it, close it and try the next route; if no route works, stop and report.
Routes to try, in order:
  a) Dashboard > Portfolio > (projects list) > hover project > Edit > "SEO & Social" (or "SEO") section > "Add alt text to images" > enter alt for each image > Apply Alt Text > Save.
  b) Editor > Pages & Menu > Portfolio Pages > Project Page > click the project gallery/widget > "Manage Projects" (opens the Portfolio manager in a panel) > open project > same SEO alt-text dialog as (a).
  The dialog may already show the API values ("<title>" / "<title> - image N"). Replace them with the descriptions below anyway, then Apply + Save.
Alt text (written from the actual images; use the SAME text for all 6 images in a project, since they're one picture):
  1. holder-rewards-system ("Costco Cat ($CCAT) Holder Rewards: Earn $COST"), image 9d1798_c0240f3515ee4c3b8fa959f6a3a740e4 (abstract blue and beige ribbons):
     Abstract blue and beige flowing ribbons, header art for Costco Cat ($CCAT) holder rewards paid in $COST
  2. costco-cat-token-hub ("Costco Cat ($CCAT) Contract Address and Token Hub"), image 9d1798_1c5fc7b10215423b9b2aaf16d15b71ef (laptop with a token dashboard):
     Laptop showing a crypto token dashboard, illustrating the Costco Cat ($CCAT) contract address and token hub
  3. community-marketing-center ("Costco Cat ($CCAT) Community: X and Telegram"), image 9d1798_6d4bbff946c14422844cecec9fe5c6b9 (megaphone icon):
     Blue megaphone icon on a beige wall, representing the Costco Cat ($CCAT) community on X and Telegram
  4. publicly-named-developer-showcase ("Publicly Named Dev Meme Coin: Meet the Costco Cat ($CCAT) Dev"), image 9d1798_9346fb39150d4c3584b2af54898bcd7f (silhouetted person in a dark blazer):
     Silhouetted person in a dark blazer, header image for meeting the publicly named Costco Cat ($CCAT) dev
     (See FLAG F1: this stock image is not Mike. If Mike approves swapping it for his real portrait, use alt "Mike Graham, publicly named lead developer of Costco Cat ($CCAT)" instead.)
  5. live-token-analytics-dashboard ("Costco Cat ($CCAT) Price Chart and Live Token Stats"), image 9d1798_850b820d8eab406184fb38d1d95f3001 (line chart on a screen):
     Line chart on a screen, illustrating live Costco Cat ($CCAT) token stats
  6. direct-token-trading-interface ("Buy Costco Cat ($CCAT): Direct Token Trading Interface"), image 9d1798_e523994dcd8c476d958193f86308f87a (tablet with a trading screen on a desk):
     Tablet on a wooden desk showing a trading screen, illustrating how to buy Costco Cat ($CCAT)
Do NOT add item titles/descriptions as a workaround (they show visibly in the gallery).
Verify (after Save, and after a site publish if still empty): for each URL https://www.costcocat.com/portfolio-collections/portfolio/<slug> count gallery <img> tags: target = 0 with alt="" and 12 with the new alt. Also check the project title, description and cover are unchanged.

---------------------------------------------------------------------
## T3. Site header/footer logo alt "logo" -> brand alt (Oct 22 alt-text plan, optional item never done)
Where: Editor > header (and footer, if it has a logo) > click the logo image > Settings (gear) > "What's in the image? Tell Google" (alt text).
Now: alt="logo" (2 per page, on EVERY page: home, posts, feature pages).
Set to: Costco Cat ($CCAT) logo
Verify after publish: curl home + one post + one feature page; no <img alt="logo"> left; both logo images have alt "Costco Cat ($CCAT) logo".

## T4. Homepage Lead Dev portrait alt (new, "any more" item)
Where: Editor > Home > ANTI-SCAM COMMITMENT section > portrait photo (media 9d1798_96348937b6bd4bc5b375280d21d322ae, selfie of the lead dev in a car) > Settings > alt text.
Now: "Lead Dev Portrait"
Set to: Mike Graham, publicly named lead developer of Costco Cat ($CCAT)
(The homepage FAQ already names Mike Graham as lead dev, so this adds no new personal info.)
Verify after publish: <img alt="Mike Graham, publicly named lead developer of Costco Cat ($CCAT)"> on the homepage.

## T5. Homepage mission image alt: add ticker (new, minor)
Where: Editor > Home > THE COSTCO CAT MISSION image (media 9d1798_2554486d2d2341e49bb0951679354e91) > Settings > alt text.
Now: "Costco Cat robot mascot in a high-tech lab"
Set to: Costco Cat ($CCAT) robot mascot in a high-tech lab
Verify after publish.

-> After T1, T3, T4, T5: one Editor Publish (see the publish warning at the top), then run all verifications and diff home text vs the pre-snapshot: only the new T1 sentence should differ in visible text.

---------------------------------------------------------------------
## T6. (Optional, low) Drop the redirected Features collection URL from the sitemap
Status: /portfolio-collections/portfolio now 301s to /portfolio (seen live Oct 27 7:30 PM PT), so the old canonical task (sweep #4) is no longer needed. But https://www.costcocat.com/portfolio-collections-sitemap.xml still lists it.
Where: Dashboard > Marketing & SEO > SEO > SEO Settings > Portfolio Collections > (collection page) > turn OFF "Let search engines index this page" (or equivalent). Only if it applies to that one collection page and NOT to the 6 project pages (Portfolio Projects is a separate type; leave it alone). If unsure, skip.
Verify: portfolio-collections-sitemap.xml no longer lists it; the 6 /portfolio-collections/portfolio/<slug> project URLs still 200, still in portfolio-projects-sitemap.xml, no noindex.

---------------------------------------------------------------------
## Flags for Mike
UPDATE Oct 27 7:45 PM PT: Mike said YES to F1 ("yes change to me") and YES to F2 ("do what you suggest"). F1 = swap the Publicly Named Dev feature page image(s) for his homepage portrait 9d1798_96348937b6bd4bc5b375280d21d322ae with alt "Mike Graham, publicly named lead developer of Costco Cat ($CCAT)"; do after T1-T5. F2 dispatched via Blog API.

- F1. The "Publicly Named Dev Meme Coin: Meet the Costco Cat ($CCAT) Dev" feature page uses a stock-style image of a silhouetted (apparently female) person, not Mike. For a publicly-named-dev page, his real portrait (already on the homepage, media 9d1798_96348937b6bd4bc5b375280d21d322ae) would fit better. Content change -> Mike decides.
- F2. Today's post "Is There a Costco Meme Coin?" says rewards are "proportional to its holdings at each snapshot" (2 places, also in its FAQ schema). "Snapshot" isn't in Ember's captured wording; earlier posts say "paid by balance" / "pro-rata by balance". Suggested fix: replace "at each snapshot" with "by balance". Reward-wording change -> Mike decides (can be done via the Blog API, no browser needed).
