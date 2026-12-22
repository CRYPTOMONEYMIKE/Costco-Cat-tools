# Costco Cat Safety Check (Read-Only) - Browser Extension

Manifest V3 extension for Chrome and Brave. It checks the website in your current tab
against a bundled local list of known crypto phishing / drainer domains and shows a
toolbar badge: **SAFE** (green, ONLY for the official costcocat.com site and domains on the
verified allowlist), **INFO** (neutral slate gray; the popup says **NOT LISTED** for unknown /
unlisted sites that are not on the phishing list or the allowlist), **WARN** (amber, looks like a
fake / impersonation), **SCAM** (red, on the known scam list).

Version 1.0.1 (Dec 19, 2026): unknown/unlisted domains now show the neutral NOT LISTED status
instead of a green SAFE badge (Kepler #2 review fix). Permissions are unchanged.

## Privacy and safety design
- Permissions: only "tabs" and "activeTab". No "scripting", no host permissions, no broad site access.
- No content scripts, no page script injection, no wallet hooks or interception.
- The background service worker only reads the active tab's URL through the tabs API.
- Every lookup runs locally (SHA-256 prefix + binary search over data/*.bin). Nothing is sent anywhere.

## How matching works (same format as scripts/build_phishing_index.py)
- Normalize: lowercase, strip trailing dot(s), strip leading "www.", punycode for international names.
- Hash: first 8 bytes of SHA-256, big-endian, stored as sorted 8-byte records.
- A host is SCAM if the host itself or any parent domain is in phishing_hashes.bin
  (for example login.0-chain.com matches 0-chain.com).
- Path entries (sites.google.com/<path>) in path_hashes.bin are matched on host + path prefix,
  on path-segment boundaries.
- Allowlisted domains in rules.json (incl. the official costcocat.com) and their subdomains are SAFE
  and never flagged. This is the only way to get SAFE.
- Any other site that is not on the phishing list and not a lookalike is NOT LISTED (neutral),
  including bare shared-hosting roots (e.g. vercel.app). Only listed phishing subdomains are SCAM.
- WARN comes from the protectedBrands lookalike rules (Costco Cat, Phantom, Jupiter, etc.).

## Files
- manifest.json, background/service_worker.js, lib/checker.js
- popup/popup.html, popup/popup.js, popup/popup.css
- data/phishing_hashes.bin, data/path_hashes.bin, data/rules.json
- icons/, scripts/ (index + icon builders), tests/

## Install (unpacked)
1. Open chrome://extensions (or brave://extensions).
2. Turn on Developer mode.
3. Click "Load unpacked" and choose this folder.

## Tests
Requires Node.js 18+. From this folder run:

    node --test tests/*.test.mjs

Version 1.0.2 (Dec 19, 2026), Kepler #2 adversarial review fixes:
- The allowlist is now a curated list only. MetaMask's imported whitelist (which contained
  lookalikes such as metmask.com, metacask.com, opensea.ru) is no longer imported. Lookalikes
  of MetaMask / OpenSea now show WARN, never SAFE. OpenSea was added as a protected brand.
- Shared-hosting roots and their subdomains (sites.google.com, docs.google.com, drive.google.com,
  t.me, discord.gg, vercel.app, github.io, ...) are checked BEFORE the allowlist and show neutral
  NOT LISTED. Known phishing paths/subdomains there stay SCAM; brand lookalikes there stay WARN.
- localhost and 127.0.0.1 (and other loopback addresses) are removed from the allowlist and show
  NOT LISTED.
- Side effect: opensea.app was on the imported whitelist but is also listed in the ScamSniffer-based
  phishing feed, so it now shows SCAM.

Version 1.0.3 (Dec 19, 2026), Phase 11A lookalike upgrade + Kepler #2 optional polish:
- New lookalike engine v2 (ported from the Telegram /link upgrade): catches plural / extra-letter /
  doubled-letter / typo copies of a brand even with a different ending (pumps.fan, pumpp.fun),
  brand+ending mashups with the ending swapped (pump-fun.io, pumpdotfun.com), combosquats
  (phantom-wallet-verify.com, metamask-verify.com) and homoglyph / Punycode copies
  (hyper1iquid.xyz, phant0m.app, xn--...). Expanded protected brand list (pump.fun, Hyperliquid,
  major Solana/EVM wallets, DEXes, NFT markets, exchanges).
- Ordinary unrelated sites whose names contain a brand word (pumpkin.com, waterpump.org,
  phantomjs.org, jupiter.com, tenor.com) are no longer flagged as lookalikes.
- script.google.com and colab.research.google.com added to shared-hosting roots (NOT LISTED).
- hyperliquid.xyz (and app.hyperliquid.xyz) added to the trusted allowlist.
- Popup footer shows the real bundled counts (entries in data/phishing_hashes.bin and
  data/path_hashes.bin), not the metadata number.
- Firefox package no longer ships the unused background/service_worker.js.

Version 1.1.0 (Dec 20, 2026), meeting-brand protection + Paste to Check:
- Meeting & invite lookalike protection from Phase 13B meeting_brands.json: Zoom, Microsoft Teams,
  Google Meet, Calendly, Webex, Riverside, Loom, DocSend, LinkedIn. Fake "meeting update" domains
  (zoom-meeting-update.com, zoomus-meeting.live, teams-meet-update.com, calendly-call.io) show WARN
  (SCAM if the link also points to a program/installer file). Official zoom.us, teams.microsoft.com,
  meet.google.com, calendly.com etc. show SAFE.
- The meeting rules only apply to sites that v1.0.3 left NOT LISTED, so every v1.0.3 SAFE/WARN/SCAM
  verdict is unchanged.
- New "Paste to Check" box in the popup. 100% local and offline. It checks pasted links/invites
  (defanged output, ClickFix and installer flags), wallet addresses (burn addresses, address-poisoning
  lookalikes, disguised number addresses), EVM calldata (approve / setApprovalForAll / permit /
  transferFrom / multicall / increaseAllowance) and raw unsigned Solana transactions (SetAuthority,
  Approve, System Assign, BPF Loader).
- Secret guard runs first: a pasted seed phrase, private key or keypair array shows
  "STOP — never paste a seed phrase or private key anywhere!" and is never repeated or stored.
- Permissions unchanged: tabs + activeTab only. No host permissions, no content scripts.
