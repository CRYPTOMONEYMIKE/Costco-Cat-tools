import { cached } from "./cache";
import { CCAT_MINT } from "./constants";
import { isSolanaAddress } from "./solana-address";
import { solanaRpc } from "./solana-rpc";
import { SourceError } from "./http";
import type { TokenCheck } from "./sources/dexscreener";

export type MintInfo = {
  address: string;
  decimals: number;
  supplyRaw: string;
  supplyUi: number;
  mintAuthority: string | null;
  freezeAuthority: string | null;
};

function asAuthority(value: unknown): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value === "string" && value.length > 0) return value;
  return null;
}

export function parseMintAccount(address: string, payload: unknown): MintInfo | null {
  if (!payload || typeof payload !== "object") return null;
  const value = (payload as { value?: unknown }).value;
  if (!value || typeof value !== "object") return null;
  const data = (value as { data?: unknown }).data;
  if (!data || typeof data !== "object") return null;
  const parsed = (data as { parsed?: unknown }).parsed;
  if (!parsed || typeof parsed !== "object") return null;
  if ((parsed as { type?: unknown }).type !== "mint") return null;
  const info = (parsed as { info?: unknown }).info;
  if (!info || typeof info !== "object") return null;
  const decimals = Number((info as { decimals?: unknown }).decimals);
  const supplyRaw = String((info as { supply?: unknown }).supply ?? "");
  if (!Number.isInteger(decimals) || decimals < 0 || decimals > 18) return null;
  if (!/^\d+$/.test(supplyRaw)) return null;
  const supplyUi = Number(supplyRaw) / 10 ** decimals;
  if (!Number.isFinite(supplyUi)) return null;
  return {
    address,
    decimals,
    supplyRaw,
    supplyUi,
    mintAuthority: asAuthority((info as { mintAuthority?: unknown }).mintAuthority),
    freezeAuthority: asAuthority((info as { freezeAuthority?: unknown }).freezeAuthority),
  };
}

export async function readMintInfo(address: string): Promise<MintInfo | null> {
  if (!isSolanaAddress(address)) throw new Error("bad address");
  return cached(`mint:${address}`, 45_000, async () => {
    const body = await solanaRpc("getAccountInfo", [address, { encoding: "jsonParsed" }]);
    if (body.result === undefined) throw new SourceError();
    return parseMintAccount(address, body.result);
  });
}

export function mintInfoToCheck(info: MintInfo): TokenCheck {
  const official = info.address === CCAT_MINT;
  const warnings: string[] = [];
  if (info.mintAuthority) warnings.push("Mint authority on");
  if (info.freezeAuthority) warnings.push("Freeze authority on");
  const plain = official
    ? "Official $CCAT mint is on Solana. DexScreener has no pair for it yet, so price is hidden. On-chain mint data is below."
    : "DexScreener has no Solana pair for this address yet. On-chain mint data is below.";
  return {
    name: official ? "Costco Cat" : "Solana mint",
    symbol: official ? "CCAT" : "Unknown",
    mint: info.address,
    pairAddress: "",
    dex: "none",
    priceUsd: null,
    marketCap: null,
    liquidityUsd: null,
    change1h: null,
    change6h: null,
    change24h: null,
    volume1h: null,
    volume6h: null,
    volume24h: null,
    pairCreatedAt: null,
    warnings,
    plain,
    source: "solana",
    decimals: info.decimals,
    supplyUi: info.supplyUi,
    mintAuthorityDisabled: info.mintAuthority === null,
    freezeAuthorityDisabled: info.freezeAuthority === null,
  };
}
