import {
  BRANDS,
  DRAINER_KEYWORDS,
  SUSPICIOUS_TLDS,
  URL_SHORTENERS,
  findOfficialBrand,
} from "./brands";
import { defangUrl } from "./defang";
import { detectHomoglyphs, foldHomoglyphs } from "./homoglyph";
import { levenshtein } from "./levenshtein";
import { isIpLiteral, parseLink } from "./parse-url";
import type { BackendMetadata, Grade, Signal, XrayReport } from "./types";

const GENERIC_GREEN_IDS = new Set(["https", "dns", "tld-ok", "no-redir", "redir-same"]);

function scanTimestamp(): string {
  return new Date().toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    timeZoneName: "short",
  });
}

function isFictionalDemo(raw: string, href: string): boolean {
  const candidates = new Set(
    DEMO_PRESETS.flatMap((demo) => {
      const parsed = parseLink(demo.url);
      return parsed.ok ? [demo.url, parsed.parsed.href] : [demo.url];
    }),
  );
  return candidates.has(raw.trim()) || candidates.has(href);
}

function gradeFor(score: number): Grade {
  if (score >= 90) return "A";
  if (score >= 80) return "B";
  if (score >= 70) return "C";
  if (score >= 50) return "D";
  return "F";
}

function verdictFor(grade: Grade): { verdict: string; kidSummary: string } {
  switch (grade) {
    case "A":
      return {
        verdict: "Looks like a normal official-style link",
        kidSummary: "This link looks pretty normal. Still type official sites yourself instead of trusting a surprise message.",
      };
    case "B":
      return {
        verdict: "Mostly okay, with a couple of things to double-check",
        kidSummary: "This link is not screaming scam, but pause and check the domain before you connect a wallet.",
      };
    case "C":
      return {
        verdict: "Caution — some warning signs showed up",
        kidSummary: "This link has warning signs. Do not connect a wallet until you confirm it from the official app or site.",
      };
    case "D":
      return {
        verdict: "High risk — treat this as unsafe",
        kidSummary: "This link looks risky. Close it. Do not connect a wallet or sign anything.",
      };
    default:
      return {
        verdict: "Danger — this looks like a phishing or fake airdrop trap",
        kidSummary: "Stop. This looks like a fake site. Do not click through, do not connect a wallet, and do not type a seed phrase.",
      };
  }
}

function add(list: Signal[], id: string, kind: Signal["kind"], title: string, detail: string) {
  if (list.some((s) => s.id === id)) return;
  list.push({ id, kind, title, detail });
}

function tokensOf(value: string): string[] {
  return foldHomoglyphs(value)
    .split(/[^a-z0-9]+/)
    .filter(Boolean);
}

function brandHits(parsedHost: string, foldedHost: string, pathAndQuery: string) {
  const hostTokens = tokensOf(foldedHost);
  const pathTokens = tokensOf(pathAndQuery);
  const sld = foldHomoglyphs(parsedHost.split(".")[0] ?? parsedHost);
  const hits: Array<{ brand: string; reason: string; distance?: number }> = [];

  for (const brand of BRANDS) {
    for (const token of brand.tokens) {
      const needle = token.replace(".", "");
      if (needle.length < 3) continue;

      if (hostTokens.includes(needle) || pathTokens.includes(needle) || foldedHost.includes(needle)) {
        hits.push({ brand: brand.name, reason: `The brand name "${brand.name}" appears in this link.` });
      }

      const candidates = [sld, ...hostTokens.filter((t) => t.length >= 4)];
      for (const candidate of candidates) {
        if (candidate === needle) continue;
        const maxDist = needle.length <= 5 ? 1 : 2;
        const dist = levenshtein(candidate, needle);
        if (dist > 0 && dist <= maxDist && Math.abs(candidate.length - needle.length) <= maxDist) {
          hits.push({
            brand: brand.name,
            reason: `"${candidate}" is ${dist} letter${dist === 1 ? "" : "s"} away from ${brand.name}.`,
            distance: dist,
          });
        }
      }
    }
  }

  const unique = new Map<string, (typeof hits)[0]>();
  for (const hit of hits) {
    if (!unique.has(hit.brand + hit.reason)) unique.set(hit.brand + hit.reason, hit);
  }
  return [...unique.values()];
}

function keywordHits(haystack: string): string[] {
  const folded = foldHomoglyphs(haystack).replace(/_/g, "-");
  return DRAINER_KEYWORDS.filter((kw) => folded.includes(kw));
}

export function analyzeUrl(raw: string, backend?: BackendMetadata): XrayReport {
  const redFlags: Signal[] = [];
  const greenSignals: Signal[] = [];
  const parsedResult = parseLink(raw);

  if (!parsedResult.ok) {
    return {
      input: raw,
      defanged: defangUrl(raw),
      parsed: null,
      parseError: parsedResult.error,
      score: 0,
      grade: "F",
      verdict: "Could not read that link",
      kidSummary: "Paste a full website link, like https://jup.ag. Do not paste a seed phrase.",
      advice: ["Paste a normal https link.", "Never paste a seed phrase or private key."],
      redFlags: [{ id: "parse", kind: "red", title: "Unreadable link", detail: parsedResult.error }],
      greenSignals: [],
      technical: { parseError: parsedResult.error },
      backend,
      scannedAt: scanTimestamp(),
      fictionalDemo: false,
    };
  }

  const parsed = parsedResult.parsed;
  let score = 100;
  const official = findOfficialBrand(parsed.hostname);
  const glyphs = detectHomoglyphs(parsed.hostname, parsed.unicodeHostname);
  const foldedHost = glyphs.folded;
  const pathAndQuery = `${parsed.pathname}${parsed.search}${parsed.hash}`;
  const haystack = `${foldedHost}${pathAndQuery}`;
  const keywords = keywordHits(haystack);
  const brands = official ? [] : brandHits(parsed.registrableDomain, foldedHost, pathAndQuery);

  if (parsed.protocol === "https:") {
    add(greenSignals, "https", "green", "Uses HTTPS", "The link starts with https, which encrypts the connection.");
  } else if (parsed.protocol === "http:") {
    score -= 12;
    add(redFlags, "http", "red", "Not HTTPS", "This link uses http, so the connection is not encrypted.");
  } else {
    score -= 40;
    add(redFlags, "scheme", "red", "Unusual scheme", `This link uses ${parsed.protocol}, which is not a normal website link.`);
  }

  if (official) {
    add(
      greenSignals,
      "official",
      "green",
      `Matches official ${official.name} domain`,
      `${parsed.hostname} is on the known official list for ${official.name}.`,
    );
    score = Math.max(score, 94);
  }

  if (glyphs.punycode) {
    score -= official ? 8 : 28;
    add(
      redFlags,
      "punycode",
      "red",
      "Punycode domain",
      `The domain uses punycode (${parsed.hostname}), which can hide lookalike letters.`,
    );
  }

  if (glyphs.unicode) {
    score -= official ? 8 : 32;
    add(
      redFlags,
      "homoglyph",
      "red",
      "Lookalike letters",
      `The domain uses Unicode or accented letters (${parsed.unicodeHostname}). Scammers swap letters so a fake site looks real.`,
    );
  }

  if (!official && brands.length) {
    const close = brands.some((b) => (b.distance ?? 99) <= 2);
    score -= close ? 28 : 24;
    add(
      redFlags,
      "brand",
      "red",
      "Brand impersonation or typosquat",
      brands
        .slice(0, 3)
        .map((b) => b.reason)
        .join(" "),
    );
  }

  if (SUSPICIOUS_TLDS.has(parsed.tld)) {
    score -= official ? 4 : 16;
    add(
      redFlags,
      "tld",
      "red",
      `Suspicious ending .${parsed.tld}`,
      `Fake airdrop sites often use cheap endings like .${parsed.tld}.`,
    );
  } else if (parsed.tld) {
    add(greenSignals, "tld-ok", "green", `Common domain ending .${parsed.tld}`, "The domain ending is not on the high-risk list.");
  }

  if (keywords.length) {
    score -= official ? 6 : Math.min(28, 10 + keywords.length * 6);
    add(
      redFlags,
      "keywords",
      "red",
      "Claim / verify / wallet bait words",
      `The link contains: ${keywords.join(", ")}. Fake airdrops use these words to rush you.`,
    );
  }

  const subLabels = parsed.subdomain ? parsed.subdomain.split(".").filter(Boolean) : [];
  if (subLabels.length >= 3) {
    score -= 14;
    add(
      redFlags,
      "subdomains",
      "red",
      "Too many subdomains",
      `${parsed.hostname} stacks extra names in front of the real domain, a common disguise.`,
    );
  }

  if (!official && subLabels.some((label) => /claim|airdrop|verify|wallet|bonus|secure|login/.test(foldHomoglyphs(label)))) {
    score -= 12;
    add(
      redFlags,
      "bait-subdomain",
      "red",
      "Bait subdomain",
      `A subdomain like "${parsed.subdomain}" is often used on wallet-drainer pages.`,
    );
  }

  if (isIpLiteral(parsed.hostname)) {
    score -= 30;
    add(redFlags, "ip", "red", "IP address instead of a domain", "Real wallet and exchange sites use names, not raw IP addresses.");
  }

  if (parsed.username || parsed.password || parsed.input.includes("@")) {
    const atTrick = /\/\/[^/]*@/.test(parsed.href) || Boolean(parsed.username);
    if (atTrick) {
      score -= 30;
      add(
        redFlags,
        "at",
        "red",
        "@ trick in the link",
        "Text before @ can hide the real site. Browsers ignore the decoy and open the host after @.",
      );
    }
  }

  const shortener = [...URL_SHORTENERS].find(
    (d) => parsed.hostname === d || parsed.hostname.endsWith(`.${d}`) || parsed.registrableDomain === d,
  );
  if (shortener) {
    score -= 18;
    add(
      redFlags,
      "shortener",
      "red",
      "URL shortener",
      `${shortener} hides the real destination. Expand it only with a safe checker, never by opening it blindly.`,
    );
  }

  if (parsed.port && parsed.port !== "80" && parsed.port !== "443") {
    score -= 10;
    add(redFlags, "port", "red", "Unusual port", `This link uses port ${parsed.port}.`);
  }

  if (backend?.attempted) {
    if (backend.skippedReason) {
      add(
        redFlags,
        "backend-skip",
        "red",
        "Live check skipped for safety",
        backend.skippedReason,
      );
      if (/private|loopback|link-local|blocked|non-public|reserved/i.test(backend.skippedReason)) score -= 25;
    }
    if (backend.dns?.resolved) {
      add(
        greenSignals,
        "dns",
        "green",
        "Public DNS resolved",
        "The domain resolved on the public internet.",
      );
    } else if (backend.dns && !backend.dns.resolved) {
      const blocked = /private|loopback|link-local|blocked|non-public|reserved/i.test(backend.dns.error ?? "");
      if (blocked) {
        score -= 25;
        add(redFlags, "dns-fail", "red", "Domain resolved to a blocked address", backend.dns.error || "Blocked DNS answer.");
      } else {
        score -= official ? 0 : 8;
        add(redFlags, "dns-fail", "red", "Domain did not resolve", backend.dns.error || "No public DNS answer.");
      }
    }

    if (backend.rdap?.available && typeof backend.rdap.ageDays === "number") {
      if (backend.rdap.ageDays < 30) {
        score -= official ? 4 : 22;
        add(
          redFlags,
          "young",
          "red",
          "Very new domain",
          `This domain looks about ${backend.rdap.ageDays} day(s) old. Scam sites are often brand new.`,
        );
      } else if (backend.rdap.ageDays < 180) {
        score -= official ? 2 : 10;
        add(
          redFlags,
          "recent",
          "red",
          "Recently registered domain",
          `This domain looks about ${backend.rdap.ageDays} days old.`,
        );
      } else {
        add(
          greenSignals,
          "age",
          "green",
          "Domain is not brand new",
          `Registration looks about ${backend.rdap.ageDays} days old.`,
        );
        if (official) score = Math.min(100, score + 2);
      }
    }

    const hops = backend.redirects?.hops ?? [];
    if (backend.redirects?.blocked) {
      score -= 20;
      add(redFlags, "redir-block", "red", "Redirect blocked", backend.redirects.error || "A redirect pointed at a blocked address.");
    } else if (hops.length > 1) {
      const hosts = new Set(
        hops
          .map((h) => {
            try {
              return new URL(h.url).hostname;
            } catch {
              return h.url;
            }
          })
          .filter(Boolean),
      );
      if (hosts.size > 1) {
        score -= 12;
        add(
          redFlags,
          "redir-cross",
          "red",
          "Redirects to another site",
          `The link bounced across ${hosts.size} hosts. Check the final destination carefully.`,
        );
      } else {
        add(greenSignals, "redir-same", "green", "Redirect stayed on the same site", "Any redirects stayed on the same host.");
      }
    } else if (backend.redirects && !backend.redirects.error) {
      add(greenSignals, "no-redir", "green", "No surprise redirects", "The live check did not see a hop to another site.");
    }
  }

  const serious = redFlags.filter((f) => !["backend-skip", "dns-fail"].includes(f.id));
  if (official && serious.length === 0) {
    score = Math.max(score, 96);
  }

  score = Math.max(0, Math.min(100, Math.round(score)));
  const grade = gradeFor(score);
  const { verdict, kidSummary } = verdictFor(grade);

  const visibleGreenSignals =
    grade === "D" || grade === "F"
      ? greenSignals.filter((signal) => !GENERIC_GREEN_IDS.has(signal.id))
      : greenSignals;

  const advice: string[] = [];
  if (grade === "A" || grade === "B") {
    advice.push("If you still want to visit, type the official address yourself instead of using a link from chat.");
    advice.push("A clean score is not a promise. Confirm the domain in the official app before connecting a wallet.");
  } else {
    advice.push("Do not open this link, connect a wallet, or sign anything.");
    advice.push("Never type a seed phrase or private key into a website. Real support will never ask for it.");
    advice.push("If a friend sent it, warn them. Scammers hijack accounts and post fake airdrops.");
  }
  if (keywords.length) {
    advice.push("Words like claim, verify, and connect-wallet are classic drainer bait. Real airdrops do not rush you on a lookalike site.");
  }

  return {
    input: raw,
    defanged: defangUrl(parsed.href),
    parsed,
    score,
    grade,
    verdict,
    kidSummary,
    advice,
    redFlags,
    greenSignals: visibleGreenSignals,
    scannedAt: scanTimestamp(),
    fictionalDemo: isFictionalDemo(raw, parsed.href),
    technical: {
      href: parsed.href,
      hostname: parsed.hostname,
      unicodeHostname: parsed.unicodeHostname,
      foldedHostname: foldedHost,
      registrableDomain: parsed.registrableDomain,
      subdomain: parsed.subdomain || "(none)",
      tld: parsed.tld,
      punycode: glyphs.punycode,
      unicodeHomoglyph: glyphs.unicode,
      officialBrand: official?.name ?? null,
      brandHits: brands,
      keywords,
      ipLiteral: isIpLiteral(parsed.hostname),
      shortener: shortener ?? null,
      backend: backend ?? null,
    },
    backend,
  };
}

export const DEMO_PRESETS = [
  {
    id: "clean",
    label: "Clean Official Site",
    gradeHint: "Grade A",
    url: "https://jup.ag",
  },
  {
    id: "homoglyph",
    label: "Typosquat / Homoglyph Fake Airdrop",
    gradeHint: "Grade F",
    url: "https://phäntom-claim-airdrop.xyz/connect-wallet",
  },
  {
    id: "subdomain",
    label: "Subdomain Drainer Trap",
    gradeHint: "Grade F",
    url: "https://claim.jupiter-bonus-drop.top/verify-wallet",
  },
] as const;
