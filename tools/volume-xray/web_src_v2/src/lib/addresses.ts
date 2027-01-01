const SOLANA_RE = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;
const EVM_RE = /^0x[a-fA-F0-9]{40}$/;
const POOL_RE = /^(?:0x[a-fA-F0-9]{40}|[1-9A-HJ-NP-Za-km-z]{32,64}|[a-zA-Z0-9]{8,128})$/;
const NETWORK_RE = /^[a-z0-9_-]{2,32}$/;

export function normalizeAddress(raw: string): string {
  return raw.trim();
}

export function isSolanaAddress(value: string): boolean {
  return SOLANA_RE.test(value);
}

export function isEvmAddress(value: string): boolean {
  return EVM_RE.test(value);
}

export function isTokenAddress(value: string): boolean {
  const v = normalizeAddress(value);
  return isSolanaAddress(v) || isEvmAddress(v);
}

export function isPoolAddress(value: string): boolean {
  const v = normalizeAddress(value);
  if (!v || v.length > 128) return false;
  if (v.includes("/") || v.includes("\\") || v.includes("..") || v.includes(":")) return false;
  return POOL_RE.test(v);
}

export function isNetworkId(value: string): boolean {
  return NETWORK_RE.test(value);
}

export function shortAddress(value: string, left = 4, right = 4): string {
  if (!value) return "—";
  if (value.length <= left + right + 1) return value;
  return `${value.slice(0, left)}…${value.slice(-right)}`;
}

const GECKO_NETWORKS: Record<string, string> = {
  solana: "solana",
  ethereum: "eth",
  eth: "eth",
  bsc: "bsc",
  polygon: "polygon_pos",
  arbitrum: "arbitrum",
  optimism: "optimism",
  avalanche: "avax",
  base: "base",
  fantom: "ftm",
  cronos: "cro",
  blast: "blast",
  linea: "linea",
  zksync: "zksync",
  mantle: "mantle",
  scroll: "scroll",
  sui: "sui-network",
  ton: "ton",
  tron: "tron",
  aptos: "aptos",
  near: "near",
  pulsechain: "pulsechain",
  sonic: "sonic",
  berachain: "berachain",
  unichain: "unichain",
};

export function geckoNetworkId(chainId: string): string {
  const key = chainId.trim().toLowerCase();
  return GECKO_NETWORKS[key] ?? key.replace(/[^a-z0-9_-]/g, "");
}
