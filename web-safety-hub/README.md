# Costco Cat Web Safety Hub (v1.0.3) — Offline, Single-File, Embeddable

A standalone **100% client-side, zero-backend, zero-network-call** HTML5 safety toolkit for `costcocat.com`.
Everything (HTML, CSS, JS, wordlist, registries) is inlined into **one file: `index.html`** (100 KB). It works offline, from a `file://` path, inside a Wix HTML embed, or on any static host.

## The 5 tabs
| Tab | What it checks |
|---|---|
| 🔗 **Link & Meeting Checker** | Lookalike / typosquat / punycode / homograph domains, disguised IPs (`0x7f000001`, `127.1`, `2130706433`, `0177.0.0.1`, `0x7f.1`, `[::1]`, raw IPs incl. CGNAT), `@` userinfo tricks, brand-as-subdomain tricks (`t.me.example.com`), shorteners, shared-hosting pages, `javascript:` links, ClickFix Win+R lures, seed-phrase requests. Brands: Zoom, Microsoft Teams, Google Meet, Calendly, Webex, Discord, Telegram, Phantom, Jupiter, Uniswap, Costco Cat, MetaMask, Ledger, OpenSea and more. |
| 🎁 **Airdrop & EIP-712 Trap Checker** | Fake claim/airdrop sites, "send gas fee to unlock" advance-fee texts, and EIP-712 typed-data JSON: `Permit`, `Permit2` (`PermitSingle`, `PermitBatch`, `PermitTransferFrom`...), Seaport `OrderComponents` / `BulkOrder` (0-consideration), `SetApprovalForAll`, Safe `delegatecall`, unlimited amounts, far-future deadlines. Labelled 32-byte `salt`/hash fields inside typed-data JSON are not mistaken for private keys. |
| 🧾 **EVM Transaction Data Decoder** | `approve`, `setApprovalForAll`, `permit`, `increaseAllowance`, `transferFrom`, `safeTransferFrom`, `transfer`, and `multicall` / `aggregate` / `aggregate3` bundles (inner calls decoded). Flags UNLIMITED (max uint256 / max uint160) amounts and collection-wide NFT approvals; recognises revokes. |
| 👯 **Address Poisoning Comparator** | Side-by-side comparison of a trusted address vs. the address about to be used (EVM + Solana), with matching start/end highlighted green and differences red. Flags the classic prefix+suffix lookalike pattern. |
| 🌉 **Bridge & Canonical Token Lookup** | Official bridges (Wormhole/Portal, Across, deBridge, Stargate/LayerZero, Relay, Mayan, Jupiter, Base, Arbitrum, Optimism, Hop, Circle CCTP) and canonical contracts for `USDC`, `USDT`, `WBTC`, `WETH`, `cbBTC`, `WSOL`, `JitoSOL`, `mSOL`, `stETH`, `wstETH`, `$CCAT`. Lookalike (spoofed) contracts are flagged STOP and shown next to the official one. Older bridged `USDC.e` variants are marked CAUTION. |

Every result shows a **plain-English verdict first** (STOP 🛑 / CAUTION ⚠️ / LOOKS OFFICIAL ✅, with a 0–100 risk score), the reasons as bullet points, and **technical details in a collapsed "Show technical details"** section.

### Global zero-echo Secret-Paste Stop! guard (every input on every tab)
Detects BIP-39 12/24-word seed phrases (sliding window, full 2048-word list), 64-hex private keys (with/without `0x`), Solana 64-byte JSON keypair arrays, base58 64-byte Solana secret keys, WIF keys, extended private keys (`xprv`...), PEM private keys and common API tokens.
On paste the paste is **blocked before it lands**; on typing/autofill the box is **cleared immediately**; a bold **STOP** banner appears. The secret is never echoed, logged, stored, or sent. The guard runs on the full input before any length handling. Inputs over 4,000 characters are never marked safe.

## Privacy / security properties
- No `<script src>`, no `<link>`, no fonts, no CDN, no images from the network.
- No `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `sendBeacon`, cookies, or web storage.
- Results are rendered with DOM text nodes only (no `innerHTML`), so pasted HTML cannot execute.
- Strict CSP in a `<meta>` tag:
  `default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'; frame-src 'none'; object-src 'none'`

## Embedding on costcocat.com (Wix)
**Option A — Wix "Embed HTML" element (simplest):**
1. In the Wix Editor open (or add) the page, e.g. `/safety-hub`.
2. **Add Elements (+) → Embed Code → Embed HTML → Code**.
3. Choose **Code**, paste the **entire** contents of `index.html`, click **Update**.
4. Stretch the element to full width and set its height to about **1000–1200 px** (mobile: check in the mobile editor).
5. Preview, try each tab, then Publish.

**Option B — Host `index.html` on its own static URL and iframe it from Wix:**
Upload `index.html` to a static host and embed that URL with Wix's iframe/"Embed a site" element. Recommended HTTP response headers on that host:
```
Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors https://www.costcocat.com https://costcocat.com;
Referrer-Policy: no-referrer
X-Content-Type-Options: nosniff
Permissions-Policy: camera=(), microphone=(), geolocation=()
```
Note: Wix does not let you set custom HTTP headers on Wix-hosted pages, which is why the same CSP is also embedded as a `<meta>` tag inside `index.html`.

## Build from source
```bash
node build.mjs        # inlines src/styles.css + src/bip39.js + src/data.js + src/core.js + src/ui.js into index.html
```
- `src/template.html` — page skeleton with `/*__CSS__*/` and `/*__JS__*/` slots
- `src/styles.css` — dark, mobile-friendly Costco Cat theme
- `src/bip39.js` — BIP-39 English wordlist (secret detection only)
- `src/data.js` — offline brand / bridge / canonical-token registries and selectors
- `src/core.js` — analysis engine (also exposed as `globalThis.CostcoCatSafetyHub` for tests)
- `src/ui.js` — tab, guard and rendering logic

## Tests
```bash
node test_web_safety_hub.mjs        # logic + static offline audit (Node, no dependencies)
node tests/browser_test.mjs         # optional: real headless Google Chrome UI test via DevTools protocol
```
`test_web_safety_hub.js` is a small wrapper that runs the `.mjs` suite.

## Limits
Offline checks use built-in lists; they cannot see domain age or live blocklists, and new scam tricks appear all the time. "LOOKS OFFICIAL" only means the input matches our known-official list. When in doubt: don't click, don't sign, don't send.

---
*Not financial advice — just education & safety tools. Costco Cat is not affiliated with Costco Wholesale.*

## Changelog
### v1.0.3 (2026-12-20) — fix for Kepler #2 Medium regression [B2-1] in v1.0.2
1. **Tab 1 Link checker / Tab 2 Airdrop:** the bare-number IP check now judges the numeric VALUE a browser resolves instead of the string length. The v1.0.2 `host.length > 10` test skipped zero-padded forms such as `0002130706433`, `02130706433` and `017700000001` (CAUTION 25 "No link found"); they are STOP 95 again. A leading `0` is read as octal, as browsers do, and zero-padded values above 4,294,967,295 (e.g. `0004294967296`) or with invalid octal digits are not treated as IPs. Plain decimal IPs within uint32 and normal domains are unchanged.

### v1.0.2 (2026-12-20) — optional polish from Kepler #2 notes on v1.0.1
1. **Tab 5 Bridge lookup:** `blob:` added to the raw-text dangerous-scheme check, so `blob:https://portalbridge.com/<uuid>` is STOP (90) instead of LOOKS OFFICIAL.
2. **Tab 1 Link checker:** bare decimal integers above the uint32 maximum (4,294,967,295), such as phone numbers like `6045551234`, are no longer treated as disguised decimal IPs. Decimal IPs within uint32 (`2130706433`, `4294967295`) are still STOP 95. Note: 8-9 digit numbers in prose (e.g. `order 12345678`) are within uint32 and are still flagged.
3. **Tab 2 Airdrop / EIP-712:** the BIP-39 seed check now counts UNIQUE BIP-39 words in each window, so a standard EIP-712 Permit JSON with `"EIP712Domain": []` is decoded (STOP) instead of SECRET_STOP. Real 12/24-word seed phrases are still caught.
4. **Secret guard:** the public EVM `/tx/<hash>` exemption now requires a known EVM block explorer host (etherscan.io, basescan.org, arbiscan.io, polygonscan.com, bscscan.com, ...). Lookalike hosts such as `etherscan-evil.com/tx/<key>` are SECRET_STOP again.

### v1.0.1 (2026-12-20) — fixes for Kepler #2 code review of v1.0.0
1. **[HIGH] Tab 5 Bridge lookup:** the URL scheme is now checked before an official bridge host is accepted. `javascript:`, `data:`, `vbscript:`, `blob:`, `file:` and `about:` links are STOP (90) even when they mention an official bridge host; other non-web schemes are CAUTION; plain `http://` on an official bridge is CAUTION (25), same as Tab 1. `https://` and bare official hosts stay LOOKS OFFICIAL.
2. **[HIGH] Tab 1 disguised IPs:** removed the redundant `if (!scheme && !hadDot) continue;` in `extractUrls`, and let bare integers of 8+ digits (decimal IPs such as `2130706433`) through the bare-decimal filter. The built-in "disguised IP" example `0x7f000001/meet` now returns STOP 95. Short plain numbers (`1830`, `1234`) are still not treated as IPs.
3. **[HIGH] Tab 3 bundles:** `findInnerCalls` now uses the selector. SwapRouter02 `multicall(uint256,bytes[])` (`0x5ae401dc`) and `multicall(bytes32,bytes[])` (`0x1f0464d1`) read the `bytes[]` offset from word 1. Note: `0x174dea71` is `aggregate3Value((address,bool,uint256,bytes)[])`, not `multicall(bytes32,bytes[])`; it is now decoded as aggregate3Value (call data offset at tuple word 3). `0x1cff79cd` is `execute(address,bytes)` and its single inner call (offset in word 1) is now decoded. Hidden unlimited approvals inside all of these now return STOP 90.
4. **[MEDIUM] Tab 5 oversized input:** an input over 4,000 characters that contains a canonical contract now returns CAUTION (25) instead of LOOKS OFFICIAL.
5. **[MEDIUM] Tab 2 typed data:** in typed-data mode, all-f / all-0 64-hex constants written as `value`/`amount`/`maxAmount`/`wad`/`allowed` (including JSON-escaped RPC strings) are no longer treated as private keys, so an unlimited Permit written in hex is decoded as STOP. `extractTypedData` parses the whole payload first, so `eth_signTypedData_v4` RPC arrays (`[address, typedData]`) and request objects (`{method, params:[...]}`) decode correctly. Real keys, WIF keys and seed phrases are still blocked with zero echo.
6. **[MEDIUM] Tabs 1 & 3 public data:** all-zero / all-f 32-byte words on their own line, and ABI-padded address words on `[n]:` lines (Etherscan "View Input As" decoded view), plus transaction hashes/signatures in explorer `/tx/` URLs (Etherscan, Solscan, Solana Explorer, SolanaFM...), are no longer SECRET_STOP. Tab 3 also rebuilds the calldata from the Etherscan decoded view so it decodes (an unlimited approve there returns STOP). A real key on an indexed line, a bare base58 64-byte secret, or a lookalike explorer host is still blocked.
7. **[LOW] Cleanup:** removed the duplicate `"b88d4fde "` selector key, unused `KNOWN_BRIDGED`, unused `isPrivateIp`, the `"google.com/sites"` shared-hosting entry that could never match, the duplicate `xprv` in `RE_XPRV`, the unused `body` constant, the dead `Object.keys(OFFICIAL_BRIDGES).some(b => false)` expression, and the now-unused `RE_HEX64`.
8. **[LOW] Regression tests:** Node unit tests and headless-Chrome UI tests added for every finding above, including clicking the built-in disguised-IP example button in Tab 1.
