export function formatTokenAmount(amount: number, digits = 2): string {
  if (!Number.isFinite(amount)) return "unknown";
  const abs = Math.abs(amount);
  if (abs >= 1_000_000_000) {
    return `${(amount / 1_000_000_000).toLocaleString(undefined, { maximumFractionDigits: digits })} billion`;
  }
  if (abs >= 1_000_000) {
    return `${(amount / 1_000_000).toLocaleString(undefined, { maximumFractionDigits: digits })} million`;
  }
  return amount.toLocaleString(undefined, { maximumFractionDigits: digits });
}

export function formatExactAmount(amount: number): string {
  if (!Number.isFinite(amount)) return "unknown";
  return amount.toLocaleString(undefined, { maximumFractionDigits: 4 });
}

export function formatPercent(part: number, whole: number): string {
  if (!Number.isFinite(part) || !Number.isFinite(whole) || whole <= 0) {
    return "unknown";
  }
  const pct = (part / whole) * 100;
  if (pct > 0 && pct < 0.01) return "<0.01%";
  return `${pct.toLocaleString(undefined, { maximumFractionDigits: 2 })}%`;
}

export function rawToUi(raw: bigint, decimals: number): number {
  const base = 10 ** decimals;
  return Number(raw) / base;
}

export function formatUtc(timestamp: number): string {
  if (!Number.isFinite(timestamp) || timestamp <= 0) return "unknown date";
  const formatted = new Date(timestamp * 1000).toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "UTC",
  });
  return `${formatted} UTC`;
}

export function shortenAddress(address: string): string {
  if (address.length <= 12) return address;
  return `${address.slice(0, 4)}…${address.slice(-4)}`;
}

export function solscanAccountUrl(address: string): string {
  return `https://solscan.io/account/${address}`;
}

