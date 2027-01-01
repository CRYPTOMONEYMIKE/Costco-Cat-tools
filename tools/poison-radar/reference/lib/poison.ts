import {
  isDustAmount,
  isSolanaAddress,
  lookalikeMatch,
  shortenAddress,
} from "./addresses";
import type {
  DustFlood,
  ScanReport,
  SpoofPair,
  VerdictLevel,
  WalletTransfer,
} from "./types";

function uniqueAddresses(transfers: WalletTransfer[]): string[] {
  const seen = new Set<string>();
  const ordered: string[] = [];
  for (const transfer of transfers) {
    if (!transfer.counterparty || seen.has(transfer.counterparty)) continue;
    seen.add(transfer.counterparty);
    ordered.push(transfer.counterparty);
  }
  return ordered;
}

export function findSpoofPairs(transfers: WalletTransfer[]): SpoofPair[] {
  const realTransfers = transfers.filter((transfer) => !transfer.dust);
  const dustTransfers = transfers.filter((transfer) => transfer.dust);
  const realAddresses = uniqueAddresses(realTransfers);
  const dustAddresses = uniqueAddresses(dustTransfers);
  const pairs: SpoofPair[] = [];
  const usedSpoofs = new Set<string>();

  for (const spoofAddress of dustAddresses) {
    if (usedSpoofs.has(spoofAddress)) continue;
    if (realAddresses.includes(spoofAddress)) continue;

    let best: SpoofPair | null = null;
    for (const realAddress of realAddresses) {
      const match = lookalikeMatch(realAddress, spoofAddress);
      if (!match) continue;
      const candidate: SpoofPair = {
        realAddress,
        spoofAddress,
        match,
        dustTransfers: dustTransfers.filter(
          (transfer) => transfer.counterparty === spoofAddress,
        ),
        realTransfers: realTransfers.filter(
          (transfer) => transfer.counterparty === realAddress,
        ),
      };
      if (
        !best ||
        match.prefixLength + match.suffixLength >
          best.match.prefixLength + best.match.suffixLength
      ) {
        best = candidate;
      }
    }

    if (best) {
      usedSpoofs.add(spoofAddress);
      pairs.push(best);
    }
  }

  return pairs;
}

export function findDustFloods(transfers: WalletTransfer[]): DustFlood[] {
  const groups = new Map<string, WalletTransfer[]>();
  for (const transfer of transfers) {
    if (!transfer.dust) continue;
    const list = groups.get(transfer.counterparty) ?? [];
    list.push(transfer);
    groups.set(transfer.counterparty, list);
  }

  const floods: DustFlood[] = [];
  for (const [sender, list] of groups) {
    floods.push({ sender, count: list.length, transfers: list });
  }

  floods.sort((a, b) => b.count - a.count);
  return floods;
}

function headlineFor(
  verdict: VerdictLevel,
  spoofCount: number,
  dustPingCount: number,
): string {
  if (verdict === "HIGH RISK") {
    const noun = spoofCount === 1 ? "address" : "addresses";
    return `Found ${spoofCount} spoofed lookalike ${noun} hiding in your recent transaction history — do NOT copy addresses from your wallet history`;
  }
  if (verdict === "CAUTION") {
    const noun = dustPingCount === 1 ? "ping" : "pings";
    return `Found ${dustPingCount} tiny dust ${noun} in this wallet history. No lookalike spoof matched a real counterparty, but do not copy unknown addresses from history.`;
  }
  return "No spoofed lookalike addresses found in the scanned history. Still compare every character before you send — never copy a destination from wallet history alone.";
}

function technicalLines(report: {
  scannedCount: number;
  spoofPairs: SpoofPair[];
  dustPingCount: number;
  dustFloods: DustFlood[];
}): string[] {
  const lines = [
    `Scanned ${report.scannedCount} recent transfer${report.scannedCount === 1 ? "" : "s"} for dust (< 0.001 SOL or < 0.01 USDC) and lookalike counterparties.`,
    "A lookalike shares at least 3 leading and 3 trailing characters with a real higher-value counterparty from the same wallet.",
  ];

  if (report.spoofPairs.length > 0) {
    for (const pair of report.spoofPairs) {
      lines.push(
        `Spoof ${shortenAddress(pair.spoofAddress, 6)} mimics real counterparty ${shortenAddress(pair.realAddress, 6)} (${pair.match.prefixLength} leading + ${pair.match.suffixLength} trailing characters match; the middle does not).`,
      );
    }
  } else {
    lines.push("No dust counterparty shared matching ends with a real higher-value counterparty.");
  }

  if (report.dustPingCount > 0) {
    lines.push(
      `${report.dustPingCount} dust transfer${report.dustPingCount === 1 ? "" : "s"} from ${report.dustFloods.length} sender${report.dustFloods.length === 1 ? "" : "s"} were treated as spam or bait.`,
    );
  } else {
    lines.push("No zero-value or sub-cent dust transfers were found.");
  }

  lines.push(
    "This scan is read-only. It never connects a wallet, never asks you to sign, and never needs a seed phrase.",
  );
  return lines;
}

export function analyzeTransfers(
  wallet: string,
  transfers: WalletTransfer[],
  extras: Pick<ScanReport, "source" | "demoId" | "demoLabel">,
): ScanReport {
  const normalized = transfers.map((transfer) => ({
    ...transfer,
    dust: transfer.dust || isDustAmount(transfer.asset, transfer.amount),
  }));

  const spoofPairs = findSpoofPairs(normalized);
  const dustFloods = findDustFloods(normalized);
  const dustPingCount = normalized.filter((transfer) => transfer.dust).length;

  let verdict: VerdictLevel = "CLEAN";
  if (spoofPairs.length > 0) verdict = "HIGH RISK";
  else if (dustPingCount >= 3) verdict = "CAUTION";
  else if (dustPingCount > 0) verdict = "CAUTION";

  const report: ScanReport = {
    wallet,
    source: extras.source,
    demoId: extras.demoId,
    demoLabel: extras.demoLabel,
    scannedCount: normalized.length,
    transfers: normalized,
    spoofPairs,
    dustFloods,
    dustPingCount,
    verdict,
    headline: "",
    technical: [],
  };

  report.headline = headlineFor(verdict, spoofPairs.length, dustPingCount);
  report.technical = technicalLines(report);
  return report;
}

export function assertPublicWallet(address: string): boolean {
  return isSolanaAddress(address);
}
