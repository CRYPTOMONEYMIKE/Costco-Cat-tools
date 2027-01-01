import type { GapSignal, RankedToken, ScanResult, VerdictKind } from "../types";
import { formatRiskScore, formatTimestamp, formatUsd, shortAddr } from "./format";
import { OFFICIAL_CCAT_MINT } from "./official";

export function computeGap(original: RankedToken | null, clones: RankedToken[], now: number): GapSignal | null {
  if (!original || clones.length === 0) return null;
  const topClone = [...clones].sort((a, b) => b.liquidityUsd - a.liquidityUsd)[0];
  const originalAgeDays = original.pairCreatedAt ? Math.max(0, (now - original.pairCreatedAt) / 86_400_000) : null;
  const cloneAgeDays = topClone.pairCreatedAt ? Math.max(0, (now - topClone.pairCreatedAt) / 86_400_000) : null;
  const liquidityGap =
    topClone.liquidityUsd > 0 ? original.liquidityUsd / topClone.liquidityUsd : original.liquidityUsd > 0 ? Infinity : null;
  const ageGapDays =
    originalAgeDays != null && cloneAgeDays != null ? originalAgeDays - cloneAgeDays : null;
  return {
    liquidityGap: liquidityGap != null && Number.isFinite(liquidityGap) ? liquidityGap : liquidityGap,
    ageGapDays,
    originalLiquidity: original.liquidityUsd,
    cloneLiquidity: topClone.liquidityUsd,
    originalAgeDays,
    cloneAgeDays,
  };
}

export function collectSpoofWarnings(original: RankedToken | null, clones: RankedToken[]): string[] {
  const warnings: string[] = [];
  if (!original) return warnings;
  for (const clone of clones) {
    if (clone.symbol.toUpperCase() === original.symbol.toUpperCase()) {
      warnings.push(`Identical ticker: ${clone.symbol} on a different mint (${shortAddr(clone.mint, 5)})`);
    } else if (clone.name.toUpperCase() === original.name.toUpperCase()) {
      warnings.push(`Identical name: ${clone.name} on a different mint (${shortAddr(clone.mint, 5)})`);
    }
    for (const warning of clone.warnings) {
      warnings.push(`${clone.symbol} (${shortAddr(clone.mint, 4)}): ${warning}`);
    }
  }
  return [...new Set(warnings)].slice(0, 12);
}

export function buildVerdict(input: {
  officialReference: boolean;
  original: RankedToken | null;
  clones: RankedToken[];
  serialCount: number;
  queryDisplay: string;
}): { verdict: VerdictKind; headline: string; plainEnglish: string } {
  const { officialReference, original, clones, serialCount, queryDisplay } = input;

  if (officialReference) {
    const lookalikes = clones.length;
    return {
      verdict: "official",
      headline: "Official Verified Reference",
      plainEnglish:
        lookalikes > 0
          ? `You searched Costco Cat. The official mint is ${OFFICIAL_CCAT_MINT}. Tickers can be copied, so compare the full address character by character. This scan also found ${lookalikes} other token${lookalikes === 1 ? "" : "s"} using a similar ticker. Those are different mints, not the official Costco Cat contract.`
          : `You searched Costco Cat. The official mint is ${OFFICIAL_CCAT_MINT}. Always compare the full address on costcocat.com before you trust any ticker.`,
    };
  }

  if (!original) {
    return {
      verdict: "empty",
      headline: "No Solana match yet",
      plainEnglish: `We could not find a Solana token for ${queryDisplay}. Check the spelling, or paste the full contract address.`,
    };
  }

  if (serialCount > 0 && clones.length > 0) {
    return {
      verdict: "warning",
      headline: "Lookalikes and a shared creator wallet",
      plainEnglish: `We found ${clones.length} lookalike${clones.length === 1 ? "" : "s"} of ${original.symbol}, and at least two tokens share the same creator wallet. That is a serial-rugger pattern: one wallet launching copy after copy. Stick to the full mint address of the token you actually meant.`,
    };
  }

  if (clones.length > 0) {
    const clone = clones[0];
    return {
      verdict: "warning",
      headline: `${clones.length} lookalike${clones.length === 1 ? "" : "s"} found`,
      plainEnglish: `The likely original ${original.symbol} is ${shortAddr(original.mint, 5)} with about ${formatUsd(original.liquidityUsd)} liquidity and ${formatUsd(original.volume24h)} daily volume. A lookalike uses a similar name but a different mint, such as ${shortAddr(clone.mint, 5)} with ${formatUsd(clone.liquidityUsd)} liquidity. Same ticker does not mean same coin.`,
    };
  }

  if (original.warnings.length > 0 && !original.rug?.jupVerified) {
    return {
      verdict: "caution",
      headline: "No clones spotted, but check the flags",
      plainEnglish: `We did not find a same-ticker clone for ${original.symbol}, but this mint still has warning signs: ${original.warnings.slice(0, 3).join(", ")}. Read the receipts below before you trust it.`,
    };
  }

  return {
    verdict: "clean",
    headline: "Likely original, no lookalikes in this scan",
    plainEnglish: `${original.name} (${original.symbol}) stood out as the likely original. This scan did not find another Solana token using the same ticker with weaker liquidity or a newer pair. Still compare the full mint address yourself.`,
  };
}

export function summarizeForShare(result: ScanResult): string {
  const lines = [
    "Costco Cat Copycat & Serial-Rugger Radar",
    `Search: ${result.query.display || result.query.normalized}`,
    `Verdict: ${result.headline}`,
    `Clone count: ${result.cloneCount}`,
  ];
  if (result.original) {
    const leadLabel = result.fictional ? "Oldest mint in cluster" : "Likely original";
    lines.push(`${leadLabel}: ${result.original.symbol} ${result.original.mint}`);
    lines.push(
      `Liquidity ${formatUsd(result.original.liquidityUsd)} · 24h volume ${formatUsd(result.original.volume24h)}`,
    );
    if (result.original.rug?.creator) {
      lines.push(`Creator: ${result.original.rug.creator}`);
    }
    if (result.original.rug?.scoreNormalised != null) {
      lines.push(`RugCheck risk score: ${formatRiskScore(result.original.rug.scoreNormalised)}`);
    }
  }
  lines.push(`Scanned ${formatTimestamp(result.scannedAt)}`);
  if (result.clones[0]) {
    lines.push(`Top lookalike: ${result.clones[0].symbol} ${result.clones[0].mint}`);
  }
  if (result.officialReference && result.officialMint) {
    lines.push(`Official Costco Cat mint: ${result.officialMint}`);
  }
  lines.push(result.plainEnglish);
  lines.push("costcocat.com");
  lines.push("NFA · Paper research aid only");
  return lines.join("\n");
}
