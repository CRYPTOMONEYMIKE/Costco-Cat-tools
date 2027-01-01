import { WRAPPED_SOL_MINT } from "./constants";
import { bpsToPercent, formatSol, formatUsd, shortenAddress } from "./format";
import type { FeeReport } from "./scan";

export function isSolQuoted(report: FeeReport): boolean {
  return !report.flags.quoteMint || report.flags.quoteMint === WRAPPED_SOL_MINT;
}

export function formatCurveWaiting(report: FeeReport): string | null {
  if (!report.curveCreatorFeeLamports || report.curveCreatorFeeLamports <= 0) {
    return null;
  }
  if (isSolQuoted(report)) {
    return formatSol(report.curveCreatorFeeLamports);
  }
  return `${report.curveCreatorFeeLamports} quote-token units`;
}

export type VerdictCardModel = {
  eyebrow: string;
  title: string;
  tokenLine: string;
  mintLine: string;
  headline: string;
  detailLines: string[];
  vaultLine: string;
  warning: string | null;
  footer: string;
};

export function verdictHeadline(report: FeeReport): string {
  if (report.feeMode === "unknown-creator") {
    return "This older curve does not store a creator address";
  }
  if (report.feeMode === "holder-rewards") {
    return "Creator fees go to the holder-rewards vault";
  }
  if (report.feeMode === "single") {
    return "100% of creator fees go to one wallet";
  }
  if (report.adminRevoked) {
    return "Creator fees follow a locked split";
  }
  return "Creator fees are split, and the split can still change";
}

export function buildVerdictCardModel(report: FeeReport): VerdictCardModel {
  const tokenBits = [report.tokenName, report.tokenSymbol ? `$${report.tokenSymbol}` : null]
    .filter((bit): bit is string => Boolean(bit))
    .join(" · ");

  const detailLines = report.recipients.map(
    (recipient) =>
      `${bpsToPercent(recipient.shareBps)}  ${shortenAddress(recipient.address, 6)}`,
  );

  let vaultLine = "Unclaimed vault balance was not available for this layout";
  if (report.unclaimedLamports !== null) {
    const usd = formatUsd(report.unclaimedUsd);
    vaultLine = usd
      ? `Unclaimed in vault: ${formatSol(report.unclaimedLamports)} (${usd})`
      : `Unclaimed in vault: ${formatSol(report.unclaimedLamports)}`;
    const waiting = formatCurveWaiting(report);
    if (waiting) {
      vaultLine += ` · curve waiting: ${waiting}`;
    }
  }

  let warning: string | null = null;
  if (report.feeMode === "sharing" && report.adminRevoked === false) {
    warning = "Admin is still active — the split can still be changed";
  } else if (report.feeMode === "sharing" && report.adminRevoked === true) {
    warning = "Admin revoked — this split is locked";
  }

  return {
    eyebrow: report.demo ? "COSTCO CAT FEE TRAIL · DEMO" : "COSTCO CAT FEE TRAIL",
    title: "Who gets paid the creator fees?",
    tokenLine: tokenBits || "Pump.fun coin",
    mintLine: shortenAddress(report.mint, 6),
    headline: verdictHeadline(report),
    detailLines,
    vaultLine,
    warning,
    footer:
      "costcocat.com  ·  read-only  ·  no wallet connect  ·  Not affiliated with Costco Wholesale.",
  };
}
