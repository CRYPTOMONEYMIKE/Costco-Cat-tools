const CHAIN_NAMES: Record<string, string> = {
  ethereum: "Ethereum",
  solana: "Solana",
  bsc: "BSC",
  base: "Base",
  tron: "Tron",
  arbitrum: "Arbitrum",
  polygon: "Polygon",
  avalanche: "Avalanche",
  avax: "Avalanche",
  optimism: "Optimism",
  hyperliquid: "Hyperliquid",
  bitcoin: "Bitcoin",
  ton: "TON",
  sui: "Sui",
  near: "Near",
  aptos: "Aptos",
  thorchain: "THORChain",
  robinhood: "Robinhood Chain",
};

export type ChainRank = { chain: string; name: string; usd24h: number };

function addBreakdown(target: Map<string, number>, breakdown: unknown): void {
  if (!breakdown || typeof breakdown !== "object") return;
  for (const [chain, value] of Object.entries(breakdown as Record<string, unknown>)) {
    const key = chain.toLowerCase();
    if (key === "off_chain" || key === "off chain") continue;
    let amount = 0;
    if (typeof value === "number" && Number.isFinite(value)) amount = value;
    else if (value && typeof value === "object") {
      for (const inner of Object.values(value as Record<string, unknown>)) {
        if (typeof inner === "number" && Number.isFinite(inner)) amount += inner;
      }
    }
    if (amount === 0) continue;
    target.set(key, (target.get(key) ?? 0) + amount);
  }
}

export function rankChainsFromOverview(payload: unknown, limit = 8): { total24h: number | null; top: ChainRank[] } {
  if (!payload || typeof payload !== "object") throw new Error("bad payload");
  const protocols = (payload as { protocols?: unknown }).protocols;
  if (!Array.isArray(protocols)) throw new Error("no protocols");
  const totals = new Map<string, number>();
  for (const protocol of protocols) {
    if (!protocol || typeof protocol !== "object") continue;
    addBreakdown(totals, (protocol as { breakdown24h?: unknown }).breakdown24h);
  }
  if (totals.size === 0) throw new Error("no chain breakdown");
  const top = [...totals.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, limit)
    .map(([chain, usd24h]) => ({
      chain,
      name: CHAIN_NAMES[chain] ?? chain.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()),
      usd24h,
    }));
  const total24h = typeof (payload as { total24h?: unknown }).total24h === "number" ? (payload as { total24h: number }).total24h : null;
  return { total24h, top };
}
