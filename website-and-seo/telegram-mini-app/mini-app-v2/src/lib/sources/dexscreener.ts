export type PairSnapshot = {
  chainId?: string;
  dexId?: string;
  url?: string;
  pairAddress?: string;
  baseToken?: { address?: string; name?: string; symbol?: string };
  quoteToken?: { address?: string; name?: string; symbol?: string };
  priceUsd?: string | number;
  marketCap?: number;
  fdv?: number;
  pairCreatedAt?: number;
  liquidity?: { usd?: number };
  volume?: { h1?: number; h6?: number; h24?: number };
  priceChange?: { h1?: number; h6?: number; h24?: number };
};

export type TokenCheck = {
  name: string;
  symbol: string;
  mint: string;
  pairAddress: string;
  dex: string;
  priceUsd: number | null;
  marketCap: number | null;
  liquidityUsd: number | null;
  change1h: number | null;
  change6h: number | null;
  change24h: number | null;
  volume1h: number | null;
  volume6h: number | null;
  volume24h: number | null;
  pairCreatedAt: number | null;
  warnings: string[];
  plain: string;
  source: "dexscreener" | "solana";
  decimals?: number | null;
  supplyUi?: number | null;
  mintAuthorityDisabled?: boolean;
  freezeAuthorityDisabled?: boolean;
};

function num(value: unknown): number | null {
  const n = typeof value === "string" ? Number(value) : typeof value === "number" ? value : NaN;
  return Number.isFinite(n) ? n : null;
}

export function pickBestPair(pairs: PairSnapshot[], mint: string): PairSnapshot | null {
  const related = pairs.filter((pair) => {
    const base = pair.baseToken?.address;
    const quote = pair.quoteToken?.address;
    return base === mint || quote === mint;
  });
  const preferred = related.filter((pair) => pair.baseToken?.address === mint);
  const pool = (preferred.length ? preferred : related).slice();
  pool.sort((a, b) => (b.liquidity?.usd ?? 0) - (a.liquidity?.usd ?? 0));
  return pool[0] ?? null;
}

export function warningChips(pair: PairSnapshot, nowMs = Date.now()): string[] {
  const chips: string[] = [];
  const liq = pair.liquidity?.usd;
  if (typeof liq === "number" && liq < 10_000) chips.push("Low liquidity");
  if (typeof liq !== "number") chips.push("Liquidity unknown");   // FULLAUDIT 04|0: missing data is never green
  if (typeof pair.pairCreatedAt === "number" && nowMs - pair.pairCreatedAt < 48 * 60 * 60 * 1000) {
    chips.push("Very new pair");
  }
  if (typeof pair.pairCreatedAt !== "number") chips.push("Pair age unknown");
  const h1 = pair.volume?.h1;
  const h24 = pair.volume?.h24;
  if (typeof h1 !== "number" || typeof h24 !== "number") chips.push("Volume unknown");
  if (typeof h1 === "number" && typeof h24 === "number" && h24 >= h1) {
    const prior = h24 - h1;
    const hourlyAvg = prior / 23;
    if (hourlyAvg > 0 && h1 <= hourlyAvg / 2) chips.push("Volume fading");
    if (hourlyAvg === 0 && h1 === 0 && h24 === 0) chips.push("Volume fading");
  }
  return chips;
}

export function summarizePair(pair: PairSnapshot, mint: string, nowMs = Date.now()): TokenCheck {
  const token = pair.baseToken?.address === mint ? pair.baseToken : pair.quoteToken?.address === mint ? pair.quoteToken : pair.baseToken;
  const warnings = warningChips(pair, nowMs);
  const symbol = token?.symbol || "Unknown";
  const plain = warnings.length
    ? `${symbol} has warning signs. Read the chips before you trust the chart.`
    : `${symbol} loaded. Check liquidity and pair age before you trade.`;
  return {
    name: token?.name || symbol,
    symbol,
    mint,
    pairAddress: pair.pairAddress || "",
    dex: pair.dexId || "unknown",
    priceUsd: num(pair.priceUsd),
    marketCap: num(pair.marketCap) ?? num(pair.fdv),
    liquidityUsd: num(pair.liquidity?.usd),
    change1h: num(pair.priceChange?.h1),
    change6h: num(pair.priceChange?.h6),
    change24h: num(pair.priceChange?.h24),
    volume1h: num(pair.volume?.h1),
    volume6h: num(pair.volume?.h6),
    volume24h: num(pair.volume?.h24),
    pairCreatedAt: typeof pair.pairCreatedAt === "number" ? pair.pairCreatedAt : null,
    warnings,
    plain,
    source: "dexscreener",
  };
}

export function normalizePairs(payload: unknown): PairSnapshot[] {
  if (Array.isArray(payload)) return payload as PairSnapshot[];
  if (payload && typeof payload === "object" && Array.isArray((payload as { pairs?: unknown }).pairs)) {
    return ((payload as { pairs: PairSnapshot[] | null }).pairs ?? []) as PairSnapshot[];
  }
  return [];
}
