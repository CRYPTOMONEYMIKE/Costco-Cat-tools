import { clamp } from "./format";
import type {
  CadenceSignal,
  ConcentrationSignal,
  HistogramBin,
  IdenticalSizeSignal,
  MarketSnapshot,
  PingPongPair,
  PingPongSignal,
  Trade,
  TraderRow,
  UniqueTradersSignal,
  VolLiqSignal,
} from "./types";

export const PING_PONG_WINDOW_MS = 5 * 60 * 1000;
export const PING_PONG_AMOUNT_TOLERANCE = 0.15;
export const IDENTICAL_SIZE_TOLERANCE = 0.01;
export const IDENTICAL_SIZE_FLAG_COUNT = 40;
export const MIN_TRADES_FOR_VERDICT = 8;
export const LIMITED_TAPE_TRADES = 25;
export const THIN_TAPE_TRADES = 20;
export const DEEP_LIQUIDITY_USD = 1_000_000;
export const ROBOTIC_SPIKE_COUNT = 40;

export function uniqueWallets(trades: Trade[]): string[] {
  return [...new Set(trades.map((t) => t.wallet).filter(Boolean))];
}

export function detectUniqueTraders(trades: Trade[]): UniqueTradersSignal {
  const tradeCount = trades.length;
  const unique = uniqueWallets(trades).length;
  const uniqueRatio = tradeCount === 0 ? 0 : unique / tradeCount;
  let organicScore = 50;
  if (tradeCount === 0) {
    organicScore = 50;
  } else if (uniqueRatio >= 0.55) {
    organicScore = 100;
  } else if (uniqueRatio >= 0.35) {
    organicScore = 70 + ((uniqueRatio - 0.35) / 0.2) * 30;
  } else if (uniqueRatio >= 0.18) {
    organicScore = 40 + ((uniqueRatio - 0.18) / 0.17) * 30;
  } else if (uniqueRatio >= 0.08) {
    organicScore = 15 + ((uniqueRatio - 0.08) / 0.1) * 25;
  } else {
    organicScore = (uniqueRatio / 0.08) * 15;
  }
  if (tradeCount >= 80 && unique <= 8) organicScore = Math.min(organicScore, 12);
  if (tradeCount >= 40 && unique <= 4) organicScore = Math.min(organicScore, 8);
  return {
    uniqueWallets: unique,
    tradeCount,
    uniqueRatio,
    organicScore: clamp(organicScore),
  };
}

function volumeByWallet(trades: Trade[]): Map<string, { trades: number; volumeUsd: number; buys: number; sells: number }> {
  const map = new Map<string, { trades: number; volumeUsd: number; buys: number; sells: number }>();
  for (const trade of trades) {
    const row = map.get(trade.wallet) ?? { trades: 0, volumeUsd: 0, buys: 0, sells: 0 };
    row.trades += 1;
    row.volumeUsd += trade.volumeUsd;
    if (trade.side === "buy") row.buys += 1;
    else row.sells += 1;
    map.set(trade.wallet, row);
  }
  return map;
}

export function detectConcentration(trades: Trade[]): ConcentrationSignal {
  const tradeCount = trades.length;
  const totalVolume = trades.reduce((sum, t) => sum + t.volumeUsd, 0);
  const wallets = [...volumeByWallet(trades).entries()];
  const rankedByTrades = [...wallets].sort((a, b) => {
    if (b[1].trades !== a[1].trades) return b[1].trades - a[1].trades;
    return b[1].volumeUsd - a[1].volumeUsd;
  });
  const rankedByVolume = [...wallets].sort((a, b) => {
    if (b[1].volumeUsd !== a[1].volumeUsd) return b[1].volumeUsd - a[1].volumeUsd;
    return b[1].trades - a[1].trades;
  });
  const top = rankedByTrades[0];
  const top3 = rankedByTrades.slice(0, 3);
  const topByVolume = rankedByVolume[0];
  const top3ByVolume = rankedByVolume.slice(0, 3);
  const topWalletTradeShare = tradeCount && top ? top[1].trades / tradeCount : 0;
  const topWalletVolumeShare = totalVolume && topByVolume ? topByVolume[1].volumeUsd / totalVolume : 0;
  const top3TradeShare = tradeCount ? top3.reduce((sum, row) => sum + row[1].trades, 0) / tradeCount : 0;
  const top3VolumeShare = totalVolume ? top3ByVolume.reduce((sum, row) => sum + row[1].volumeUsd, 0) / totalVolume : 0;

  const worstShare = Math.max(topWalletTradeShare, topWalletVolumeShare, top3TradeShare * 0.85, top3VolumeShare * 0.85);
  let organicScore = 100;
  if (worstShare >= 0.8) organicScore = 4;
  else if (worstShare >= 0.6) organicScore = 4 + ((0.8 - worstShare) / 0.2) * 18;
  else if (worstShare >= 0.4) organicScore = 22 + ((0.6 - worstShare) / 0.2) * 28;
  else if (worstShare >= 0.22) organicScore = 50 + ((0.4 - worstShare) / 0.18) * 30;
  else organicScore = 80 + ((0.22 - worstShare) / 0.22) * 20;

  const unique = wallets.length;
  if (tradeCount >= 80 && unique > 0 && unique <= 10) {
    organicScore = Math.min(organicScore, 18);
  }

  return {
    topWallet: top?.[0] ?? null,
    topWalletTrades: top?.[1].trades ?? 0,
    topWalletTradeShare,
    topWalletVolumeShare,
    top3TradeShare,
    top3VolumeShare,
    organicScore: clamp(organicScore),
  };
}

function amountsSimilar(a: number, b: number, tolerance: number): boolean {
  const denom = Math.max(a, b, 1e-9);
  return Math.abs(a - b) / denom <= tolerance;
}

export function detectPingPong(trades: Trade[]): PingPongSignal {
  const byWallet = new Map<string, { trade: Trade; index: number }[]>();
  trades.forEach((trade, index) => {
    const list = byWallet.get(trade.wallet) ?? [];
    list.push({ trade, index });
    byWallet.set(trade.wallet, list);
  });

  const pairs: PingPongPair[] = [];
  const used = new Set<number>();
  const pingPongWallets = new Set<string>();

  for (const [wallet, rows] of byWallet) {
    const sorted = [...rows].sort((a, b) => a.trade.timestamp - b.trade.timestamp);
    for (let i = 0; i < sorted.length; i += 1) {
      const left = sorted[i];
      if (used.has(left.index)) continue;
      let bestJ = -1;
      let bestGap = Number.POSITIVE_INFINITY;
      for (let j = i + 1; j < sorted.length; j += 1) {
        const right = sorted[j];
        const gap = right.trade.timestamp - left.trade.timestamp;
        if (gap > PING_PONG_WINDOW_MS) break;
        if (used.has(right.index)) continue;
        if (right.trade.side === left.trade.side) continue;
        if (!amountsSimilar(left.trade.volumeUsd, right.trade.volumeUsd, PING_PONG_AMOUNT_TOLERANCE)) continue;
        if (gap < bestGap) {
          bestGap = gap;
          bestJ = j;
        }
      }
      if (bestJ >= 0) {
        const right = sorted[bestJ];
        used.add(left.index);
        used.add(right.index);
        pingPongWallets.add(wallet);
        const buy = left.trade.side === "buy" ? left : right;
        const sell = left.trade.side === "sell" ? left : right;
        pairs.push({
          wallet,
          buyIndex: buy.index,
          sellIndex: sell.index,
          buyUsd: buy.trade.volumeUsd,
          sellUsd: sell.trade.volumeUsd,
          gapMs: bestGap,
        });
      }
    }
  }

  const tradeCount = trades.length;
  const pingPongTrades = used.size;
  const pingPongTradeShare = tradeCount ? pingPongTrades / tradeCount : 0;
  let organicScore = 100;
  if (pingPongTradeShare >= 0.7) organicScore = 4;
  else if (pingPongTradeShare >= 0.45) organicScore = 4 + ((0.7 - pingPongTradeShare) / 0.25) * 18;
  else if (pingPongTradeShare >= 0.22) organicScore = 22 + ((0.45 - pingPongTradeShare) / 0.23) * 30;
  else if (pingPongTradeShare >= 0.08) organicScore = 52 + ((0.22 - pingPongTradeShare) / 0.14) * 28;
  else organicScore = 80 + ((0.08 - pingPongTradeShare) / 0.08) * 20;

  return {
    pairs,
    pairCount: pairs.length,
    pingPongTrades,
    pingPongTradeShare,
    pingPongWallets: [...pingPongWallets],
    organicScore: clamp(organicScore),
  };
}

export function clusterTradeSizes(
  trades: Trade[],
  tolerance = IDENTICAL_SIZE_TOLERANCE,
): { count: number; share: number; usd: number | null } {
  const amounts = trades.map((t) => t.volumeUsd).filter((v) => Number.isFinite(v) && v > 0).sort((a, b) => a - b);
  if (!amounts.length) return { count: 0, share: 0, usd: null };

  let bestCount = 1;
  let bestUsd = amounts[0];
  let i = 0;
  while (i < amounts.length) {
    let j = i + 1;
    const start = amounts[i];
    while (j < amounts.length && amountsSimilar(start, amounts[j], tolerance)) j += 1;
    const count = j - i;
    if (count > bestCount) {
      bestCount = count;
      const slice = amounts.slice(i, j);
      bestUsd = slice[Math.floor(slice.length / 2)];
    }
    i += 1;
  }

  return {
    count: bestCount,
    share: bestCount / trades.length,
    usd: bestUsd,
  };
}

export function detectIdenticalSizes(trades: Trade[]): IdenticalSizeSignal {
  const cluster = clusterTradeSizes(trades);
  let organicScore = 100;
  if (cluster.count >= IDENTICAL_SIZE_FLAG_COUNT && cluster.share >= 0.45) organicScore = 4;
  else if (cluster.count >= IDENTICAL_SIZE_FLAG_COUNT) organicScore = 12;
  else if (cluster.share >= 0.35) organicScore = 18;
  else if (cluster.share >= 0.2) organicScore = 40;
  else if (cluster.share >= 0.1) organicScore = 65;
  else organicScore = 90;

  if (trades.length < 12) organicScore = Math.max(organicScore, 55);

  return {
    clusterCount: cluster.count,
    clusterShare: cluster.share,
    clusterUsd: cluster.usd,
    organicScore: clamp(organicScore),
  };
}

export function detectCadence(trades: Trade[]): CadenceSignal {
  const buys = trades.filter((t) => t.side === "buy").length;
  const sells = trades.length - buys;
  const buyShare = trades.length ? buys / trades.length : 0.5;

  const byWallet = new Map<string, Trade[]>();
  for (const trade of trades) {
    const list = byWallet.get(trade.wallet) ?? [];
    list.push(trade);
    byWallet.set(trade.wallet, list);
  }
  let flips = 0;
  let steps = 0;
  for (const list of byWallet.values()) {
    const sorted = [...list].sort((a, b) => a.timestamp - b.timestamp);
    for (let i = 1; i < sorted.length; i += 1) {
      steps += 1;
      if (sorted[i].side !== sorted[i - 1].side) flips += 1;
    }
  }
  const alternationRate = steps ? flips / steps : 0;
  const uniqueRatio = trades.length ? uniqueWallets(trades).length / trades.length : 1;
  const identical = detectIdenticalSizes(trades);
  const roboticFiftyFifty =
    trades.length >= 40 &&
    Math.abs(buyShare - 0.5) <= 0.05 &&
    uniqueRatio < 0.15 &&
    (identical.clusterShare >= 0.35 || alternationRate >= 0.75);
  const honeypotTape = trades.length >= 20 && (buyShare >= 0.95 || buyShare <= 0.05);

  let organicScore = 88;
  if (honeypotTape) organicScore = 12;
  else if (roboticFiftyFifty) organicScore = 10;
  else if (Math.abs(buyShare - 0.5) <= 0.04 && uniqueRatio < 0.2 && trades.length >= 40) organicScore = 38;
  else if (buyShare >= 0.85 || buyShare <= 0.15) organicScore = 42;
  else if (buyShare >= 0.75 || buyShare <= 0.25) organicScore = 62;
  else organicScore = 90;

  return {
    buys,
    sells,
    buyShare,
    alternationRate,
    roboticFiftyFifty,
    honeypotTape,
    organicScore: clamp(organicScore),
  };
}

export function detectVolLiq(
  market: MarketSnapshot | null,
  uniqueRatio: number,
  tradeCount: number,
): VolLiqSignal {
  const volume24h = market?.volume.h24 ?? 0;
  const liquidityUsd = market?.liquidityUsd ?? 0;
  if (!market) {
    return { volume24h, liquidityUsd, ratio: null, organicScore: 55 };
  }
  if (liquidityUsd <= 0) {
    return {
      volume24h,
      liquidityUsd,
      ratio: volume24h > 0 ? Number.POSITIVE_INFINITY : null,
      organicScore: volume24h > 0 ? 8 : 30,
    };
  }
  const ratio = volume24h / liquidityUsd;
  let organicScore = 90;
  if (ratio >= 50 && uniqueRatio < 0.25) organicScore = 4;
  else if (ratio >= 20 && uniqueRatio < 0.25) organicScore = 12;
  else if (ratio >= 50) organicScore = 28;
  else if (ratio >= 20) organicScore = 42;
  else if (ratio >= 10) organicScore = 62;
  else if (ratio >= 5) organicScore = 78;
  else organicScore = 94;

  if (tradeCount >= 80 && uniqueRatio < 0.08 && ratio >= 8) {
    organicScore = Math.min(organicScore, 10);
  }

  return {
    volume24h,
    liquidityUsd,
    ratio,
    organicScore: clamp(organicScore),
  };
}

export function buildTraderRows(trades: Trade[], pingPongWallets: Set<string>): TraderRow[] {
  const totalVolume = trades.reduce((sum, t) => sum + t.volumeUsd, 0);
  const rows = [...volumeByWallet(trades).entries()].map(([wallet, stats]) => ({
    wallet,
    buys: stats.buys,
    sells: stats.sells,
    trades: stats.trades,
    volumeUsd: stats.volumeUsd,
    tradeShare: trades.length ? stats.trades / trades.length : 0,
    volumeShare: totalVolume ? stats.volumeUsd / totalVolume : 0,
    pingPong: pingPongWallets.has(wallet),
  }));
  rows.sort((a, b) => b.trades - a.trades || b.volumeUsd - a.volumeUsd);
  return rows;
}

export function buildHistogram(trades: Trade[], spikeUsd: number | null): HistogramBin[] {
  const amounts = trades.map((t) => t.volumeUsd).filter((v) => Number.isFinite(v) && v >= 0);
  if (!amounts.length) return [];
  const min = Math.min(...amounts);
  const max = Math.max(...amounts);
  const binCount = Math.min(12, Math.max(6, Math.ceil(Math.sqrt(amounts.length))));
  if (max === min) {
    return [
      {
        label: `$${min.toFixed(2)}`,
        min,
        max,
        count: amounts.length,
        volumeUsd: amounts.reduce((s, v) => s + v, 0),
        spike: true,
      },
    ];
  }

  const useLog = max / Math.max(min, 0.01) > 25;
  const edges: number[] = [];
  for (let i = 0; i <= binCount; i += 1) {
    if (useLog) {
      const lo = Math.log10(Math.max(min, 0.01));
      const hi = Math.log10(Math.max(max, 0.02));
      edges.push(10 ** (lo + ((hi - lo) * i) / binCount));
    } else {
      edges.push(min + ((max - min) * i) / binCount);
    }
  }

  const bins: HistogramBin[] = [];
  for (let i = 0; i < binCount; i += 1) {
    const lo = edges[i];
    const hi = edges[i + 1];
    const inBin = amounts.filter((v) => (i === binCount - 1 ? v >= lo && v <= hi : v >= lo && v < hi));
    const spike =
      spikeUsd != null &&
      inBin.length > 0 &&
      inBin.filter((v) => amountsSimilar(v, spikeUsd, IDENTICAL_SIZE_TOLERANCE)).length >= ROBOTIC_SPIKE_COUNT;
    bins.push({
      label: `$${lo < 10 ? lo.toFixed(2) : lo.toFixed(0)}–$${hi < 10 ? hi.toFixed(2) : hi.toFixed(0)}`,
      min: lo,
      max: hi,
      count: inBin.length,
      volumeUsd: inBin.reduce((s, v) => s + v, 0),
      spike,
    });
  }
  return bins;
}
