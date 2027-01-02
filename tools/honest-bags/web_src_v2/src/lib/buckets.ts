import { JUNK_USD_THRESHOLD, MAX_QUOTED_HOLDINGS } from '../constants';
import type { Holding } from '../types';
import { isCashMint } from './math';

export function isJunkHolding(holding: Pick<Holding, 'mint' | 'tokenProgram' | 'paperUsd'>): boolean {
  if (isCashMint(holding.mint, holding.tokenProgram)) return false;
  if (holding.paperUsd == null) return true;
  return holding.paperUsd < JUNK_USD_THRESHOLD;
}

export function splitJunk(holdings: Holding[]): { main: Holding[]; junk: Holding[] } {
  const main: Holding[] = [];
  const junk: Holding[] = [];
  for (const holding of holdings) {
    if (isJunkHolding(holding) || holding.isJunk) junk.push({ ...holding, isJunk: true });
    else main.push({ ...holding, isJunk: false });
  }
  main.sort((a, b) => (b.paperUsd ?? 0) - (a.paperUsd ?? 0));
  junk.sort((a, b) => (b.paperUsd ?? 0) - (a.paperUsd ?? 0));
  return { main, junk };
}

export function selectQuoteTargets(main: Holding[], cap = MAX_QUOTED_HOLDINGS): {
  targets: Holding[];
  capped: boolean;
} {
  const eligible = main
    .filter(
      (holding) =>
        !isCashMint(holding.mint, holding.tokenProgram) &&
        holding.paperUsd != null &&
        holding.paperUsd >= JUNK_USD_THRESHOLD,
    )
    .sort((a, b) => (b.paperUsd ?? 0) - (a.paperUsd ?? 0));

  return {
    targets: eligible.slice(0, cap),
    capped: eligible.length > cap,
  };
}

export function pickTopProblemCoin(main: Holding[]): Holding | null {
  const ranked = main
    .filter((holding) => holding.label === 'Trapped' || holding.label === 'Costly Exit')
    .sort((a, b) => {
      const rank = (label: Holding['label']) => (label === 'Trapped' ? 2 : 1);
      const byLabel = rank(b.label) - rank(a.label);
      if (byLabel !== 0) return byLabel;
      return (b.paperUsd ?? 0) - (a.paperUsd ?? 0);
    });
  return ranked[0] ?? null;
}
