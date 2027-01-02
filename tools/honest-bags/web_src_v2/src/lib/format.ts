import type { Currency } from '../types';

export function formatMoney(amount: number, currency: Currency, digits = 2): string {
  if (!Number.isFinite(amount)) return '—';
  return new Intl.NumberFormat(currency === 'CAD' ? 'en-CA' : 'en-US', {
    style: 'currency',
    currency,
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(amount);
}

export function formatPct(value: number, digits = 1): string {
  if (!Number.isFinite(value)) return '—';
  const sign = value > 0 ? '+' : '';
  return `${sign}${value.toFixed(digits)}%`;
}

export function formatGapPct(paper: number, exit: number): string {
  if (!Number.isFinite(paper) || paper === 0) return '—';
  const pct = ((paper - exit) / paper) * 100;
  return `${pct.toFixed(1)}%`;
}

export function shortMint(mint: string): string {
  if (mint.length <= 10) return mint;
  return `${mint.slice(0, 4)}…${mint.slice(-4)}`;
}

export function formatTokenAmount(uiAmount: number): string {
  if (!Number.isFinite(uiAmount)) return '—';
  if (uiAmount === 0) return '0';
  if (Math.abs(uiAmount) >= 1_000_000) {
    return uiAmount.toLocaleString('en-US', { maximumFractionDigits: 2 });
  }
  if (Math.abs(uiAmount) >= 1) {
    return uiAmount.toLocaleString('en-US', { maximumFractionDigits: 4 });
  }
  return uiAmount.toLocaleString('en-US', { maximumSignificantDigits: 4 });
}

export function convertUsd(amountUsd: number, currency: Currency, usd: number, cad: number | null): number {
  if (currency === 'USD' || cad == null || usd <= 0) return amountUsd;
  return amountUsd * (cad / usd);
}
