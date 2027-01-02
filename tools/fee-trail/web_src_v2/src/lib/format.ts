import { LAMPORTS_PER_SOL } from "./constants";

export function shortenAddress(address: string, size = 4): string {
  if (address.length <= size * 2 + 1) return address;
  return `${address.slice(0, size)}…${address.slice(-size)}`;
}

export function lamportsToSol(lamports: number | bigint): number {
  return Number(lamports) / LAMPORTS_PER_SOL;
}

export function formatSol(lamports: number | bigint, digits = 6): string {
  const sol = lamportsToSol(lamports);
  if (sol === 0) return "0 SOL";
  if (sol < 0.000001) return `${sol.toExponential(2)} SOL`;
  return `${sol.toFixed(digits).replace(/\.?0+$/, "")} SOL`;
}

export function formatUsd(amount: number | null): string | null {
  if (amount === null || !Number.isFinite(amount)) return null;
  if (amount === 0) return "$0.00";
  if (amount < 0.01) return `$${amount.toFixed(4)}`;
  return `$${amount.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function bpsToPercent(bps: number): string {
  const percent = bps / 100;
  if (Number.isInteger(percent)) return `${percent}%`;
  return `${percent.toFixed(2).replace(/\.?0+$/, "")}%`;
}

export function formatShareLine(address: string, shareBps: number): string {
  return `${bpsToPercent(shareBps)} → ${shortenAddress(address, 4)}`;
}
