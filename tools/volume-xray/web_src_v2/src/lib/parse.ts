import { safeNumber } from "./format";
import type { MarketSnapshot, SideCounts, Trade, TradeSide } from "./types";

function asRecord(value: unknown): Record<string, unknown> | null {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    return value as Record<string, unknown>;
  }
  return null;
}

function readSideCounts(value: unknown): SideCounts {
  const rec = asRecord(value);
  return {
    buys: Math.max(0, Math.round(safeNumber(rec?.buys))),
    sells: Math.max(0, Math.round(safeNumber(rec?.sells))),
  };
}

function pairLiquidity(pair: Record<string, unknown>): number {
  const liq = asRecord(pair.liquidity);
  return Math.max(0, safeNumber(liq?.usd));
}

function tokenField(pair: Record<string, unknown>, key: "baseToken" | "quoteToken", field: string): string {
  const token = asRecord(pair[key]);
  const value = token?.[field];
  return typeof value === "string" ? value : "";
}

export function extractDexPairs(payload: unknown): Record<string, unknown>[] {
  if (Array.isArray(payload)) {
    return payload.filter((item) => asRecord(item)) as Record<string, unknown>[];
  }
  const rec = asRecord(payload);
  if (!rec) return [];
  if (Array.isArray(rec.pairs)) {
    return rec.pairs.filter((item) => asRecord(item)) as Record<string, unknown>[];
  }
  if (Array.isArray(rec.data)) {
    return rec.data.filter((item) => asRecord(item)) as Record<string, unknown>[];
  }
  if (typeof rec.pairAddress === "string") return [rec];
  return [];
}

export function pickTopLiquidityPair(
  pairs: Record<string, unknown>[],
  mint: string,
): Record<string, unknown> | null {
  if (!pairs.length) return null;
  const needle = mint.toLowerCase();
  const matching = pairs.filter((pair) => {
    const base = tokenField(pair, "baseToken", "address").toLowerCase();
    const quote = tokenField(pair, "quoteToken", "address").toLowerCase();
    return base === needle || quote === needle || (!base && !quote);
  });
  const pool = matching.length ? matching : pairs;
  const ranked = [...pool].sort((a, b) => {
    const aBase = tokenField(a, "baseToken", "address").toLowerCase() === needle ? 1 : 0;
    const bBase = tokenField(b, "baseToken", "address").toLowerCase() === needle ? 1 : 0;
    if (aBase !== bBase) return bBase - aBase;
    return pairLiquidity(b) - pairLiquidity(a);
  });
  return ranked[0] ?? null;
}

export function parseMarketSnapshot(payload: unknown, mint: string): MarketSnapshot | null {
  const pairs = extractDexPairs(payload);
  const pair = pickTopLiquidityPair(pairs, mint);
  if (!pair) return null;

  const pairAddress = typeof pair.pairAddress === "string" ? pair.pairAddress : "";
  if (!pairAddress) return null;

  const baseAddr = tokenField(pair, "baseToken", "address");
  const quoteAddr = tokenField(pair, "quoteToken", "address");
  const mintIsQuote = quoteAddr.toLowerCase() === mint.toLowerCase() && baseAddr.toLowerCase() !== mint.toLowerCase();
  const tokenKey = mintIsQuote ? "quoteToken" : "baseToken";

  const volume = asRecord(pair.volume) ?? {};
  const txns = asRecord(pair.txns) ?? {};
  const priceUsdRaw = pair.priceUsd;
  const priceUsd = priceUsdRaw == null || priceUsdRaw === "" ? null : safeNumber(priceUsdRaw, NaN);

  return {
    chainId: typeof pair.chainId === "string" ? pair.chainId : "unknown",
    dexId: typeof pair.dexId === "string" ? pair.dexId : "unknown",
    pairAddress,
    tokenAddress: tokenField(pair, tokenKey, "address") || mint,
    tokenName: tokenField(pair, tokenKey, "name") || "Unknown token",
    tokenSymbol: tokenField(pair, tokenKey, "symbol") || "TOKEN",
    priceUsd: priceUsd != null && Number.isFinite(priceUsd) ? priceUsd : null,
    liquidityUsd: pairLiquidity(pair),
    volume: {
      m5: Math.max(0, safeNumber(volume.m5)),
      h1: Math.max(0, safeNumber(volume.h1)),
      h6: Math.max(0, safeNumber(volume.h6)),
      h24: Math.max(0, safeNumber(volume.h24)),
    },
    txns: {
      m5: readSideCounts(txns.m5),
      h1: readSideCounts(txns.h1),
      h6: readSideCounts(txns.h6),
      h24: readSideCounts(txns.h24),
    },
    pairUrl: typeof pair.url === "string" ? pair.url : undefined,
  };
}

export function mergeMarketPayloads(payloads: unknown[], mint: string): MarketSnapshot | null {
  const pairs = payloads.flatMap((payload) => extractDexPairs(payload));
  if (!pairs.length) return null;
  return parseMarketSnapshot(pairs, mint);
}

function parseSide(value: unknown): TradeSide | null {
  if (typeof value !== "string") return null;
  const v = value.toLowerCase();
  if (v === "buy" || v === "sell") return v;
  return null;
}

function parseTimestamp(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value < 1e12 ? value * 1000 : value;
  }
  if (typeof value === "string" && value.trim()) {
    const asNum = Number(value);
    if (Number.isFinite(asNum) && value.trim() !== "") {
      return asNum < 1e12 ? asNum * 1000 : asNum;
    }
    const ms = Date.parse(value);
    if (Number.isFinite(ms)) return ms;
  }
  return null;
}

export function parseGeckoTrades(payload: unknown): Trade[] {
  const rec = asRecord(payload);
  const rows = Array.isArray(payload)
    ? payload
    : Array.isArray(rec?.data)
      ? rec.data
      : Array.isArray(rec?.trades)
        ? rec.trades
        : [];

  const trades: Trade[] = [];
  for (const row of rows) {
    const item = asRecord(row);
    if (!item) continue;
    const attrs = asRecord(item.attributes) ?? item;
    const wallet =
      (typeof attrs.tx_from_address === "string" && attrs.tx_from_address) ||
      (typeof attrs.wallet === "string" && attrs.wallet) ||
      "";
    const side = parseSide(attrs.kind ?? attrs.side);
    const volumeUsd = safeNumber(attrs.volume_in_usd ?? attrs.volumeUsd, NaN);
    const timestamp = parseTimestamp(attrs.block_timestamp ?? attrs.timestamp);
    if (!wallet || !side || !Number.isFinite(volumeUsd) || volumeUsd < 0 || timestamp == null) {
      continue;
    }
    trades.push({
      wallet,
      side,
      volumeUsd,
      timestamp,
      txHash: typeof attrs.tx_hash === "string" ? attrs.tx_hash : undefined,
    });
  }

  trades.sort((a, b) => a.timestamp - b.timestamp);
  return trades.slice(-300);
}

export function parseJsonSafe(text: string): unknown {
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return null;
  }
}
