import { defangForDisplay } from "./defang";
import { classifyIpHost } from "./ip";
import { decodePunycodeLabel } from "./punycode";

export type UrlVerdict = "STOP" | "CAUTION" | "LOOKS_LOCAL_OK";

export interface UrlFinding {
  id: string;
  severity: "stop" | "caution" | "info";
  title: string;
  detail: string;
}

export interface UrlCheckResult {
  input: string;
  defanged: string;
  href: string;
  hostname: string;
  verdict: UrlVerdict;
  score: number;
  kidSummary: string;
  findings: UrlFinding[];
  technical: string[];
}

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
  ԁ: "d",
  ԛ: "q",
  ԝ: "w",
  Α: "A",
  Β: "B",
  Ε: "E",
  Ζ: "Z",
  Η: "H",
  Ι: "I",
  Κ: "K",
  Μ: "M",
  Ν: "N",
  Ο: "O",
  Ρ: "P",
  Τ: "T",
  Υ: "Y",
  Χ: "X",
  α: "a",
  ο: "o",
  ρ: "p",
  ν: "v",
  τ: "t",
  υ: "u",
  χ: "x",
  ι: "i",
  κ: "k",
};

const BRANDS = [
  { name: "Phantom", hosts: ["phantom.app", "phantom.com"] },
  { name: "Jupiter", hosts: ["jup.ag", "jupiter.ag"] },
  { name: "Uniswap", hosts: ["uniswap.org", "app.uniswap.org"] },
  { name: "MetaMask", hosts: ["metamask.io"] },
  { name: "Solscan", hosts: ["solscan.io"] },
  { name: "Solana", hosts: ["solana.com", "explorer.solana.com"] },
  { name: "Raydium", hosts: ["raydium.io"] },
  { name: "Costco Cat", hosts: ["costcocat.com", "www.costcocat.com"] },
];

const SHORTENERS = new Set([
  "bit.ly",
  "tinyurl.com",
  "t.co",
  "goo.gl",
  "ow.ly",
  "is.gd",
  "cutt.ly",
  "rb.gy",
  "shorturl.at",
]);

const DANGEROUS_SCHEMES = new Set(["javascript", "data", "vbscript", "file", "blob", "about"]);

const TWO_PART_SUFFIXES = new Set(["co.uk", "com.au", "org.uk", "com.br", "co.jp"]);

function foldHomoglyphs(value: string): string {
  return [...value].map((ch) => HOMOGLYPHS[ch] ?? ch).join("");
}

function hasMixedScripts(value: string): boolean {
  const hasLatin = /[A-Za-z]/.test(value);
  const hasNonLatin = /[^\u0000-\u007f]/.test(value);
  return hasLatin && hasNonLatin;
}

export function levenshtein(a: string, b: string): number {
  if (a === b) return 0;
  if (Math.abs(a.length - b.length) > 8) return Math.abs(a.length - b.length);
  const rows = a.length + 1;
  const cols = b.length + 1;
  const grid: number[][] = Array.from({ length: rows }, () => Array(cols).fill(0));
  for (let i = 0; i < rows; i += 1) grid[i]![0] = i;
  for (let j = 0; j < cols; j += 1) grid[0]![j] = j;
  for (let i = 1; i < rows; i += 1) {
    for (let j = 1; j < cols; j += 1) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      grid[i]![j] = Math.min(
        grid[i - 1]![j]! + 1,
        grid[i]![j - 1]! + 1,
        grid[i - 1]![j - 1]! + cost,
      );
    }
  }
  return grid[a.length]![b.length]!;
}

export function registrable(hostname: string): string {
  const parts = hostname.toLowerCase().split(".").filter(Boolean);
  if (parts.length <= 2) return parts.join(".");
  const lastTwo = parts.slice(-2).join(".");
  if (TWO_PART_SUFFIXES.has(lastTwo) && parts.length >= 3) {
    return parts.slice(-3).join(".");
  }
  return lastTwo;
}

function parseTarget(raw: string): { href: string; url: URL | null; error?: string } {
  const trimmed = raw.trim();
  const withScheme = /^[a-z][a-z0-9+.-]*:/i.test(trimmed)
    ? trimmed
    : trimmed.startsWith("//")
      ? `https:${trimmed}`
      : `https://${trimmed}`;
  try {
    const url = new URL(withScheme);
    return { href: url.href, url };
  } catch {
    return { href: withScheme, url: null, error: "Could not parse this as a URL." };
  }
}

export function originalHostname(raw: string): string {
  const trimmed = raw.trim();
  const withoutScheme = trimmed.replace(/^[a-z][a-z0-9+.-]*:\/\//i, "").replace(/^\/\//, "");
  const authority = withoutScheme.split(/[/?#]/)[0] ?? "";
  const hostPort = authority.includes("@") ? authority.slice(authority.lastIndexOf("@") + 1) : authority;
  if (hostPort.startsWith("[")) {
    const end = hostPort.indexOf("]");
    return end >= 0 ? hostPort.slice(1, end) : hostPort;
  }
  return hostPort.replace(/:\d+$/, "");
}

export function hasUserinfoAt(raw: string): boolean {
  const trimmed = raw.trim();
  const withoutScheme = trimmed.replace(/^[a-z][a-z0-9+.-]*:\/\//i, "").replace(/^\/\//, "");
  const authority = withoutScheme.split(/[/?#]/)[0] ?? "";
  return authority.includes("@");
}

function decodeHostLabels(hostname: string): string {
  return hostname
    .split(".")
    .map((label) => decodePunycodeLabel(label))
    .join(".");
}

function isOfficialHost(hostname: string): boolean {
  const host = hostname.toLowerCase();
  return BRANDS.some((brand) =>
    brand.hosts.some((official) => host === official || host.endsWith(`.${official}`)),
  );
}

function hostTokens(hostname: string): string[] {
  return hostname
    .toLowerCase()
    .split(/[.-]/)
    .filter(Boolean);
}

function brandHit(foldedHost: string, foldedBase: string, brandWord: string, officialBase: string): boolean {
  if (foldedBase === officialBase) return false;
  const tokens = hostTokens(foldedHost);
  if (tokens.includes(brandWord)) return true;
  if (brandWord.length < 4) return false;
  const hostWord = foldedBase.split(".")[0] ?? foldedBase;
  if (Math.abs(hostWord.length - brandWord.length) <= 2 && levenshtein(hostWord, brandWord) > 0 && levenshtein(hostWord, brandWord) <= 2) {
    return true;
  }
  return tokens.some((label) => {
    const compact = label.replace(/0/g, "o").replace(/1/g, "l").replace(/3/g, "e");
    if (compact === brandWord) return true;
    if (compact.length < 4) return false;
    if (Math.abs(compact.length - brandWord.length) > 2) return false;
    const distance = levenshtein(compact, brandWord);
    return distance > 0 && distance <= 2;
  });
}

export function inspectUrl(raw: string): UrlCheckResult {
  const findings: UrlFinding[] = [];
  const technical: string[] = [];
  const parsed = parseTarget(raw);
  const defanged = defangForDisplay(raw.trim());

  if (!parsed.url) {
    return {
      input: raw,
      defanged,
      href: parsed.href,
      hostname: "",
      verdict: "CAUTION",
      score: 40,
      kidSummary: "This does not look like a normal web link. Do not tap it until a grown-up checks it.",
      findings: [
        {
          id: "parse",
          severity: "caution",
          title: "Could not parse the link",
          detail: parsed.error ?? "The text is not a usable URL.",
        },
      ],
      technical: ["URL parser rejected the input."],
    };
  }

  const url = parsed.url;
  const hostname = url.hostname.replace(/^\[|\]$/g, "");
  const unicodeHost = originalHostname(raw) || hostname;
  const decodedHost = decodeHostLabels(unicodeHost.includes("xn--") ? hostname : unicodeHost || hostname);
  const inspectHost = decodeHostLabels(unicodeHost) || decodedHost || hostname;
  const scheme = url.protocol.replace(":", "").toLowerCase();
  technical.push(`Scheme: ${scheme}`);
  technical.push(`Host: ${hostname || "(none)"}`);
  if (inspectHost !== hostname) technical.push(`Unicode host: ${inspectHost}`);
  technical.push(`Port: ${url.port || (scheme === "https" ? "443" : scheme === "http" ? "80" : "default")}`);
  technical.push("Inspection stayed in this browser. No request was made to the target.");

  if (DANGEROUS_SCHEMES.has(scheme)) {
    findings.push({
      id: "scheme",
      severity: "stop",
      title: "Dangerous link type",
      detail: `${scheme}: links can run code or hide a fake page. Close it.`,
    });
  }

  if (url.username || url.password || hasUserinfoAt(raw)) {
    findings.push({
      id: "userinfo",
      severity: "stop",
      title: "Hidden real destination",
      detail: "The @ trick can show a trusted name first while sending you somewhere else.",
    });
  }

  if (scheme === "http") {
    findings.push({
      id: "http",
      severity: "caution",
      title: "Not using HTTPS",
      detail: "The page is not encrypted. Treat wallet or claim pages on HTTP as unsafe.",
    });
  }

  if (url.port && url.port !== "80" && url.port !== "443") {
    findings.push({
      id: "port",
      severity: "caution",
      title: "Unusual port",
      detail: `This link uses port ${url.port}. Real wallet sites almost always use 443.`,
    });
  }

  const labels = hostname.split(".");
  if (labels.some((label) => label.startsWith("xn--"))) {
    findings.push({
      id: "punycode",
      severity: "stop",
      title: "Punycode lookalike host",
      detail: "xn-- names can hide foreign letters that look like English. This is a classic fake-site trick.",
    });
    technical.push(`Punycode decoded: ${decodeHostLabels(hostname)}`);
  }

  if (
    hasMixedScripts(inspectHost) ||
    [...inspectHost].some((ch) => HOMOGLYPHS[ch]) ||
    hasMixedScripts(decodedHost)
  ) {
    findings.push({
      id: "homoglyph",
      severity: "stop",
      title: "Lookalike letters in the name",
      detail: "Some characters are not plain English letters. Fake sites swap in lookalike letters so the name still looks familiar.",
    });
    technical.push(`Homoglyph fold: ${foldHomoglyphs(inspectHost)}`);
  }

  const foldedHost = foldHomoglyphs(inspectHost).toLowerCase();
  const foldedBase = registrable(foldedHost);
  const official =
    isOfficialHost(hostname.toLowerCase()) &&
    !hasMixedScripts(inspectHost) &&
    !hostname.split(".").some((label) => label.startsWith("xn--"));

  if (!official) {
    const seenBrands = new Set<string>();
    for (const brand of BRANDS) {
      for (const officialHost of brand.hosts) {
        const officialBase = registrable(officialHost);
        const brandWord = officialBase.split(".")[0] ?? officialBase;
        if (seenBrands.has(brand.name)) continue;
        if (brandHit(foldedHost, foldedBase, brandWord, officialBase)) {
          seenBrands.add(brand.name);
          findings.push({
            id: `typosquat-${brandWord}`,
            severity: "stop",
            title: `Looks like a fake ${brand.name} site`,
            detail: `The name is close to ${officialHost}, but it is not the official site. Type the real address yourself.`,
          });
        }
      }
    }
  } else {
    findings.push({
      id: "official-host",
      severity: "info",
      title: "Host matches a known official name",
      detail: "The spelling matches a known official site. Still check the full address bar before you connect anything.",
    });
  }

  const ipClass = classifyIpHost(hostname) ?? classifyIpHost(unicodeHost);
  if (ipClass) {
    findings.push({
      id: "raw-ip",
      severity: ipClass,
      title: ipClass === "stop" ? "Private, reserved, or local IP address" : "Raw IP address",
      detail: "Wallet and claim pages should use a real domain name, not a bare IP.",
    });
  }

  if (hostname === "localhost" || hostname.endsWith(".localhost") || hostname.endsWith(".local")) {
    findings.push({
      id: "local-host",
      severity: "stop",
      title: "Local machine address",
      detail: "This points at a local or private name, not a public crypto site.",
    });
  }

  if (SHORTENERS.has(hostname.toLowerCase()) || SHORTENERS.has(registrable(hostname))) {
    findings.push({
      id: "shortener",
      severity: "caution",
      title: "Shortened link",
      detail: "Short links hide the real site. Expand them from a trusted source before you tap.",
    });
  }

  const haystack = `${hostname} ${url.pathname} ${url.search}`.toLowerCase();
  if (/(claim|airdrop|free-mint|wallet-connect|verify-wallet|seed|unlock)/i.test(haystack)) {
    findings.push({
      id: "claim-lure",
      severity: "caution",
      title: "Claim or airdrop wording",
      detail: "Fake giveaways rush you to connect a wallet. Slow down and check the contract and the domain.",
    });
  }

  const stopCount = findings.filter((finding) => finding.severity === "stop").length;
  const cautionCount = findings.filter((finding) => finding.severity === "caution").length;
  let verdict: UrlVerdict = "LOOKS_LOCAL_OK";
  let score = 12;
  if (stopCount > 0) {
    verdict = "STOP";
    score = Math.min(98, 70 + stopCount * 8);
  } else if (cautionCount > 0) {
    verdict = "CAUTION";
    score = Math.min(68, 35 + cautionCount * 10);
  }

  const kidSummary =
    verdict === "STOP"
      ? "Do not tap this link. It looks like a trick that could steal a wallet. Close it and ask a trusted adult."
      : verdict === "CAUTION"
        ? "Slow down. This link has warning signs. Do not connect a wallet until you check the real official site yourself."
        : "This local check did not see the usual fake-link tricks. That is not a promise it is safe. Still type official sites yourself.";

  return {
    input: raw,
    defanged,
    href: url.href,
    hostname,
    verdict,
    score,
    kidSummary,
    findings,
    technical,
  };
}
