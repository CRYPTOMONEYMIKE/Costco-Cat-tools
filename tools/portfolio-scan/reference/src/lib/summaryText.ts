import { NFA_FOOTER } from "./constants";
import { formatPct, formatUsd } from "./score";
import type { PortfolioScanResult } from "./types";

export function formatUtcStamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "Scanned unknown UTC";
  const yyyy = date.getUTCFullYear();
  const mm = String(date.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(date.getUTCDate()).padStart(2, "0");
  const hh = String(date.getUTCHours()).padStart(2, "0");
  const min = String(date.getUTCMinutes()).padStart(2, "0");
  return `Scanned ${yyyy}-${mm}-${dd} ${hh}:${min} UTC`;
}

export function buildPlainTextSummary(result: PortfolioScanResult): string {
  const who = result.source === "demo" ? `Demo: ${result.presetName}` : `Wallet: ${result.wallet}`;
  const lines = [
    "Costco Cat Portfolio Rug-Exposure Scan",
    who,
    `Wallet Health Grade: ${result.grade}`,
    `${result.livesLeft} / 9 Lives Left`,
    `Value at risk: ${formatPct(result.valueAtRiskPct)}`,
    `Exposure: Safe ${formatPct(result.exposure.safePct)} · Caution ${formatPct(result.exposure.cautionPct)} · High-risk ${formatPct(result.exposure.highPct)}`,
    `Portfolio value: ${formatUsd(result.exposure.totalUsd)}`,
    `Scanned ${result.stats.scanned} tokens · skipped ${result.stats.skippedDust} as dust/spam`,
    "",
    result.summary,
    "",
    "What to check first:",
    ...(result.priorities.length
      ? result.priorities.map((item) => `${item.rank}. ${item.title} — ${item.detail}`)
      : ["No urgent flags in the scanned set."]),
    "",
    "Top risk flags:",
    ...(result.topFlags.length ? result.topFlags.map((flag) => `- ${flag}`) : ["- None"]),
    "",
    formatUtcStamp(result.scannedAt),
    NFA_FOOTER,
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
    // Fall through to the textarea path.
  }
  try {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "true");
    area.className = "sr-copy";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(area);
    return ok;
  } catch {
    return false;
  }
}
