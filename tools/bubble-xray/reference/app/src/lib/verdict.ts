import { formatPct } from "./format";
import type { HolderAnalysis, MarketSummary, RugReport } from "./types";

export const HONEST_LIMIT =
  "On-chain links only show wallets that interacted directly. Clusters funded through a CEX or bridge may not appear.";

export function buildVerdict(
  analysis: HolderAnalysis,
  options?: { holdersMissing?: boolean; graphEmpty?: boolean; graphFailed?: boolean },
): string {
  if (options?.holdersMissing) {
    return "No top-holder list came back for this mint, so the bubble map cannot judge concentration yet.";
  }
  if (analysis.nodes.length === 0) {
    return "No holders were available to map.";
  }
  if (options?.graphFailed && analysis.linkedClusterCount === 0) {
    return "Insider-cluster data could not be loaded, so linked wallets cannot be judged from this scan.";
  }
  if (analysis.linkedClusterCount === 0) {
    return "No linked insider clusters found in top holders.";
  }

  const clusterWord = analysis.linkedClusterCount === 1 ? "cluster" : "clusters";
  const walletWord = analysis.linkedWalletCount === 1 ? "wallet" : "wallets";
  return `${analysis.linkedClusterCount} linked ${clusterWord} control ${formatPct(analysis.linkedSupplyPct)} of supply across ${analysis.linkedWalletCount} ${walletWord} — top cluster alone holds ${formatPct(analysis.topClusterPct)}.`;
}

export function buildTechnicalNotes(
  analysis: HolderAnalysis,
  report: RugReport | null | undefined,
  market: MarketSummary,
): string[] {
  const notes = [
    `Top-10 concentration, raw: ${formatPct(analysis.top10RawPct)}.`,
    `Top-10 concentration excluding labeled pools, lockers, exchanges, and burns: ${formatPct(analysis.top10ExInfraPct)}.`,
    `Linked cluster count: ${analysis.linkedClusterCount}.`,
    `Labeled pool / locker / exchange wallets in the map: ${analysis.infraCount}.`,
  ];

  if (market.pairCount === 0) {
    notes.push("No DexScreener pair matched this mint as the base token.");
  } else if (market.liquidityUsd <= 0) {
    notes.push("Matched pairs report zero liquidity.");
  } else {
    notes.push(`Matched base-token liquidity: about $${Math.round(market.liquidityUsd).toLocaleString("en-US")}.`);
  }

  const risks = report?.risks ?? [];
  if (risks.length === 0) {
    notes.push("RugCheck listed no risk flags.");
  } else {
    notes.push(
      `RugCheck risk flags: ${risks
        .map((risk) => `${risk.name}${risk.level ? ` (${risk.level})` : ""}`)
        .join("; ")}.`,
    );
  }

  if (typeof report?.score_normalised === "number") {
    notes.push(`RugCheck normalised score: ${report.score_normalised}.`);
  }

  notes.push(HONEST_LIMIT);
  return notes;
}
