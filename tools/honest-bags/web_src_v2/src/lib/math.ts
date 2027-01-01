import { CASH_MINTS, JUNK_USD_THRESHOLD, SOL_MINT, USDC_MINT, USDT_MINT } from '../constants';
import type { ExitLabel, Holding, QuoteState, ScanSummary } from '../types';

export function rawToUi(raw: string, decimals: number): number {
  if (!/^\d+$/.test(raw)) return 0;
  const value = BigInt(raw);
  const base = 10n ** BigInt(decimals);
  const whole = value / base;
  const frac = value % base;
  return Number(whole) + Number(frac) / Number(base);
}

export function lamportsToSol(lamports: string): number {
  return rawToUi(lamports, 9);
}

export function usdToLamports(usd: number, solUsd: number): string {
  if (!Number.isFinite(usd) || !Number.isFinite(solUsd) || solUsd <= 0 || usd <= 0) return '0';
  const sol = usd / solUsd;
  const lamports = BigInt(Math.floor(sol * 1_000_000_000));
  return lamports.toString();
}

export function jupiterImpactToPercent(priceImpactPct: string | number | null | undefined): number {
  const n = typeof priceImpactPct === 'string' ? Number(priceImpactPct) : priceImpactPct;
  if (n == null || !Number.isFinite(n)) return 0;
  return n * 100;
}

export function isCashMint(mint: string, tokenProgram: Holding['tokenProgram'] = 'spl-token'): boolean {
  if (tokenProgram === 'native') return true;
  return CASH_MINTS.has(mint);
}

export function cashUsdPrice(mint: string, solUsd: number): number | null {
  if (mint === SOL_MINT || mint === 'native-sol') return solUsd;
  if (mint === USDC_MINT || mint === USDT_MINT) return 1;
  return null;
}

export function paperValueUsd(uiAmount: number, priceUsd: number | null): number | null {
  if (priceUsd == null || !Number.isFinite(priceUsd) || !Number.isFinite(uiAmount)) return null;
  return uiAmount * priceUsd;
}

export function quoteOutToUsd(outAmountLamports: string, solUsd: number): number {
  return lamportsToSol(outAmountLamports) * solUsd;
}

export function derivedImpactPct(paperUsd: number | null, exitUsd: number | null): number | null {
  if (paperUsd == null || exitUsd == null || paperUsd <= 0) return null;
  return ((paperUsd - exitUsd) / paperUsd) * 100;
}

export function labelForHolding(args: {
  isCash: boolean;
  paperUsd: number | null;
  quoteState: QuoteState;
  priceImpactPct: number | null;
  exitUsd: number | null;
}): ExitLabel {
  if (args.isCash) return 'Cash';
  if (args.paperUsd == null) return 'Unpriced';
  if (args.quoteState === 'failed') return 'Quote failed';
  if (args.quoteState === 'no_route') return 'Trapped';
  if (args.quoteState === 'skipped') return args.paperUsd < JUNK_USD_THRESHOLD ? 'Unpriced' : 'Quote failed';

  const derived = derivedImpactPct(args.paperUsd, args.exitUsd);
  const impact = Math.max(args.priceImpactPct ?? 0, derived ?? 0);
  const deadPool =
    impact >= 99 ||
    (args.paperUsd >= JUNK_USD_THRESHOLD && args.exitUsd != null && args.exitUsd <= args.paperUsd * 0.01);

  if (deadPool || impact > 15) return 'Trapped';
  if (impact >= 3) return 'Costly Exit';
  return 'Easy Exit';
}

export function gapUsd(paperUsd: number, exitUsd: number): number {
  return paperUsd - exitUsd;
}

export function gapPct(paperUsd: number, exitUsd: number): number | null {
  if (!Number.isFinite(paperUsd) || paperUsd === 0) return null;
  return ((paperUsd - exitUsd) / paperUsd) * 100;
}

export function plainTakeaway(summary: {
  paperUsd: number;
  exitUsd: number | null;
  incomplete: boolean;
  trappedCount: number;
}): string {
  if (summary.incomplete) {
    return 'Some sell quotes did not come back. A failed quote is not the same as $0 — tap retry and we will ask again.';
  }
  if (summary.paperUsd <= 0) {
    return 'No priced bags showed up in the main list. Tiny or unpriced coins sit in the junk bucket so they do not confuse the totals.';
  }
  if (summary.exitUsd == null) {
    return 'Paper value is ready, but the walk-away number is still waiting on sell quotes.';
  }

  const pct = gapPct(summary.paperUsd, summary.exitUsd) ?? 0;
  if (summary.trappedCount > 0 && pct >= 15) {
    return 'Some bags look big on paper, but buyers are scarce. The pool is thin, so selling a big bag pushes the price down — and a few coins may not sell at all.';
  }
  if (pct < 3) {
    return 'Your paper number and your walk-away number are close. Selling these bags should not move the price much.';
  }
  if (pct < 15) {
    return 'You would walk away with less than the paper number. The pool is thin, so selling a big bag pushes the price down.';
  }
  return 'The pool is thin, so selling a big bag pushes the price down. Paper value is the sticker price. Real exit is what buyers will pay you right now.';
}

export function summarizeHoldings(main: Holding[], top40Capped: boolean): ScanSummary {
  const paperUsd = main.reduce((sum, holding) => sum + (holding.paperUsd ?? 0), 0);
  const failedQuoteCount = main.filter((holding) => holding.quoteState === 'failed').length;
  const noRouteCount = main.filter((holding) => holding.quoteState === 'no_route').length;
  const unfinished = main.filter((holding) => {
    if (holding.label === 'Cash') return false;
    if (holding.paperUsd == null || holding.paperUsd < JUNK_USD_THRESHOLD) return false;
    return holding.quoteState !== 'ok' && holding.quoteState !== 'no_route';
  });
  const incomplete = failedQuoteCount > 0 || unfinished.length > 0 || top40Capped;

  let knownExit = 0;
  for (const holding of main) {
    if (holding.label === 'Cash' && holding.paperUsd != null) {
      knownExit += holding.paperUsd;
      continue;
    }
    if (holding.quoteState === 'ok' && holding.exitUsd != null) {
      knownExit += holding.exitUsd;
    }
  }

  const trappedCount = main.filter((holding) => holding.label === 'Trapped').length;

  return {
    paperUsd,
    exitUsd: knownExit,
    gapUsd: incomplete ? null : gapUsd(paperUsd, knownExit),
    gapPct: incomplete ? null : gapPct(paperUsd, knownExit),
    incomplete,
    quotedCount: main.filter((holding) => holding.quoteState === 'ok').length,
    failedQuoteCount,
    noRouteCount,
    top40Capped,
    takeaway: plainTakeaway({
      paperUsd,
      exitUsd: knownExit,
      incomplete,
      trappedCount,
    }),
  };
}

export function parseDollarAmount(raw: string): number | null {
  const cleaned = raw.trim().replace(/[$,\s]/g, '').replace(/^CAD/i, '').replace(/^USD/i, '');
  if (!cleaned) return null;
  const value = Number(cleaned);
  if (!Number.isFinite(value) || value <= 0) return null;
  return value;
}

export function roundTripLoss(spendUsd: number, sellUsd: number): { lossUsd: number; lossPct: number } {
  const lossUsd = spendUsd - sellUsd;
  const lossPct = spendUsd === 0 ? 0 : (lossUsd / spendUsd) * 100;
  return { lossUsd, lossPct };
}
