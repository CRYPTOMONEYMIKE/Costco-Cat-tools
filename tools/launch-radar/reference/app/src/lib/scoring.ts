import { clamp, formatAge, formatPct, formatRatio, formatUsd } from "./format";
import type { CheckResult, PairSnapshot, RadarCard, Verdict } from "./types";

export function verdictFromScore(score: number): Verdict {
  if (score >= 72) return "LOW RISK SIGNALS";
  if (score >= 42) return "CAUTION";
  return "HIGH RISK";
}

function statusFromRatio(score: number, max: number): CheckResult["status"] {
  const pct = max === 0 ? 0 : score / max;
  if (pct >= 0.75) return "pass";
  if (pct >= 0.45) return "warn";
  return "fail";
}

function ratio(numer: number | null, denom: number | null): number | null {
  if (numer === null || denom === null || denom <= 0) return null;
  return numer / denom;
}

function scoreLiquidity(snapshot: PairSnapshot): CheckResult {
  const liq = snapshot.liquidityUsd;
  const why =
    "Thin pools move hard on small trades. Under $10K is a critical first-5-minutes trap; under $30K is still easy to slip or pull.";
  if (liq === null) {
    return {
      id: "liquidity",
      title: "Liquidity USD",
      score: 6,
      max: 20,
      status: "unknown",
      plain: "Pool liquidity was missing, so this check cannot treat the market as safe.",
      why,
      metric: "Unknown",
    };
  }

  let score = 20;
  if (liq < 10_000) score = 2;
  else if (liq < 30_000) score = 8;
  else if (liq < 100_000) score = 14;
  else if (liq < 500_000) score = 17;

  let plain = `The top pool shows about ${formatUsd(liq)} of liquidity.`;
  if (liq < 10_000) plain += " That is critical. A small sell can crash the price.";
  else if (liq < 30_000) plain += " That is thin. Bigger trades can still slip hard.";
  else if (liq < 100_000) plain += " That is modest for a new launch.";
  else plain += " That is deeper than a typical first-minutes pool.";

  return {
    id: "liquidity",
    title: "Liquidity USD",
    score,
    max: 20,
    status: statusFromRatio(score, 20),
    plain,
    why,
    metric: formatUsd(liq),
  };
}

function scoreAge(snapshot: PairSnapshot, now: number): CheckResult {
  const why =
    "The first 5 minutes are when rugs, snipes, and fake volume show up most. Brand-new pairs deserve extra caution.";
  if (snapshot.pairCreatedAt === null) {
    return {
      id: "age",
      title: "Pair Age",
      score: 6,
      max: 20,
      status: "unknown",
      plain: "Pair age was missing, so this radar cannot tell a first-minutes launch from an established pool.",
      why,
      metric: "Unknown",
    };
  }

  const ageMs = Math.max(0, now - snapshot.pairCreatedAt);
  const minutes = ageMs / 60_000;
  let score = 20;
  if (minutes < 5) score = 1;
  else if (minutes < 60) score = 5;
  else if (minutes < 24 * 60) score = 10;
  else if (minutes < 7 * 24 * 60) score = 14;
  else if (minutes < 30 * 24 * 60) score = 17;

  const ageLabel = formatAge(snapshot.pairCreatedAt, now);
  let plain = `This pair is about ${ageLabel} old.`;
  if (minutes < 5) plain += " It is still inside the first 5 minutes.";
  else if (minutes < 60) plain += " It is less than 1 hour old.";
  else if (minutes < 24 * 60) plain += " It is less than 24 hours old.";
  else plain += " It is older than a same-day launch.";

  return {
    id: "age",
    title: "Pair Age",
    score,
    max: 20,
    status: statusFromRatio(score, 20),
    plain,
    why,
    metric: ageLabel,
  };
}

function scoreFdv(snapshot: PairSnapshot): CheckResult {
  const why =
    "A huge FDV sitting on a tiny pool is a slippage trap. The chart can look rich while exits stay expensive.";
  const fdvRatio = ratio(snapshot.fdvUsd, snapshot.liquidityUsd);
  if (fdvRatio === null) {
    return {
      id: "fdv",
      title: "FDV / Liquidity",
      score: 6,
      max: 15,
      status: "unknown",
      plain: "FDV or liquidity was missing, so the slippage-trap ratio could not be computed.",
      why,
      metric: "Unknown",
    };
  }

  const liq = snapshot.liquidityUsd ?? 0;
  let score = 15;
  if (fdvRatio > 100) score = 1;
  else if (fdvRatio > 50) score = 4;
  else if (fdvRatio > 20) score = 8;
  else if (fdvRatio > 10) score = 11;

  // Deep pools can carry a large FDV without being a first-minutes slippage trap.
  if (liq >= 500_000 && score < 12) score = 12;
  else if (liq >= 100_000 && score < 10) score = 10;

  let plain = `FDV is about ${formatRatio(fdvRatio)} the pool liquidity (${formatUsd(snapshot.fdvUsd)} FDV).`;
  if (liq < 30_000 && fdvRatio > 50) plain += " That is an extreme thin-liquidity setup.";
  else if (liq < 30_000 && fdvRatio > 20) plain += " That is stretched. Exits can slip.";
  else if (fdvRatio > 50) plain += " The quoted valuation is large versus this pool, but liquidity is deeper than a first-minutes trap.";
  else plain += " The pool is closer in size to the quoted valuation.";

  return {
    id: "fdv",
    title: "FDV / Liquidity",
    score,
    max: 15,
    status: statusFromRatio(score, 15),
    plain,
    why,
    metric: formatRatio(fdvRatio),
  };
}

function scoreVolume(snapshot: PairSnapshot, now: number): CheckResult {
  const why =
    "Volume far above liquidity can be wash trading. Volume near zero on an older pool can mean a dead market.";
  const h24 = ratio(snapshot.volumeH24, snapshot.liquidityUsd);
  const h1 = ratio(snapshot.volumeH1, snapshot.liquidityUsd);
  if (h24 === null && h1 === null) {
    return {
      id: "volume",
      title: "Volume / Liquidity",
      score: 6,
      max: 15,
      status: "unknown",
      plain: "Volume or liquidity was missing, so wash-trading and dead-pool checks could not finish.",
      why,
      metric: "Unknown",
    };
  }

  const ageHours =
    snapshot.pairCreatedAt === null ? null : Math.max(0, now - snapshot.pairCreatedAt) / 3_600_000;
  let score = 15;
  const wash = (h24 !== null && h24 > 40) || (h1 !== null && h1 > 15);
  const hot = (h24 !== null && h24 > 20) || (h1 !== null && h1 > 8);
  const dead = h24 !== null && h24 < 0.02 && (ageHours === null || ageHours >= 1);

  if (wash) score = 2;
  else if (hot) score = 6;
  else if (dead) score = 4;
  else if ((h24 !== null && h24 < 0.08) || (h1 !== null && h1 < 0.02)) score = 9;

  const plainParts = [
    `24h volume / liquidity: ${formatRatio(h24)}.`,
    `1h volume / liquidity: ${formatRatio(h1)}.`,
  ];
  if (wash) plainParts.push("Turnover is extreme versus the pool, a common wash-trading pattern.");
  else if (dead) plainParts.push("Turnover is nearly dead versus the pool.");
  else if (hot) plainParts.push("Turnover is hot. Confirm the volume is real two-way trading.");
  else plainParts.push("Turnover looks closer to a normal trading range.");

  return {
    id: "volume",
    title: "Volume / Liquidity",
    score,
    max: 15,
    status: statusFromRatio(score, 15),
    plain: plainParts.join(" "),
    why,
    metric: `24h ${formatRatio(h24)} · 1h ${formatRatio(h1)}`,
  };
}

function imbalance(buys: number | null, sells: number | null): number | null {
  if (buys === null || sells === null) return null;
  const total = buys + sells;
  if (total <= 0) return 0;
  return (buys - sells) / total;
}

function scorePressure(snapshot: PairSnapshot): CheckResult {
  const why =
    "A wall of sells can be a dump. A wall of buys with almost no sells can be bots painting a chart.";
  const h1 = imbalance(snapshot.buysH1, snapshot.sellsH1);
  const h24 = imbalance(snapshot.buysH24, snapshot.sellsH24);
  if (h1 === null && h24 === null) {
    return {
      id: "pressure",
      title: "Buy vs Sell Pressure",
      score: 4,
      max: 10,
      status: "unknown",
      plain: "Buy and sell counts were missing, so trade pressure could not be scored.",
      why,
      metric: "Unknown",
    };
  }

  const sellsH1 = snapshot.sellsH1 ?? 0;
  const buysH1 = snapshot.buysH1 ?? 0;
  const sellsH24 = snapshot.sellsH24 ?? 0;
  const buysH24 = snapshot.buysH24 ?? 0;
  let score = 10;

  const dump =
    (snapshot.sellsH1 !== null &&
      snapshot.buysH1 !== null &&
      sellsH1 >= 20 &&
      sellsH1 > buysH1 * 2.5) ||
    (snapshot.sellsH24 !== null &&
      snapshot.buysH24 !== null &&
      sellsH24 >= 40 &&
      sellsH24 > buysH24 * 2);
  const painted =
    (snapshot.buysH1 !== null &&
      snapshot.sellsH1 !== null &&
      buysH1 >= 30 &&
      buysH1 > Math.max(1, sellsH1) * 4) ||
    (snapshot.buysH24 !== null &&
      snapshot.sellsH24 !== null &&
      buysH24 >= 80 &&
      buysH24 > Math.max(1, sellsH24) * 5);

  if (dump) score = 2;
  else if (painted) score = 4;
  else if ((h1 !== null && Math.abs(h1) > 0.45) || (h24 !== null && Math.abs(h24) > 0.4)) score = 6;

  const plain = [
    `1h buys/sells: ${snapshot.buysH1 ?? "?"} / ${snapshot.sellsH1 ?? "?"}.`,
    `24h buys/sells: ${snapshot.buysH24 ?? "?"} / ${snapshot.sellsH24 ?? "?"}.`,
    dump
      ? "Sell pressure is heavy."
      : painted
        ? "Buys dominate with very few sells, which can be painted demand."
        : "Buy and sell counts are closer to balanced.",
  ].join(" ");

  return {
    id: "pressure",
    title: "Buy vs Sell Pressure",
    score,
    max: 10,
    status: statusFromRatio(score, 10),
    plain,
    why,
    metric: `1h ${snapshot.buysH1 ?? "?"}–${snapshot.sellsH1 ?? "?"}`,
  };
}

function scoreVolatility(snapshot: PairSnapshot): CheckResult {
  const why =
    "Violent 5-minute, 1-hour, or 24-hour swings are common in first-minutes launches and make exits unpredictable.";
  const m5 = snapshot.priceChangeM5;
  const h1 = snapshot.priceChangeH1;
  const h24 = snapshot.priceChangeH24;
  if (m5 === null && h1 === null && h24 === null) {
    return {
      id: "volatility",
      title: "Price Swing Volatility",
      score: 4,
      max: 10,
      status: "unknown",
      plain: "Price-change data was missing, so volatility could not be scored.",
      why,
      metric: "Unknown",
    };
  }

  const abs = (value: number | null) => (value === null ? 0 : Math.abs(value));
  let score = 10;
  if (abs(m5) > 40 || abs(h1) > 80 || abs(h24) > 300) score = 1;
  else if (abs(m5) > 20 || abs(h1) > 40 || abs(h24) > 150) score = 4;
  else if (abs(m5) > 10 || abs(h1) > 20 || abs(h24) > 60) score = 7;

  return {
    id: "volatility",
    title: "Price Swing Volatility",
    score,
    max: 10,
    status: statusFromRatio(score, 10),
    plain: `Price change — 5m ${formatPct(m5)}, 1h ${formatPct(h1)}, 24h ${formatPct(h24)}.`,
    why,
    metric: `5m ${formatPct(m5)}`,
  };
}

function scorePairs(snapshot: PairSnapshot): CheckResult {
  const why =
    "Copycat pools reuse a ticker on extra pairs. Always match the full contract, and treat a crowd of lookalike pools as a warning.";
  const count = snapshot.pairCount;
  const liq = snapshot.liquidityUsd ?? 0;
  let score = 10;
  if (count <= 0) score = 4;
  else if (count >= 9) score = liq >= 100_000 ? 8 : 3;
  else if (count >= 4) score = liq >= 50_000 ? 8 : 5;
  else if (count >= 2) score = 8;

  const plain =
    count <= 1
      ? `DexScreener shows ${Math.max(count, 1)} Solana pool for this contract. Top pair: ${snapshot.dexId || "unknown"} / ${snapshot.quoteSymbol || "quote"}.`
      : `DexScreener shows ${count} Solana pools. This radar scores the top pool by liquidity (${snapshot.dexId || "unknown"} / ${snapshot.quoteSymbol || "quote"}) and notes the pool count.${liq < 50_000 ? " Extra thin pools can be copycats." : " Extra pools are listed; always match the full contract."}`;

  return {
    id: "pairs",
    title: "Multi-Pair / Copycat",
    score,
    max: 10,
    status: count <= 0 ? "unknown" : statusFromRatio(score, 10),
    plain,
    why,
    metric: `${count} pool${count === 1 ? "" : "s"}`,
  };
}

function takeawayFor(card: Omit<RadarCard, "takeaway">): string {
  if (card.source === "demo" && card.verdict === "HIGH RISK") {
    return "This fictional demo shows a first-minutes wash/rug pattern: thin liquidity, extreme turnover, and violent swings.";
  }
  if (card.verdict === "LOW RISK SIGNALS") {
    return "Public market checks look calmer. Still confirm the full contract and do your own research.";
  }
  if (card.verdict === "CAUTION") {
    return "Mixed launch signals showed up. Slow down and read every check before you treat this as safe.";
  }
  return "This radar found serious first-minutes risk signs. Treat the pool as unsafe until proven otherwise.";
}

export function scoreSnapshot(snapshot: PairSnapshot, now = Date.now()): RadarCard {
  const checks = [
    scoreLiquidity(snapshot),
    scoreAge(snapshot, now),
    scoreFdv(snapshot),
    scoreVolume(snapshot, now),
    scorePressure(snapshot),
    scoreVolatility(snapshot),
    scorePairs(snapshot),
  ];
  const score = clamp(
    checks.reduce((sum, check) => sum + check.score, 0),
    0,
    100,
  );
  const partial: Omit<RadarCard, "takeaway"> = {
    mint: snapshot.mint,
    name: snapshot.name,
    symbol: snapshot.symbol,
    score,
    verdict: verdictFromScore(score),
    checks,
    source: snapshot.source,
    demoLabel: snapshot.demoLabel,
    notes: snapshot.notes,
    fetchedAt: snapshot.fetchedAt,
    snapshot,
  };
  return { ...partial, takeaway: takeawayFor(partial) };
}

export function topMetrics(card: RadarCard): Array<{ label: string; value: string }> {
  const snap = card.snapshot;
  return [
    { label: "Liquidity", value: formatUsd(snap.liquidityUsd) },
    { label: "Pair age", value: formatAge(snap.pairCreatedAt, Date.parse(card.fetchedAt) || Date.now()) },
    { label: "FDV / liq", value: formatRatio(ratio(snap.fdvUsd, snap.liquidityUsd)) },
    { label: "24h vol / liq", value: formatRatio(ratio(snap.volumeH24, snap.liquidityUsd)) },
  ];
}
