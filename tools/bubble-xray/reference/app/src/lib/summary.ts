import { formatPct, formatUsd, utcStamp } from "./format";
import type { ScanResult } from "./types";
import { buildVerdict } from "./verdict";

export function buildPlainSummary(result: ScanResult): string {
  const verdict = buildVerdict(result.analysis, {
    holdersMissing: result.holdersMissing,
    graphEmpty: result.graphEmpty,
    graphFailed: result.graphFailed,
  });
  const lines = [
    `Costco Cat Holder Bubble Map & Bundle X-Ray`,
    `${result.name} (${result.symbol})`,
    `Mint: ${result.mint}`,
    `Scanned ${utcStamp(new Date(result.scannedAt))}`,
    "",
    verdict,
    `Top cluster: ${formatPct(result.analysis.topClusterPct)}`,
    `Linked wallets: ${result.analysis.linkedWalletCount}`,
    `Top-10 excluding labeled pools/lockers: ${formatPct(result.analysis.top10ExInfraPct)}`,
    `Liquidity: ${result.market.liquidityUsd > 0 ? formatUsd(result.market.liquidityUsd) : "None reported"}`,
    `Price: ${formatUsd(result.market.priceUsd, 6)}`,
    "",
    "NFA · Research aid only. Not affiliated with Costco Wholesale.",
  ];
  return lines.join("\n");
}

export async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fall through to the textarea fallback.
  }

  try {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "true");
    area.style.position = "fixed";
    area.style.left = "-9999px";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(area);
    return ok;
  } catch {
    return false;
  }
}
