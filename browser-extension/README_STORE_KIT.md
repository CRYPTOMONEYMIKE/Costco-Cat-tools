# Costco Cat Safety Check (Read-Only) - Store Submission Kit v1.0.2 (Dec 19, 2026)

Nothing in this kit has been uploaded to any store or emailed. Mike reviews and submits.

## Contents
- `costco_cat_safety_chrome_v1.0.2.zip` - Chrome Web Store upload (MV3, manifest at root)
- `costco_cat_safety_firefox_v1.0.2.zip` - Firefox AMO upload (MV3, gecko id safety-guard@costcocat.com)
- `chrome_build/`, `firefox_build/` - the same packages unpacked
- `STORE_LISTING.md` - ready-to-paste listing fields, permission justifications, privacy disclosures
- `PRIVACY_POLICY.md`, `privacy_policy.html` - privacy policy for costcocat.com/extension-privacy (not published yet)
- `screenshots/` - 3 store screenshots, 1280x800 PNG
- `source_popup_previews/` - real popup renders used in the screenshots
- `tools/` - build_store_packages.py, render_popup_previews.mjs, make_store_screenshots.py
- `tests/` - background_harness.mjs, store_kit_harness_v102.mjs, firefox_manifest_compat.test.mjs
- `test_store_kit.py` + `STORE_KIT_TEST_RESULTS.txt` - store-kit validation (run: python3 test_store_kit.py)
- `archive_v1.0.1/` - superseded v1.0.1 store zips (before the Kepler #2 v1.0.2 fixes)

## v1.0.2 fixes (Kepler #2 adversarial review)
1. Allowlist is curated only; MetaMask's imported whitelist (with lookalikes like metmask.com,
   metacask.com, opensea.ru) is no longer imported. Those lookalikes now show WARN.
2. Shared-hosting roots and subdomains (sites.google.com, docs.google.com, drive.google.com, t.me,
   discord.gg, vercel.app, github.io, ...) are checked before the allowlist and show NOT LISTED.
   Known phishing pages/subdomains there stay SCAM.
3. localhost and 127.0.0.1 removed from the SAFE allowlist; they show NOT LISTED.

## Firefox notes
- The Firefox background is `background/firefox_background.js`, a classic script generated from
  lib/checker.js + background/service_worker.js by tools/build_store_packages.py.
- It does not declare `service_worker` (Firefox 109-120 would not start the background if it did)
  and does not need `"type": "module"` (added in Firefox 112), so it works from Firefox 109.
- It maps `chrome` to Firefox's promise-based `browser` namespace, because Firefox's `chrome.*`
  alias is callback-only and the code awaits promises.
- `data_collection_permissions: {required: ["none"]}` is declared (required by AMO for new extensions).

## Rebuild
    python3 tools/build_store_packages.py
    python3 test_store_kit.py

## v1.0.3 (Dec 19, 2026): Phase 11A lookalike upgrade + Kepler #2 optional polish
Nothing was uploaded or emailed. The v1.0.2 zips are kept unchanged. Pre-change backup: ../browser_extension_store_kit_v102_backup_pre_v103/

1. Lookalike engine v2 in lib/checker.js (same rules as ../phase11a_lookalike/lookalike_v2.py). It flags pumps.fan,
   pumpp.fun, pump-fun mashups, combosquats and homoglyph/Punycode copies across an expanded brand list.
   Known unrelated sites (pumpkin.com, waterpump.org, phantomjs.org, jupiter.com, tenor.com) are no longer flagged.
2. script.google.com and colab.research.google.com added to sharedHostingRoots (NOT LISTED, never SAFE).
3. The Firefox zip no longer ships the unused background/service_worker.js.
4. Screenshot 1 headline now reads "Land on a known scam site?"; the popup footer count now comes from the bundled
   .bin files (495,508 domains / 5,931 pages).
- hyperliquid.xyz was added to the allowlist so app.hyperliquid.xyz shows SAFE.

Build and test:
    python3 tools/build_store_packages.py
    python3 test_store_kit.py
    node tests/adversarial_v103.mjs <extracted zip dir>

## v1.1.0 (Dec 20, 2026): meeting-brand protection + Paste to Check
Pre-change backup: ../browser_extension_v110_backup_pre/ (full copy of browser_extension/ and this store kit before v1.1.0).
- costco_cat_safety_chrome_v1.1.0.zip / costco_cat_safety_firefox_v1.1.0.zip are the current packages.
- Meeting & invite lookalikes (Phase 13B meeting_brands.json) in lib/checker.js; rules only touch sites v1.0.3 left NOT LISTED.
- Paste to Check: lib/paste_checker.js + lib/bip39_words.js, popup section; offline, secret guard first.
- Kepler #2 optional v1.0.3 notes: stale v1.0.2 zips and archive_v1.0.1/ removed (kept in the backup);
  tests/firefox_manifest_compat.test.mjs is now standalone (no ./helpers.mjs import).
- v1.0.3 store zips are kept here unchanged for reference.

    python3 tools/build_store_packages.py
    python3 test_store_kit.py
    node tests/adversarial_v110.mjs <extracted zip dir>
    node --test tests/firefox_manifest_compat.test.mjs
