import type { DexPair, TokenSnapshot } from "../types";
import { normalizeTicker } from "./official";

function num(value: number | null | undefined): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

function tokenMatchesQuery(
  token: { name?: string; symbol?: string } | undefined,
  queryTicker: string,
): boolean {
  if (!token || !queryTicker) return false;
  const symbol = normalizeTicker(token.symbol ?? "");
  const name = normalizeTicker(token.name ?? "");
  return symbol === queryTicker || name === queryTicker || name.includes(queryTicker);
}

function pickSide(
  pair: DexPair,
  focusMint: string | null,
  queryTicker: string | null,
): { mint: string; symbol: string; name: string } | null {
  const base = pair.baseToken;
  const quote = pair.quoteToken;
  if (focusMint) {
    if (base?.address === focusMint) {
      return { mint: base.address, symbol: base.symbol || "UNKNOWN", name: base.name || base.symbol || "Unknown" };
    }
    if (quote?.address === focusMint) {
      return { mint: quote.address, symbol: quote.symbol || "UNKNOWN", name: quote.name || quote.symbol || "Unknown" };
    }
  }
  if (queryTicker) {
    if (tokenMatchesQuery(base, queryTicker) && base?.address) {
      return { mint: base.address, symbol: base.symbol || queryTicker, name: base.name || base.symbol || queryTicker };
    }
    if (tokenMatchesQuery(quote, queryTicker) && quote?.address) {
      return { mint: quote.address, symbol: quote.symbol || queryTicker, name: quote.name || quote.symbol || queryTicker };
    }
  }
  if (base?.address) {
    return { mint: base.address, symbol: base.symbol || "UNKNOWN", name: base.name || base.symbol || "Unknown" };
  }
  return null;
}

export function aggregateSolanaPairs(
  pairs: DexPair[],
  options: { focusMint?: string | null; queryTicker?: string | null } = {},
): TokenSnapshot[] {
  const focusMint = options.focusMint ?? null;
  const queryTicker = options.queryTicker ? normalizeTicker(options.queryTicker) : null;
  const byMint = new Map<string, TokenSnapshot>();

  for (const pair of pairs) {
    if ((pair.chainId ?? "").toLowerCase() !== "solana") continue;
    const side = pickSide(pair, focusMint, queryTicker);
    if (!side) continue;

    const existing = byMint.get(side.mint);
    const liquidity = num(pair.liquidity?.usd);
    const volume = num(pair.volume?.h24);
    const created = typeof pair.pairCreatedAt === "number" ? pair.pairCreatedAt : null;
    const socials = Boolean(pair.info?.socials?.some((item) => item?.url));
    const website = Boolean(pair.info?.websites?.some((item) => item?.url));
    const dexUrl = pair.url ?? null;

    if (!existing) {
      byMint.set(side.mint, {
        mint: side.mint,
        symbol: side.symbol,
        name: side.name,
        liquidityUsd: liquidity,
        volume24h: volume,
        pairCreatedAt: created,
        pairCount: 1,
        hasSocials: socials,
        hasWebsite: website,
        dexUrl,
        rug: null,
        rugError: null,
      });
      continue;
    }

    existing.liquidityUsd += liquidity;
    existing.volume24h += volume;
    existing.pairCount += 1;
    existing.hasSocials = existing.hasSocials || socials;
    existing.hasWebsite = existing.hasWebsite || website;
    if (created != null && (existing.pairCreatedAt == null || created < existing.pairCreatedAt)) {
      existing.pairCreatedAt = created;
    }
    if (!existing.dexUrl && dexUrl) existing.dexUrl = dexUrl;
  }

  return [...byMint.values()];
}

export function looksLikeClone(token: TokenSnapshot, original: TokenSnapshot, queryTicker: string): boolean {
  if (token.mint === original.mint) return false;
  const q = normalizeTicker(queryTicker);
  const symbol = normalizeTicker(token.symbol);
  const name = normalizeTicker(token.name);
  const originalSymbol = normalizeTicker(original.symbol);
  const originalName = normalizeTicker(original.name);
  if (q && (symbol === q || name === q || name.includes(q))) return true;
  if (symbol && symbol === originalSymbol) return true;
  if (name && name === originalName) return true;
  if (token.rug?.copycatFlag) return true;
  return false;
}
