import { isBase58 } from "./base58";

const BASE58_RUN = /[1-9A-HJ-NP-Za-km-z]{32,44}/g;

function stripTrailingPunctuation(value: string): string {
  return value.replace(/[/?#].*$/, "").replace(/[),.;]+$/, "");
}

function firstBase58Segment(value: string): string | null {
  const cleaned = stripTrailingPunctuation(value.trim());
  if (isBase58(cleaned) && cleaned.length >= 32 && cleaned.length <= 44) {
    return cleaned;
  }
  const match = cleaned.match(/[1-9A-HJ-NP-Za-km-z]{32,44}/);
  return match ? match[0] : null;
}

function pathSegments(pathname: string): string[] {
  return pathname
    .split("/")
    .map((part) => part.trim())
    .filter((part) => part.length > 0);
}

function mintFromUrl(url: URL): string | null {
  const host = url.hostname.replace(/^www\./, "").toLowerCase();
  const parts = pathSegments(url.pathname);

  const tokenIndex = parts.findIndex((part) => part.toLowerCase() === "token");
  if (tokenIndex >= 0 && parts[tokenIndex + 1]) {
    return firstBase58Segment(parts[tokenIndex + 1]!);
  }

  if (host === "solscan.io" || host.endsWith(".solscan.io")) {
    const accountIndex = parts.findIndex((part) => part.toLowerCase() === "account");
    if (accountIndex >= 0 && parts[accountIndex + 1]) {
      return firstBase58Segment(parts[accountIndex + 1]!);
    }
  }

  if (host === "dexscreener.com" || host.endsWith(".dexscreener.com")) {
    const solanaIndex = parts.findIndex((part) => part.toLowerCase() === "solana");
    if (solanaIndex >= 0 && parts[solanaIndex + 1]) {
      return firstBase58Segment(parts[solanaIndex + 1]!);
    }
  }

  if (host === "pump.fun" || host.endsWith(".pump.fun")) {
    const coinIndex = parts.findIndex((part) => part.toLowerCase() === "coin");
    if (coinIndex >= 0 && parts[coinIndex + 1]) {
      return firstBase58Segment(parts[coinIndex + 1]!);
    }
    if (parts[0]) return firstBase58Segment(parts[0]);
  }

  for (let i = parts.length - 1; i >= 0; i -= 1) {
    const found = firstBase58Segment(parts[i]!);
    if (found) return found;
  }

  const queryMint =
    url.searchParams.get("mint") ||
    url.searchParams.get("token") ||
    url.searchParams.get("address");
  if (queryMint) return firstBase58Segment(queryMint);

  return null;
}

export function extractMintCandidate(raw: string): string | null {
  const value = raw.trim();
  if (!value) return null;

  if (isBase58(value) && value.length >= 32 && value.length <= 48) {
    return value;
  }

  const withProtocol = /^https?:\/\//i.test(value) ? value : `https://${value}`;
  try {
    const url = new URL(withProtocol);
    if (url.hostname.includes(".")) {
      const fromUrl = mintFromUrl(url);
      if (fromUrl) return fromUrl;
    }
  } catch {
    // Fall through to a loose address search.
  }

  const runs = value.match(BASE58_RUN);
  if (!runs || runs.length === 0) return null;
  const preferred = runs.find((run) => run.length >= 32 && run.length <= 44);
  return preferred ?? runs[0] ?? null;
}
