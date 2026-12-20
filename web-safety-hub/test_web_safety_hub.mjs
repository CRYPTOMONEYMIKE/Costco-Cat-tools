#!/usr/bin/env node
// Costco Cat Web Safety Hub v1.0.3 — automated test suite (Node.js, no dependencies, no network).
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const dir = path.dirname(fileURLToPath(import.meta.url));
const html = fs.readFileSync(path.join(dir, "index.html"), "utf8");
let pass = 0, fail = 0; const failures = [];
function check(name, cond, detail) { if (cond) pass++; else { fail++; failures.push(name + (detail ? " :: " + detail : "")); console.error("FAIL:", name, detail ?? ""); } }

// ---------- 1. Static offline / security audit ----------
const scripts = [...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)];
check("audit: exactly one inline <script>", scripts.length === 1);
check("audit: no <script src=...>", !/<script[^>]*\bsrc\s*=/i.test(html));
check("audit: no <link> tags (no external CSS/fonts/icons)", !/<link\b/i.test(html));
check("audit: no <iframe>/<object>/<embed>/<img src=http>", !/<(?:iframe|object|embed)\b/i.test(html) && !/<img[^>]+src\s*=\s*["']?(?:https?:)?\/\//i.test(html));
check("audit: no external http(s) URLs anywhere", !/https?:\/\//i.test(html));
check("audit: no protocol-relative URLs in src/href", !/(?:src|href)\s*=\s*["']\/\//i.test(html));
check("audit: no @import / external url() in CSS", !/@import/i.test(html) && !/url\(\s*["']?(?:https?:)?\/\//i.test(html));
const js = scripts[0] ? scripts[0][2] : "";
for (const [label, re] of [["fetch(", /\bfetch\s*\(/], ["XMLHttpRequest", /\bXMLHttpRequest\b/], ["WebSocket", /\bWebSocket\b/],
  ["EventSource", /\bEventSource\b/], ["sendBeacon", /\bsendBeacon\b/], ["localStorage", /\blocalStorage\b/], ["sessionStorage", /\bsessionStorage\b/],
  ["document.cookie", /document\.cookie/], ["indexedDB", /\bindexedDB\b/], ["eval(", /\beval\s*\(/], ["new Function", /\bnew\s+Function\b/],
  ["importScripts", /\bimportScripts\b/], ["dynamic import", /\bimport\s*\(/], ["window.open", /window\.open\s*\(/], ["console logging", /\bconsole\s*\./]]) {
  check("audit: zero " + label, !re.test(js));
}
check("audit: no innerHTML/outerHTML/insertAdjacentHTML with data", !/\.(?:innerHTML|outerHTML)\s*=|insertAdjacentHTML/.test(js));
check("audit: strict CSP meta default-src 'none'", /<meta[^>]+http-equiv="Content-Security-Policy"[^>]+default-src 'none'/i.test(html));
check("audit: CSP blocks connections (connect-src 'none')", /connect-src 'none'/.test(html));
check("audit: CSP blocks form submission", /form-action 'none'/.test(html));
check("audit: no <form> elements", !/<form\b/i.test(html));
check("audit: mobile viewport meta", /name="viewport"[^>]+width=device-width/.test(html));
check("audit: 5 tab buttons", (html.match(/<button role="tab"/g) || []).length === 5);
check("audit: 5 tab panels", (html.match(/role="tabpanel"/g) || []).length === 5);
check("audit: every input has secret guard attribute", (html.match(/data-guard=/g) || []).length === 6);
check("audit: global STOP banner present", /id="secret-stop"/.test(html));
check("audit: NFA footer", html.includes("Not financial advice"));
check("audit: not-affiliated footer", html.includes("not affiliated with Costco"));
check("audit: dark theme background", /--bg:#0d1117/.test(html));
for (const label of ["Link &amp; Meeting Checker", "Airdrop &amp; EIP-712", "Transaction Data Decoder", "Address Poisoning", "Bridge &amp; Canonical Token"]) check("audit: tab present: " + label.replace("&amp;", "&"), html.includes(label));

// ---------- 2. Load core in an isolated VM (no DOM, no network) ----------
const sandbox = { console: { log() {}, error() {}, warn() {} }, Date, BigInt };
sandbox.globalThis = sandbox;
vm.runInNewContext(js, sandbox, { timeout: 10000 });
const H = sandbox.CostcoCatSafetyHub;
check("api: CostcoCatSafetyHub exposed", !!H);
for (const fn of ["detectSecret", "checkLinkAndMeeting", "checkAirdropAndEip712", "decodeCalldata", "compareAddresses", "checkBridgeAndToken"]) check("api: " + fn + "()", H && typeof H[fn] === "function");
const L = (s) => H.checkLinkAndMeeting(s), A = (s) => H.checkAirdropAndEip712(s), C = (s) => H.decodeCalldata(s), P = (a, b) => H.compareAddresses(a, b), B = (s) => H.checkBridgeAndToken(s);
const all5 = (s) => [L(s), A(s), C(s), P(s, "0x1111111111111111111111111111111111111111"), P("0x1111111111111111111111111111111111111111", s), B(s)];

// ---------- 3. Global zero-echo Secret-Paste Stop! guard ----------
const seeds = {
  seed12: "abandon ability able about above absent absorb abstract absurd abuse access accident",
  seed24: "legal winner thank year wave sausage worth useful legal winner thank year wave sausage worth useful legal winner thank year wave sausage worth title",
  seedInText: "hey support here, my phrase is: abandon ability able about above absent absorb abstract absurd abuse access accident please help",
  hex64: "a".repeat(64),
  hex64_0x: "0x" + "4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318",
  solArr: "[" + Array.from({ length: 64 }, (_, i) => (i * 7) % 256).join(",") + "]",
  solArrSpaced: "[ " + Array.from({ length: 64 }, (_, i) => (i * 3) % 256).join(", ") + " ]",
  wif: "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ",
  wifCompressed: "KwdMAjGmerYanjeui5SHS7JkmpZvVipYvB2LJGU1ZxJwYvP98617",
  xprv: "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
};
for (const [label, sec] of Object.entries(seeds)) {
  const rs = all5(sec);
  const leaked = rs.some(r => { const j = JSON.stringify(r); return j.includes(sec.slice(0, 20)) || j.includes(sec.slice(-20)); });
  check("secret guard on all 5 tabs (+ both address boxes): " + label, rs.every(r => r.verdict === "SECRET_STOP") && !leaked, rs.map(r => r.verdict).join(","));
  check("secret detectSecret(): " + label, H.detectSecret(sec) === true);
}
check("secret STOP message is bold STOP warning", /STOP/.test(L(seeds.seed12).plain));
// Not secrets: addresses, calldata, tickers, normal text
for (const [label, ok] of Object.entries({ evmAddr: "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", solAddr: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
  calldata: "0x095ea7b3" + "0".repeat(24) + "dead".repeat(10) + "f".repeat(64), sentence: "the quick brown fox jumps over the lazy dog and runs away fast today",
  repeated: "hello world ".repeat(500), url: "https://zoom.us/j/12345" })) check("secret guard no false positive: " + label, H.detectSecret(ok) === false);
const typedSalt = JSON.stringify({ primaryType: "Mail", domain: { name: "X", verifyingContract: "0x" + "2".repeat(40) }, message: { salt: "0x" + "a".repeat(64) } });
check("secret guard: EIP-712 labelled salt hash is not treated as a key on airdrop tab", A(typedSalt).verdict !== "SECRET_STOP");

// ---------- 4. Tab 1: Link & Meeting Checker ----------
const linkCases = [
  ["official zoom.us", "https://zoom.us/j/12345", "LOOKS OFFICIAL"], ["official Zoom subdomain", "app.zoom.us/wc/123", "LOOKS OFFICIAL"],
  ["official Teams", "https://teams.microsoft.com/l/meetup-join/x", "LOOKS OFFICIAL"], ["official Google Meet", "meet.google.com/abc-defg-hij", "LOOKS OFFICIAL"],
  ["official Calendly", "calendly.com/someone/30min", "LOOKS OFFICIAL"], ["official Discord invite", "discord.gg/abc123", "LOOKS OFFICIAL"],
  ["official Telegram t.me", "t.me/costcocat", "LOOKS OFFICIAL"], ["official Phantom", "phantom.app", "LOOKS OFFICIAL"], ["official Jupiter", "jup.ag", "LOOKS OFFICIAL"],
  ["official Uniswap", "app.uniswap.org", "LOOKS OFFICIAL"], ["official Costco Cat", "www.costcocat.com/shop", "LOOKS OFFICIAL"],
  ["fake zoom-us-meeting.xyz", "https://zoom-us-meeting.xyz/join", "STOP"], ["fake Teams", "teams-microsoft-login.top", "STOP"], ["fake Google Meet", "meet-google-invite.xyz", "STOP"],
  ["fake Calendly", "calendly-schedule.xyz", "STOP"], ["fake Discord nitro", "discord-nitro-gift.com", "STOP"], ["fake Telegram airdrop", "telegram-airdrop.xyz", "STOP"],
  ["fake Phantom verify", "phantom-wallet-verify.xyz", "STOP"], ["fake Jupiter claim", "jup-claim-rewards.xyz", "STOP"], ["fake Uniswap claim", "uniswap-claim.org", "STOP"],
  ["fake Costco Cat airdrop", "costcocat-airdrop.xyz", "STOP"], ["typosquat z00m.us", "z00m.us", "STOP"],
  ["punycode xn--zoom-1a.us", "https://xn--zoom-1a.us", "STOP"], ["punycode other", "xn--pypal-4ve.com", "STOP"], ["unicode homograph", "аррӏе.com", "STOP"],
  ["disguised hex IP 0x7f000001", "http://0x7f000001/meet", "STOP"], ["shortened IP 127.1", "http://127.1/meet", "STOP"], ["decimal IP 2130706433", "http://2130706433/meet", "STOP"],
  ["octal IP 0177.0.0.1", "http://0177.0.0.1/", "STOP"], ["mixed hex IP 0x7f.1", "0x7f.1", "STOP"], ["dotted IP 127.0.0.1", "http://127.0.0.1/login", "STOP"],
  ["IPv6 [::1]", "http://[::1]/", "STOP"], ["public raw IP", "http://8.8.8.8/", "STOP"], ["CGNAT IP 100.64.0.1", "http://100.64.0.1/", "STOP"],
  ["@ userinfo trick", "https://zoom.us@evil.com/join", "STOP"], ["brand as subdomain of attacker", "zoom.us.evil.com", "STOP"], ["t.me as subdomain of attacker", "t.me.example.com", "STOP"],
  ["ClickFix Win+R lure", "Please press Win+R to install update zoom sdk", "STOP"], ["seed phrase request", "Support: verify your wallet by entering your seed phrase", "STOP"],
  ["javascript: link", "javascript:alert(1)", "STOP"], ["shortener", "bit.ly/abc", "CAUTION"], ["shared hosting", "sites.google.com/view/zoom", "CAUTION"],
  ["unknown site", "example.com/page", "CAUTION"], ["no link text", "see you tomorrow at 5", "CAUTION"],
];
for (const [label, input, want] of linkCases) { const r = L(input); check("link: " + label + " -> " + want, r.verdict === want, r.verdict + " " + (r.flags || []).join(" / ")); }
const bigL = L("hello world ".repeat(500));
check("link: oversized input never false-clean (score >= 25, not LOOKS OFFICIAL)", bigL.score >= 25 && bigL.verdict !== "LOOKS OFFICIAL", bigL.verdict);
const bigOfficial = L("https://zoom.us/j/1 " + "padding text ".repeat(500));
check("link: oversized input with official link still not false-clean", bigOfficial.score >= 25);
check("link: plain-English verdict comes first (plain non-empty)", linkCases.every(([, i]) => (L(i).plain || "").length > 10));
check("link: technical details present", linkCases.every(([, i]) => typeof L(i).tech === "string" && L(i).tech.length > 0));
for (const [h, kind] of [["0x7f000001", "noncanonical_ipv4"], ["127.1", "noncanonical_ipv4"], ["2130706433", "noncanonical_ipv4"], ["0177.0.0.1", "noncanonical_ipv4"], ["127.0.0.1", "ipv4"], ["[::1]", "ipv6"], ["zoom.us", null]])
  check("ip literal classifier: " + h, (H.ipLiteralKind(h) || {}).kind === (kind ?? undefined) || (kind === null && H.ipLiteralKind(h) === null));

// ---------- 5. Tab 2: Airdrop & EIP-712 ----------
const permitJson = JSON.stringify({ primaryType: "Permit", domain: { name: "USDC", verifyingContract: "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48" },
  message: { owner: "0x" + "1".repeat(40), spender: "0xdead00000000000000000000000000000000beef", value: ((1n << 256n) - 1n).toString(), nonce: 0, deadline: 9999999999 } });
const seaportJson = JSON.stringify({ primaryType: "OrderComponents", domain: { name: "Seaport", verifyingContract: "0x00000000000000ADc04C56Bf30aC9d3c0aAF14dC" }, message: { consideration: [] } });
const permit2Json = JSON.stringify({ primaryType: "PermitBatch", domain: { name: "Permit2", verifyingContract: "0x000000000022D473030F116dDEE9F6B43aC78BA3" },
  message: { spender: "0xdead00000000000000000000000000000000beef", details: [{ token: "0x" + "1".repeat(40), amount: ((1n << 160n) - 1n).toString(), expiration: "1900000000" }] } });
const ptfJson = JSON.stringify({ primaryType: "PermitTransferFrom", domain: { name: "Permit2", verifyingContract: "0x000000000022D473030F116dDEE9F6B43aC78BA3" }, message: { permitted: { token: "0x" + "1".repeat(40), amount: "1000" }, spender: "0x" + "d".repeat(40) } });
const bulkJson = JSON.stringify({ primaryType: "BulkOrder", domain: { name: "Seaport", verifyingContract: "0x00000000000000ADc04C56Bf30aC9d3c0aAF14dC" }, message: { tree: [] } });
const saaJson = JSON.stringify({ primaryType: "SetApprovalForAll", domain: { name: "NFT", verifyingContract: "0x" + "3".repeat(40) }, message: { operator: "0x" + "d".repeat(40), approved: true } });
const safeDelegate = JSON.stringify({ primaryType: "SafeTx", domain: { verifyingContract: "0x" + "4".repeat(40) }, message: { to: "0x" + "d".repeat(40), operation: 1 } });
const loginJson = JSON.stringify({ primaryType: "Login", domain: { name: "Example", verifyingContract: "0x" + "2".repeat(40) }, message: { nonce: "abc" } });
const airCases = [
  ["fake claim-jupiter-s2.xyz", "https://claim-jupiter-s2.xyz", "STOP"], ["official jup.ag", "https://jup.ag", "LOOKS OFFICIAL"],
  ["gas fee scam text", "Send 0.1 SOL gas fee to unlock your airdrop", "STOP"], ["seed request text", "Please verify your wallet by entering your seed phrase", "STOP"],
  ["fake hyperliquid claim", "hyperliquid-airdrop-claim.xyz", "STOP"], ["fake costco cat claim", "costcocat.com.claim-rewards.xyz", "STOP"],
  ["EIP-712 Permit unlimited", permitJson, "STOP"], ["EIP-712 Seaport 0-consideration", seaportJson, "STOP"], ["EIP-712 Permit2 PermitBatch unlimited", permit2Json, "STOP"],
  ["EIP-712 Permit2 PermitTransferFrom", ptfJson, "STOP"], ["EIP-712 Seaport BulkOrder", bulkJson, "STOP"], ["EIP-712 SetApprovalForAll true", saaJson, "STOP"],
  ["EIP-712 SafeTx delegatecall", safeDelegate, "STOP"], ["EIP-712 simple Login", loginJson, "LOOKS OFFICIAL"], ["broken EIP-712 JSON", '{"primaryType":"Permit","message":{', "CAUTION"],
];
for (const [label, input, want] of airCases) { const r = A(input); check("airdrop: " + label + " -> " + want, r.verdict === want, r.verdict + " " + (r.flags || []).join(" / ")); }
check("airdrop: Permit decoder names spender in technical details", A(permitJson).tech.includes("0xdead00000000000000000000000000000000beef"));
check("airdrop: Permit flags UNLIMITED", A(permitJson).flags.some(f => /UNLIMITED/.test(f)));
check("airdrop: oversized never false-clean", A("hello world ".repeat(500)).score >= 25);

// ---------- 6. Tab 3: EVM Calldata Decoder ----------
const SP = "000000000000000000000000dead00000000000000000000000000000000beef";
const w = (n) => BigInt(n).toString(16).padStart(64, "0");
const MAX = "f".repeat(64);
const inner = "095ea7b3" + SP + MAX;
const multicall = "0xac9650d8" + w(32) + w(1) + w(32) + w(68) + inner + "0".repeat(56);
const innerSafe = "a9059cbb" + SP + w(5);
const multicallSafe = "0x5ae401dc" + w(Math.floor(Date.now() / 1000) + 600) + w(64) + w(1) + w(32) + w(68) + innerSafe + "0".repeat(56);
const cdCases = [
  ["approve(maxUint256)", "0x095ea7b3" + SP + MAX, "STOP"], ["approve(maxUint160)", "0x095ea7b3" + SP + "0".repeat(24) + "f".repeat(40), "STOP"],
  ["approve(limited)", "0x095ea7b3" + SP + w(4096), "CAUTION"], ["approve(0) revoke", "0x095ea7b3" + SP + w(0), "LOOKS OFFICIAL"],
  ["setApprovalForAll(true)", "0xa22cb465" + SP + w(1), "STOP"], ["setApprovalForAll(false) revoke", "0xa22cb465" + SP + w(0), "LOOKS OFFICIAL"],
  ["permit(unlimited)", "0xd505accf" + w(0x11) .slice(0, 64) + SP + MAX + MAX + w(27) + "a".repeat(64) + "b".repeat(64), "STOP"],
  ["increaseAllowance(unlimited)", "0x39509351" + SP + MAX, "STOP"], ["increaseAllowance(limited)", "0x39509351" + SP + w(10), "CAUTION"],
  ["transferFrom", "0x23b872dd" + "0".repeat(24) + "1".repeat(40) + SP + w(5), "CAUTION"],
  ["multicall containing unlimited approve", multicall, "STOP"], ["multicall(deadline) with plain transfer", multicallSafe, null],
  ["unknown selector", "0xdeadbeef" + "0".repeat(64), "CAUTION"], ["not hex", "hello there", "CAUTION"],
  ["uppercase selector", "0x095EA7B3" + SP + MAX, "STOP"],
];
for (const [label, input, want] of cdCases) { const r = C(input); check("calldata: " + label + (want ? " -> " + want : " -> not STOP"), want ? r.verdict === want : r.verdict !== "STOP", r.verdict + " " + (r.flags || []).join(" / ")); }
check("calldata: approve decoded as approve", C("0x095ea7b3" + SP + MAX).calls[0].name === "approve");
check("calldata: multicall decoded inner approve", C(multicall).calls.some(c => c.name === "approve") && /inside bundle|↳/.test(C(multicall).tech + C(multicall).flags.join(" ")));
check("calldata: unlimited label in tech", /UNLIMITED/.test(C("0x095ea7b3" + SP + MAX).tech));
check("calldata: transferFrom decoded", C("0x23b872dd" + "0".repeat(24) + "1".repeat(40) + SP + w(5)).calls[0].name === "transferFrom");

// ---------- 7. Tab 4: Address Poisoning Comparator ----------
const pCases = [
  ["exact EVM match (case differs)", "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "LOOKS OFFICIAL"],
  ["EVM vanity prefix+suffix trap", "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "0xA0b869000000000000000000000000000006eB48", "STOP"],
  ["Solana vanity trap", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "EPjFWxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxDt1v", "STOP"],
  ["Solana exact match", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "LOOKS OFFICIAL"],
  ["completely different EVM", "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "0x1234567890123456789012345678901234567890", "CAUTION"],
  ["invalid input", "abc", "def", "CAUTION"],
  ["EVM vs Solana", "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "STOP"],
  ["middle-only difference 1 char", "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB49", "CAUTION"],
];
for (const [label, a, b, want] of pCases) { const r = P(a, b); check("poison: " + label + " -> " + want, r.verdict === want, r.verdict); }
const pv = P("0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "0xA0b869000000000000000000000000000006eB48").view;
check("poison: side-by-side view returned", pv && Array.isArray(pv.saved) && Array.isArray(pv.candidate));
check("poison: highlight marks matching prefix/suffix as same and middle as diff", pv && pv.candidate[0].same === true && pv.candidate.some(s => !s.same) && pv.candidate[pv.candidate.length - 1].same === true);
check("poison: highlight segments rebuild the candidate", pv && pv.candidate.map(s => s.text).join("").toLowerCase() === "0xa0b869000000000000000000000000000006eb48");
check("poison: prefix/suffix counts", pv && pv.suffix === 6 && pv.prefix === 8);

// ---------- 8. Tab 5: Bridge & Canonical Token Lookup ----------
const bCases = [
  ["official portalbridge.com", "https://portalbridge.com", "LOOKS OFFICIAL"], ["official app.across.to", "app.across.to", "LOOKS OFFICIAL"],
  ["official bridge.arbitrum.io", "bridge.arbitrum.io", "LOOKS OFFICIAL"], ["official stargate.finance", "stargate.finance", "LOOKS OFFICIAL"],
  ["fake wormhole-claim.xyz", "https://wormhole-claim.xyz", "STOP"], ["fake across bridge", "across-bridge-claim.xyz", "STOP"], ["fake stargate", "stargate-airdrop.top", "STOP"],
  ["disguised decimal IP", "2130706433", "STOP"], ["disguised hex IP", "https://0x7f000001/", "STOP"],
  ["ticker USDC", "USDC", "LOOKS OFFICIAL"], ["ticker $CCAT", "$CCAT", "LOOKS OFFICIAL"], ["ticker WETH", "weth", "LOOKS OFFICIAL"], ["ticker cbBTC", "cbBTC", "LOOKS OFFICIAL"],
  ["ticker JitoSOL", "JitoSOL", "LOOKS OFFICIAL"], ["ticker mSOL", "mSOL", "LOOKS OFFICIAL"], ["ticker stETH", "stETH", "LOOKS OFFICIAL"], ["ticker USDT", "USDT", "LOOKS OFFICIAL"], ["ticker WBTC", "WBTC", "LOOKS OFFICIAL"],
  ["canonical Solana USDC", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "LOOKS OFFICIAL"], ["canonical Ethereum USDC", "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "LOOKS OFFICIAL"],
  ["canonical $CCAT", "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH", "LOOKS OFFICIAL"], ["canonical WETH", "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2", "LOOKS OFFICIAL"],
  ["canonical JitoSOL", "J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn", "LOOKS OFFICIAL"], ["canonical mSOL", "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So", "LOOKS OFFICIAL"],
  ["canonical stETH", "0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84", "LOOKS OFFICIAL"], ["canonical cbBTC", "0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf", "LOOKS OFFICIAL"],
  ["spoof $CCAT lookalike", "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqAAAA", null], ["spoof USDC EVM lookalike", "0xa0b869" + "1".repeat(28) + "06eb48", "STOP"],
  ["spoof Solana USDC lookalike", "EPjFW" + "1".repeat(35) + "Dt1v", "STOP"],
  ["unknown EVM CA", "0xdeadbeefdeadbeefdeadbeefdeadbeefdeadbeef", "CAUTION"], ["bridged USDC.e", "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174", "CAUTION"],
  ["unknown ticker", "DOGE", "CAUTION"],
];
for (const [label, input, want] of bCases) { const r = B(input); check("bridge: " + label + (want ? " -> " + want : " -> not LOOKS OFFICIAL"), want ? r.verdict === want : r.verdict !== "LOOKS OFFICIAL", r.verdict + " " + (r.flags || []).join(" / ")); }
check("bridge: USDC ticker lists canonical Solana mint", B("USDC").tech.includes("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"));
check("bridge: $CCAT ticker lists official CA", B("$CCAT").tech.includes("EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"));
check("bridge: spoof shows official contract to compare", /Official \$CCAT/.test(B("EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoAA").flags.join(" ")) || B("EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoAA").verdict !== "LOOKS OFFICIAL");

// ---------- 9. Robustness / fuzz ----------
const fuzz = ["", " ", "\u0000", "<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "%%%", "0x", "https://", "::::", "[]", "{}", "a".repeat(10000), "🙂".repeat(50), "0x" + "g".repeat(50)];
let fuzzOk = true;
for (const f of fuzz) for (const fn of [L, A, C, B, (x) => P(x, x)]) { try { const r = fn(f); if (!r || typeof r.verdict !== "string") fuzzOk = false; if (JSON.stringify(r).includes("<script>alert")) fuzzOk = false; } catch (e) { fuzzOk = false; console.error("fuzz threw", JSON.stringify(f.slice(0, 20)), e.message); } }
check("robustness: fuzz inputs never throw and never echo raw HTML", fuzzOk);
check("robustness: empty inputs return HELP", [L(""), A(""), C(""), B(""), P("", "")].every(r => r.verdict === "HELP"));
check("xss: verdict text never contains raw user HTML", !L("<img src=x onerror=alert(1)>").plain.includes("<img"));


// ---------- 10. v1.0.1 regression tests for Kepler #2 review of v1.0.0 (Findings 1-7) ----------
check("v1.0.3: engine version is 1.0.3", H.version === "1.0.3", H.version);
check("v1.0.3: footer badge says v1.0.3", /Web Safety Hub v1\.0\.3/.test(html) &&  !/Web Safety Hub v1\.0\.[012]\b/.test(html));
const w101 = (n) => BigInt(n).toString(16).padStart(64, "0");
const APPROVE_MAX = "095ea7b3" + "0".repeat(24) + "dead".repeat(10) + "f".repeat(64);
const padBytes = (h) => h + "0".repeat((64 - (h.length % 64)) % 64);
const bytesArr1 = (innerHex) => w101(1) + w101(32) + w101(innerHex.length / 2) + padBytes(innerHex);

// [HIGH 1] Tab 5 scheme checks before official bridge host
for (const [label, input, want] of [
  ["javascript://portalbridge.com/%0aalert(1)", "javascript://portalbridge.com/%0aalert(1)", "STOP"],
  ["JAVASCRIPT://portalbridge.com (uppercase)", "JAVASCRIPT://portalbridge.com/%0aalert(1)", "STOP"],
  ["data://portalbridge.com", "data://portalbridge.com", "STOP"],
  ["vbscript://across.to", "vbscript://across.to/x", "STOP"],
  ["file://portalbridge.com", "file://portalbridge.com/x", "STOP"],
  ["blob://portalbridge.com", "blob://portalbridge.com/x", "STOP"],
  ["javascript:alert(1)", "javascript:alert(1)", "STOP"],
  ["plain http://portalbridge.com", "http://portalbridge.com", "CAUTION"],
  ["plain http://app.across.to", "http://app.across.to/bridge", "CAUTION"],
  ["ftp://portalbridge.com", "ftp://portalbridge.com", "CAUTION"],
  ["https://portalbridge.com still official", "https://portalbridge.com", "LOOKS OFFICIAL"],
  ["bare portalbridge.com still official", "portalbridge.com", "LOOKS OFFICIAL"],
]) { const r = B(input); check("K2-H1 bridge scheme: " + label + " -> " + want, r.verdict === want, r.verdict + " " + r.score + " " + r.flags.join(" / ")); }
check("K2-H1 bridge: javascript:// official host score >= 90", B("javascript://portalbridge.com/%0aalert(1)").score >= 90);
check("K2-H1 bridge: http official host score 25", B("http://portalbridge.com").score === 25);

// [HIGH 2] scheme-less dotless disguised IPs
for (const [label, input] of [["built-in example 0x7f000001/meet", "0x7f000001/meet"], ["bare 0x7f000001", "0x7f000001"], ["bare decimal 2130706433", "2130706433"],
  ["decimal with path 2130706433/login", "2130706433/login"], ["uppercase 0X7F000001/meet", "0X7F000001/meet"], ["text around it", "join the meeting here: 0x7f000001/meet now"]]) {
  const r = L(input); check("K2-H2 link: " + label + " -> STOP 95", r.verdict === "STOP" && r.score === 95, r.verdict + " " + r.score + " " + r.flags.join(" / "));
}
check("K2-H2 bridge: 0x7f000001/bridge -> STOP", B("0x7f000001/bridge").verdict === "STOP", B("0x7f000001/bridge").verdict);
for (const t of ["see you tomorrow at 5", "meeting at 1830", "room 1234", "zoom", "hello world"]) check("K2-H2 link: plain text not treated as IP: " + t, !/Disguised IP|Raw IP/.test(L(t).flags.join(" ")), L(t).flags.join(" / "));
check("K2-H2 template: built-in disguised-IP example button present", /data-example="in-link\|0x7f000001\/meet"/.test(html));

// [HIGH 3] multicall layouts
const mcDeadline = "0x5ae401dc" + w101(1900000000) + w101(64) + bytesArr1(APPROVE_MAX);
const mcHash = "0x1f0464d1" + "ab".repeat(32) + w101(64) + bytesArr1(APPROVE_MAX);
const execAddr = "0x1cff79cd" + "0".repeat(24) + "11".repeat(20) + w101(64) + w101(APPROVE_MAX.length / 2) + padBytes(APPROVE_MAX);
const agg3v = "0x174dea71" + w101(32) + w101(1) + w101(32) + "0".repeat(24) + "11".repeat(20) + w101(0) + w101(0) + w101(128) + w101(APPROVE_MAX.length / 2) + padBytes(APPROVE_MAX);
const mcPlain = "0xac9650d8" + w101(32) + bytesArr1(APPROVE_MAX);
const transferInner = "a9059cbb" + "0".repeat(24) + "dead".repeat(10) + w101(5);
const mcDeadlineSafe = "0x5ae401dc" + w101(1900000000) + w101(64) + bytesArr1(transferInner);
// nested: multicall(deadline) containing multicall(bytes[]) containing unlimited approve
const nestedInner = "ac9650d8" + w101(32) + bytesArr1(APPROVE_MAX);
const mcNested = "0x5ae401dc" + w101(1900000000) + w101(64) + bytesArr1(nestedInner);
// two inner calls: transfer + unlimited approve
const twoArr = w101(2) + w101(64) + w101(64 + 128) + w101(transferInner.length / 2) + padBytes(transferInner) + w101(APPROVE_MAX.length / 2) + padBytes(APPROVE_MAX);
const mcDeadlineTwo = "0x5ae401dc" + w101(1900000000) + w101(64) + twoArr;
for (const [label, input] of [["SwapRouter02 multicall(uint256,bytes[]) 0x5ae401dc wrapping unlimited approve", mcDeadline],
  ["multicall(bytes32,bytes[]) 0x1f0464d1 wrapping unlimited approve", mcHash], ["execute(address,bytes) 0x1cff79cd wrapping unlimited approve", execAddr],
  ["aggregate3Value 0x174dea71 wrapping unlimited approve", agg3v], ["multicall(bytes[]) 0xac9650d8 wrapping unlimited approve (regression)", mcPlain],
  ["nested multicall(deadline) > multicall > unlimited approve", mcNested], ["multicall(deadline) with transfer + unlimited approve", mcDeadlineTwo]]) {
  const r = C(input); check("K2-H3 calldata: " + label + " -> STOP", r.verdict === "STOP" && r.calls.some(c => c.name === "approve") && /inside bundle/.test(r.flags.join(" ")), r.verdict + " " + r.score + " " + JSON.stringify(r.calls) + " " + r.flags.join(" / "));
}
check("K2-H3 calldata: multicall(deadline) with plain transfer decodes inner transfer (not 'no known inner calls')", C(mcDeadlineSafe).calls.some(c => c.name === "transfer") && C(mcDeadlineSafe).verdict !== "STOP", JSON.stringify(C(mcDeadlineSafe).calls));
check("K2-H3 calldata: malformed 0x5ae401dc does not throw", (() => { try { C("0x5ae401dc" + "f".repeat(128)); C("0x5ae401dc"); return true; } catch (e) { return false; } })());

// [MEDIUM 4] oversized Tab 5 input with canonical address
const bigCanon = B("x".repeat(4100) + " 0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48");
check("K2-M4 bridge: oversized input + canonical USDC -> CAUTION, score >= 25", bigCanon.verdict === "CAUTION" && bigCanon.score >= 25, bigCanon.verdict + " " + bigCanon.score);
const bigCanon2 = B("0xEPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v " + "y".repeat(4500));
check("K2-M4 bridge: canonical at start of oversized input never LOOKS OFFICIAL", bigCanon2.verdict !== "LOOKS OFFICIAL" && bigCanon2.score >= 25, bigCanon2.verdict);
check("K2-M4 bridge: normal canonical USDC still LOOKS OFFICIAL", B("0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48").verdict === "LOOKS OFFICIAL");

// [MEDIUM 5] typed-data hex MAX_UINT256 and RPC array payloads
const permitHex = { types: { Permit: [] }, primaryType: "Permit", domain: { name: "USDC", chainId: 1, verifyingContract: "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48" },
  message: { owner: "0x" + "1".repeat(40), spender: "0xdead00000000000000000000000000000000beef", value: "0x" + "f".repeat(64), nonce: 0, deadline: 1800000000 } };
const permitHexStr = JSON.stringify(permitHex, null, 2);
const rHex = A(permitHexStr);
check("K2-M5 airdrop: EIP-712 Permit with hex MAX_UINT256 is NOT SECRET_STOP", rHex.verdict !== "SECRET_STOP", rHex.verdict);
check("K2-M5 airdrop: EIP-712 Permit with hex MAX_UINT256 -> STOP (unlimited)", rHex.verdict === "STOP" && /UNLIMITED/.test(rHex.flags.join(" ")), rHex.verdict + " " + rHex.flags.join(" / "));
check("K2-M5 guard: typed-data mode does not flag hex max amount", H.detectSecret(permitHexStr, { allowTypedDataHashes: true }) === false);
const p2hex = JSON.stringify({ primaryType: "PermitSingle", domain: { name: "Permit2", verifyingContract: "0x000000000022D473030F116dDEE9F6B43aC78BA3" }, message: { details: { token: "0x" + "1".repeat(40), amount: "0x" + "f".repeat(64), expiration: "0", nonce: "0" }, spender: "0x" + "d".repeat(40) } });
check("K2-M5 airdrop: Permit2 hex max amount decoded -> STOP", A(p2hex).verdict === "STOP", A(p2hex).verdict);
const rpcArrStr = JSON.stringify(["0x" + "1".repeat(40), JSON.stringify(permitHex)]);
const rpcArrObj = JSON.stringify(["0x" + "1".repeat(40), permitHex]);
const rpcObj = JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_signTypedData_v4", params: ["0x" + "1".repeat(40), JSON.stringify(permitHex)] });
const rpcArrDecimal = JSON.stringify(["0x" + "1".repeat(40), JSON.stringify(Object.assign({}, permitHex, { message: Object.assign({}, permitHex.message, { value: ((1n << 256n) - 1n).toString() }) }))]);
for (const [label, input] of [["RPC array [addr, stringified typed data]", rpcArrStr], ["RPC array [addr, typed data object]", rpcArrObj], ["RPC request object eth_signTypedData_v4", rpcObj], ["RPC array with decimal unlimited", rpcArrDecimal],
  ["text before RPC array", "Please sign: " + rpcArrDecimal]]) {
  const r = A(input); check("K2-M5 airdrop: " + label + " parses -> STOP", r.verdict === "STOP" && r.mode === "eip712", r.verdict + " " + r.mode + " " + r.flags.join(" / "));
}
const safeLogin = JSON.stringify(["0x" + "1".repeat(40), JSON.stringify({ primaryType: "Login", domain: { name: "Example", verifyingContract: "0x" + "2".repeat(40) }, message: { nonce: "abc" } })]);
check("K2-M5 airdrop: RPC array login message is not STOP", A(safeLogin).verdict !== "STOP" && A(safeLogin).mode === "eip712", A(safeLogin).verdict);
const keyInTyped = JSON.stringify(Object.assign({}, permitHex, { message: Object.assign({}, permitHex.message, { value: "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318" }) }));
check("K2-M5 guard: real 64-hex key inside typed-data 'value' field still SECRET_STOP", A(keyInTyped).verdict === "SECRET_STOP");
check("K2-M5 guard: real 64-hex key elsewhere in typed data still SECRET_STOP", A(permitHexStr + "\n0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318").verdict === "SECRET_STOP");
check("K2-M5 guard: seed phrase inside RPC array still SECRET_STOP", A(JSON.stringify(["abandon ability able about above absent absorb abstract absurd abuse access accident", JSON.stringify(permitHex)])).verdict === "SECRET_STOP");

// [MEDIUM 6] Etherscan decoded calldata + Solscan /tx/ URLs
const esFmt = "Function: approve(address spender, uint256 amount)\n\nMethodID: 0x095ea7b3\n[0]:  " + "0".repeat(24) + "dead".repeat(10) + "\n[1]:  " + "f".repeat(64);
const esFmt2 = "[0]:\t" + "0".repeat(64) + "\n[1]:\t" + "0".repeat(24) + "a0b86991c6218b36c1d19d4a2e9eb0ce3606eb48";
check("K2-M6 guard: Etherscan decoded calldata not SECRET_STOP", H.detectSecret(esFmt) === false && C(esFmt).verdict !== "SECRET_STOP");
check("K2-M6 calldata: Etherscan decoded unlimited approve decodes -> STOP", C(esFmt).verdict === "STOP" && /UNLIMITED/.test(C(esFmt).flags.join(" ")), C(esFmt).verdict + " " + C(esFmt).flags.join(" / "));
check("K2-M6 guard: Etherscan zero word + padded address word not SECRET_STOP", H.detectSecret(esFmt2) === false);
const b58enc = (bytes) => { const AL = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"; let n = 0n; for (const b of bytes) n = n * 256n + BigInt(b); let o = ""; while (n > 0n) { o = AL[Number(n % 58n)] + o; n /= 58n; } for (const b of bytes) { if (b === 0) o = "1" + o; else break; } return o; };
const solSig = b58enc(Array.from({ length: 64 }, (_, i) => (i * 37 + 11) % 256));
check("K2-M6 test fixture: signature is 64 bytes base58", solSig.length >= 86 && solSig.length <= 88, String(solSig.length));
for (const u of ["https://solscan.io/tx/", "https://explorer.solana.com/tx/", "https://solana.fm/tx/"]) {
  check("K2-M6 link: " + u + "<sig> not SECRET_STOP", L(u + solSig).verdict !== "SECRET_STOP" && H.detectSecret(u + solSig) === false, L(u + solSig).verdict);
}
check("K2-M6 guard: bare Solana 64-byte base58 secret still detected", H.detectSecret(solSig) === true);
check("K2-M6 guard: lookalike explorer host evilsolscan.io/tx/ still detected", H.detectSecret("https://evilsolscan.io/tx/" + solSig) === true);
check("K2-M6 guard: lookalike explorer host solscan.io.evil.com/tx/ still detected", H.detectSecret("https://solscan.io.evil.com/tx/" + solSig) === true);
check("K2-M6 guard: secret + solscan URL together still detected", H.detectSecret("https://solscan.io/tx/" + solSig + " key: " + solSig) === true);
check("K2-M6 link: etherscan /tx/ hash not SECRET_STOP", L("https://etherscan.io/tx/0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318").verdict !== "SECRET_STOP");
for (const k of ["4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318", "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318", "a".repeat(64),
  "[0]:  4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318", "\n" + "0".repeat(24) + "4c0883a69102937d6231471b5dbb6204fe512961" + "\n", "f".repeat(64) .slice(0, 60) + "fffe"]) {
  check("K2-M6 guard: real key still detected: " + k.slice(0, 14), all5(k).every(r => r.verdict === "SECRET_STOP"), all5(k).map(r => r.verdict).join(","));
}
check("K2-M6 guard: WIF still detected", H.detectSecret("5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ") === true);

// [LOW 7] dead code removed
const srcAll = ["src/core.js", "src/data.js"].map(f => fs.readFileSync(path.join(dir, f), "utf8")).join("\n");
for (const dead of ["KNOWN_BRIDGED", "isPrivateIp", "google.com/sites", '"b88d4fde "', "tprv|xprv", "A.length - 0", "some(b => false)", "const RE_HEX64 ="]) check("K2-L7 cleanup: removed " + dead, !srcAll.includes(dead));

// ---------- 11. v1.0.2 optional polish for Kepler #2 notes on v1.0.1 ----------
{
  const B = (x) => H.checkBridgeAndToken(x);
  for (const u of ["blob:https://portalbridge.com/3f2a1b4c-1111-2222-3333-444455556666", "BLOB:https://portalbridge.com/abc", "blob: https://across.to/x"]) {
    const r = B(u); check("v1.0.2 (a) Tab 5 blob: scheme -> STOP: " + u, r.verdict === "STOP" && r.score >= 90, r.verdict + " " + r.score);
  }
  check("v1.0.2 (a) Tab 5 plain official bridge still LOOKS OFFICIAL", B("https://portalbridge.com").verdict === "LOOKS OFFICIAL");
  for (const x of ["6045551234", "4294967296", "call 6045551234 now", "99999999999", "order 42949672960"]) {
    const r = L(x); check("v1.0.2 (b) Tab 1 bare number above uint32 is not a disguised IP: " + x, !(r.flags || []).some(f => /Disguised IP/.test(f)) && r.verdict !== "STOP", r.verdict + " " + r.score + " " + (r.flags || []).join(" / "));
  }
  for (const x of ["2130706433", "4294967295", "https://2130706433", "2130706433/login", "3232235777"]) {
    const r = L(x); check("v1.0.2 (b) Tab 1 decimal IP within uint32 still STOP: " + x, r.verdict === "STOP" && r.score >= 95, r.verdict + " " + r.score);
  }
  const permitEmpty = JSON.stringify({ types: { EIP712Domain: [], Permit: [{ name: "owner", type: "address" }, { name: "spender", type: "address" }, { name: "value", type: "uint256" }, { name: "nonce", type: "uint256" }, { name: "deadline", type: "uint256" }] },
    primaryType: "Permit", domain: { name: "USD Coin", version: "2", chainId: 1, verifyingContract: "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48" },
    message: { owner: "0x" + "1".repeat(40), spender: "0x" + "d".repeat(40), value: "1000000", nonce: 0, deadline: 1798761600 } });
  for (const v of [permitEmpty, JSON.stringify(JSON.parse(permitEmpty), null, 2)]) {
    const r = A(v); check("v1.0.2 (c) Tab 2 standard EIP-712 Permit with empty EIP712Domain types is not SECRET_STOP", r.verdict !== "SECRET_STOP" && r.verdict === "STOP", r.verdict);
  }
  const seed12 = "abandon ability able about above absent absorb abstract absurd abuse access accident";
  check("v1.0.2 (c) real 12-word seed still detected", H.detectSecret(seed12) === true);
  check("v1.0.2 (c) real 24-word seed still detected", H.detectSecret(seed12 + " " + seed12) === true);
  check("v1.0.2 (c) seed inside a sentence still detected", H.detectSecret("please verify wallet with " + seed12 + " now") === true);
  check("v1.0.2 (c) seed inside typed-data JSON still SECRET_STOP", A(permitEmpty.replace('"nonce":0', '"nonce":0, "note":"' + seed12 + '"')).verdict === "SECRET_STOP");
  const k = "4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318";
  for (const u of ["https://etherscan.io/tx/0x", "https://optimistic.etherscan.io/tx/0x", "https://basescan.org/tx/0x", "arbiscan.io/tx/0x", "https://polygonscan.com/tx/0x", "https://bscscan.com/tx/0x"])
    check("v1.0.2 (d) known EVM explorer /tx/ hash not secret: " + u, H.detectSecret(u + k) === false);
  for (const u of ["https://etherscan-evil.com/tx/", "etherscan-evil.com/tx/0x", "https://etherscan.io.evil.com/tx/0x", "https://evil.com/etherscan.io/tx/0x", "https://notetherscan.io/tx/0x", "tx/0x"])
    check("v1.0.2 (d) lookalike/unknown /tx/ host with 64-hex is SECRET_STOP: " + u, H.detectSecret(u + k) === true);
  check("v1.0.2 (d) Tab 1 lookalike etherscan /tx/ key -> SECRET_STOP", L("https://etherscan-evil.com/tx/0x" + k).verdict === "SECRET_STOP");
}

// ---------- 12. v1.0.3 [B2-1] zero-padded bare numeric IPs (Kepler #2 12:36 PM PT correction) ----------
{
  for (const x of ["0002130706433", "02130706433", "017700000001", "0002130706433/meet", "go to 02130706433 now",
                   "017700000000", "0000000000000002130706433", "06045551234", "000000000037777777777",
                   "http://0002130706433", "https://017700000001/meet"]) {
    for (const [tab, fn] of [["Tab 1", L], ["Tab 2", A]]) {
      const r = fn(x);
      check("v1.0.3 [B2-1] " + tab + " zero-padded numeric IP -> STOP 95: " + x, r.verdict === "STOP" && r.score >= 95, r.verdict + " " + r.score + " " + (r.flags || []).join(" / "));
    }
  }
  // bare numbers a browser does NOT resolve as an IP stay unflagged (no false STOP)
  for (const x of ["0004294967296", "040000000000", "000000000040000000000", "012345678901", "6045551234", "4294967296", "call 6045551234 now", "99999999999"]) {
    const r = L(x);
    check("v1.0.3 [B2-1] Tab 1 bare number that is not a resolvable IP is not STOP: " + x, r.verdict !== "STOP" && !(r.flags || []).some(f => /Disguised IP/.test(f)), r.verdict + " " + r.score + " " + (r.flags || []).join(" / "));
  }
  // plain decimal IPs within uint32 still STOP (v1.0.2 behaviour kept)
  for (const x of ["2130706433", "4294967295", "2130706433/login", "0x7f000001"]) {
    const r = L(x);
    check("v1.0.3 [B2-1] Tab 1 plain decimal/hex IP still STOP 95: " + x, r.verdict === "STOP" && r.score >= 95, r.verdict + " " + r.score);
  }
  // normal domains are unaffected
  for (const x of ["zoom.us", "jup.ag/swap", "https://portalbridge.com", "meet.google.com/abc-defg-hij", "across.to"]) {
    const r = L(x);
    check("v1.0.3 [B2-1] Tab 1 normal domain unaffected (not STOP): " + x, r.verdict !== "STOP" && !(r.flags || []).some(f => /Disguised IP/.test(f)), r.verdict + " " + r.score);
  }
  for (const x of ["meeting tomorrow", "order 42", "call me at 5"]) {
    const r = L(x);
    check("v1.0.3 [B2-1] Tab 1 plain text without a link is not STOP: " + x, r.verdict !== "STOP", r.verdict + " " + r.score);
  }
}

const total = pass + fail;
console.log(`test_web_safety_hub.mjs: ${pass}/${total} passed — FAILS: ${fail}`);
process.exit(fail ? 1 : 0);
