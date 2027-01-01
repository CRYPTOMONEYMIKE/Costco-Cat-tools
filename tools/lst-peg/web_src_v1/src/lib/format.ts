export function formatSol(value: number | null, digits = 6): string {
  if (value === null || !Number.isFinite(value)) return "—";
  return `${value.toFixed(digits)} SOL`;
}

export function formatUsd(value: number | null, digits = 2): string {
  if (value === null || !Number.isFinite(value)) return "—";
  const sign = value < 0 ? "-" : "";
  return `${sign}$${Math.abs(value).toFixed(digits)}`;
}

export function formatPct(value: number | null, digits = 3): string {
  if (value === null || !Number.isFinite(value)) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(digits)}%`;
}

export function formatBps(value: number | null, digits = 1): string {
  if (value === null || !Number.isFinite(value)) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(digits)} bps`;
}

export function shortAddr(value: string | null): string {
  if (!value) return "—";
  return `${value.slice(0, 4)}…${value.slice(-4)}`;
}

export function solscanAccount(address: string): string {
  return `https://solscan.io/account/${address}`;
}


