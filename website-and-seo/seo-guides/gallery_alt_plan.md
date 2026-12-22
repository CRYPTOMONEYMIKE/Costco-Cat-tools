# Gallery alt text: browser plan for the 5 feature pages (Oct 31, 2026 ~7:40 PM PT)
Approved by Mike Oct 28 (T2), re-confirmed "Do all seo ideas" Oct 31 7:19 PM PT.

## What the API shows
- Portfolio Project Items API (GET /portfolio/v1/projectItems/{projectId}/items) shows ALL 30 items (6 per project) ALREADY have image.imageInfo.altText set to the approved text below. Nothing to write via API, so nothing was changed.
- But the live project pages still render 12 gallery <img alt=""> each (cache-busted curl, Oct 31 ~7:35 PM PT). Those are the Pro Gallery's blurred server-rendered images (blur_2, w_147). The gallery widget isn't using the item altText in its HTML. Only the cover <img> carries alt.
- Likely fix: the gallery needs a site publish to pick up item data, or alt must be re-saved in the dashboard's "Add alt text to images" dialog. A site publish pushes all staged Editor edits, so it needs Mike's OK.

## Steps (box browser, signed in to Wix)
1. Dashboard: https://manage.wix.com/dashboard/b9b91998-58ae-4af4-8eb6-8ee821d1fbdb/portfolio > Projects.
2. For each project below: hover > Edit > "SEO" (or "SEO & Social") > "Add alt text to images". Check every one of the 6 image fields shows the alt text below. If any is blank or "<title> - image N", paste the text. Click Apply, then Save. Do NOT add visible item titles/descriptions.
3. Re-check live with curl ?cb=<ts>: target 0 gallery <img alt="">.
4. If still alt="": open the Editor (manage.wix.com > Edit Site) > Pages & Menu > Portfolio Pages > Project Page. Click the project gallery widget > Settings, and check for an option to show/use image alt text (none expected). STOP before Publish and ask Mike, because Publish pushes all staged edits, including the unpublished NFT landing work if it's staged.
5. Report per project: dialog screenshot, saved yes/no, live count of empty-alt images.

## Pages, gallery, alt text (same text for all 6 images, in order 1-6)
| Page | Live URL | Project id | Gallery | Alt text (images 1-6) |
|---|---|---|---|---|
| Holder Rewards System | /portfolio-collections/portfolio/holder-rewards-system | 6b56961f-7935-44c1-b2d7-1208d044329c | project media gallery (6 images, 9d1798_c0240f35...) | Abstract blue and beige flowing ribbons, header art for Costco Cat ($CCAT) holder rewards paid in $COST |
| Costco Cat Token Hub | /portfolio-collections/portfolio/costco-cat-token-hub | 8eba4adc-7f9b-4289-b47f-991c7784fcd0 | project media gallery (6 images, 9d1798_1c5fc7b1...) | Laptop showing a crypto token dashboard, illustrating the Costco Cat ($CCAT) contract address and token hub |
| Community Marketing Center | /portfolio-collections/portfolio/community-marketing-center | 1d3ee54c-8064-45cc-aa19-1135d2fc7063 | project media gallery (6 images, 9d1798_6d4bbff9...) | Blue megaphone icon on a beige wall, representing the Costco Cat ($CCAT) community on X and Telegram |
| Live Token Analytics Dashboard | /portfolio-collections/portfolio/live-token-analytics-dashboard | 0c7b8c86-16df-460c-b9fd-a3fe348f4894 | project media gallery (6 images, 9d1798_850b820d...) | Line chart on a screen, illustrating live Costco Cat ($CCAT) token stats |
| Direct Token Trading Interface | /portfolio-collections/portfolio/direct-token-trading-interface | ef01247b-ac04-44d2-ae2d-e0ce7ed0bc93 | project media gallery (6 images, 9d1798_e523994d...) | Tablet on a wooden desk showing a trading screen, illustrating how to buy Costco Cat ($CCAT) |
Skip publicly-named-developer-showcase (89fc7179, not in scope).
