export type StablecoinView = {
  totalUsd: number;
  prevDayUsd: number | null;
  changeDayUsd: number | null;
  top: Array<{ name: string; symbol: string; usd: number }>;
};

function pegged(value: unknown): number | null {
  if (!value || typeof value !== "object") return null;
  const n = (value as { peggedUSD?: unknown }).peggedUSD;
  return typeof n === "number" && Number.isFinite(n) ? n : null;
}

export function parseStablecoins(payload: unknown): StablecoinView {
  if (!payload || typeof payload !== "object") throw new Error("bad payload");
  const assets = (payload as { peggedAssets?: unknown }).peggedAssets;
  if (!Array.isArray(assets) || assets.length === 0) throw new Error("empty");
  let totalUsd = 0;
  let prevDayUsd = 0;
  let prevKnown = false;
  const ranked: Array<{ name: string; symbol: string; usd: number }> = [];
  for (const asset of assets) {
    if (!asset || typeof asset !== "object") continue;
    const usd = pegged((asset as { circulating?: unknown }).circulating);
    if (usd === null) continue;
    totalUsd += usd;
    const prev = pegged((asset as { circulatingPrevDay?: unknown }).circulatingPrevDay);
    if (prev !== null) {
      prevDayUsd += prev;
      prevKnown = true;
    }
    ranked.push({
      name: String((asset as { name?: unknown }).name ?? "Unknown"),
      symbol: String((asset as { symbol?: unknown }).symbol ?? "?"),
      usd,
    });
  }
  if (ranked.length === 0) throw new Error("no supplies");
  ranked.sort((a, b) => b.usd - a.usd);
  return {
    totalUsd,
    prevDayUsd: prevKnown ? prevDayUsd : null,
    changeDayUsd: prevKnown ? totalUsd - prevDayUsd : null,
    top: ranked.slice(0, 8),
  };
}
