export function formatUsd(value: number, digits = 2): string {
  if (!Number.isFinite(value)) {
    return "$0.00";
  }
  const abs = Math.abs(value);
  if (abs >= 1_000_000) {
    return `$${(value / 1_000_000).toFixed(2)}M`;
  }
  if (abs >= 10_000) {
    return `$${value.toLocaleString("en-US", {
      maximumFractionDigits: 0,
    })}`;
  }
  return `$${value.toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}`;
}

export function formatPct(rate: number, digits = 2): string {
  if (!Number.isFinite(rate)) {
    return "0%";
  }
  return `${(rate * 100).toFixed(digits)}%`;
}

export function formatBreakEvenLabel(
  roundTripRate: number,
  breakEvenGainRate: number,
): string {
  if (Number.isFinite(roundTripRate) && roundTripRate >= 1) {
    return "Fees >= trade";
  }
  return formatPct(breakEvenGainRate, 1);
}

export function formatInputDraft(value: number): string {
  if (!Number.isFinite(value)) {
    return "0";
  }
  return String(value);
}

export function formatPctPoints(pct: number, digits = 2): string {
  if (!Number.isFinite(pct)) {
    return "0%";
  }
  return `${pct.toFixed(digits)}%`;
}

export function formatSol(value: number): string {
  if (!Number.isFinite(value)) {
    return "0 SOL";
  }
  return `${value.toFixed(value >= 0.01 ? 3 : 6)} SOL`;
}

export function parseInputNumber(raw: string): number {
  if (raw.trim() === "") {
    return 0;
  }
  const value = Number(raw);
  return Number.isFinite(value) ? value : 0;
}
