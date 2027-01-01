import type { AccountLabel, KnownAccount, RugMarket, RugReport, TopHolder } from "./types";

const WELL_KNOWN: Record<string, AccountLabel> = {
  "11111111111111111111111111111111": {
    name: "Burn / System Program",
    type: "BURN",
    source: "wellKnown",
  },
  "1nc1nerator11111111111111111111111111111111": {
    name: "Incinerator Burn",
    type: "BURN",
    source: "wellKnown",
  },
  "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM": {
    name: "Binance",
    type: "EXCHANGE",
    source: "wellKnown",
  },
  "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9": {
    name: "Binance",
    type: "EXCHANGE",
    source: "wellKnown",
  },
  "H8sMJSCQxfKiFTCfDR3DUMLPwcRbM61LGFJ8N4dK3WjS": {
    name: "Coinbase",
    type: "EXCHANGE",
    source: "wellKnown",
  },
  "2AQdpHJ2JpcEgPiATUXjQxA8QmafFegfQwSLWSprPicm": {
    name: "Coinbase",
    type: "EXCHANGE",
    source: "wellKnown",
  },
};

const INFRA_TYPES = new Set([
  "AMM",
  "LOCKER",
  "LOCK",
  "CEX",
  "EXCHANGE",
  "BURN",
  "VAULT",
  "CREATOR",
]);

function lockerOwnerList(value: RugReport["lockerOwners"] | unknown): string[] {
  if (Array.isArray(value)) {
    return value.filter((item): item is string => typeof item === "string");
  }
  if (value && typeof value === "object") {
    return Object.keys(value);
  }
  return [];
}

export function isInfrastructureLabel(label: AccountLabel | null | undefined): boolean {
  if (!label) return false;
  const type = label.type.toUpperCase();
  if (INFRA_TYPES.has(type) && type !== "CREATOR") return true;
  const name = label.name.toLowerCase();
  return /(pool|locker|amm|exchange|burn|vault|raydium|orca|meteora|market)/.test(name);
}

function fromKnown(
  known: Record<string, KnownAccount> | null | undefined,
  address: string | null | undefined,
): AccountLabel | null {
  if (!known || !address) return null;
  const hit = known[address];
  if (!hit) return null;
  return { name: hit.name, type: hit.type, source: "knownAccounts" };
}

function fromWellKnown(address: string | null | undefined): AccountLabel | null {
  if (!address) return null;
  return WELL_KNOWN[address] ?? null;
}

function fromMarkets(
  markets: RugMarket[] | null | undefined,
  holder: TopHolder,
  mint?: string,
): AccountLabel | null {
  if (!markets) return null;
  for (const market of markets) {
    const poolName = market.marketType
      ? `${market.marketType} pool`
      : "Liquidity pool";
    if (
      holder.address === market.liquidityA ||
      holder.address === market.liquidityB ||
      holder.owner === market.pubkey
    ) {
      return { name: poolName, type: "AMM", source: "market" };
    }
    if (mint && (market.mintA === mint || market.mintB === mint)) {
      if (holder.address === market.pubkey) {
        return { name: poolName, type: "AMM", source: "market" };
      }
    }
  }
  return null;
}

function fromLockers(report: RugReport | null | undefined, holder: TopHolder): AccountLabel | null {
  const lockers = report?.lockers;
  if (lockers && typeof lockers === "object") {
    if (holder.address in lockers || (holder.owner && holder.owner in lockers)) {
      return { name: "Token locker", type: "LOCKER", source: "locker" };
    }
  }
  const owners = lockerOwnerList(report?.lockerOwners);
  if (holder.owner && owners.includes(holder.owner)) {
    return { name: "Token locker", type: "LOCKER", source: "locker" };
  }
  if (owners.includes(holder.address)) {
    return { name: "Token locker", type: "LOCKER", source: "locker" };
  }
  return null;
}

export function labelHolder(
  holder: TopHolder,
  report: RugReport | null | undefined,
): AccountLabel | null {
  const known = report?.knownAccounts;
  return (
    fromKnown(known, holder.address) ??
    fromKnown(known, holder.owner) ??
    fromLockers(report, holder) ??
    fromMarkets(report?.markets, holder, report?.mint) ??
    fromWellKnown(holder.address) ??
    fromWellKnown(holder.owner) ??
    null
  );
}

export function labelAddress(
  address: string,
  report: RugReport | null | undefined,
): AccountLabel | null {
  return (
    fromKnown(report?.knownAccounts, address) ??
    fromWellKnown(address) ??
    (report?.lockers && address in report.lockers
      ? { name: "Token locker", type: "LOCKER", source: "locker" }
      : null)
  );
}
