import { AFFILIATION, DISCLAIMER, SITE } from "./copyRules";
import { formatTimestamp, shortenCa } from "./format";
import type { RadarCard } from "./types";

export function buildShareSummary(card: RadarCard): string {
  const checks = card.checks
    .map((check) => `• ${check.title}: ${check.score}/${check.max} — ${check.plain}`)
    .join("\n");

  return [
    "Costco Cat Launch Radar",
    `${card.name} ($${card.symbol})`,
    `CA: ${shortenCa(card.mint, 4)}`,
    `Safety Score: ${card.score}/100 · ${card.verdict}`,
    card.source === "demo"
      ? `Mode: ${card.demoLabel ?? "FICTIONAL DEMO"}`
      : "Mode: live public DexScreener scan",
    "",
    checks,
    "",
    card.takeaway,
    `Scanned: ${formatTimestamp(card.fetchedAt)}`,
    DISCLAIMER,
    AFFILIATION,
    SITE,
  ].join("\n");
}
