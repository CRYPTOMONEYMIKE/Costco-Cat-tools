export type UrlVerdict = "STOP" | "CAUTION" | "OFFICIAL";

export interface UrlCheckResult {
  verdict: UrlVerdict;
  headline: string;
  reasons: string[];
  host: string;
  decodedHost: string;
}

const OFFICIAL_HOSTS = new Set([
  "solana.com",
  "docs.solana.com",
  "phantom.app",
  "phantom.com",
  "solflare.com",
  "backpack.app",
  "costcocat.com",
  "www.costcocat.com",
]);

const KNOWN_TOOL_HOSTS = new Set([
  "sol-incinerator.com",
  "www.sol-incinerator.com",
  "docs.sol-incinerator.com",
]);

const SUSPICIOUS_TLDS = new Set([
  "xyz",
  "top",
  "click",
  "zip",
  "mov",
  "gq",
  "tk",
  "ml",
  "cf",
  "ga",
  "rest",
  "icu",
  "buzz",
  "cam",
  "monster",
  "quest",
  "cfd",
  "sbs",
  "bond",
  "cyou",
  "lol",
]);

const SHORTENERS = new Set([
  "bit.ly",
  "tinyurl.com",
  "t.co",
  "goo.gl",
  "ow.ly",
  "is.gd",
  "cutt.ly",
  "rb.gy",
]);

const HOMOGLYPHS: Record<string, string> = {
  а: "a",
  е: "e",
  о: "o",
  р: "p",
  с: "c",
  у: "y",
  х: "x",
  і: "i",
  ј: "j",
  ѕ: "s",
  Α: "A",
  В: "B",
  Ε: "E",
  Ν: "N",
  Ο: "O",
  Р: "P",
  С: "C",
  Τ: "T",
  Χ: "X",
};

const LOOKALIKE_PATTERNS: Array<{ re: RegExp; reason: string }> = [
  { re: /sol[-_.]?incinerat/, reason: "The host looks like a Sol Incinerator copy, not the exact official domain." },
  { re: /incinerator/, reason: "The host uses “incinerator,” a word fake reclaim sites copy." },
  { re: /claim[-_.]?rent|rent[-_.]?claim|reclaim[-_.]?sol|sol[-_.]?reclaim/, reason: "The host uses a claim-rent or reclaim-SOL name that phishing pages reuse." },
  { re: /wallet[-_.]?clean|close[-_.]?account|empty[-_.]?account/, reason: "The host looks like a wallet-cleaner lure." },
  { re: /unfreeze|thaw[-_.]?account/, reason: "The host mentions unfreezing accounts. Fake unfreeze pages are a common drain." },
];

function registrableHint(host: string): string {
  const parts = host.split(".").filter(Boolean);
  if (parts.length <= 2) return host;
  return parts.slice(-2).join(".");
}

function decodePunycodeLabel(label: string): string {
  if (!label.startsWith("xn--")) return label;
  try {
    return new URL(`http://${label}`).hostname;
  } catch {
    return label;
  }
}

export function decodeHost(host: string): string {
  return host
    .split(".")
    .map((label) => decodePunycodeLabel(label))
    .join(".");
}

function foldHomoglyphs(host: string): { folded: string; changed: boolean } {
  let changed = false;
  const folded = [...host]
    .map((ch) => {
      const mapped = HOMOGLYPHS[ch];
      if (mapped) {
        changed = true;
        return mapped.toLowerCase();
      }
      return ch;
    })
    .join("");
  return { folded, changed };
}

function looksLikeIp(host: string): boolean {
  return /^\d{1,3}(?:\.\d{1,3}){3}$/.test(host) || host.includes(":");
}

export function checkReclaimUrl(raw: string): UrlCheckResult {
  const reasons: string[] = [];
  const trimmed = raw.trim();
  if (!trimmed) {
    return {
      verdict: "CAUTION",
      headline: "Paste a URL to check it.",
      reasons: ["No URL was entered."],
      host: "",
      decodedHost: "",
    };
  }

  let parsed: URL;
  try {
    parsed = new URL(trimmed.includes("://") ? trimmed : `https://${trimmed}`);
  } catch {
    return {
      verdict: "STOP",
      headline: "STOP. That is not a usable web address.",
      reasons: ["The text could not be parsed as a URL."],
      host: "",
      decodedHost: "",
    };
  }

  if (parsed.protocol !== "https:" && parsed.protocol !== "http:") {
    return {
      verdict: "STOP",
      headline: "STOP. That link is not a normal https page.",
      reasons: [`The scheme is ${parsed.protocol.replace(":", "")}, which a real reclaim page should not use.`],
      host: parsed.host,
      decodedHost: parsed.host,
    };
  }

  const host = parsed.hostname.toLowerCase();
  const decodedHost = decodeHost(host);
  const { folded, changed } = foldHomoglyphs(decodedHost);
  const asciiHost = folded;
  const root = registrableHint(asciiHost);
  const tld = asciiHost.split(".").pop() ?? "";

  if (parsed.protocol === "http:") {
    reasons.push("The link uses http, not https.");
  }
  if (host.includes("xn--") || decodedHost !== host || /[^\u0000-\u007f]/.test(trimmed)) {
    reasons.push("The host uses punycode. That is a common way to hide lookalike letters.");
  }
  if (changed) {
    reasons.push("The host mixes lookalike letters from another alphabet.");
  }
  if (looksLikeIp(host)) {
    reasons.push("The link points at a raw IP address instead of a named site.");
  }
  if (SHORTENERS.has(root) || SHORTENERS.has(host)) {
    reasons.push("This is a shortened link. Expand it and check the real host before you open it.");
  }
  if (SUSPICIOUS_TLDS.has(tld)) {
    reasons.push(`The .${tld} ending is often used by throwaway phishing sites.`);
  }
  if (parsed.username || parsed.password) {
    reasons.push("The URL hides a username or password field, which can disguise the real host.");
  }

  const haystack = `${asciiHost}${parsed.pathname}`.toLowerCase();
  for (const pattern of LOOKALIKE_PATTERNS) {
    if (pattern.re.test(haystack) && !KNOWN_TOOL_HOSTS.has(host) && !KNOWN_TOOL_HOSTS.has(asciiHost)) {
      reasons.push(pattern.reason);
    }
  }

  const labels = asciiHost.split(".");
  if (labels.some((label) => /claim-?rent|reclaim-?sol|free-?sol|airdrop/.test(label)) && !OFFICIAL_HOSTS.has(root)) {
    reasons.push("A subdomain is advertising a claim or reclaim. Official wallet apps do not need a special claim-rent subdomain.");
  }

  if (KNOWN_TOOL_HOSTS.has(host) || KNOWN_TOOL_HOSTS.has(asciiHost)) {
    if (reasons.length === 0) {
      return {
        verdict: "CAUTION",
        headline: "This matches the well-known Sol Incinerator domain. Still type the address yourself and read every transaction.",
        reasons: [
          "The host matches sol-incinerator.com exactly.",
          "A real rent reclaim only closes empty accounts and sends SOL into your wallet.",
          "Never paste a seed phrase. This estimator stays read-only and never connects a wallet.",
        ],
        host,
        decodedHost,
      };
    }
  }

  if ((OFFICIAL_HOSTS.has(host) || OFFICIAL_HOSTS.has(root) || OFFICIAL_HOSTS.has(asciiHost)) && reasons.length === 0) {
    return {
      verdict: "OFFICIAL",
      headline: "This host matches a known official site. Closing empty accounts inside your own wallet is the safer path.",
      reasons: [
        "The domain matches an official wallet, Solana, or Costco Cat host.",
        "Still read the transaction: SOL should come into your wallet, and the instructions should only close empty accounts.",
      ],
      host,
      decodedHost,
    };
  }

  const stopSignals = reasons.some((reason) =>
    /punycode|lookalike|incinerator|claim-rent|reclaim-SOL|unfreez|raw IP|not a normal|username/i.test(reason),
  );

  if (stopSignals || reasons.length >= 2) {
    return {
      verdict: "STOP",
      headline: "STOP. This link looks like a fake rent-reclaim or incinerator page.",
      reasons: reasons.length ? reasons : ["The host does not match a known official practice."],
      host,
      decodedHost,
    };
  }

  if (reasons.length === 1) {
    return {
      verdict: "CAUTION",
      headline: "Be careful. This URL has a warning sign.",
      reasons,
      host,
      decodedHost,
    };
  }

  return {
    verdict: "CAUTION",
    headline: "Unknown reclaim site. Do not connect a wallet until you have checked the exact domain yourself.",
    reasons: [
      "This host is not a known official wallet or documentation site.",
      "Fake SOL Incinerator pages often look polished and still drain wallets.",
      "Safer path: close empty accounts inside Phantom, Solflare, or another wallet you already trust.",
    ],
    host,
    decodedHost,
  };
}
