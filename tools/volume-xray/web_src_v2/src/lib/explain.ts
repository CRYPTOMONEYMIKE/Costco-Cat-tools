import { formatPct, formatRatio, formatUsd } from "./format";
import type { AnalysisResult, VerdictKind } from "./types";

export function verdictLabel(verdict: VerdictKind): string {
  if (verdict === "organic") return "ORGANIC VOLUME";
  if (verdict === "mixed") return "MIXED / WATCH CLOSELY";
  if (verdict === "wash") return "LIKELY WASH-TRADED";
  return "NOT ENOUGH TRADES YET";
}

export function buildPlainEnglish(input: {
  verdict: VerdictKind;
  tradeCount: number;
  uniqueWallets: number;
  pingPongTrades: number;
  pingPongWalletCount: number;
  topWalletCountForShare: number;
  topShareTrades: number;
  identicalCount: number;
  identicalUsd: number | null;
  buyShare: number;
  volLiqRatio: number | null;
  limitedTape: boolean;
}): string {
  const {
    verdict,
    tradeCount,
    uniqueWallets,
    pingPongTrades,
    pingPongWalletCount,
    topShareTrades,
    topWalletCountForShare,
    identicalCount,
    identicalUsd,
    buyShare,
    volLiqRatio,
    limitedTape,
  } = input;

  if (tradeCount === 0) {
    return limitedTape
      ? "We found the token, but no recent trades came back yet. Try again in a minute, or tap a built-in scenario to see how the X-ray works."
      : "There are no trades to inspect. Paste a token address, pick a live example, or try a built-in scenario.";
  }
  if (tradeCount === 1) {
    return "Only 1 recent trade showed up. That is too little tape to tell real shoppers from volume bots. Check back after more trades print.";
  }
  if (verdict === "insufficient") {
    const thinBuyOnly = tradeCount < 20 && (buyShare >= 0.9 || buyShare <= 0.1);
    if (thinBuyOnly) {
      return `Only ${tradeCount} recent trades showed up, and almost all of them went one way. That is too thin to call the volume organic. Wait for a thicker two-sided tape.`;
    }
    return `Only ${tradeCount} recent trades showed up from ${uniqueWallets} wallet${uniqueWallets === 1 ? "" : "s"}. Wait for a thicker tape before trusting a volume verdict.`;
  }

  if (verdict === "wash") {
    if (pingPongTrades >= Math.round(tradeCount * 0.45) && pingPongWalletCount > 0) {
      return `${pingPongTrades} of the last ${tradeCount} trades came from just ${pingPongWalletCount} wallet${pingPongWalletCount === 1 ? "" : "s"} trading back and forth. That is a classic volume-bot loop: the same wallets buy and sell to each other so the chart looks busy.`;
    }
    if (topShareTrades >= Math.round(tradeCount * 0.6)) {
      return `${topShareTrades} of the last ${tradeCount} trades came from the top ${topWalletCountForShare} wallet${topWalletCountForShare === 1 ? "" : "s"}. Real coins usually have a crowd of different buyers and sellers, not a tiny group printing most of the tape.`;
    }
    if (identicalCount >= 40 && identicalUsd != null) {
      return `${identicalCount} of the last ${tradeCount} trades were almost the same size, about ${formatUsd(identicalUsd)}. People buying snacks do not all spend the exact same dollar amount. Robots often do.`;
    }
    return `The last ${tradeCount} trades look staged. Only ${uniqueWallets} wallets showed up, and the tape has the fingerprints of volume bots rather than a real crowd.`;
  }

  if (verdict === "mixed") {
    const limitedBit = limitedTape
      ? " This tape is thin, so treat the score as a first look rather than a final call."
      : "";
    return `Some of this tape looks like real shoppers, and some of it looks automated. ${uniqueWallets} wallets made the last ${tradeCount} trades. Watch the top wallets and any copy-paste trade sizes before you trust the volume number.${limitedBit}`;
  }

  const twoSided = buyShare > 0.15 && buyShare < 0.85;
  const volBit =
    volLiqRatio != null && Number.isFinite(volLiqRatio) && volLiqRatio > 0 && volLiqRatio < 8 && tradeCount >= 25
      ? ` 24h volume is about ${formatRatio(volLiqRatio)} the pool's liquidity.`
      : "";
  const crowdBit = twoSided
    ? "with mixed buy and sell sizes"
    : "though the recent tape leans one way";
  const limitedBit = limitedTape
    ? " Fewer than 25 recent trades came back, so this is a limited tape."
    : "";
  return `${uniqueWallets} different wallets made the last ${tradeCount} trades, ${crowdBit}. That looks like a real crowd, not a handful of bots painting volume.${volBit}${limitedBit}`;
}

export function buildFindings(result: Pick<
  AnalysisResult,
  | "tradeCount"
  | "uniqueWallets"
  | "topWalletTradeShare"
  | "top3TradeShare"
  | "pingPongPairs"
  | "pingPongTradeShare"
  | "identicalClusterCount"
  | "identicalClusterUsd"
  | "buyShare"
  | "volLiqRatio"
  | "verdict"
>): string[] {
  const findings: string[] = [];
  if (result.tradeCount === 0) {
    findings.push("No recent trades were available to X-ray.");
    return findings;
  }
  findings.push(
    `${result.uniqueWallets} unique wallets made ${result.tradeCount} trades (${formatPct(result.tradeCount ? result.uniqueWallets / result.tradeCount : 0)} unique).`,
  );
  findings.push(
    `The top wallet made ${formatPct(result.topWalletTradeShare)} of trades; the top 3 made ${formatPct(result.top3TradeShare)}.`,
  );
  findings.push(
    `${result.pingPongPairs} ping-pong round trips covered ${formatPct(result.pingPongTradeShare)} of the tape.`,
  );
  if (result.identicalClusterCount >= 40 && result.identicalClusterUsd != null) {
    findings.push(
      `${result.identicalClusterCount} trades clustered near ${formatUsd(result.identicalClusterUsd)}, a robotic size spike.`,
    );
  }
  findings.push(`Buys were ${formatPct(result.buyShare)} of the inspected trades.`);
  if (result.volLiqRatio != null) {
    findings.push(`24h volume / liquidity is ${formatRatio(result.volLiqRatio)}.`);
  }
  return findings.slice(0, 6);
}

export function buildTechnicalSummary(result: AnalysisResult): string {
  if (result.verdict === "insufficient") {
    return "The six wash-trade checks need a thicker recent tape. Market stats can still load, but the Organic Score stays on hold until more trades arrive.";
  }
  const worst = [...result.signals].sort((a, b) => a.organicScore - b.organicScore)[0];
  return `Organic Volume Score ${Math.round(result.organicScore)}/100. Weakest check: ${worst?.name ?? "n/a"} (${Math.round(worst?.organicScore ?? 0)}/100). ${worst?.detail ?? ""}`.trim();
}
