// Costco Cat Safety Check - pure, read-only domain lookup logic.
// Shared by the background service worker, the popup, and the Node test suite.
// No DOM access, no network calls, no page access: it only hashes strings and
// binary-searches the bundled local index.
//
// Index format (see scripts/build_phishing_index.py):
//   data/phishing_hashes.bin : sorted unique 64-bit big-endian SHA-256 prefixes (8 bytes each)
//   data/path_hashes.bin     : same format, for "host/path" entries (sites.google.com/...)
//   data/rules.json          : allowlist, sharedHostingRoots, protectedBrands
// Normalization used when the index was built: lowercase, strip trailing dot(s), strip leading "www.".

export const OFFICIAL_CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH";
export const OFFICIAL_SITE = "https://costcocat.com";

// NOT_LISTED = neutral: not on the phishing list, not a lookalike, but NOT on the verified
// allowlist either. SAFE is reserved for the official costcocat.com site and allowlisted domains.
export const VERDICT = Object.freeze({ SAFE: "SAFE", NOT_LISTED: "NOT_LISTED", WARN: "WARN", SCAM: "SCAM", NA: "NA" });

export const NOT_LISTED_MESSAGE =
  "Not on our phishing list or official allowlist \u2014 double-check the URL before connecting a wallet.";

export const BADGE = Object.freeze({
  SAFE: { text: "SAFE", color: "#1E8E3E" },
  NOT_LISTED: { text: "INFO", color: "#64748B" },
  WARN: { text: "WARN", color: "#E8A317" },
  SCAM: { text: "SCAM", color: "#D93025" },
  NA: { text: "", color: "#9AA0A6" },
});

/** Normalize a hostname exactly like build_phishing_index.py normalize_host(). */
export function normalizeHost(raw) {
  let h = String(raw ?? "").trim().toLowerCase();
  h = h.replace(/\.+$/, "");
  if (h.startsWith("www.")) h = h.slice(4);
  return h;
}

/**
 * Parse a tab URL or a user-typed domain/URL into { host, path } (path lowercased,
 * percent-decoded when possible, trailing slashes removed), or { unsupported } / null.
 */
export function parseTarget(input) {
  let s = String(input ?? "").trim();
  if (!s) return null;
  const hasScheme = /^[a-z][a-z0-9+.-]*:\/\//i.test(s) || /^[a-z][a-z0-9+.-]*:(?!\d)/i.test(s);
  if (!hasScheme) s = "https://" + s.replace(/^\/+/, "");
  let u;
  try {
    u = new URL(s);
  } catch {
    return null;
  }
  if (u.protocol !== "http:" && u.protocol !== "https:") {
    return { unsupported: true, protocol: u.protocol };
  }
  const host = normalizeHost(u.hostname);
  if (!host) return null;
  let path = u.pathname || "/";
  try {
    path = decodeURIComponent(path);
  } catch {
    /* keep the raw path if it has bad escapes */
  }
  path = path.toLowerCase().replace(/\/+$/, "");
  return { host, path, protocol: u.protocol };
}

export function isIpAddress(host) {
  if (/^\d{1,3}(\.\d{1,3}){3}$/.test(host)) return true;
  if (host.startsWith("[") && host.endsWith("]")) return true;
  return false;
}

/**
 * The hostname plus every parent domain, most specific first.
 * "a.b.bad.xyz" -> ["a.b.bad.xyz", "b.bad.xyz", "bad.xyz"]. Single labels are never returned.
 * IP addresses return only themselves.
 */
export function hostChain(host) {
  const h = normalizeHost(host);
  if (!h) return [];
  if (isIpAddress(h)) return [h];
  const labels = h.split(".").filter(Boolean);
  const out = [];
  for (let i = 0; i < labels.length - 1; i++) out.push(labels.slice(i).join("."));
  return out;
}

/** Local / loopback host names and addresses (never SAFE). */
export function isLocalHost(host) {
  const h = normalizeHost(host);
  if (!h) return false;
  if (h === "localhost" || h.endsWith(".localhost")) return true;
  if (h === "[::1]" || h === "::1" || h === "0.0.0.0") return true;
  if (/^127\.\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(h)) return true;
  return false;
}

/** First 8 bytes of SHA-256(text), big-endian, as a BigInt (JS numbers cannot hold 64 bits exactly). */
export async function sha256Prefix64(text) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return new DataView(digest).getBigUint64(0, false);
}

/** Wrap a sorted 8-byte-per-entry buffer for binary search. */
export function makeIndex(buffer) {
  const buf = buffer instanceof ArrayBuffer
    ? buffer
    : buffer.buffer.slice(buffer.byteOffset, buffer.byteOffset + buffer.byteLength);
  if (buf.byteLength % 8 !== 0) throw new Error("Hash index length is not a multiple of 8 bytes");
  return { view: new DataView(buf), size: buf.byteLength / 8 };
}

export function indexHas(index, value) {
  let lo = 0;
  let hi = index.size - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >>> 1;
    const v = index.view.getBigUint64(mid * 8, false);
    if (v === value) return true;
    if (v < value) lo = mid + 1;
    else hi = mid - 1;
  }
  return false;
}

export async function indexHasText(index, text) {
  return indexHas(index, await sha256Prefix64(text));
}

export function levenshtein(a, b) {
  if (a === b) return 0;
  if (!a.length) return b.length;
  if (!b.length) return a.length;
  let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
    }
    prev = cur;
  }
  return prev[b.length];
}

function isSameOrSubdomainOf(host, domain) {
  return host === domain || host.endsWith("." + domain);
}

// ---- BEGIN generated from phase11a_lookalike/lookalike_v2.py by tools_export_brands_js.py ----
export const V2_BRANDS = [
  {
    "brand": "pump.fun",
    "officialDomains": [
      "pump.fun"
    ],
    "tokens": [
      "pumpfun",
      "pump"
    ],
    "weak": [
      "pump"
    ],
    "guard": [
      "pumpkin",
      "pumpspot",
      "pumpingiron",
      "waterpump",
      "heatpump",
      "fuelpump",
      "sumppump"
    ]
  },
  {
    "brand": "Hyperliquid",
    "officialDomains": [
      "hyperliquid.xyz"
    ],
    "tokens": [
      "hyperliquid"
    ]
  },
  {
    "brand": "Phantom",
    "officialDomains": [
      "phantom.app",
      "phantom.com"
    ],
    "tokens": [
      "phantom"
    ],
    "weak": [
      "phantom"
    ],
    "guard": [
      "phantomjs",
      "phantomopera",
      "phantomoftheopera"
    ]
  },
  {
    "brand": "Solflare",
    "officialDomains": [
      "solflare.com"
    ],
    "tokens": [
      "solflare"
    ]
  },
  {
    "brand": "Backpack",
    "officialDomains": [
      "backpack.app",
      "backpack.exchange"
    ],
    "tokens": [
      "backpack"
    ],
    "weak": [
      "backpack"
    ],
    "guard": [
      "backpacker",
      "backpacking",
      "backpacks"
    ]
  },
  {
    "brand": "MetaMask",
    "officialDomains": [
      "metamask.io"
    ],
    "tokens": [
      "metamask"
    ]
  },
  {
    "brand": "Rabby",
    "officialDomains": [
      "rabby.io"
    ],
    "tokens": [
      "rabbywallet",
      "rabby"
    ]
  },
  {
    "brand": "Ledger",
    "officialDomains": [
      "ledger.com"
    ],
    "tokens": [
      "ledgerwallet",
      "ledgerlive",
      "ledger"
    ],
    "weak": [
      "ledger"
    ],
    "guard": [
      "ledgergate",
      "ledgerstone"
    ]
  },
  {
    "brand": "Trezor",
    "officialDomains": [
      "trezor.io"
    ],
    "tokens": [
      "trezor"
    ]
  },
  {
    "brand": "Coinbase",
    "officialDomains": [
      "coinbase.com",
      "wallet.coinbase.com",
      "base.org"
    ],
    "tokens": [
      "coinbasewallet",
      "coinbase"
    ]
  },
  {
    "brand": "Trust Wallet",
    "officialDomains": [
      "trustwallet.com"
    ],
    "tokens": [
      "trustwallet"
    ]
  },
  {
    "brand": "Jupiter",
    "officialDomains": [
      "jup.ag",
      "jupiter.ag"
    ],
    "tokens": [
      "jupiter",
      "jup"
    ],
    "weak": [
      "jupiter"
    ],
    "guard": [
      "jupiterplus"
    ]
  },
  {
    "brand": "Raydium",
    "officialDomains": [
      "raydium.io"
    ],
    "tokens": [
      "raydium"
    ]
  },
  {
    "brand": "Orca",
    "officialDomains": [
      "orca.so"
    ],
    "tokens": [
      "orca"
    ],
    "weak": [
      "orca"
    ],
    "guard": [
      "orcas",
      "orcacard",
      "orcasound",
      "orcamedia"
    ]
  },
  {
    "brand": "Meteora",
    "officialDomains": [
      "meteora.ag"
    ],
    "tokens": [
      "meteora"
    ]
  },
  {
    "brand": "Birdeye",
    "officialDomains": [
      "birdeye.so"
    ],
    "tokens": [
      "birdeye"
    ]
  },
  {
    "brand": "DexScreener",
    "officialDomains": [
      "dexscreener.com"
    ],
    "tokens": [
      "dexscreener"
    ]
  },
  {
    "brand": "Tensor",
    "officialDomains": [
      "tensor.trade"
    ],
    "tokens": [
      "tensor"
    ],
    "weak": [
      "tensor"
    ],
    "guard": [
      "tensorflow",
      "tensorwave",
      "tensors"
    ]
  },
  {
    "brand": "Magic Eden",
    "officialDomains": [
      "magiceden.io",
      "magiceden.us"
    ],
    "tokens": [
      "magiceden"
    ]
  },
  {
    "brand": "Drift",
    "officialDomains": [
      "drift.trade"
    ],
    "tokens": [
      "drift"
    ],
    "weak": [
      "drift"
    ],
    "guard": [
      "driftwood",
      "drifters",
      "drifting",
      "driftaway",
      "drifts"
    ]
  },
  {
    "brand": "Kamino",
    "officialDomains": [
      "kamino.finance"
    ],
    "tokens": [
      "kamino"
    ]
  },
  {
    "brand": "marginfi",
    "officialDomains": [
      "marginfi.com"
    ],
    "tokens": [
      "marginfi"
    ]
  },
  {
    "brand": "Axiom",
    "officialDomains": [
      "axiom.trade"
    ],
    "tokens": [
      "axiom"
    ],
    "weak": [
      "axiom"
    ],
    "guard": [
      "axioms",
      "axiomatic"
    ]
  },
  {
    "brand": "Photon",
    "officialDomains": [
      "photon-sol.tinyastro.io"
    ],
    "tokens": [
      "photon"
    ],
    "weak": [
      "photon"
    ],
    "guard": [
      "photonics",
      "photonic",
      "photons",
      "photonstar"
    ]
  },
  {
    "brand": "BullX",
    "officialDomains": [
      "bullx.io"
    ],
    "tokens": [
      "bullx"
    ]
  },
  {
    "brand": "GMGN",
    "officialDomains": [
      "gmgn.ai"
    ],
    "tokens": [
      "gmgn"
    ]
  },
  {
    "brand": "Uniswap",
    "officialDomains": [
      "uniswap.org"
    ],
    "tokens": [
      "uniswap"
    ]
  },
  {
    "brand": "Aave",
    "officialDomains": [
      "aave.com"
    ],
    "tokens": [
      "aave"
    ]
  },
  {
    "brand": "OpenSea",
    "officialDomains": [
      "opensea.io",
      "opensea.com"
    ],
    "tokens": [
      "opensea"
    ]
  },
  {
    "brand": "Binance",
    "officialDomains": [
      "binance.com",
      "binance.us"
    ],
    "tokens": [
      "binance"
    ]
  },
  {
    "brand": "OKX",
    "officialDomains": [
      "okx.com"
    ],
    "tokens": [
      "okxwallet",
      "okx"
    ]
  },
  {
    "brand": "Bybit",
    "officialDomains": [
      "bybit.com"
    ],
    "tokens": [
      "bybit"
    ]
  },
  {
    "brand": "Kraken",
    "officialDomains": [
      "kraken.com"
    ],
    "tokens": [
      "kraken"
    ],
    "weak": [
      "kraken"
    ],
    "guard": [
      "krakens"
    ]
  },
  {
    "brand": "Solscan",
    "officialDomains": [
      "solscan.io"
    ],
    "tokens": [
      "solscan"
    ]
  },
  {
    "brand": "RugCheck",
    "officialDomains": [
      "rugcheck.xyz"
    ],
    "tokens": [
      "rugcheck"
    ]
  },
  {
    "brand": "Costco Cat",
    "officialDomains": [
      "costcocat.com",
      "costcopussycat.com"
    ],
    "tokens": [
      "costcopussycat",
      "costcocat"
    ]
  }
];
export const V2_CONFUSABLES = Object.freeze({
  "а": "a",
  "ɑ": "a",
  "α": "a",
  "à": "a",
  "á": "a",
  "â": "a",
  "ä": "a",
  "ã": "a",
  "å": "a",
  "ь": "b",
  "б": "b",
  "в": "b",
  "ʙ": "b",
  "β": "b",
  "с": "c",
  "ϲ": "c",
  "ς": "c",
  "ć": "c",
  "č": "c",
  "ç": "c",
  "ԁ": "d",
  "ɗ": "d",
  "đ": "d",
  "е": "e",
  "ё": "e",
  "ε": "e",
  "ҽ": "e",
  "є": "e",
  "℮": "e",
  "é": "e",
  "è": "e",
  "ê": "e",
  "ë": "e",
  "ɡ": "g",
  "ɢ": "g",
  "ğ": "g",
  "һ": "h",
  "ʜ": "h",
  "н": "h",
  "і": "i",
  "ї": "i",
  "ι": "i",
  "ӏ": "i",
  "í": "i",
  "ì": "i",
  "î": "i",
  "ï": "i",
  "ı": "i",
  "ɪ": "i",
  "ј": "j",
  "ʝ": "j",
  "к": "k",
  "κ": "k",
  "ĸ": "k",
  "ʟ": "l",
  "ɭ": "l",
  "ł": "l",
  "м": "m",
  "ϻ": "m",
  "ṃ": "m",
  "п": "n",
  "ո": "n",
  "η": "n",
  "ñ": "n",
  "ń": "n",
  "о": "o",
  "ο": "o",
  "օ": "o",
  "ө": "o",
  "ǿ": "o",
  "ø": "o",
  "ó": "o",
  "ò": "o",
  "ô": "o",
  "ö": "o",
  "õ": "o",
  "σ": "o",
  "р": "p",
  "ρ": "p",
  "ҏ": "p",
  "ԛ": "q",
  "գ": "q",
  "г": "r",
  "ʀ": "r",
  "ɼ": "r",
  "ѕ": "s",
  "ʂ": "s",
  "ś": "s",
  "š": "s",
  "ş": "s",
  "т": "t",
  "τ": "t",
  "ţ": "t",
  "ť": "t",
  "υ": "u",
  "ц": "u",
  "ú": "u",
  "ù": "u",
  "û": "u",
  "ü": "u",
  "ս": "u",
  "ν": "v",
  "ѵ": "v",
  "ʋ": "v",
  "ԝ": "w",
  "ѡ": "w",
  "ω": "w",
  "ɯ": "w",
  "х": "x",
  "χ": "x",
  "ҳ": "x",
  "у": "y",
  "ұ": "u",
  "γ": "y",
  "ү": "y",
  "ý": "y",
  "ÿ": "y",
  "ӯ": "y",
  "ʐ": "z",
  "ż": "z",
  "ž": "z",
  "ź": "z"
});
export const V2_LEET = Object.freeze({
  "0": "o",
  "1": "i",
  "l": "i",
  "|": "i",
  "!": "i",
  "3": "e",
  "4": "a",
  "5": "s",
  "7": "t",
  "@": "a",
  "$": "s",
  "€": "e",
  "£": "l"
});
export const V2_BENIGN_DOMAINS = new Set([
  "axiom.com",
  "backpacker.com",
  "drift.com",
  "jupiter.com",
  "kraken.com",
  "ledger-enquirer.com",
  "ledger.com",
  "orca-sound.org",
  "orca.com",
  "phantom.com",
  "phantomjs.org",
  "photon.com",
  "pumpkin.com",
  "tenor.com",
  "tensor.com",
  "tensorflow.org",
  "tremorhub.com",
  "waterpump.org"
]);
export const V2_BAIT_WORDS = [
  "claim",
  "airdrop",
  "connect",
  "verify",
  "validate",
  "reward",
  "rewards",
  "bonus",
  "gift",
  "giveaway",
  "restore",
  "recover",
  "recovery",
  "unlock",
  "sync",
  "support",
  "whitelist",
  "presale",
  "drainer",
  "wallet",
  "login",
  "signin",
  "secure",
  "security",
  "update",
  "migrate",
  "migration",
  "auth",
  "kyc",
  "refund",
  "mint",
  "download",
  "extension",
  "app",
  "official",
  "portal",
  "help",
  "fix",
  "bridge",
  "swap",
  "staking",
  "stake",
  "promo",
  "live",
  "web",
  "online",
  "desktop",
  "mobile",
  "apk",
  "ios",
  "android"
];
export const V2_STRONG_BAIT = [
  "claim",
  "airdrop",
  "connect",
  "verify",
  "validate",
  "reward",
  "rewards",
  "bonus",
  "gift",
  "giveaway",
  "restore",
  "recover",
  "recovery",
  "unlock",
  "sync",
  "support",
  "whitelist",
  "presale",
  "drainer",
  "wallet",
  "login",
  "signin",
  "secure",
  "security",
  "update",
  "migrate",
  "migration",
  "auth",
  "kyc",
  "refund",
  "download",
  "extension",
  "official",
  "portal",
  "help",
  "fix",
  "bridge",
  "staking",
  "stake",
  "promo",
  "apk",
  "android"
];
export const V2_RISKY_TLDS = new Set([
  "bond",
  "buzz",
  "cam",
  "cfd",
  "click",
  "cyou",
  "fit",
  "fun",
  "icu",
  "live",
  "lol",
  "monster",
  "mov",
  "online",
  "quest",
  "rest",
  "sbs",
  "site",
  "top",
  "work",
  "xyz",
  "zip"
]);
export const V2_MULTI_SUFFIXES = new Set([
  "ac.uk",
  "co.id",
  "co.il",
  "co.in",
  "co.jp",
  "co.ke",
  "co.kr",
  "co.nz",
  "co.uk",
  "co.za",
  "com.ar",
  "com.au",
  "com.bd",
  "com.br",
  "com.cn",
  "com.co",
  "com.ec",
  "com.eg",
  "com.hk",
  "com.mx",
  "com.my",
  "com.ng",
  "com.pe",
  "com.ph",
  "com.pk",
  "com.pl",
  "com.sa",
  "com.sg",
  "com.tr",
  "com.tw",
  "com.ua",
  "com.ve",
  "com.vn",
  "gov.uk",
  "me.uk",
  "ne.jp",
  "net.au",
  "net.br",
  "net.cn",
  "net.in",
  "or.jp",
  "org.au",
  "org.cn",
  "org.in",
  "org.nz",
  "org.uk",
  "org.za"
]);
// ---- END generated ----


// ======================= Phase 11A lookalike engine v2 (ported from lookalike_v2.py) =======================
// Catches plural / extra-letter / doubled-letter / typo lookalikes even with a different ending
// (pumps.fan, pumpp.fun), brand+ending mashups with the ending swapped (pump-fun.io, pumpdotfun.com),
// combosquats (metamask-verify.com, phantom-wallet-verify.com) and homoglyph / Punycode copies
// (hyper1iquid.xyz, phant0m.app, xn--...). Pure string logic: no network, no DOM.

const PUNY_BASE = 36, PUNY_TMIN = 1, PUNY_TMAX = 26, PUNY_SKEW = 38, PUNY_DAMP = 700, PUNY_INITIAL_BIAS = 72, PUNY_INITIAL_N = 128;

function punyDigit(cp) {
  if (cp - 48 < 10) return cp - 22;
  if (cp - 65 < 26) return cp - 65;
  if (cp - 97 < 26) return cp - 97;
  return PUNY_BASE;
}
function punyAdapt(delta, numPoints, firstTime) {
  let k = 0;
  delta = firstTime ? Math.floor(delta / PUNY_DAMP) : delta >> 1;
  delta += Math.floor(delta / numPoints);
  while (delta > ((PUNY_BASE - PUNY_TMIN) * PUNY_TMAX) >> 1) {
    delta = Math.floor(delta / (PUNY_BASE - PUNY_TMIN));
    k += PUNY_BASE;
  }
  return k + Math.floor(((PUNY_BASE - PUNY_TMIN + 1) * delta) / (delta + PUNY_SKEW));
}
/** Decode one Punycode label (without the "xn--" prefix). Throws on bad input. */
export function decodePunycodeLabel(input) {
  const output = [];
  let n = PUNY_INITIAL_N, i = 0, bias = PUNY_INITIAL_BIAS;
  const basic = input.lastIndexOf("-");
  for (let j = 0; j < basic; ++j) {
    const c = input.charCodeAt(j);
    if (c >= 0x80) throw new Error("bad punycode");
    output.push(c);
  }
  for (let index = basic > 0 ? basic + 1 : 0; index < input.length; ) {
    const oldi = i;
    for (let w = 1, k = PUNY_BASE; ; k += PUNY_BASE) {
      if (index >= input.length) throw new Error("bad punycode");
      const digit = punyDigit(input.charCodeAt(index++));
      if (digit >= PUNY_BASE) throw new Error("bad punycode");
      i += digit * w;
      const t = k <= bias ? PUNY_TMIN : (k >= bias + PUNY_TMAX ? PUNY_TMAX : k - bias);
      if (digit < t) break;
      w *= PUNY_BASE - t;
    }
    const out = output.length + 1;
    bias = punyAdapt(i - oldi, out, oldi === 0);
    n += Math.floor(i / out);
    i %= out;
    output.splice(i++, 0, n);
  }
  return String.fromCodePoint(...output);
}

const V2_DOT_CHARS = { "\u3002": ".", "\uff0e": ".", "\uff61": "." };

/** Lower-case, map unicode dots, decode Punycode labels -> { host, punycode } */
export function decodeHostV2(host) {
  let h = String(host || "").trim().toLowerCase().replace(/\.+$/, "");
  for (const [k, v] of Object.entries(V2_DOT_CHARS)) h = h.split(k).join(v);
  const punycode = h.includes("xn--");
  const out = h.split(".").map((label) => {
    if (!label.startsWith("xn--")) return label;
    try { return decodePunycodeLabel(label.slice(4)); } catch { return label; }
  });
  return { host: out.join("."), punycode };
}

const skeletonCache = new Map();
/** Confusable skeleton: same output for strings that look alike to a person. */
export function skeletonV2(input) {
  const key = String(input || "");
  const hit = skeletonCache.get(key);
  if (hit !== undefined) return hit;
  let s = key.toLowerCase().normalize("NFKC").normalize("NFKD");
  s = Array.from(s).filter((c) => !/\p{M}/u.test(c)).join("");
  s = Array.from(s).map((c) => V2_CONFUSABLES[c] || c).join("");
  s = s.normalize("NFKD");
  s = Array.from(s).filter((c) => !/\p{M}/u.test(c)).join("");
  s = Array.from(s).map((c) => V2_LEET[c] || c).join("");
  s = s.split("vv").join("w").split("rn").join("m");
  if (skeletonCache.size > 50000) skeletonCache.clear();
  skeletonCache.set(key, s);
  return s;
}

export function damerauV2(a, b) {
  const la = a.length, lb = b.length;
  const d = Array.from({ length: la + 1 }, () => new Array(lb + 1).fill(0));
  for (let i = 0; i <= la; i++) d[i][0] = i;
  for (let j = 0; j <= lb; j++) d[0][j] = j;
  for (let i = 1; i <= la; i++) {
    for (let j = 1; j <= lb; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
    }
  }
  return d[la][lb];
}

function isSameOrSubV2(host, domain) { return host === domain || host.endsWith("." + domain); }
function hasNonAscii(s) { return Array.from(s || "").some((c) => c.codePointAt(0) > 127); }
const isAlnum = (c) => !!c && /[\p{L}\p{N}]/u.test(c);

function baseDomainV2(host) {
  const parts = host.toLowerCase().replace(/^\.+|\.+$/g, "").split(".");
  if (parts.length >= 3 && V2_MULTI_SUFFIXES.has(parts.slice(-2).join("."))) return parts.slice(-3).join(".");
  return parts.slice(-2).join(".");
}

function sharedRootV2(host, rules) {
  const h = host.toLowerCase().replace(/\.+$/, "");
  let best = null;
  for (const r of (rules && rules.sharedHostingRoots) || []) {
    if ((h === r || h.endsWith("." + r)) && (best === null || r.length > best.length)) best = r;
  }
  return best;
}

function splitRegistrableV2(host, rules) {
  const h = host.toLowerCase().replace(/\.+$/, "");
  const sr = sharedRootV2(h, rules);
  if (sr) {
    if (h === sr) return { base: h, name: h.split(".")[0], suffix: h.split(".").slice(1).join("."), subs: [], shared: sr };
    const labels = h.slice(0, -(sr.length + 1)).split(".").filter(Boolean);
    return { base: labels[labels.length - 1] + "." + sr, name: labels[labels.length - 1], suffix: sr, subs: labels.slice(0, -1), shared: sr };
  }
  const base = baseDomainV2(h);
  const bp = base.split(".");
  const sub = h !== base && h.endsWith("." + base) ? h.slice(0, -(base.length + 1)) : "";
  return { base, name: bp[0], suffix: bp.slice(1).join("."), subs: sub.split(".").filter(Boolean), shared: null };
}

const collapseDoubles = (s) => s.replace(/(.)\1+/g, "$1");

function isDoubled(cand, tok) {
  if (cand.length !== tok.length + 1) return false;
  for (let i = 0; i < cand.length; i++) {
    if (((i > 0 && cand[i] === cand[i - 1]) || (i + 1 < cand.length && cand[i] === cand[i + 1])) && cand.slice(0, i) + cand.slice(i + 1) === tok) return true;
  }
  return false;
}
function fuzzyShortOk(cand, tok) {
  if (cand === tok) return "same";
  if (cand === tok + "s" || cand === tok + "es" || cand === tok + "z") return "plural";
  if (isDoubled(cand, tok)) return "doubled";
  return null;
}
function tokenVsName(tok, nameSk) {
  if (!nameSk) return null;
  if (nameSk === tok) return "same";
  if (tok.length < 5) return fuzzyShortOk(nameSk, tok);
  const d = damerauV2(nameSk, tok);
  const lim = tok.length >= 8 ? 2 : 1;
  if (d === 1) {
    if (tok.length === 5 && !(nameSk.length === tok.length + 1 && (isDoubled(nameSk, tok) || nameSk === tok + "s" || nameSk === "s" + tok))) return null;
    if (nameSk.length === tok.length + 1 && (nameSk === tok + "s" || nameSk === "s" + tok)) return "plural";
    if (isDoubled(nameSk, tok)) return "doubled";
    return "typo";
  }
  if (d === 2 && lim >= 2) return "typo2";
  if (tok.length >= 6 && collapseDoubles(nameSk) === collapseDoubles(tok)) return "doubled";
  return null;
}
const guardsOf = (b) => b.guard || [];
function guarded(b, nameSk, rawFlat) {
  return guardsOf(b).some((g) => nameSk.includes(skeletonV2(g)) || rawFlat.includes(g));
}
function stripGuards(b, s) {
  for (const g of guardsOf(b)) s = s.split(skeletonV2(g)).join("#");
  return s;
}
function dashedBounded(uni, dashed) {
  let i = uni.indexOf(dashed);
  while (i !== -1) {
    const before = i > 0 ? uni[i - 1] : ".";
    const j = i + dashed.length;
    const after = j < uni.length ? uni[j] : ".";
    if (!isAlnum(before) && !isAlnum(after)) return true;
    i = uni.indexOf(dashed, i + 1);
  }
  return false;
}
const baitSk = () => V2_BAIT_WORDS.map(skeletonV2);
function affixOk(rest, allowShort) {
  if (rest === "") return true;
  if (/^\d+$/.test(rest)) return true;
  for (const ws of baitSk()) if (rest === ws || rest.startsWith(ws) || rest.endsWith(ws)) return true;
  if (allowShort && rest.length <= 2) return true;
  return false;
}
function piecesWithAffix(piece, tsk, allowShort) {
  if (piece.length <= tsk.length) return false;
  if (piece.startsWith(tsk) && affixOk(piece.slice(tsk.length), allowShort)) return true;
  if (piece.endsWith(tsk) && affixOk(piece.slice(0, -tsk.length), allowShort)) return true;
  if (tsk.length >= 7) {
    for (const Lw of new Set([tsk.length - 1, tsk.length, tsk.length + 1])) {
      if (Lw >= piece.length || Lw < 5) continue;
      const head = piece.slice(0, Lw), tail = piece.slice(-Lw);
      if (damerauV2(head, tsk) <= 1 && affixOk(piece.slice(Lw), allowShort)) return true;
      if (damerauV2(tail, tsk) <= 1 && affixOk(piece.slice(0, -Lw), allowShort)) return true;
    }
  }
  return false;
}
function combosquat(b, partsAll, namePieces, ctrlLabels, hostScan, bait, strongBait) {
  const partsScan = partsAll.map((x) => stripGuards(b, x));
  const nameScan = namePieces.map((x) => stripGuards(b, x));
  const ctrlScan = ctrlLabels.map((x) => stripGuards(b, x));
  const weakSet = new Set(b.weak || []);
  for (const tok of b.tokens) {
    const tsk = skeletonV2(tok);
    const weak = weakSet.has(tok);
    if (tsk.length >= 5) {
      if (!weak) {
        if (hostScan.includes(tsk)) return "combo";
        for (const piece of ctrlScan) if (piecesWithAffix(piece, tsk, true)) return "combo";
      } else {
        for (const piece of partsScan) {
          if (piece === tsk && bait.length) return "combo";
          if (piecesWithAffix(piece, tsk, false)) return "combo";
        }
        if (hostScan.includes(tsk) && strongBait.length) return "combo";
      }
    } else {
      for (const piece of partsScan) {
        if (piece === tsk && !(weak && !bait.length)) return "combo";
        if (["plural", "doubled"].includes(fuzzyShortOk(piece, tsk))) return "combo";
        if (piece.length > tsk.length && (piece.startsWith(tsk) || piece.endsWith(tsk))) {
          const rest = piece.startsWith(tsk) ? piece.slice(tsk.length) : piece.slice(0, -tsk.length);
          if (V2_BAIT_WORDS.some((w) => { const ws = skeletonV2(w); return rest === ws || rest.startsWith(ws) || rest.endsWith(ws); })) return "combo";
          if (bait.length && (rest === "s" || rest === "es")) return "combo";
        }
      }
      for (const w of V2_STRONG_BAIT) {
        const ws = skeletonV2(w);
        if (hostScan.includes(tsk + ws) || hostScan.includes(ws + tsk)) return "combo";
      }
    }
  }
  return null;
}

const V2_OFFICIAL_ALL = new Set(V2_BRANDS.flatMap((b) => b.officialDomains));
function officialAnyV2(host) {
  for (const d of V2_OFFICIAL_ALL) if (isSameOrSubV2(host, d)) return d;
  return null;
}

function reasonTextV2(brand, official, kind, shown) {
  const off = official.length ? official.join(", ") : "the official site";
  const what = {
    homoglyph: "uses lookalike letters or symbols to copy",
    plural: "is a plural / extra-letter copy of",
    doubled: "is a doubled-letter copy of",
    typo: "is a one-letter typo copy of",
    typo2: "is a near-copy (two letter changes) of",
    combo: "uses the name of",
    mashup: "joins the name and ending of",
    embedded: "hides the real name of",
    tldswap: "copies the name of",
  }[kind] || "looks like";
  return "'" + shown + "' " + what + " " + brand + " but is NOT official";
}

/**
 * Lookalike engine v2. host = normalized hostname (punycode allowed).
 * Returns { lookalike, official, benign, brand, officialDomains, reason, kind } .
 */
export function lookalikeV2(host, rules) {
  const dec = decodeHostV2(host);
  const uni = dec.host;
  const res = { lookalike: false, official: null, benign: false, brand: null, officialDomains: [], reason: "", kind: null, unicodeHost: uni };
  if (!uni || !uni.includes(".") || isIpAddress(uni)) return res;
  const { base, name, suffix, subs, shared } = splitRegistrableV2(uni, rules || {});
  const off = officialAnyV2(uni);
  if (off) { res.official = off; return res; }

  const nameSk = skeletonV2(name).split("-").join("");
  const nameRawFlat = name.split("-").join("");
  const allLabels = subs.concat([name]);
  const partsSk = [];
  for (const x of allLabels) for (const q of x.split("-")) if (q) partsSk.push(skeletonV2(q));
  const hostFlatSk = skeletonV2(uni).split("-").join("").split(".").join("");
  const suffixSk = skeletonV2(suffix);
  const words = uni.toLowerCase();
  const bait = V2_BAIT_WORDS.filter((w) => words.includes(w));
  const strongBait = V2_STRONG_BAIT.filter((w) => words.includes(w));
  const matches = [];
  const add = (b, kind) => matches.push({ brand: b.brand, kind, official: b.officialDomains, text: reasonTextV2(b.brand, b.officialDomains, kind, uni) });

  for (const b of V2_BRANDS) {
    if (b.officialDomains.some((d) => isSameOrSubV2(uni, d))) continue;
    const officialTlds = new Set(b.officialDomains.filter((d) => d.includes(".")).map((d) => skeletonV2(d.split(".").slice(1).join("."))));
    const weakSet = new Set(b.weak || []);
    let found = null;

    // (a) official full domain inside the host, or dashed form (pump-fun) as a bounded word
    for (const d of b.officialDomains) {
      const dashed = d.split(".").join("-");
      if (uni.includes(d) && !isSameOrSubV2(uni, d)) { found = ["embedded", d]; break; }
      if (uni.includes(dashed) && !uni.includes(d) && dashedBounded(uni, dashed)) { found = ["mashup", dashed]; break; }
      const dsk = skeletonV2(d);
      const flatD = dsk.split(".").join("");
      const subFlat = subs.length ? skeletonV2(subs.join(".")).split(".").join("").split("-").join("") : "";
      if (flatD.length >= 6 && subFlat && subFlat.includes(flatD)) { found = ["embedded", d]; break; }
    }
    if (found) { add(b, found[0]); continue; }

    // (b) brand + its own ending mashed together, ending swapped
    let mashed = false;
    for (const d of b.officialDomains) {
      if (!d.includes(".")) continue;
      const on = d.split(".")[0], ot = d.split(".").slice(1).join(".");
      const onSk = skeletonV2(on), otSk = skeletonV2(ot.split(".").join(""));
      for (const jf of [onSk + otSk, onSk + "dot" + otSk]) {
        if (jf.length >= 6 && nameSk.startsWith(jf) && affixOk(nameSk.slice(jf.length), true)) mashed = true;
        else if (jf.length >= 6 && nameSk.endsWith(jf) && affixOk(nameSk.slice(0, -jf.length), true)) mashed = true;
      }
      if ((onSk + otSk).length >= 6 && subs.some((x) => skeletonV2(x).split("-").join("").includes(onSk + otSk))) mashed = true;
      if (onSk.length < 5 && partsSk.map((x) => x.split("-").join("")).includes(onSk + otSk)) mashed = true;
      if (weakSet.has(on) || onSk.length < 5) {
        if (nameSk === onSk && suffixSk !== skeletonV2(ot) && damerauV2(suffixSk, skeletonV2(ot)) <= 1 && !shared) found = ["tldswap", uni];
      }
    }
    if (mashed && !found) found = ["mashup", uni];
    if (found) { add(b, found[0]); continue; }

    const isGuarded = guarded(b, nameSk, nameRawFlat);

    // (c) registrable name vs each token
    for (const tok of b.tokens) {
      const tsk = skeletonV2(tok);
      const weak = weakSet.has(tok);
      const kind = tokenVsName(tsk, nameSk);
      if (kind && !isGuarded) {
        if (kind === "same") {
          const homoglyphRaw = nameRawFlat !== tok && skeletonV2(nameRawFlat) === tsk;
          if (homoglyphRaw || hasNonAscii(name)) { found = ["homoglyph", uni]; break; }
          if (!weak) { found = [shared ? "combo" : "tldswap", uni]; break; }
          if (strongBait.length) { found = ["combo", uni]; break; }
          if (!shared && [...officialTlds].some((o) => damerauV2(suffixSk, o) <= 1)) { found = ["tldswap", uni]; break; }
          continue;
        }
        if (weak && (kind === "typo" || kind === "typo2")) {
          const tldLast = suffixSk.split(".").pop();
          const near = [...officialTlds].some((o) => suffixSk === o || damerauV2(suffixSk, o) <= 1);
          if (!(near || V2_RISKY_TLDS.has(tldLast) || bait.length)) continue;
        }
        found = [kind, uni]; break;
      }
      for (const d of b.officialDomains) {
        if (skeletonV2(base).split(".").join("") === skeletonV2(d).split(".").join("") && base !== d) { found = ["homoglyph", uni]; break; }
      }
      if (found) break;
    }
    if (found) { add(b, found[0]); continue; }

    // (d) combosquat
    const namePieces = name.split("-").filter(Boolean).map(skeletonV2);
    const ctrlLabels = subs.concat([name]).map(skeletonV2);
    const f = combosquat(b, partsSk, namePieces, ctrlLabels, stripGuards(b, hostFlatSk), bait, strongBait);
    if (f) { add(b, f); continue; }
  }

  const seen = new Set();
  let uniq = matches.filter((m) => (seen.has(m.text) ? false : (seen.add(m.text), true)));
  const benignBase = V2_BENIGN_DOMAINS.has(baseDomainV2(uni)) || V2_BENIGN_DOMAINS.has(base);
  if (uniq.length && benignBase) uniq = [];
  res.benign = benignBase && !uniq.length;
  if (uniq.length) {
    res.lookalike = true;
    res.brand = uniq[0].brand;
    res.officialDomains = uniq[0].official;
    res.kind = uniq[0].kind;
    res.reason = uniq[0].text;
  }
  return res;
}
// ======================= end Phase 11A lookalike engine v2 =======================

/** v1 lookalike check (kept unchanged; wrapped by findLookalike below). */
function findLookalikeV1(host, rules) {
  const h = normalizeHost(host);
  if (!h || isIpAddress(h)) return null;
  const labels = h.split(".");
  const nameLabels = labels.slice(0, -1); // skip the TLD label
  const flat = h.replace(/[.-]/g, "");

  for (const b of rules.protectedBrands || []) {
    const official = b.officialDomains || [];
    if (official.some((d) => isSameOrSubdomainOf(h, d))) continue;

    for (const s of b.strictSubstring || []) {
      const needle = String(s).toLowerCase();
      if (h.includes(needle) || flat.includes(needle.replace(/-/g, ""))) {
        return { brand: b.brand, officialDomains: official, reason: 'contains "' + s + '" but is not an official ' + b.brand + " domain" };
      }
    }
    for (const t of b.tokens || []) {
      const tok = String(t).toLowerCase();
      for (const label of nameLabels) {
        for (const p of [label, ...label.split("-")]) {
          if (!p) continue;
          if (tok.length <= 4) {
            // Short names (ccat, jup): only an exact label match counts, to avoid false alarms.
            if (p === tok) return { brand: b.brand, officialDomains: official, reason: 'uses the name "' + tok + '" but is not an official ' + b.brand + " domain" };
            continue;
          }
          if (p.length < tok.length - 1) continue;
          const d = levenshtein(p, tok);
          if (d <= (b.maxEditDistance ?? 1)) {
            const why = d === 0
              ? 'uses the name "' + tok + '" but is not an official ' + b.brand + " domain"
              : 'looks like a misspelling of "' + tok + '"';
            return { brand: b.brand, officialDomains: official, reason: why };
          }
        }
      }
    }
  }
  return null;
}

/**
 * Lookalike / impersonation check: Phase 11A engine v2 first, then the v1 rules.
 * Known unrelated real sites (phantomjs.org, jupiter.com, pumpkin.com, ...) are never flagged.
 */
export function findLookalike(host, rules) {
  const h = normalizeHost(host);
  if (!h || isIpAddress(h)) return null;
  const v2 = lookalikeV2(h, rules);
  if (v2.official) return null;
  if (v2.benign) return null;
  // v1 first, so existing v1 reasons/official lists stay exactly as reviewed in v1.0.2.
  const v1 = findLookalikeV1(h, rules);
  if (v1) return { ...v1, engine: "v1" };
  if (v2.lookalike) {
    return { brand: v2.brand, officialDomains: v2.officialDomains, reason: v2.reason, engine: "v2", kind: v2.kind };
  }
  return null;
}

/** Candidate "host/path" prefixes to test against the path index, most specific first. */
export function pathCandidates(host, path) {
  if (!path || path === "/") return [];
  const segs = path.split("/").filter(Boolean);
  const out = [];
  for (let n = segs.length; n >= 1; n--) out.push(host + "/" + segs.slice(0, n).join("/"));
  return out;
}

/**
 * Check a URL or domain. db = { phishing: index, paths: index, rules }.
 * Returns { verdict, host, path, reason, matched?, ... }.
 */
export async function checkTarget(input, db) {
  const parsed = parseTarget(input);
  if (!parsed) {
    return { verdict: VERDICT.NA, host: "", reason: "That doesn't look like a web address." };
  }
  if (parsed.unsupported) {
    return { verdict: VERDICT.NA, host: "", reason: "Only http and https websites can be checked." };
  }
  const { host, path } = parsed;
  const rules = db.rules || {};
  const chain = hostChain(host);

  // 1) Path-specific phishing entries (e.g. sites.google.com/<scam path>) apply even on shared hosts.
  for (const cand of pathCandidates(host, path)) {
    if (await indexHasText(db.paths, cand)) {
      return { verdict: VERDICT.SCAM, host, path, matched: cand, reason: "This exact page is on the known phishing list." };
    }
  }

  // 2) Known phishing domain: the host itself or any parent domain.
  for (const h of chain) {
    if (await indexHasText(db.phishing, h)) {
      return {
        verdict: VERDICT.SCAM, host, path, matched: h,
        reason: h === host
          ? "This domain is on the known phishing / drainer list."
          : "This site is a subdomain of " + h + ", which is on the known phishing / drainer list.",
      };
    }
  }

  const allowlist = rules.allowlist || [];
  const sharedRoots = rules.sharedHostingRoots || [];
  const onSharedHost = sharedRoots.some((r) => isSameOrSubdomainOf(host, r));

  // 3) Shared hosting (v1.0.2): sites.google.com, docs.google.com, drive.google.com, t.me,
  //    discord.gg, vercel.app, github.io, ... and their subdomains. Anyone can host a page
  //    there, so they are neutral NOT LISTED, never green SAFE, even when a parent domain
  //    (e.g. google.com) is allowlisted. Known phishing paths/subdomains were already caught
  //    as SCAM in steps 1-2. A lookalike brand name on a shared host is still WARN.
  if (onSharedHost) {
    const lookShared = findLookalike(host, rules);
    if (lookShared) {
      return {
        verdict: VERDICT.WARN, host, path, brand: lookShared.brand, officialDomains: lookShared.officialDomains, sharedRoot: true,
        reason: "Careful: this address " + lookShared.reason + ". Official: " + lookShared.officialDomains.join(", ") + ".",
      };
    }
    return {
      verdict: VERDICT.NOT_LISTED, host, path, sharedRoot: true,
      reason: "This is a shared hosting site where anyone can host a page. " + NOT_LISTED_MESSAGE,
    };
  }

  // 4) Local / loopback addresses (v1.0.2): never green SAFE.
  if (isLocalHost(host)) {
    return { verdict: VERDICT.NOT_LISTED, host, path, local: true, reason: "This is a local address on your own device. " + NOT_LISTED_MESSAGE };
  }

  // 5) Curated allowlist of legitimate domains (the domain or a parent), incl. the official site: SAFE (green).
  //    This is the ONLY path that returns SAFE. Local addresses are never SAFE.
  for (const a of allowlist) {
    if (isLocalHost(a)) continue;
    if (isSameOrSubdomainOf(host, a)) {
      return {
        verdict: VERDICT.SAFE, host, path, matched: a, allowlisted: true,
        reason: a === "costcocat.com"
          ? "This is the official Costco Cat website."
          : "This domain is on the trusted list of well-known sites.",
      };
    }
  }

  // 6) Lookalike / impersonation of a protected brand.
  const look = findLookalike(host, rules);
  if (look) {
    return {
      verdict: VERDICT.WARN, host, path, brand: look.brand, officialDomains: look.officialDomains,
      reason: "Careful: this address " + look.reason + ". Official: " + look.officialDomains.join(", ") + ".",
    };
  }

  // 6) Anything else is unknown / unlisted: neutral NOT LISTED, never SAFE.
  return { verdict: VERDICT.NOT_LISTED, host, path, reason: NOT_LISTED_MESSAGE };
}

/** Load the bundled index. resolveUrl maps a relative path to a fetchable URL. */
export async function loadDatabase(resolveUrl, fetchFn = fetch) {
  const [ph, pa, rules] = await Promise.all([
    fetchFn(resolveUrl("data/phishing_hashes.bin")).then((r) => r.arrayBuffer()),
    fetchFn(resolveUrl("data/path_hashes.bin")).then((r) => r.arrayBuffer()),
    fetchFn(resolveUrl("data/rules.json")).then((r) => r.json()),
  ]);
  return { phishing: makeIndex(ph), paths: makeIndex(pa), rules };
}
