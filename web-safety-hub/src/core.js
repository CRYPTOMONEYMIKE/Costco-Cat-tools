// Costco Cat Web Safety Hub — core analysis engine (pure JS, zero network, zero storage).
"use strict";

const HUB_VERSION = "1.0.3";
const MAX_INPUT_CHARS = 4000;
const MAX_UINT256 = (1n << 256n) - 1n;
const MAX_UINT160 = (1n << 160n) - 1n;
const UINT256_WARN = 1n << 200n;
const UINT160_WARN = 1n << 140n;
const B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";

const SECRET_STOP_PLAIN = "STOP! That looks like a secret (a seed phrase or private key). It was erased right away. " +
  "Never paste your seed phrase or private key into ANY website, chat, or tool, including this one. " +
  "If you already typed it somewhere else, move your funds to a brand-new wallet.";

function secretStop() {
  return { verdict: "SECRET_STOP", score: 100, plain: SECRET_STOP_PLAIN, flags: ["Secret detected and erased. Nothing was saved, shown, or sent."],
    tech: "Global zero-echo Secret-Paste Stop! guard triggered. The input was discarded before analysis.", secret: true };
}

// ---------- Secret detection (runs on the FULL input before any slicing) ----------
const RE_SOL_KEYPAIR = /\[\s*(?:\d{1,3}\s*,\s*){60,63}\d{1,3}\s*\]/;
const RE_WIF = /(^|[^1-9A-HJ-NP-Za-km-z])[5KL][1-9A-HJ-NP-Za-km-z]{50,51}(?![1-9A-HJ-NP-Za-km-z])/;
const RE_XPRV = /\b(?:xprv|yprv|zprv|tprv)[1-9A-HJ-NP-Za-km-z]{100,112}\b/;
const RE_SAFE_HASH_FIELD = /"(?:salt|hash|merkleRoot|root|digest|zoneHash|conduitKey|domainSeparator|offerHash|orderHash|txHash|r|s)"\s*:\s*"(?:0x)?[0-9a-fA-F]{64}"/gi;
const RE_TOKEN = /(?:ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-[A-Za-z0-9_-]{20,}|xox[baprs]-[0-9A-Za-z-]{10,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)/;
const RE_MNEMONIC_FIELD = /["']?(?:mnemonic|seed[ _-]?phrase|seedPhrase|secretKey|private[ _-]?key)["']?\s*[:=]\s*["']?\s*(?:[a-z]{3,8}[\s,]+){11,23}[a-z]{3,8}/i;

function b58decode(s) {
  let n = 0n;
  for (const ch of s) { const i = B58.indexOf(ch); if (i < 0) return null; n = n * 58n + BigInt(i); }
  let hex = n.toString(16); if (hex.length % 2) hex = "0" + hex;
  const bytes = hex === "00" ? [] : hex.match(/../g).map(h => parseInt(h, 16));
  for (const ch of s) { if (ch === "1") bytes.unshift(0); else break; }
  return bytes;
}

function isValidWif(s) {
  const b = b58decode(s);
  if (!b || (b.length !== 37 && b.length !== 38)) return false;
  if (b[0] !== 0x80) return false;
  return true; // version byte check is enough for a conservative stop
}

// v1.0.2 (K2 optional): known EVM block explorers whose /tx/<hash> pages show a PUBLIC transaction hash.
const EVM_TX_EXPLORER_RE = /(?:^|[^a-z0-9./-])(?:https?:\/\/)?(?:www\.)?(?:(?:[a-z0-9-]+\.)?(?:etherscan\.io|basescan\.org|arbiscan\.io|polygonscan\.com|bscscan\.com|snowtrace\.io|snowscan\.xyz|ftmscan\.com|sonicscan\.org|lineascan\.build|scrollscan\.com|blastscan\.io|celoscan\.io|moonscan\.io|gnosisscan\.io|era\.zksync\.network|explorer\.zksync\.io|mantlescan\.xyz|explorer\.mantle\.xyz|fraxscan\.com|modescan\.io|uniscan\.xyz|optimistic\.etherscan\.io|routescan\.io|blockscout\.com|explorer\.base\.org)|(?:[a-z0-9-]+\.)?blockscout\.com)\/(?:[a-z0-9_-]+\/)?tx\/(?:0x)?$/i;

function detectSecret(text, opts) {
  if (typeof text !== "string" || !text) return false;
  opts = opts || {};
  const s = text;
  if (RE_SOL_KEYPAIR.test(s)) return true;
  if (RE_XPRV.test(s) || RE_TOKEN.test(s) || RE_MNEMONIC_FIELD.test(s)) return true;
  const wm = s.match(new RegExp(RE_WIF.source, "g"));
  if (wm) for (const m of wm) { const k = m.replace(/^[^5KL]/, ""); if (isValidWif(k)) return true; }
  let hexScan = s;
  if (opts.allowTypedDataHashes && /"(?:primaryType|types|domain)"\s*:/.test(s)) hexScan = s.replace(RE_SAFE_HASH_FIELD, "");
  // v1.0.1 (K2 M5/M6): ignore PUBLIC 32-byte values that are not keys, without weakening real key detection:
  //  - all-zero / all-f 32-byte words and 12-zero-byte ABI-padded address words that sit on their own line
  //    (Etherscan "View Input As" decoded calldata), 
  //  - 32-byte EVM transaction hashes that follow an explorer /tx/ path,
  //  - in typed-data JSON, 64-hex constants written as an amount (value/amount/maxAmount/wad/allowed).
  const RE_HEX64_G = /(^|[^0-9a-fA-F])(0x)?([0-9a-fA-F]{64})(?![0-9a-fA-F])/g;
  let hm;
  while ((hm = RE_HEX64_G.exec(hexScan)) !== null) {
    const h = hm[3].toLowerCase();
    const start = hm.index + hm[1].length;
    const before = hexScan.slice(Math.max(0, start - 80), start);
    const after = hexScan.slice(start + hm[0].length - hm[1].length, start + hm[0].length - hm[1].length + 2);
    const ownLine = /(^|\n)[ \t]*(?:\[\d+\]\s*:?[ \t]*)?$/.test(before) && /^[ \t]*(\r?\n|$)/.test(after);
    const indexedWord = /(^|\n)[ \t]*\[\d+\]\s*:?[ \t]*$/.test(before);
    if (ownLine && (/^0{64}$/.test(h) || /^f{64}$/.test(h))) continue; // constants, never valid private keys
    if (indexedWord && /^0{24}[0-9a-f]{40}$/.test(h)) continue; // ABI-padded address word in explorer decoded view
    // v1.0.2 (K2 optional): only exempt 64-hex values that follow /tx/ on a KNOWN EVM block explorer host
    // (lookalike hosts such as etherscan-evil.com/tx/<key> are still treated as a possible private key).
    if (/\/tx\/(?:0x)?$/i.test(before) && EVM_TX_EXPLORER_RE.test(hexScan.slice(Math.max(0, start - 120), start))) continue; // explorer transaction hash (public)
    if (opts.allowTypedDataHashes && /\\?"(?:value|amount|maxAmount|wad|allowed)\\?"\s*:\s*\\?"(?:0x)?$/i.test(before) && (/^0{64}$/.test(h) || /^f{64}$/.test(h))) continue;
    return true;
  }
  // Solana base58-encoded 64-byte secret key (~87-88 chars). Public tx signatures in explorer /tx/ URLs are exempt.
  const b58re = /(^|[^1-9A-HJ-NP-Za-km-z])([1-9A-HJ-NP-Za-km-z]{86,90})(?![1-9A-HJ-NP-Za-km-z])/g;
  let bm;
  while ((bm = b58re.exec(s)) !== null) {
    const k = bm[2];
    const b = b58decode(k);
    if (!(b && b.length === 64)) continue;
    const at = bm.index + bm[1].length;
    if (at > 0 && /\/tx\/$/.test(s.slice(Math.max(0, at - 4), at)) && /(?:^|[^a-z0-9.-])(?:https?:\/\/)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com|solana\.fm|solanabeach\.io|xray\.helius\.xyz|orb\.helius\.dev)\/(?:[a-z0-9_-]+\/)?tx\/$/i.test(s.slice(Math.max(0, at - 60), at))) continue;
    return true;
  }
  // BIP-39 seed phrases: sliding windows of 12 and 24 words
  const words = (s.toLowerCase().match(/[a-z]+/g) || []);
  if (words.length >= 12) {
    for (const win of [24, 12]) {
      if (words.length < win) continue;
      const need = win === 12 ? 10 : 20;
      for (let i = 0; i + win <= words.length; i++) {
        let hits = 0;
        const uniq = new Set();
        const uniqBip = new Set(); // v1.0.2 (K2 optional): count UNIQUE BIP-39 words so repeated JSON keys ("name", "type", "address") in EIP-712 typed data are not mistaken for a seed phrase
        for (let j = i; j < i + win; j++) { uniq.add(words[j]); if (BIP39_WORDS.has(words[j])) { hits++; uniqBip.add(words[j]); } }
        if (uniq.size < (win === 12 ? 8 : 14)) continue; // repeated filler words are not a seed phrase
        if (hits >= need && uniqBip.size >= (win === 12 ? 8 : 16)) return true;
      }
    }
  }
  return false;
}

// ---------- Small helpers ----------
function clean(s, n) {
  s = String(s == null ? "" : s).replace(/[\u0000-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2066-\u2069]/g, "");
  n = n || 120;
  return s.length > n ? s.slice(0, n) + "…" : s;
}
function verdictFromScore(score) { return score >= 70 ? "STOP" : score >= 25 ? "CAUTION" : "LOOKS OFFICIAL"; }
function levenshtein(a, b) {
  if (a === b) return 0;
  let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    for (let j = 1; j <= b.length; j++) cur.push(Math.min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)));
    prev = cur;
  }
  return prev[b.length];
}
const CONFUSABLES = { "0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "$": "s", "@": "a",
  "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i", "ѕ": "s", "ԁ": "d", "һ": "h",
  "ο": "o", "α": "a", "ν": "v", "ρ": "p", "τ": "t", "ι": "i", "κ": "k", "ℓ": "l", "ı": "i" };
function skeleton(s) { let o = ""; for (const ch of String(s).toLowerCase()) o += CONFUSABLES[ch] || ch; return o.replace(/[^a-z0-9]/g, "").replace(/rn/g, "m").replace(/vv/g, "w"); }

// ---------- Host / URL parsing with disguised-IP detection ----------
function parseIpv4Part(p) {
  if (/^0x[0-9a-f]+$/i.test(p)) return { v: parseInt(p.slice(2), 16), odd: true };
  if (/^0[0-7]+$/.test(p)) return { v: parseInt(p, 8), odd: true };
  if (/^\d+$/.test(p)) return { v: parseInt(p, 10), odd: p.length > 1 && p[0] === "0" };
  return null;
}
// Returns null if not an IP literal, else {kind, canonical}
function ipLiteralKind(host) {
  let h = host.replace(/^\[|\]$/g, "");
  if (h.includes(":")) return { kind: "ipv6" };
  if (/^0x[0-9a-f]+$/i.test(h)) return { kind: "noncanonical_ipv4" };
  if (/^\d+$/.test(h)) return { kind: h.length > 3 || h[0] === "0" ? "noncanonical_ipv4" : "ipv4_ambiguous" };
  const parts = h.split(".");
  if (parts.length >= 2 && parts.length <= 4 && parts.every(p => /^(?:0x[0-9a-f]+|\d+)$/i.test(p))) {
    const parsed = parts.map(parseIpv4Part);
    const odd = parts.length !== 4 || parsed.some(x => x.odd);
    return { kind: odd ? "noncanonical_ipv4" : "ipv4" };
  }
  if (parts.length >= 2 && parts.every(p => /^(?:0x[0-9a-f]*|\d*)$/i.test(p)) && parts.some(p => /^0x/i.test(p))) return { kind: "noncanonical_ipv4" };
  return null;
}

function extractUrls(text) {
  const out = [];
  const re = /(?:\b([a-z][a-z0-9+.-]{0,15}):(?:\/\/|(?=(?:javascript|data|vbscript|blob|file):)))?(?:([^\s\/@:?#]+)@)?(\[[0-9a-f:.]+\]|(?:[^\s\/?#:@,;<>"'()\[\]]+\.)*[^\s\/?#:@,;<>"'()\[\]]+)(?::(\d{1,5}))?([\/?#][^\s<>"']*)?/gi;
  let m;
  while ((m = re.exec(text)) !== null) {
    let scheme = (m[1] || "").toLowerCase();
    let host = m[3] || "";
    const hadDot = host.includes(".") || host.startsWith("[");
    if (!hadDot && !/^0x[0-9a-f]+$/i.test(host) && !/^\d{4,}$/.test(host) && !(m[4] && /^[a-z0-9-]+$/i.test(host))) { if (!scheme) continue; }
    if (/^\d+(\.\d+)*$/.test(host) && !scheme && host.split(".").length < 4 && !/(^|\s)(?:\/\/)/.test(text.slice(Math.max(0, m.index - 2), m.index))) {
      // bare decimals like "1.5" are not hosts unless 4 octets; a bare integer of 8+ digits is a decimal IP (e.g. 2130706433)
      if (!/^\d+\.\d+\.\d+\.\d+$/.test(host) && !/^\d{8,}$/.test(host)) continue;
      // v1.0.2 (K2 optional): a bare decimal integer bigger than uint32 max (4294967295) cannot be an IPv4 address
      // (e.g. phone numbers like 6045551234), so do not treat it as a disguised IP.
      // v1.0.3 [B2-1]: judge by the numeric VALUE the browser resolves, not by string length. The old
      // host.length > 10 test skipped zero-padded forms such as 0002130706433 / 017700000001, which browsers
      // open as IPs. A leading 0 means the browser reads the digits as OCTAL (invalid octal digits 8/9 -> not a host).
      if (/^\d+$/.test(host) && host.length >= 10) {
        let bareVal;
        if (host.length > 1 && host[0] === "0") bareVal = /^0[0-7]*$/.test(host) ? parseInt(host, 8) : NaN;
        else bareVal = Number(host);
        if (!(bareVal >= 0 && bareVal <= 4294967295)) continue;
      }
    }
    out.push({ raw: m[0], scheme, userinfo: m[2] || "", host: host.toLowerCase().replace(/\.$/, ""), port: m[4] || "", rest: m[5] || "" });
    if (out.length > 20) break;
  }
  return out;
}

function registrable(host) {
  const p = host.split(".");
  if (p.length >= 3 && /^(?:co|com|org|net|ac|gov)$/.test(p[p.length - 2]) && p[p.length - 1].length === 2) return p.slice(-3).join(".");
  return p.slice(-2).join(".");
}
function hostMatches(host, domain) { return host === domain || host.endsWith("." + domain); }
function isSharedHosting(host) { return SHARED_HOSTING.some(d => hostMatches(host, d)); }

function officialBrandFor(host) {
  if (isSharedHosting(host)) return null;
  for (const [brand, doms] of Object.entries(OFFICIAL_BRANDS)) for (const d of doms) if (hostMatches(host, d)) return brand;
  return null;
}
function officialBridgeFor(host) {
  if (isSharedHosting(host)) return null;
  for (const [brand, doms] of Object.entries(OFFICIAL_BRIDGES)) for (const d of doms) if (hostMatches(host, d)) return brand;
  return null;
}

function brandImpersonation(host) {
  const hits = [];
  const reg = registrable(host);
  const labels = host.split(".");
  const whole = skeleton(host);
  const regSkel = skeleton(reg.split(".")[0]);
  for (const [kw, brand] of Object.entries(BRAND_KEYWORDS)) {
    if (whole.includes(kw)) hits.push({ kw, brand });
  }
  for (const [kw, brand] of Object.entries(SHORT_KEYWORDS)) {
    const re = new RegExp("(^|[^a-z])" + kw + "([^a-z]|$)");
    if (labels.some(l => re.test(l)) || re.test(host.replace(/[.\-_]/g, " "))) hits.push({ kw, brand });
  }
  // Typosquats: registrable label close to an official label
  const stems = [];
  for (const [brand, doms] of Object.entries(OFFICIAL_BRANDS)) for (const d of doms) stems.push([registrable(d).split(".")[0], brand]);
  for (const [brand, doms] of Object.entries(OFFICIAL_BRIDGES)) for (const d of doms) stems.push([registrable(d).split(".")[0], brand]);
  for (const [stem, brand] of stems) {
    if (stem.length < 4 || regSkel === stem) continue;
    const dist = levenshtein(regSkel, stem);
    if (dist > 0 && dist <= (stem.length >= 7 ? 2 : 1)) hits.push({ kw: stem, brand, typo: true });
  }
  return hits;
}

// ---------- Shared URL risk analysis ----------
function analyzeHost(u, mode) {
  const flags = [];
  let score = 0;
  const host = u.host;
  const res = { host: clean(host, 80), official: null, score: 0, flags };
  if (u.scheme && !["http", "https", ""].includes(u.scheme)) {
    if (["javascript", "data", "vbscript", "blob", "file"].includes(u.scheme)) {
      flags.push("Dangerous link type (" + clean(u.scheme, 12) + ":) that can run code or open local files."); score = Math.max(score, 90);
    }
  }
  const ip = ipLiteralKind(host);
  if (ip) {
    if (ip.kind === "noncanonical_ipv4") flags.push("Disguised IP address (" + clean(host, 40) + "): a number written as hex, octal, decimal, or shortened form to hide where the link really goes.");
    else flags.push("Raw IP address (" + clean(host, 40) + ") instead of a normal website name.");
    flags.push("Real companies and crypto apps NEVER send you to a raw or disguised IP address.");
    res.score = 95; res.ip = ip.kind; return res;
  }
  if (u.userinfo) {
    flags.push("The link hides its real site after an @ sign. Everything before @ is a trick; the real site is " + clean(host, 60) + ".");
    score = Math.max(score, 85);
  }
  const puny = host.split(".").some(l => l.startsWith("xn--"));
  const nonAscii = /[^\x00-\x7f]/.test(host);
  if (puny || nonAscii) { flags.push("Lookalike letters detected (punycode / non-English characters). Scammers swap letters so a fake site looks real."); score = Math.max(score, 85); }
  const officialB = officialBrandFor(host);
  const officialBr = officialBridgeFor(host);
  if (officialB || officialBr) {
    res.official = officialB || officialBr;
    if (u.scheme === "http") { flags.push("Uses plain http (not https). Fine for the official site, but prefer https."); score = Math.max(score, 25); }
    res.score = score; return res;
  }
  const shared = isSharedHosting(host);
  const imps = brandImpersonation(host);
  const labelsAll = host.split(".");
  for (const [brand, doms] of Object.entries(Object.assign({}, OFFICIAL_BRANDS, OFFICIAL_BRIDGES))) {
    for (const d of doms) {
      const dl = d.split(".");
      for (let i = 0; i + dl.length < labelsAll.length; i++) {
        if (labelsAll.slice(i, i + dl.length).join(".") === d) { imps.push({ kw: d, brand, embedded: true }); break; }
      }
    }
  }
  const tld = host.split(".").pop();
  const flat = skeleton(host + u.rest);
  const bait = BAIT_WORDS.filter(w => flat.includes(w));
  if (imps.length) {
    const brands = [...new Set(imps.map(i => i.brand))];
    if (imps.some(i => i.embedded) && !imps.some(i => !i.embedded)) flags.push("The real " + brands[0] + " name appears in the FRONT of this address, but the site actually belongs to " + clean(registrable(host), 60) + ".");
    const typo = imps.some(i => i.typo);
    const officialList = brands.map(b => (OFFICIAL_BRANDS[b] || OFFICIAL_BRIDGES[b] || []).join(", ")).filter(Boolean).join("; ");
    flags.push("FAKE " + brands.join(" / ") + (typo ? " (misspelled lookalike)" : " lookalike") + "! " + clean(host, 60) + " is NOT an official " + brands[0] + " site" + (officialList ? " (official: " + officialList + ")" : "") + ".");
    score = Math.max(score, 90);
  }
  if (shared) {
    flags.push("Hosted on a free shared-hosting / user-content service (" + clean(registrable(host), 40) + "). Anyone can put a page there, so it is not proof of who made it.");
    score = Math.max(score, imps.length || bait.length ? 90 : 45);
  }
  if (SHORTENERS.has(registrable(host))) { flags.push("Shortened link: the real destination is hidden. Open it only if you trust who sent it, and check where it lands."); score = Math.max(score, 50); }
  if (RISKY_TLDS.has(tld) && (imps.length || bait.length || mode === "airdrop" || mode === "bridge")) { flags.push("Uses a cheap, high-abuse ending (." + clean(tld, 10) + ") that scam sites love."); score = Math.max(score, 40); }
  if (bait.length && !imps.length && !shared) { flags.push("Uses claim/airdrop/reward words (" + bait.slice(0, 4).join(", ") + ") on a site we cannot verify as official."); score = Math.max(score, mode === "airdrop" ? 75 : 45); }
  if (host.split(".").length >= 5) { flags.push("Unusually many sub-domains, a common trick to make a fake link look official."); score = Math.max(score, 35); }
  if (u.port && !["80", "443"].includes(u.port)) { flags.push("Uses an unusual port (" + clean(u.port, 6) + ")."); score = Math.max(score, 35); }
  if (!flags.length) { flags.push("Not on our list of known official sites. That does NOT mean it is bad, but check it yourself before connecting a wallet."); score = Math.max(score, 30); }
  res.score = score;
  return res;
}

const CLICKFIX_RE = /(win(?:dows)?\s*(?:key)?\s*\+\s*r|⌘\s*\+\s*space|press\s+(?:win|windows)|(?:ctrl|control)\s*\+\s*v|paste\s+(?:it\s+)?(?:in|into)\s+(?:the\s+)?(?:run|terminal|powershell|command)|powershell|mshta|terminal\s+command|install\s+(?:the\s+)?(?:zoom|update|sdk|plugin))/i;
const GAS_FEE_RE = /(send|pay|deposit|transfer)\s+(?:a\s+)?(?:small\s+)?[\d.]+\s*(?:sol|eth|bnb|matic|usdt|usdc|\$)?[^.]{0,40}(?:gas|fee|activat|unlock|verif|claim)|(?:gas|activation|unlock|verification|claim)\s+fee/i;
const SEED_ASK_RE = /(enter|type|input|verify|validate|sync|restore|confirm|recover)\s+(?:your\s+)?(?:\d+[- ]word\s+)?(?:seed|recovery|secret|mnemonic|wallet)\s*(?:phrase|words|key)?/i;
const URGENCY_RE = /(act now|urgent|immediately|within \d+ (?:minutes|hours)|expires? (?:today|soon)|last chance|limited time)/i;

function textSignals(text, flags) {
  let score = 0;
  if (CLICKFIX_RE.test(text)) { flags.push("ClickFix trick: it asks you to press Win+R / paste a command / install an 'update'. That installs malware that steals wallets."); score = Math.max(score, 95); }
  if (SEED_ASK_RE.test(text) && /(seed|recovery|mnemonic|secret|private)/i.test(text)) { flags.push("It asks for your seed phrase or recovery words. NO real company, wallet, or support team will ever ask for that."); score = Math.max(score, 98); }
  if (GAS_FEE_RE.test(text)) { flags.push("Advance-fee trick: real airdrops never ask you to SEND crypto to 'unlock', 'activate', or pay 'gas' for a claim."); score = Math.max(score, 90); }
  if (URGENCY_RE.test(text)) { flags.push("Pressure / urgency language, a common scam tactic."); score = Math.max(score, 25); }
  return score;
}

function oversized(text, flags) {
  if (text.length > MAX_INPUT_CHARS) { flags.push("Very long input (" + text.length + " characters). Only the start and end were checked, so this can NOT be marked safe."); return true; }
  return false;
}
function sliceForCheck(text) { return text.length > MAX_INPUT_CHARS ? text.slice(0, MAX_INPUT_CHARS / 2) + " " + text.slice(-MAX_INPUT_CHARS / 2) : text; }

function finish(score, flags, plainMap, tech, extra) {
  score = Math.min(100, Math.max(0, Math.round(score)));
  const verdict = verdictFromScore(score);
  const plain = plainMap[verdict] || plainMap[verdict.replace(/ /g, "_")] || plainMap.OK || "";
  return Object.assign({ verdict, score, plain, flags, tech }, extra || {});
}

// ---------- Tab 1: Link & Meeting Checker ----------
function checkLinkAndMeeting(input) {
  if (detectSecret(input)) return secretStop();
  const raw = String(input || "").trim();
  if (!raw) return { verdict: "HELP", score: 0, plain: "Paste a link or meeting invite to check it.", flags: [], tech: "" };
  const flags = [];
  const big = oversized(raw, flags);
  const text = sliceForCheck(raw);
  let score = textSignals(text, flags);
  const urls = extractUrls(text);
  if (/\b(?:javascript|vbscript)\s*:|\bdata\s*:\s*(?:text\/html|application)/i.test(text)) { flags.push("Dangerous link type (javascript: / data:) that can run code inside a page."); score = Math.max(score, 90); }
  const hosts = [];
  let anyOfficial = false, anyUnknown = false;
  for (const u of urls) {
    const r = analyzeHost(u, "link");
    hosts.push(r);
    if (r.official && r.score < 25) anyOfficial = true; else anyUnknown = true;
    score = Math.max(score, r.score);
    for (const f of r.flags) flags.push((urls.length > 1 ? "[" + r.host + "] " : "") + f);
  }
  if (!urls.length && !flags.length) { flags.push("No link found in that text. Paste the full link, like zoom.us/j/123."); score = Math.max(score, 25); }
  if (big) score = Math.max(score, 25);
  let plain;
  if (score >= 70) plain = "STOP! 🛑 This looks like a fake or dangerous link. Do not click it, do not download anything, and do not connect your wallet.";
  else if (score >= 25) plain = "Careful. ⚠️ We cannot confirm this link is official. Check the spelling yourself and only continue if you fully trust who sent it.";
  else plain = "Looks official. ✅ This link goes to a real " + ((hosts.find(h => h.official) || {}).official || "") + " site. Still, always look at the address bar before you sign in.";
  const tech = "Links found: " + (urls.length ? urls.map(u => clean(u.host, 60) + (u.userinfo ? " (has @ userinfo)" : "")).join(", ") : "none") +
    ". Verdicts: " + (hosts.map(h => clean(h.host, 40) + "=" + (h.official ? "official " + h.official : (h.ip ? h.ip : "unverified"))).join("; ") || "n/a") + ". Risk score " + Math.min(100, score) + "/100.";
  return finish(score, flags, { STOP: plain, CAUTION: plain, OK: plain }, tech, { hosts: hosts.map(h => ({ host: h.host, official: h.official })) , anyOfficial, anyUnknown });
}

// ---------- Tab 2: Airdrop & EIP-712 Trap Checker ----------
function parseBig(v) {
  if (typeof v === "number" && Number.isFinite(v)) return BigInt(Math.trunc(v));
  if (typeof v === "bigint") return v;
  if (typeof v === "string") {
    const t = v.trim().toLowerCase();
    try { if (/^0x[0-9a-f]+$/.test(t)) return BigInt(t); if (/^\d+$/.test(t)) return BigInt(t); } catch (e) { return null; }
  }
  return null;
}
function isTypedDataObj(o) {
  if (!o || typeof o !== "object" || Array.isArray(o)) return false;
  const keys = Object.keys(o).map(k => k.toLowerCase());
  return keys.includes("primarytype") || (keys.includes("domain") && keys.includes("message")) || (keys.includes("types") && keys.includes("message"));
}
// Find typed data inside objects / arrays / JSON strings (eth_signTypedData_v4 RPC payloads: [address, typedData] or {method, params:[...]}).
function findTypedData(o, depth) {
  if (depth > 5 || o == null) return null;
  if (typeof o === "string") {
    const t = o.trim();
    if (!(t.startsWith("{") || t.startsWith("["))) return null;
    try { return findTypedData(JSON.parse(t), depth + 1); } catch (e) { return null; }
  }
  if (typeof o !== "object") return null;
  if (isTypedDataObj(o)) return o;
  const items = Array.isArray(o) ? o.slice(0, 20) : Object.values(o).slice(0, 40);
  for (const x of items) { const f = findTypedData(x, depth + 1); if (f) return f; }
  return null;
}
function extractTypedData(text) {
  const s = text.trim();
  const looksTyped = /primaryType|"types"|"domain"/i.test(s);
  let obj, parsed = false;
  // v1.0.1: try the whole payload first so top-level RPC arrays "[...]" are parsed intact.
  if (s.startsWith("[") || s.startsWith("{")) { try { obj = JSON.parse(s); parsed = true; } catch (e) { parsed = false; } }
  if (!parsed) {
    const ai = s.indexOf("[");
    if (ai >= 0 && (s.indexOf("{") < 0 || ai < s.indexOf("{")) && s.lastIndexOf("]") > ai) {
      try { obj = JSON.parse(s.slice(ai, s.lastIndexOf("]") + 1)); parsed = true; } catch (e) { parsed = false; }
    }
  }
  if (!parsed) {
    const a = s.indexOf("{"), b = s.lastIndexOf("}");
    if (a < 0) return null;
    if (b <= a) return looksTyped ? { parseError: true } : null;
    try { obj = JSON.parse(s.slice(a, b + 1)); } catch (e) { return { parseError: true }; }
  }
  const td = findTypedData(obj, 0);
  if (td) return td;
  if (looksTyped && typeof obj === "object") return null;
  return null;
}
function walkObjects(o, out, depth) {
  if (!o || typeof o !== "object" || depth > 6) return out;
  if (Array.isArray(o)) { for (const x of o.slice(0, 50)) walkObjects(x, out, depth + 1); return out; }
  out.push(o);
  for (const v of Object.values(o)) if (v && typeof v === "object") walkObjects(v, out, depth + 1);
  return out;
}
function analyzeTypedData(obj, nowMs) {
  const flags = []; let score = 0;
  const primaryType = String(obj.primaryType || obj.primary_type || "").trim();
  const domain = obj.domain && typeof obj.domain === "object" ? obj.domain : {};
  const message = obj.message && typeof obj.message === "object" ? obj.message : {};
  const pt = primaryType.toLowerCase();
  if (DRAIN_PRIMARY_TYPES[pt]) { score = Math.max(score, 85); flags.push("High-risk signature type " + clean(primaryType, 40) + ": " + DRAIN_PRIMARY_TYPES[pt]); }
  else if (/permit|order|approval|delegate|transfer/.test(pt)) { score = Math.max(score, 70); flags.push("Risky signature type " + clean(primaryType, 40) + ". This is NOT a simple login message; it can let someone move your assets."); }
  const all = walkObjects(message, [], 0);
  if (parseBig(message.operation) === 1n || /delegatecall/i.test(JSON.stringify(obj))) { score = Math.max(score, 95); flags.push("DELEGATECALL detected: lets outside code run with FULL control of the wallet."); }
  const now = Math.floor((nowMs || Date.now()) / 1000);
  let spender = null;
  for (const d of all) {
    for (const k of ["spender", "operator", "recipient", "to", "offerer"]) if (!spender && typeof d[k] === "string" && /^0x[0-9a-f]{40}$/i.test(d[k])) spender = d[k];
    for (const k of ["value", "amount", "maxAmount", "wad", "allowed"]) {
      if (!(k in d)) continue;
      if (typeof d.allowed === "boolean" && k === "allowed") { if (d.allowed === true) { score = Math.max(score, 90); flags.push("allowed: true gives an operator control over your NFTs."); } continue; }
      const n = parseBig(d[k]);
      if (n === null) continue;
      if (n >= UINT256_WARN) { score = Math.max(score, 95); flags.push("UNLIMITED spending amount (" + k + " is about the maximum number). The spender could take 100% of that token."); }
      else if (n >= UINT160_WARN) { score = Math.max(score, 90); flags.push("UNLIMITED Permit2-style amount (" + k + " is about the maximum 160-bit number). The spender could sweep your whole balance."); }
    }
    for (const k of ["deadline", "expiration", "sigDeadline", "endTime", "expiry"]) {
      const t = parseBig(d[k]); if (t === null) continue;
      if (t >= UINT160_WARN || t > BigInt(now + 365 * 86400)) { score = Math.max(score, 80); flags.push("Far-future or never-expiring " + k + ": the signature could be used months or years later."); }
      else if (t > BigInt(now + 30 * 86400)) { score = Math.max(score, 55); flags.push("Long " + k + " (over 30 days): stays valid long after you leave the site."); }
    }
    if (typeof d.approved === "boolean" && d.approved) { score = Math.max(score, 90); flags.push("approved: true gives an operator control over a whole NFT collection."); }
  }
  if (["ordercomponents", "bulkorder", "order"].includes(pt)) {
    const cons = message.consideration;
    if (Array.isArray(cons) && cons.length === 0) { score = Math.max(score, 95); flags.push("Seaport order with ZERO consideration: you would give away your NFTs for FREE."); }
    else if (Array.isArray(cons)) {
      const total = cons.reduce((acc, c) => acc + (parseBig(c && (c.startAmount ?? c.amount)) || 0n), 0n);
      if (total === 0n) { score = Math.max(score, 95); flags.push("Seaport order where you receive 0 in return: you would give away your items for FREE."); }
    }
  }
  if (!domain.verifyingContract) { score = Math.max(score, 40); flags.push("No verifyingContract in the signature's domain, which is unusual and harder to verify."); }
  if (score < 25 && !flags.length) flags.push("No known drainer pattern found in this signature. Still read exactly what your wallet shows before signing.");
  const info = { primaryType: clean(primaryType || "(unknown)", 40), domainName: clean(domain.name || "(none)", 60), chainId: clean(domain.chainId ?? "(none)", 20),
    verifyingContract: clean(domain.verifyingContract || "(none)", 50), spender: clean(spender || "(none)", 50) };
  return { score, flags, info };
}

function checkAirdropAndEip712(input) {
  if (detectSecret(input, { allowTypedDataHashes: true })) return secretStop();
  const raw = String(input || "").trim();
  if (!raw) return { verdict: "HELP", score: 0, plain: "Paste an airdrop link, a message, or EIP-712 signature JSON.", flags: [], tech: "" };
  const flags = [];
  const big = oversized(raw, flags);
  const text = sliceForCheck(raw);
  const td = extractTypedData(text);
  if (td && td.parseError && /primaryType|"types"|"domain"/.test(text)) {
    flags.push("This looks like signature JSON but it could not be read (broken or cut off). Do NOT sign something you cannot read.");
    return finish(Math.max(50, big ? 50 : 50), flags, { STOP: "", CAUTION: "Careful. ⚠️ We could not read this signature data. Do not sign it until you can see exactly what it does.", OK: "" }, "EIP-712 JSON parse failed.", { mode: "eip712" });
  }
  if (td) {
    const r = analyzeTypedData(td);
    let score = r.score; flags.push(...r.flags);
    if (big) score = Math.max(score, 25);
    const plain = score >= 70 ? "STOP! 🛑 This signature can give someone permission to take your tokens or NFTs. Do NOT sign it unless you are 100% sure you started this yourself on the official site."
      : score >= 25 ? "Careful. ⚠️ This is a signature request that needs a close look. Read every line in your wallet before signing, and reject it if anything is unclear."
      : "No known trap found. ✅ This signature does not match the common drainer patterns, but always read what your wallet shows before you sign.";
    const i = r.info;
    const tech = "EIP-712 primaryType: " + i.primaryType + " | domain: " + i.domainName + " | chainId: " + i.chainId + " | verifyingContract: " + i.verifyingContract + " | spender/operator: " + i.spender + " | risk " + Math.min(100, score) + "/100.";
    return finish(score, flags, { STOP: plain, CAUTION: plain, LOOKS_OFFICIAL: plain }, tech, { mode: "eip712", info: i });
  }
  let score = textSignals(text, flags);
  const urls = extractUrls(text);
  for (const u of urls) {
    const r = analyzeHost(u, "airdrop");
    score = Math.max(score, r.score);
    for (const f of r.flags) flags.push((urls.length > 1 ? "[" + r.host + "] " : "") + f);
  }
  if (!urls.length && !flags.length) { flags.push("No link or signature JSON found. Paste the claim link, the message, or the EIP-712 JSON from your wallet."); score = Math.max(score, 25); }
  if (big) score = Math.max(score, 25);
  const plain = score >= 70 ? "STOP! 🛑 This looks like a fake airdrop or claim scam. Do not connect your wallet, do not sign anything, and never send crypto to 'unlock' a reward."
    : score >= 25 ? "Careful. ⚠️ We cannot confirm this is an official airdrop. Real airdrops never ask for your seed phrase and never ask you to pay first."
    : "Looks official. ✅ This is a known official site. Still type the address yourself instead of using links from DMs.";
  const tech = "Links found: " + (urls.map(u => clean(u.host, 60)).join(", ") || "none") + ". Risk " + Math.min(100, score) + "/100. Offline check only (no domain-age lookup).";
  return finish(score, flags, { STOP: plain, CAUTION: plain, LOOKS_OFFICIAL: plain }, tech, { mode: "text" });
}

// ---------- Tab 3: EVM Calldata Decoder ----------
function word(hex, i) { return hex.slice(8 + i * 64, 8 + (i + 1) * 64); }
function wordAddr(w) { return "0x" + w.slice(24); }
function wordBig(w) { return w.length === 64 ? BigInt("0x" + w) : null; }
function unlimitedLabel(n) {
  if (n === null) return null;
  if (n === MAX_UINT256) return "UNLIMITED (max uint256)";
  if (n === MAX_UINT160) return "UNLIMITED (max uint160, Permit2 style)";
  if (n >= UINT256_WARN) return "practically unlimited (near max uint256)";
  if (n >= UINT160_WARN) return "practically unlimited (near max uint160)";
  return null;
}
function decodeOne(hex, depth, out) {
  const sel = hex.slice(0, 8).toLowerCase();
  const name = SELECTORS[sel] || null;
  const args = hex.slice(8);
  const nWords = Math.floor(args.length / 64);
  const item = { selector: "0x" + sel, name: name || "unknown", details: [], flags: [], score: 0 };
  const need = (n) => args.length >= n * 64;
  if (name === "approve" && need(2)) {
    const sp = wordAddr(word(hex, 0)), amt = wordBig(word(hex, 1));
    const un = unlimitedLabel(amt);
    item.details.push("approve(spender=" + sp + ", amount=" + (un || amt.toString()) + ")");
    if (un) { item.score = 90; item.flags.push("UNLIMITED token approval to " + sp + ". That spender could take ALL of this token from your wallet, now or later."); }
    else if (amt === 0n) { item.flags.push("Approval amount is 0: this REVOKES the spender's permission. Good if you meant to revoke."); item.revoke = true; }
    else { item.score = 30; item.flags.push("Token approval for a limited amount (" + amt.toString() + " raw units). Only approve spenders you trust."); }
  } else if (name === "increaseAllowance" && need(2)) {
    const sp = wordAddr(word(hex, 0)), amt = wordBig(word(hex, 1));
    const un = unlimitedLabel(amt);
    item.details.push("increaseAllowance(spender=" + sp + ", addedValue=" + (un || amt.toString()) + ")");
    if (un) { item.score = 90; item.flags.push("UNLIMITED allowance increase for " + sp + ". Same danger as an unlimited approve."); }
    else { item.score = 30; item.flags.push("Increases how much " + sp + " can spend."); }
  } else if (name === "setApprovalForAll" && need(2)) {
    const op = wordAddr(word(hex, 0)), on = wordBig(word(hex, 1));
    item.details.push("setApprovalForAll(operator=" + op + ", approved=" + (on !== 0n) + ")");
    if (on !== 0n) { item.score = 90; item.flags.push("Gives " + op + " control over your ENTIRE NFT collection (every NFT of this type). Drainers use this."); }
    else { item.flags.push("approved=false: this REVOKES the operator. Good if you meant to revoke."); item.revoke = true; }
  } else if (name === "permit" && need(5)) {
    const owner = wordAddr(word(hex, 0)), sp = wordAddr(word(hex, 1)), val = wordBig(word(hex, 2)), dl = wordBig(word(hex, 3));
    const un = unlimitedLabel(val);
    item.details.push("permit(owner=" + owner + ", spender=" + sp + ", value=" + (un || val.toString()) + ", deadline=" + dl.toString() + ")");
    item.score = 75; item.flags.push("Gasless permit: a signature that lets " + sp + " move tokens owned by " + owner + ".");
    if (un) { item.score = 95; item.flags.push("UNLIMITED permit amount. The spender could take ALL of this token."); }
    if (dl > BigInt(Math.floor(Date.now() / 1000) + 365 * 86400)) { item.score = Math.max(item.score, 85); item.flags.push("Deadline is more than a year away (or never expires)."); }
  } else if (name === "transferFrom" && need(3)) {
    const f = wordAddr(word(hex, 0)), t = wordAddr(word(hex, 1)), amt = wordBig(word(hex, 2));
    item.details.push("transferFrom(from=" + f + ", to=" + t + ", amount=" + (unlimitedLabel(amt) || amt.toString()) + ")");
    item.score = 55; item.flags.push("Moves tokens FROM " + f + " to " + t + " using an earlier approval. Make sure 'from' is not your wallet unless you meant it.");
  } else if (name === "safeTransferFrom" && need(3)) {
    item.details.push("safeTransferFrom(from=" + wordAddr(word(hex, 0)) + ", to=" + wordAddr(word(hex, 1)) + ", tokenId/amount=" + (wordBig(word(hex, 2)) ?? "?").toString() + ")");
    item.score = 45; item.flags.push("Moves an NFT or tokens from one wallet to another.");
  } else if (name === "transfer" && need(2)) {
    item.details.push("transfer(to=" + wordAddr(word(hex, 0)) + ", amount=" + (wordBig(word(hex, 1)) ?? "?").toString() + ")");
    item.score = 20; item.flags.push("Normal token transfer. Double-check the 'to' address for lookalikes (use the Address Poisoning tab).");
  } else if ((name === "multicall" || name === "aggregate" || name === "aggregate3" || name === "aggregate3Value" || name === "execute") && depth < 3) {
    item.details.push(name + "(): a bundle of several calls");
    const inner = findInnerCalls(args, name, sel);
    if (!inner.length) { item.score = 35; item.flags.push("Bundle found, but no known inner calls could be decoded. Treat unknown bundles with caution."); }
    for (const c of inner.slice(0, 25)) {
      const sub = decodeOne(c, depth + 1, out);
      item.score = Math.max(item.score, sub.score);
      item.flags.push(...sub.flags.map(f => "[inside bundle] " + f));
      item.details.push(...sub.details.map(d => "  ↳ " + d));
    }
  } else if (name) {
    item.details.push(name + "() with " + nWords + " data word(s)"); item.score = 30;
  } else {
    item.score = 35; item.flags.push("Unknown function 0x" + clean(sel, 8) + ". This tool cannot tell what it does, so do not assume it is safe.");
  }
  out.push(item);
  return item;
}
// Decode nested calls inside multicall(bytes[]) / aggregate((address,bytes)[]) / aggregate3((address,bool,bytes)[]).
function findInnerCalls(args, name, sel) {
  const found = [];
  const W = (off) => (off + 64 <= args.length ? BigInt("0x" + args.slice(off, off + 64)) : null);
  const sliceBytes = (pos) => {
    const len = W(pos);
    if (len === null || len > 200000n) return null;
    const start = pos + 64, n = Number(len) * 2;
    if (start + n > args.length) return null;
    return args.slice(start, start + n);
  };
  try {
    if (sel === "1cff79cd") {
      // execute(address target, bytes data): single inner call, bytes offset in word 1
      const dbo = W(64);
      if (dbo === null) return found;
      const d0 = sliceBytes(Number(dbo) * 2);
      if (d0 && d0.length >= 8) found.push(d0);
      return found;
    }
    // v1.0.1 (K2 HIGH 3): multicall(uint256 deadline, bytes[]) 0x5ae401dc and multicall(bytes32, bytes[]) 0x1f0464d1
    // put the bytes[] offset in word 1; multicall(bytes[]) 0xac9650d8 and the aggregate* tuples put it in word 0.
    const arrOff = (sel === "5ae401dc" || sel === "1f0464d1") ? W(64) : W(0);
    if (arrOff === null) return found;
    const base = Number(arrOff) * 2;
    const count = W(base);
    if (count === null || count > 50n) return found;
    const heads = base + 64;
    for (let i = 0; i < Number(count); i++) {
      if (name === "multicall") {
        const eo = W(heads + i * 64);
        if (eo === null) continue;
        const d = sliceBytes(heads + Number(eo) * 2);
        if (d && d.length >= 8) found.push(d);
      } else {
        const to = W(heads + i * 64);
        if (to === null) continue;
        const tup = heads + Number(to) * 2;
        const bo = W(tup + (name === "aggregate3Value" ? 192 : name === "aggregate3" ? 128 : 64));
        if (bo === null) continue;
        const d = sliceBytes(tup + Number(bo) * 2);
        if (d && d.length >= 8) found.push(d);
      }
    }
  } catch (e) { /* malformed bundle: return what we decoded */ }
  return found;
}
function decodeCalldata(input) {
  if (detectSecret(input)) return secretStop();
  const raw = String(input || "").trim();
  if (!raw) return { verdict: "HELP", score: 0, plain: "Paste transaction data (hex starting with 0x) to decode it.", flags: [], tech: "" };
  const flags = [];
  const big = oversized(raw, flags);
  let src = sliceForCheck(raw);
  // v1.0.1 (K2 M6): Etherscan "View Input As -> Decoded" copy format: "MethodID: 0x........" then "[0]:  <32-byte word>" lines.
  const wordLines = src.match(/(?:^|\n)[ \t]*\[\d+\]\s*:?[ \t]*(?:0x)?[0-9a-fA-F]{1,64}[ \t]*(?=\r?(?:\n|$))/g);
  if (wordLines && wordLines.length) {
    const mid = src.match(/\b0x[0-9a-fA-F]{8}(?![0-9a-fA-F])/);
    if (mid) src = mid[0] + wordLines.map(l => l.replace(/^\s*\[\d+\]\s*:?[ \t]*/, "").replace(/\s+$/, "").replace(/^0x/i, "").padStart(64, "0")).join("");
  }
  let hex = src.replace(/\s+/g, "");
  const m = hex.match(/0x[0-9a-fA-F]{8,}/);
  hex = (m ? m[0] : hex).replace(/^0x/i, "").toLowerCase();
  if (!/^[0-9a-f]+$/.test(hex) || hex.length < 8) {
    return finish(30, ["That does not look like transaction data. Paste the hex 'data' field from your wallet or a block explorer (starts with 0x)."],
      { CAUTION: "Hmm. 🤔 I could not read that as transaction data. Copy the 'Hex' or 'Input data' field and try again." }, "Input is not hex calldata.");
  }
  if (hex.length % 2) flags.push("Odd number of hex characters: the data may be cut off.");
  const out = [];
  const top = decodeOne(hex, 0, out);
  let score = Math.max(...out.map(o => o.score));
  for (const o of out) flags.push(...o.flags);
  if (big) score = Math.max(score, 25);
  const revoke = top.revoke && out.length === 1;
  let plain;
  if (score >= 70) plain = "STOP! 🛑 This transaction gives someone permission to take your tokens or NFTs. Only approve if you fully trust the app AND you started this yourself.";
  else if (score >= 25) plain = "Careful. ⚠️ Read what this transaction does below before you confirm it in your wallet.";
  else if (revoke) plain = "Looks like a revoke. ✅ This turns OFF a permission. Good hygiene, as long as that is what you meant to do.";
  else plain = "Looks low-risk. ✅ No dangerous permission was found, but always double-check addresses and amounts.";
  const tech = out.map(o => o.selector + " " + o.name + (o.details.length ? ": " + o.details.join(" | ") : "")).join("\n") + "\nRisk " + Math.min(100, score) + "/100.";
  return finish(score, flags, { STOP: plain, CAUTION: plain, LOOKS_OFFICIAL: plain }, tech, { calls: out.map(o => ({ selector: o.selector, name: o.name })) });
}

// ---------- Tab 4: Address Poisoning Comparator ----------
function addrKind(a) {
  if (/^0x[0-9a-fA-F]{40}$/.test(a)) return "evm";
  if (/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(a)) { const b = b58decode(a); if (b && b.length === 32) return "solana"; return "solana_badlen"; }
  return "unknown";
}
function diffSegments(a, b) {
  // Returns segments [{text, same}] for b relative to a, plus prefix/suffix match lengths.
  let p = 0; while (p < a.length && p < b.length && a[p] === b[p]) p++;
  let s = 0; while (s < a.length - p && s < b.length - p && a[a.length - 1 - s] === b[b.length - 1 - s]) s++;
  const segs = [];
  if (p) segs.push({ text: b.slice(0, p), same: true });
  if (b.length - s > p) segs.push({ text: b.slice(p, b.length - s), same: false });
  if (s) segs.push({ text: b.slice(b.length - s), same: true });
  const segsA = [];
  if (p) segsA.push({ text: a.slice(0, p), same: true });
  if (a.length - s > p) segsA.push({ text: a.slice(p, a.length - s), same: false });
  if (s) segsA.push({ text: a.slice(a.length - s), same: true });
  let diffCount = 0; const L = Math.max(a.length, b.length);
  for (let i = 0; i < L; i++) if (a[i] !== b[i]) diffCount++;
  return { prefix: p, suffix: s, diffCount, a: segsA, b: segs };
}
function compareAddresses(savedInput, candidateInput) {
  if (detectSecret(savedInput) || detectSecret(candidateInput)) return secretStop();
  const A0 = String(savedInput || "").trim(), B0 = String(candidateInput || "").trim();
  if (!A0 || !B0) return { verdict: "HELP", score: 0, plain: "Paste the address you TRUST (from your address book or the official site) and the address you are about to send to.", flags: [], tech: "" };
  if (A0.length > 200 || B0.length > 200) return finish(50, ["One of the inputs is too long to be an address."], { CAUTION: "Careful. ⚠️ That does not look like a wallet address." }, "Input too long.");
  const kA = addrKind(A0), kB = addrKind(B0);
  const flags = [];
  if (kA === "unknown" || kB === "unknown" || kA === "solana_badlen" || kB === "solana_badlen") {
    flags.push("One or both inputs are not a valid EVM (0x + 40 hex) or Solana (32-byte base58) address.");
    return finish(50, flags, { CAUTION: "Hmm. 🤔 One of these is not a valid wallet address. Check for missing or extra characters." }, "Types: " + kA + " vs " + kB + ".");
  }
  if (kA !== kB) {
    flags.push("One address is EVM (" + kA + ") and the other is Solana (" + kB + "). They are different kinds of chains.");
    return finish(80, flags, { STOP: "STOP! 🛑 These are addresses for different kinds of blockchains. Do not send." }, "Types: " + kA + " vs " + kB + ".");
  }
  const evm = kA === "evm";
  const A = evm ? A0.toLowerCase() : A0, B = evm ? B0.toLowerCase() : B0;
  const d = diffSegments(A, B);
  const view = { kind: kA, saved: d.a, candidate: d.b, prefix: d.prefix, suffix: d.suffix, diffCount: d.diffCount };
  const edgeP = evm ? Math.max(0, d.prefix - 2) : d.prefix; // ignore the "0x" prefix for EVM
  if (A === B) {
    flags.push("Every character matches.");
    return finish(0, flags, { LOOKS_OFFICIAL: "Match! ✅ Both addresses are exactly the same." + (evm && A0 !== B0 ? " (Only the capital letters differ, which does not change an EVM address.)" : "") }, "Exact " + kA + " match (" + A.length + " characters).", { view });
  }
  const lookalike = edgeP >= 3 && d.suffix >= 3;
  const partial = (edgeP >= 4 || d.suffix >= 4);
  let score, plain;
  if (lookalike) {
    score = 95;
    flags.push("Classic address-poisoning pattern: the first " + edgeP + " and last " + d.suffix + " characters match, but " + d.diffCount + " character(s) in the middle are different.");
    flags.push("Scammers send tiny 'dust' transfers from lookalike addresses so the fake one shows up in your history. Always copy addresses from your own address book, never from transaction history.");
    plain = "STOP! 🛑 These addresses only LOOK the same. The start and end match, but the middle is different. This is the classic address-poisoning trick. Do NOT send.";
  } else if (partial) {
    score = 60;
    flags.push("The addresses share " + (edgeP >= 4 ? "the first " + edgeP : "the last " + d.suffix) + " characters but differ elsewhere (" + d.diffCount + " differences).");
    plain = "Careful. ⚠️ These addresses are different, and part of them looks alike. Compare every character before sending.";
  } else {
    score = 45;
    flags.push("The addresses are different (" + d.diffCount + " characters differ).");
    plain = "These are different addresses. ⚠️ If you expected them to be the same, do not send. Only send if you know this other address is correct.";
  }
  const tech = kA + " comparison: prefix match " + d.prefix + " chars, suffix match " + d.suffix + " chars, " + d.diffCount + " differing positions, lengths " + A.length + "/" + B.length + ".";
  return finish(score, flags, { STOP: plain, CAUTION: plain, LOOKS_OFFICIAL: plain }, tech, { view });
}

// ---------- Tab 5: Bridge & Canonical Token Lookup ----------
const ADDR_INDEX = (() => {
  const idx = new Map();
  for (const [tkr, rows] of Object.entries(CANONICAL_TOKENS)) for (const [chain, addr, note] of rows) {
    const key = addr.startsWith("0x") ? addr.toLowerCase() : addr;
    if (!idx.has(key)) idx.set(key, []);
    idx.get(key).push({ ticker: tkr, chain, addr, note });
  }
  return idx;
})();
function tokenRowsText(tkr) { return CANONICAL_TOKENS[tkr].map(r => r[0] + ": " + r[1] + " (" + r[2] + ")").join("\n"); }
function normTicker(s) {
  const t = s.trim().replace(/^\$/, "").toLowerCase();
  for (const k of Object.keys(CANONICAL_TOKENS)) if (k.replace(/^\$/, "").toLowerCase() === t) return k;
  return null;
}
function nearCanonical(addr) {
  const evm = addr.startsWith("0x");
  const a = evm ? addr.toLowerCase() : addr;
  let best = null;
  for (const [key, rows] of ADDR_INDEX.entries()) {
    if (key.startsWith("0x") !== evm || key === a) continue;
    const d = diffSegments(key, a);
    const edgeP = evm ? d.prefix - 2 : d.prefix;
    const dist = levenshtein(key, a);
    const lookalike = (edgeP >= 3 && d.suffix >= 3) || dist <= 3 || edgeP >= 8 || d.suffix >= 8 || (edgeP >= 5 && d.suffix >= 2) || (d.suffix >= 5 && edgeP >= 2);
    if (lookalike && (!best || dist < best.dist)) best = { key, rows, dist, prefix: edgeP, suffix: d.suffix, view: d };
  }
  return best;
}
function checkBridgeAndToken(input) {
  if (detectSecret(input)) return secretStop();
  const raw = String(input || "").trim();
  if (!raw) return { verdict: "HELP", score: 0, plain: "Paste a bridge link, a token ticker (like USDC), or a token contract address.", flags: [], tech: "" };
  const flags = [];
  const big = oversized(raw, flags);
  const text = sliceForCheck(raw);

  // 0) bare IP literal (possibly disguised)
  const bareIp = ipLiteralKind(raw.replace(/^\[|\]$/g, "").toLowerCase());
  const looksAddr = /^0x[0-9a-fA-F]{40}$/.test(raw) || (/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(raw) && (b58decode(raw) || []).length === 32);
  if (bareIp && !looksAddr && !raw.includes("/")) {
    flags.push((bareIp.kind === "noncanonical_ipv4" ? "Disguised" : "Raw") + " IP address (" + clean(raw, 40) + "). Real bridges NEVER use raw or disguised IP addresses.");
    return finish(95, flags, { STOP: "STOP! 🛑 This is a raw or disguised IP address, not a real bridge site." }, "IP literal kind: " + bareIp.kind + ".", { mode: "ip" });
  }
  const tk = raw.length <= 12 ? normTicker(raw) : null;
  if (tk) {
    const rows = CANONICAL_TOKENS[tk];
    flags.push("Always match the FULL contract address, not just the ticker. Fake tokens can use the same name.");
    return finish(0, flags, { LOOKS_OFFICIAL: "Here are the official " + tk + " contracts. ✅ Copy the one for YOUR chain and compare every character." },
      "Canonical " + tk + " contracts:\n" + tokenRowsText(tk), { mode: "ticker", rows });
  }
  // 2) contract address / mint
  const addrTok = (text.match(/0x[0-9a-fA-F]{40}(?![0-9a-fA-F])/) || [])[0] || (text.match(/(?:^|[^1-9A-HJ-NP-Za-km-z])([1-9A-HJ-NP-Za-km-z]{32,44})(?![1-9A-HJ-NP-Za-km-z])/) || [])[1];
  if (addrTok && (addrTok.startsWith("0x") || (b58decode(addrTok) || []).length === 32) && !text.includes("/") && !/\.[a-z]{2,}/i.test(text.replace(addrTok, ""))) {
    const key = addrTok.startsWith("0x") ? addrTok.toLowerCase() : addrTok;
    if (ADDR_INDEX.has(key)) {
      const rows = ADDR_INDEX.get(key);
      const label = rows.map(r => r.ticker + " on " + r.chain).join(", ");
      flags.push("Exact match with the official registry: " + label + ".");
      if (big) return finish(25, flags, { CAUTION: "Careful. ⚠️ Part of this very long input matches the official " + rows[0].ticker + " contract, but the whole input could NOT be checked, so it can NOT be marked safe." },
        rows.map(r => r.ticker + " | " + r.chain + " | " + r.addr + " | " + r.note).join("\n"), { mode: "address", canonical: true, oversized: true });
      return finish(0, flags, { LOOKS_OFFICIAL: "Official contract. ✅ This is the real " + rows[0].ticker + " (" + rows.map(r => r.chain).join(", ") + ")." },
        rows.map(r => r.ticker + " | " + r.chain + " | " + r.addr + " | " + r.note).join("\n"), { mode: "address", canonical: true });
    }
    if (BRIDGED_VARIANTS[key]) {
      flags.push(BRIDGED_VARIANTS[key] + ".");
      flags.push("It is a real bridged token, but not the native issuer contract. Make sure the app or person meant this version.");
      return finish(35, flags, { CAUTION: "Careful. ⚠️ This is an older bridged version, not the native official contract. Check which one you were promised." }, "Known bridged variant: " + BRIDGED_VARIANTS[key], { mode: "address" });
    }
    const near = nearCanonical(addrTok);
    if (near) {
      const r = near.rows[0];
      flags.push("LOOKALIKE of official " + r.ticker + " on " + r.chain + "! Start/end characters match, but it is NOT the official contract.");
      flags.push("Official " + r.ticker + " (" + r.chain + "): " + r.addr);
      const d = near.view;
      return finish(95, flags, { STOP: "STOP! 🛑 This contract PRETENDS to be " + r.ticker + ". It looks similar but it is a different, fake contract. Do not buy or trust it." },
        "Compared with " + r.addr + ": prefix match " + d.prefix + ", suffix match " + d.suffix + ", edit distance " + near.dist + ".",
        { mode: "address", spoof: true, view: { kind: addrTok.startsWith("0x") ? "evm" : "solana", saved: d.a, candidate: d.b, prefix: d.prefix, suffix: d.suffix, diffCount: d.diffCount } });
    }
    flags.push("Not in our official registry (USDC, USDT, WBTC, WETH, cbBTC, WSOL, JitoSOL, mSOL, stETH, wstETH, $CCAT).");
    flags.push("If someone told you this is one of those tokens, STOP. Otherwise, check it on the official project site or a trusted explorer.");
    return finish(40, flags, { CAUTION: "Unknown contract. ⚠️ This is not one of the official major tokens we know. If someone said it was USDC, $CCAT, etc., it is fake." },
      "Address " + clean(addrTok, 50) + " not found in canonical registry.", { mode: "address" });
  }
  // 3) bridge URL / text
  let score = textSignals(text, flags);
  const urls = extractUrls(text);
  // v1.0.2 (K2 optional): blob: scheme added (e.g. a blob link that wraps an official bridge address).
  if (/\b(?:javascript|vbscript|blob)\s*:|\bdata\s*:\s*(?:text\/html|application)/i.test(text)) { flags.push("Dangerous link type (javascript: / blob: / data:) that can run code inside a page."); score = Math.max(score, 90); }
  if (!urls.length) {
    const maybeTicker = raw.length <= 20 && /^\$?[a-z0-9.]+$/i.test(raw);
    flags.push(maybeTicker ? "Unknown ticker. Supported: " + Object.keys(CANONICAL_TOKENS).join(", ") + "." : "Could not find a link, ticker, or contract address.");
    score = Math.max(score, 30);
  }
  for (const u of urls) {
    const host = u.host;
    const ip = ipLiteralKind(host);
    if (ip) { score = Math.max(score, 95); flags.push((ip.kind === "noncanonical_ipv4" ? "Disguised" : "Raw") + " IP address (" + clean(host, 40) + "). Real bridges NEVER use raw or disguised IP addresses."); continue; }
    const ob = officialBridgeFor(host);
    // v1.0.1 (K2 HIGH 1): check the URL scheme BEFORE accepting an official bridge host.
    const sch = (u.scheme || "").toLowerCase();
    if (sch && sch !== "https" && sch !== "http") {
      if (["javascript", "data", "vbscript", "blob", "file", "about"].includes(sch)) {
        score = Math.max(score, 90); flags.push("Dangerous link type (" + clean(sch, 12) + ":) that can run code or open local files" + (ob ? ", even though it mentions the official " + ob + " site" : "") + ".");
      } else { score = Math.max(score, 40); flags.push("Unusual link type (" + clean(sch, 12) + ":), not a normal https web link."); }
      continue;
    }
    if (ob) {
      if (u.userinfo) { score = Math.max(score, 85); flags.push("The link hides the real site after an @ sign."); }
      else if (sch === "http") { score = Math.max(score, 25); flags.push("Official " + ob + " site: " + clean(host, 60) + ", but it uses plain http (not https), so it could be tampered with on the way. Use the secure https address instead."); }
      else flags.push("Official " + ob + " site: " + clean(host, 60) + ".");
      continue;
    }
    const r = analyzeHost(u, "bridge");
    let s = r.score;
    const flat = skeleton(host);
    const bridgeKw = /(bridge|portal)/.test(flat);
    if (bridgeKw && s < 70 && !isSharedHosting(host)) { s = Math.max(s, 60); r.flags.push("Uses the word 'bridge'/'portal' but is not on our official bridge list."); }
    if (!r.official && s < 30) s = 30;
    score = Math.max(score, s);
    for (const f of r.flags) if (!flags.includes(f)) flags.push(f);
  }
  if (big) score = Math.max(score, 25);
  const plain = score >= 70 ? "STOP! 🛑 This looks like a fake bridge or claim site. Do not connect your wallet. Use only the official bridge address you type yourself."
    : score >= 25 ? "Careful. ⚠️ This is not on our list of official bridges. Find the bridge link from the project's official site or docs."
    : "Looks official. ✅ This is a known official bridge site. Still check the address bar before connecting your wallet.";
  const tech = "Official bridges: " + Object.entries(OFFICIAL_BRIDGES).map(([b, d]) => b + " (" + d.join(", ") + ")").join("; ") + ". Risk " + Math.min(100, score) + "/100.";
  return finish(score, flags, { STOP: plain, CAUTION: plain, LOOKS_OFFICIAL: plain }, tech, { mode: "url" });
}

const CostcoCatSafetyHub = { version: HUB_VERSION, detectSecret, checkLinkAndMeeting, checkAirdropAndEip712, decodeCalldata, compareAddresses, checkBridgeAndToken, ipLiteralKind };
if (typeof globalThis !== "undefined") globalThis.CostcoCatSafetyHub = CostcoCatSafetyHub;
