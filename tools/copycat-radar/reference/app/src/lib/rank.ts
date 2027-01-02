import type { RankedToken, TokenSnapshot } from "../types";
import { isCanonicalMint, normalizeTicker, OFFICIAL_CCAT_MINT } from "./official";
import { looksLikeClone } from "./aggregate";

export function originalityScore(token: TokenSnapshot, now: number): number {
  const volume = Math.log10(token.volume24h + 1);
  const liquidity = Math.log10(token.liquidityUsd + 1);
  const ageDays = token.pairCreatedAt ? Math.max(0, (now - token.pairCreatedAt) / 86_400_000) : 0;
  const age = Math.min(ageDays, 1500) / 120;
  const social = token.hasSocials ? 1.6 : 0;
  const website = token.hasWebsite ? 0.7 : 0;
  const verified = token.rug?.jupVerified ? 4.5 : 0;
  const canonical = isCanonicalMint(token.mint) ? 7 : 0;
  const official = token.mint === OFFICIAL_CCAT_MINT ? 8 : 0;
  const risk = token.rug?.scoreNormalised != null ? token.rug.scoreNormalised / 22 : 0;
  const mismatch = token.liquidityUsd >= 100_000 && token.volume24h < 50 ? 5 : 0;
  const tiny = token.liquidityUsd > 0 && token.liquidityUsd < 2_000 ? 1.5 : 0;
  return volume * 3.4 + liquidity * 1.05 + age + social + website + verified + canonical + official - risk - mismatch - tiny;
}

export function rankTokens(
  tokens: TokenSnapshot[],
  options: { queryTicker: string; now: number; preferredMint?: string | null },
): RankedToken[] {
  const scored = tokens.map((token) => ({
    ...token,
    score: originalityScore(token, options.now),
    role: "related" as const,
    warnings: collectWarnings(token),
  }));

  scored.sort((a, b) => b.score - a.score || b.volume24h - a.volume24h || b.liquidityUsd - a.liquidityUsd);

  if (scored.length === 0) return [];

  let original = scored[0];
  if (options.preferredMint) {
    const preferred = scored.find((token) => token.mint === options.preferredMint);
    if (preferred) original = preferred;
  }

  const queryTicker = normalizeTicker(options.queryTicker || original.symbol);
  return scored
    .map((token) => {
      if (token.mint === original.mint) {
        return { ...token, role: "original" as const };
      }
      if (looksLikeClone(token, original, queryTicker)) {
        return { ...token, role: "clone" as const };
      }
      return { ...token, role: "related" as const };
    })
    .sort((a, b) => {
      const rank = { original: 0, clone: 1, related: 2 };
      if (rank[a.role] !== rank[b.role]) return rank[a.role] - rank[b.role];
      if (a.role === "clone") {
        return cloneDanger(b) - cloneDanger(a) || a.liquidityUsd - b.liquidityUsd;
      }
      return b.score - a.score;
    });
}

function cloneDanger(token: RankedToken): number {
  const risk = token.rug?.scoreNormalised ?? 0;
  const tiny = token.liquidityUsd < 5_000 ? 20 : 0;
  const young = token.pairCreatedAt && Date.now() - token.pairCreatedAt < 14 * 86_400_000 ? 10 : 0;
  const flags = token.warnings.length * 3;
  return risk + tiny + young + flags;
}

export function collectWarnings(token: TokenSnapshot): string[] {
  const warnings: string[] = [];
  const verified = Boolean(token.rug?.jupVerified) || isCanonicalMint(token.mint);
  if (!token.hasSocials && !verified) warnings.push("Missing socials");
  if (token.liquidityUsd > 0 && token.liquidityUsd < 5_000) warnings.push("Tiny liquidity pool");
  if (token.liquidityUsd >= 100_000 && token.volume24h < 50) {
    warnings.push("Big pool, almost no trading");
  }
  if (token.rug?.copycatFlag) warnings.push("RugCheck copycat flag");
  if (token.rug?.insiderFlag) warnings.push("Insider / holder concentration flag");
  if (token.rug?.dangerFlag) warnings.push("RugCheck danger flag");
  if (!verified && token.rug?.freezeAuthorityActive) warnings.push("Freeze authority still on");
  if (!verified && token.rug?.mintAuthorityActive) warnings.push("Mint authority still on");
  if (token.rug?.mutableMetadata) warnings.push("Mutable metadata");
  if (token.rug?.risks.some((risk) => /honeypot/i.test(risk.name) || /honeypot/i.test(risk.description))) {
    warnings.push("Honeypot-style warning");
  }
  return warnings;
}

export function pickOriginal(tokens: RankedToken[]): RankedToken | null {
  return tokens.find((token) => token.role === "original") ?? tokens[0] ?? null;
}

export function pickClones(tokens: RankedToken[]): RankedToken[] {
  return tokens.filter((token) => token.role === "clone");
}
