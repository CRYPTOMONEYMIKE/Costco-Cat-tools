# Costco Cat Safety Check (Read-Only) v1.1.0: Store Listing Copy

Ready to paste into the Chrome Web Store Developer Dashboard and Firefox Add-ons (AMO) Developer Hub.
Nothing here has been submitted. Mike reviews and submits.

---

## 1. Extension name
Costco Cat Safety Check (Read-Only)

## 2. Short summary (Chrome "Summary" / AMO "Summary", max 132 characters)
Checks the site in your current tab against a local list of known crypto scam sites. Read-only. No wallet access.

(113 characters. Length is checked by test_store_kit.py.)

## 3. Category
- Chrome Web Store: **Tools** (or "Privacy & Security" if your dashboard shows it)
- Firefox AMO: **Privacy & Security**

## 4. Language
English

## 5. Detailed description (plain English, friendly, no hype)

Costco Cat Safety Check is a small, read-only helper that looks at the website in your current tab and tells you if it is on a local list of known crypto scam and phishing sites. 🐱🛡️

Here's how it works, step by step:

1. You open a website like normal.
2. The extension reads only that tab's web address.
3. It checks the address against a scam list that is saved inside the extension on your own device.
4. The little badge on the toolbar shows the result:
   🟥 SCAM = this site is on the known scam / wallet-drainer list. Do not connect your wallet.
   🟧 WARN = this site looks like a fake copy of a known brand (for example a Costco Cat or wallet lookalike). Be careful.
   ⬜ NOT LISTED (gray INFO badge) = we don't know this site. It is not on our scam list, but it is not on our trusted list either. Double-check the URL before connecting a wallet.
   🟩 SAFE = this is the official costcocat.com site or a site on our short trusted allowlist. Green is only used for these.

You can also click the icon and paste any link into the "Check any website or link" box to check it before you open it.

The popup shows the official $CCAT contract address and links to costcocat.com, so you can always compare.

What this extension does NOT do:
🚫 It never reads or changes what's on the page.
🚫 It never connects to your wallet, and it never asks for a seed phrase or private key.
🚫 It never sends your browsing to us or anyone else. Every check happens on your device.
🚫 It does not use remote code. Everything it runs is inside the package you install.

Good to know:
- No list catches every scam. "NOT LISTED" does not mean a site is safe. Always double-check the web address before you connect a wallet or sign anything.
- The scam list is bundled with the extension and updates when a new version is released.

Questions, or a site you think should be on the list? Visit https://costcocat.com

Not financial advice. Not affiliated with Costco.

## 6. Single purpose statement (Chrome "Single purpose" field)
This extension has one purpose: to check the web address of the user's current tab (or a link the user pastes into the popup) against a locally bundled list of known crypto scam and phishing domains, and show the result as a toolbar badge and in the popup.

## 7. Permission justifications (Chrome "Privacy practices" tab)

**tabs**
The "tabs" permission lets the extension read the web address (URL) of the tab the user is viewing, so it can check that address against the bundled local scam list and set the toolbar badge. It is used only to read the URL. The extension does not read page content, does not inject scripts, and does not send the URL anywhere. All checks run locally on the user's device.

**activeTab**
The "activeTab" permission lets the popup identify and check the tab the user is currently looking at when they click the extension icon. It gives temporary access only to the active tab, and only when the user opens the popup. It is not used to read or change page content.

**Host permissions:** none requested.
**Remote code:** No, I am not using remote code. All JavaScript is packaged inside the extension. There are no remote scripts, no eval, and no downloaded code.

## 8. Data usage disclosures (Chrome "Privacy practices" > Data usage)

Does the extension collect or use any user data? **No.** Leave every data-type box unchecked:
- Personally identifiable information: not collected
- Health information: not collected
- Financial and payment information: not collected
- Authentication information: not collected
- Personal communications: not collected
- Location: not collected
- Web history: not collected
- User activity: not collected
- Website content: not collected

Certifications (tick all three):
- [x] I do not sell or transfer user data to third parties, outside of the approved use cases
- [x] I do not use or transfer user data for purposes that are unrelated to my item's single purpose
- [x] I do not use or transfer user data to determine creditworthiness or for lending purposes

**Privacy policy URL:** https://costcocat.com/extension-privacy
(Publish privacy_policy.html there first. The page is not live yet.)

## 9. Firefox AMO extra fields
- **Add-on ID:** safety-guard@costcocat.com (already in the manifest)
- **License:** "All Rights Reserved" unless Mike prefers an open-source license.
- **Requires payment, non-free services or software, or extra hardware?** No.
- **Data collection:** declared in the manifest as `data_collection_permissions: { "required": ["none"] }` (AMO has required this declaration for new extensions since Nov 3, 2025).
- **Privacy policy:** paste the PRIVACY_POLICY.md text or link https://costcocat.com/extension-privacy
- **Notes to reviewer:** The extension is read-only. Permissions are only "tabs" and "activeTab". It makes no network requests to outside servers. The background script loads its bundled data files (data/*.bin, data/rules.json) from inside the extension package with runtime.getURL. The background file background/firefox_background.js is generated from lib/checker.js and background/service_worker.js by tools/build_store_packages.py (included in this store kit), so it can run as a classic script on Firefox 109+. The code is not minified or obfuscated.

## 10. Images
- Store icon: chrome_build/icons/icon128.png (128x128)
- Screenshots (1280x800 PNG):
  1. screenshots/screenshot_1_scam_warning_1280x800.png (red SCAM on a phishing site)
  2. screenshots/screenshot_2_safe_costcocat_1280x800.png (green SAFE on costcocat.com)
  3. screenshots/screenshot_3_not_listed_readonly_1280x800.png (gray NOT LISTED + "100% Read-Only / No Wallet Connect")
- Chrome small promo tile (440x280) and marquee (1400x560) are optional and not included.

## 11. Upload files
- Chrome Web Store: costco_cat_safety_chrome_v1.1.0.zip
- Firefox AMO: costco_cat_safety_firefox_v1.1.0.zip

## What's new in v1.1.0 (Dec 20, 2026)
- Meeting & invite link protection: fake Zoom, Microsoft Teams, Google Meet, Calendly, Webex, Riverside, Loom,
  DocSend and LinkedIn "update" / invite sites show WARN (SCAM if they link to a program file). Official
  zoom.us, teams.microsoft.com, meet.google.com and calendly.com show SAFE.
- New "Paste to Check" box in the popup: paste a link, meeting invite, wallet address, EVM transaction data or a
  raw Solana transaction and get a plain-English answer with technical details underneath. It runs on your device
  only and makes no network requests.
- If you paste something that looks like a seed phrase or private key, it shows
  "STOP — never paste a seed phrase or private key anywhere!" and never repeats what you pasted.
- Permissions are unchanged: tabs + activeTab only. No host permissions, no content scripts, no data collection.
