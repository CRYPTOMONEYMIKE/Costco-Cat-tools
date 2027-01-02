import { DUST_USD_THRESHOLD, ESTABLISHED_MINTS, MAX_SCAN_TOKENS, WRAPPED_SOL_MINT } from "./constants";
import type { TokenHoldingInput } from "./types";

export interface PricedHolding extends TokenHoldingInput {
  priceUsd: number | null;
  valueUsd: number | null;
  liquidityUsd: number | null;
}

export interface DustFilterResult {
  kept: PricedHolding[];
  skippedDust: number;
  skippedOverflow: number;
  accountsSeen: number;
}

export function holdingValueUsd(amount: number, priceUsd: number | null): number | null {
  if (priceUsd === null || !Number.isFinite(priceUsd) || !Number.isFinite(amount)) return null;
  return amount * priceUsd;
}

export function isZeroBalance(amount: number): boolean {
  return !Number.isFinite(amount) || amount <= 0;
}

export function dropZeroBalanceHoldings<T extends { amount: number }>(holdings: T[]): T[] {
  return holdings.filter((holding) => !isZeroBalance(holding.amount));
}

export function isDustHolding(holding: PricedHolding): boolean {
  if (isZeroBalance(holding.amount)) return true;
  if (holding.mint === WRAPPED_SOL_MINT || holding.program === "native") {
    return holding.valueUsd !== null && holding.valueUsd < DUST_USD_THRESHOLD;
  }
  if (ESTABLISHED_MINTS.has(holding.mint)) {
    return holding.valueUsd !== null && holding.valueUsd < DUST_USD_THRESHOLD;
  }
  if (holding.valueUsd !== null && holding.valueUsd < DUST_USD_THRESHOLD) return true;
  const noMarket =
    holding.priceUsd === null && (holding.liquidityUsd === null || holding.liquidityUsd <= 0);
  if (noMarket && holding.amount < 1e-6) return true;
  return false;
}

export function isSpamLike(holding: PricedHolding): boolean {
  const label = `${holding.symbol} ${holding.name}`.toLowerCase();
  if (/https?:\/\//.test(label) || /\b(claim|airdrop|visit|www\.)\b/.test(label)) return true;
  if (holding.symbol.length > 16) return true;
  return false;
}

function sortScore(holding: PricedHolding): number {
  if (holding.valueUsd !== null) return holding.valueUsd;
  if (holding.liquidityUsd !== null) return holding.liquidityUsd * 0.0001;
  return 0;
}

export function filterDustAndCap(
  holdings: PricedHolding[],
  maxTokens = MAX_SCAN_TOKENS,
): DustFilterResult {
  const accountsSeen = holdings.length;
  const nonZero = holdings.filter((h) => !isZeroBalance(h.amount));
  const skippedZero = accountsSeen - nonZero.length;
  const survivors: PricedHolding[] = [];
  let skippedDust = skippedZero;

  for (const holding of nonZero) {
    if (isDustHolding(holding) || isSpamLike(holding)) {
      skippedDust += 1;
      continue;
    }
    survivors.push(holding);
  }

  survivors.sort((a, b) => sortScore(b) - sortScore(a));
  const kept = survivors.slice(0, maxTokens);
  const skippedOverflow = Math.max(0, survivors.length - kept.length);
  return { kept, skippedDust, skippedOverflow, accountsSeen };
}
