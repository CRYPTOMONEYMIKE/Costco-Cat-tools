// v1.1.0 adversarial suite: meeting-brand protection, Paste to Check (secret guard, links, addresses,
// EVM calldata, Solana transactions), zero v1.0.3 regressions, zero new permissions, offline only.
// Usage: node tests/adversarial_v110.mjs <extracted package dir>
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const dir = path.resolve(process.argv[2] || ".");
const C = await import(pathToFileURL(path.join(dir, "lib/checker.js")).href);
const P = await import(pathToFileURL(path.join(dir, "lib/paste_checker.js")).href);
const db = {
  phishing: C.makeIndex(fs.readFileSync(path.join(dir, "data/phishing_hashes.bin"))),
  paths: C.makeIndex(fs.readFileSync(path.join(dir, "data/path_hashes.bin"))),
  rules: JSON.parse(fs.readFileSync(path.join(dir, "data/rules.json"))),
};
let pass = 0, fail = 0;
const fails = [];
const ok = (name, cond, detail = "") => { if (cond) pass++; else { fail++; fails.push(name + (detail ? "  [" + detail + "]" : "")); } };
const verdict = async (s) => (await C.checkTarget(s, db)).verdict;

// ---- manifest / permissions
const manifest = JSON.parse(fs.readFileSync(path.join(dir, "manifest.json"), "utf8"));
ok("manifest version 1.1.0", manifest.version === "1.1.0", manifest.version);
ok("permissions exactly tabs + activeTab", JSON.stringify([...manifest.permissions].sort()) === JSON.stringify(["activeTab", "tabs"]), JSON.stringify(manifest.permissions));
for (const k of ["host_permissions", "optional_permissions", "optional_host_permissions", "content_scripts", "web_accessible_resources"]) ok("manifest has no " + k, manifest[k] === undefined);
ok("manifest text has no <all_urls> / scripting", !JSON.stringify(manifest).includes("<all_urls>") && !JSON.stringify(manifest).includes("scripting"));
ok("no content/ directory shipped", !fs.existsSync(path.join(dir, "content")));

// ---- offline: paste engine + popup never touch the network
for (const f of ["lib/paste_checker.js", "lib/bip39_words.js", "popup/popup.js", "lib/checker.js"]) {
  const src = fs.readFileSync(path.join(dir, f), "utf8");
  ok(f + ": no XMLHttpRequest/WebSocket/sendBeacon/storage", !/XMLHttpRequest|WebSocket|sendBeacon|chrome\.storage|localStorage/.test(src));
  const fetches = [...src.matchAll(/fetch\w*\s*\(\s*([^,)]+)/g)].map((m) => m[1]);
  ok(f + ": no remote fetch", fetches.every((a) => !/["'`]https?:/i.test(a)), fetches.join(" "));
}
ok("paste_checker.js does not call fetch at all", !/\bfetch\s*\(/.test(fs.readFileSync(path.join(dir, "lib/paste_checker.js"), "utf8")));
ok("popup has Paste to Check box", /id="paste-input"/.test(fs.readFileSync(path.join(dir, "popup/popup.html"), "utf8")));

// ---- meeting brands: fakes WARN/SCAM, officials SAFE
const meetingFakes = ["zoom-meeting-update.com", "zoomus-meeting.live", "teams-meet-update.com", "calendly-call.io",
  "https://zoom-meeting-update.com/join", "zoom-update.xyz", "z00m.us", "zoom-us-download.com", "zoomus-meeting-update.top",
  "teams-update-download.com", "msteams-invite.xyz", "microsoftteams-meeting.live", "googlemeet-update.com", "google-meet-invite.xyz",
  "gmeet-join.live", "meet-invite.com", "calendly-meeting.xyz", "caIendly.com".replace("I", "l") === "calendly.com" ? "calendly-verify.com" : "calendly-verify.com",
  "webex-meeting-update.xyz", "riverside-podcast-invite.com", "loom-invite.com", "loom-video-share.xyz", "docsend-verify.com",
  "linkedln.com", "linkedin-verify-login.com", "zoom.us.secure-login.com", "zoom-meeting-update.com/ZoomSetup.exe",
  "zoom-update.web.app", "teams-meeting-update.pages.dev"];
for (const s of meetingFakes) { const v = await verdict(s); ok("meeting fake flagged " + s, v === "WARN" || v === "SCAM", v); }
ok("installer link on fake zoom is SCAM", (await verdict("zoom-meeting-update.com/ZoomSetup.exe")) === "SCAM");
const punyZoom = new URL("http://z\u043eom-update.com").hostname;
ok("cyrillic zoom homoglyph flagged", ["WARN", "SCAM"].includes(await verdict(punyZoom)), punyZoom + " " + (await verdict(punyZoom)));
for (const s of ["zoom.us", "https://zoom.us/j/123456", "zoom.com", "zoomgov.com", "teams.microsoft.com", "teams.live.com", "meet.google.com",
  "calendly.com", "webex.com", "riverside.fm", "loom.com", "docsend.com", "linkedin.com"]) {
  const v = await verdict(s); ok("official meeting site SAFE " + s, v === "SAFE", v);
}
for (const s of ["teamsnap.com", "riverside.com", "heirloom.com", "zoominfo.com", "loom.co", "bloom.com", "teamster.org", "meetings.com", "teams.com",
  "riversidetheatre.com", "jitsi.org", "whereby.com", "microsoft.com", "zookeeper.com"]) {
  const v = await verdict(s); ok("benign/unrelated not flagged " + s, v === "NOT_LISTED" || v === "SAFE", v);
}

// ---- zero v1.0.3 regressions on the v1.0.3 adversarial lists
const flagged = ["pumps.fan", "pumpp.fun", "pump-fun.io", "pumpfun-claim.com", "hyper1iquid.xyz", "phant0m.app", "metamask-verify.com",
  "phantom-wallet-verify.com", "pump.fan", "puump.fun", "pumpfun.com", "pumpdotfun.com", "hyperliquid-airdrop.xyz", "phantom-login.com",
  "ledger-live-restore.com", "coinbase-login.com", "costcocat-airdrop.com", "binance-verify.com", "opensea-claim.io", "metmask.com", "metacask.com",
  "opensea.ru", "pumps.vercel.app", "pumpp.github.io", "phantom-wallet.netlify.app"];
for (const s of flagged) { const v = await verdict(s); ok("v1.0.3 flagged still flagged " + s, v === "WARN" || v === "SCAM", v); }
for (const s of ["pump.fun", "app.hyperliquid.xyz", "hyperliquid.xyz", "phantom.app", "jup.ag", "costcocat.com", "metamask.io", "solflare.com", "ledger.com", "google.com"]) {
  const v = await verdict(s); ok("v1.0.3 SAFE still SAFE " + s, v === "SAFE", v);
}
for (const s of ["pumpkin.com", "waterpump.org", "phantomjs.org", "jupiter.com", "example.com", "tenor.com"]) {
  const v = await verdict(s); ok("v1.0.3 benign still NOT_LISTED " + s, v === "NOT_LISTED", v);
}
for (const s of ["script.google.com", "sites.google.com", "docs.google.com", "t.me", "discord.gg", "http://localhost:3000", "http://127.0.0.1:8545"]) {
  const v = await verdict(s); ok("v1.0.3 shared/local still NOT_LISTED " + s, v === "NOT_LISTED", v);
}
ok("known scam still SCAM", (await verdict("https://0-chain.com/")) === "SCAM");

// ---- paste: secret guard FIRST, zero echo
const STOP = "STOP — never paste a seed phrase or private key anywhere!";
const seed12 = "abandon ability able about above absent absorb abstract absurd abuse access accident";
const seed24 = seed12 + " " + seed12;
const hexKey = "4f3edf983ac636a65a842ce7c78d9aa706d3b113bce9c46f30d7d21715b23b1d";
const jsonKey = "[174,47,154,16,202,193,206,113,199,190,53,133,169,175,31,56,222,53,138,189,224,216,117,173,10,149,53,45,73,251,237,246,15,185,186,82,177,240,148,69,241,227,167,80,141,89,240,121,121,35,172,247,68,251,226,218,48,63,176,109,168,89,238,135]";
const secrets = {
  "seed 12": seed12,
  "seed 24": seed24,
  "seed numbered": seed12.split(" ").map((w, i) => (i + 1) + ". " + w).join("\n"),
  "seed uppercase": seed12.toUpperCase(),
  "seed inside invite": "Join the meeting https://zoom-meeting-update.com and confirm your wallet: " + seed12,
  "hex private key": hexKey,
  "0x hex private key": "0x" + hexKey,
  "json keypair": jsonKey,
  "keypair json file": "{" + JSON.stringify("keypair") + ":" + jsonKey + "}",
};
for (const [name, s] of Object.entries(secrets)) {
  const r = await P.pasteCheck(s, db);
  const dump = JSON.stringify(r);
  ok("secret STOP " + name, r.level === "STOP" && r.title === STOP, r.level + " " + r.title);
  const words = s.toLowerCase().match(/[a-z]{4,}/g) || [];
  const leaked = dump.toLowerCase().includes(hexKey) || dump.includes("174,47,154") || dump.includes("174, 47")
    || (name.startsWith("seed") && dump.toLowerCase().includes("abandon ability"));
  ok("secret not echoed " + name, !leaked);
  void words;
}
// base58 64-byte Solana secret key
const b58key = P.base58Encode(Uint8Array.from({ length: 64 }, (_, i) => (i * 37 + 11) & 0xff));
const rb = await P.pasteCheck(b58key, db);
ok("base58 64-byte private key STOP", rb.level === "STOP" && !JSON.stringify(rb).includes(b58key), rb.level);
// secrets are checked before calldata/links even when mixed
const mixed = await P.pasteCheck("0x095ea7b3 " + hexKey, db);
ok("secret guard runs before calldata check", mixed.level === "STOP", mixed.level);

// ---- paste: EVM calldata
const pad = (h) => h.padStart(64, "0");
const SP = pad("1234567890123456789012345678901234567890");
const cd = {
  unlimitedApprove: "0x095ea7b3" + SP + "f".repeat(64),
  smallApprove: "0x095ea7b3" + SP + pad("64"),
  setAllTrue: "0xa22cb465" + SP + pad("1"),
  setAllFalse: "0xa22cb465" + SP + pad("0"),
  permit: "0xd505accf" + SP + SP + "f".repeat(64) + pad("ffffffff") + pad("1b") + "a".repeat(64) + "b".repeat(64),
  transferFrom: "0x23b872dd" + SP + SP + pad("64"),
  increase: "0x39509351" + SP + "f".repeat(64),
};
let r = await P.pasteCheck(cd.unlimitedApprove, db);
ok("unlimited approve calldata SCAM", r.kind === "evm-calldata" && r.level === "SCAM" && /UNLIMITED/.test(r.details.join(" ")), r.level);
r = await P.pasteCheck(cd.smallApprove, db);
ok("limited approve calldata WARN (not unlimited)", r.kind === "evm-calldata" && r.level === "WARN", r.level);
r = await P.pasteCheck(cd.setAllTrue, db);
ok("setApprovalForAll(true) SCAM", r.kind === "evm-calldata" && r.level === "SCAM" && /setApprovalForAll/.test(r.details.join(" ")), r.level);
r = await P.pasteCheck(cd.setAllFalse, db);
ok("setApprovalForAll(false) revoke not SCAM", r.kind === "evm-calldata" && r.level !== "SCAM", r.level);
r = await P.pasteCheck(cd.permit, db);
ok("permit calldata SCAM", r.kind === "evm-calldata" && r.level === "SCAM" && /permit/.test(r.details.join(" ")), r.level);
r = await P.pasteCheck(cd.transferFrom, db);
ok("transferFrom calldata decoded WARN", r.kind === "evm-calldata" && r.level === "WARN" && /transferFrom/.test(r.details.join(" ")), r.level);
r = await P.pasteCheck(cd.increase, db);
ok("increaseAllowance unlimited SCAM", r.kind === "evm-calldata" && r.level === "SCAM", r.level);
// multicall wrapping an unlimited approve
function multicall(innerHex) {
  const inner = innerHex.replace(/^0x/, "");
  const len = (inner.length / 2).toString(16).padStart(64, "0");
  const padded = inner + "0".repeat((64 - (inner.length % 64)) % 64);
  const elem = len + padded;
  const arr = pad("1") + pad("20") + elem; // length, offset of element 0 = 0x20, element
  return "0xac9650d8" + pad("20") + arr;
}
r = await P.pasteCheck(multicall(cd.unlimitedApprove), db);
ok("multicall hiding unlimited approve SCAM", r.kind === "evm-calldata" && r.level === "SCAM" && /multicall/.test(r.details.join(" ")), r.level + " " + r.details.join(" | ").slice(0, 200));
r = await P.pasteCheck("0xdeadbeef" + pad("1"), db);
ok("unknown selector WARN", r.kind === "evm-calldata" && r.level === "WARN", r.level);

// ---- paste: Solana raw transactions
function sv(n) { return [n]; }
const key = (b) => new Uint8Array(32).fill(b);
function tx(keys, ixs) {
  const out = [1, ...new Array(64).fill(0), 1, 0, 1, keys.length, ...keys.flatMap((k) => [...k]), ...new Array(32).fill(3), ixs.length];
  for (const ix of ixs) out.push(ix.p, ix.accs.length, ...ix.accs, ix.data.length, ...ix.data);
  return new Uint8Array(out);
}
const TOKEN = P.base58Decode("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA");
const BPF = P.base58Decode("BPFLoaderUpgradeab1e11111111111111111111111");
const solTxs = {
  setAuthority: tx([key(7), key(9), TOKEN], [{ p: 2, accs: [0, 1], data: [6, 2, 1, ...key(9)] }]),
  approve: tx([key(7), key(9), TOKEN], [{ p: 2, accs: [0, 1, 0], data: [4, ...new Array(8).fill(255)] }]),
  assign: tx([key(7), key(9), key(0)], [{ p: 2, accs: [0], data: [1, 0, 0, 0, ...key(9)] }]),
  bpf: tx([key(7), BPF], [{ p: 1, accs: [0], data: [2, 0, 0, 0] }]),
};
for (const [name, t] of Object.entries(solTxs)) {
  for (const [enc, s] of [["base64", Buffer.from(t).toString("base64")], ["base58", P.base58Encode(t)]]) {
    const rr = await P.pasteCheck(s, db);
    ok("solana " + name + " (" + enc + ") SCAM", rr.kind === "solana-tx" && rr.level === "SCAM", rr.kind + " " + rr.level);
  }
}
const transfer = tx([key(7), key(9), key(0)], [{ p: 2, accs: [0, 1], data: [2, 0, 0, 0, 0, 202, 154, 59, 0, 0, 0, 0] }]);
r = await P.pasteCheck(Buffer.from(transfer).toString("base64"), db);
ok("solana SOL transfer decoded WARN", r.kind === "solana-tx" && r.level === "WARN" && /1 SOL/.test(r.details.join(" ")), r.kind + " " + r.level);

// ---- paste: addresses
r = await P.pasteCheck("EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH", db);
ok("solana address recognized", r.kind === "address" && r.level === "INFO", r.kind + " " + r.level);
r = await P.pasteCheck("1nc1nerator11111111111111111111111111111111", db);
ok("solana burn address WARN", r.kind === "address" && r.level === "WARN" && /burn/i.test(r.details.join(" ")), r.level);
r = await P.pasteCheck("0x000000000000000000000000000000000000dEaD", db);
ok("EVM dead burn address WARN", r.kind === "address" && r.level === "WARN", r.kind + " " + r.level);
r = await P.pasteCheck("0xAbCd12345678901234567890123456789012Ef01 vs 0xAbCd99999999999999999999999999999999Ef01", db);
ok("EVM address poisoning vs SCAM", r.kind === "address" && r.level === "SCAM" && /poison/i.test(r.plain), r.kind + " " + r.level);
const s1 = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH";
const s2 = "EYwSS81oY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH";
r = await P.pasteCheck(s1 + " vs " + s2, db);
ok("solana address poisoning vs SCAM", r.kind === "address" && r.level === "SCAM", r.kind + " " + r.level + " " + s2);
r = await P.pasteCheck("0xAbCd12345678901234567890123456789012Ef01 vs 0x9999d12345678901234567890123456789011111", db);
ok("different EVM addresses not called poisoning", r.kind === "address" && r.level !== "SCAM", r.kind + " " + r.level);
for (const s of ["http://0x7f000001/", "0x7f000001", "127.1", "http://2130706433/", "http://0177.0.0.1/"]) {
  const rr = await P.pasteCheck(s, db);
  ok("disguised IPv4 flagged " + s, rr.kind === "links" && rr.level === "WARN" && /Disguised/.test(JSON.stringify(rr.items)), rr.kind + " " + rr.level);
}

// ---- paste: links / meeting invites
for (const s of ["https://zoom-meeting-update.com/", "zoomus-meeting.live", "Join here: hxxps://teams-meet-update[.]com/j/55", "calendly-call.io/invite"]) {
  const rr = await P.pasteCheck(s, db);
  ok("paste fake meeting link WARN/SCAM " + s, rr.kind === "links" && (rr.level === "WARN" || rr.level === "SCAM"), rr.kind + " " + rr.level);
  ok("paste output defanged " + s, rr.items.length > 0 && rr.items.every((i) => !/https?:\/\//.test(i.link) && i.link.includes("[.]")), JSON.stringify(rr.items.map((i) => i.link)));
}
for (const s of ["https://zoom.us/j/123", "https://teams.microsoft.com/l/meetup-join/x", "https://meet.google.com/abc-defg-hij", "https://calendly.com/someone"]) {
  const rr = await P.pasteCheck(s, db);
  ok("paste official meeting link SAFE " + s, rr.kind === "links" && rr.level === "SAFE", rr.kind + " " + rr.level);
}
r = await P.pasteCheck("https://zoom-meeting-update.com/ZoomInstaller.exe", db);
ok("paste installer link on fake zoom SCAM", r.level === "SCAM", r.level);
r = await P.pasteCheck("Your audio driver failed. Press Win + R, then Ctrl+V and Enter to fix it.", db);
ok("ClickFix message SCAM", r.level === "SCAM" && /Windows \+ R/.test(r.details.join(" ")), r.level);
r = await P.pasteCheck("https://zoom.us@zoom-meeting-update.com/j/1", db);
ok("userinfo @ trick SCAM", r.level === "SCAM", r.level);
r = await P.pasteCheck("https://costcocat.com", db);
ok("paste costcocat.com SAFE", r.level === "SAFE", r.level);
r = await P.pasteCheck("https://pumps.fan/claim", db);
ok("paste v1.0.3 lookalike still WARN", r.level === "WARN", r.level);

for (const f of fails) console.log("FAIL " + f);
console.log("ADVERSARIAL v1.1.0 " + path.basename(dir) + ": " + pass + "/" + (pass + fail) + " passed");
process.exit(fail ? 1 : 0);
