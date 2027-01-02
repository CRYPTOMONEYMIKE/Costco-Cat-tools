import { describe, expect, it } from 'vitest';
import {
  derivedImpactPct,
  gapPct,
  gapUsd,
  jupiterImpactToPercent,
  labelForHolding,
  paperValueUsd,
  parseDollarAmount,
  plainTakeaway,
  quoteOutToUsd,
  rawToUi,
  roundTripLoss,
  summarizeHoldings,
  usdToLamports,
} from '../src/lib/math';
import type { Holding } from '../src/types';

function bag(partial: Partial<Holding>): Holding {
  return {
    mint: 'Mint1111111111111111111111111111111111111',
    symbol: 'BAG',
    name: 'Bag',
    amountRaw: '1000',
    decimals: 6,
    uiAmount: 1,
    tokenProgram: 'spl-token',
    paperUsd: 100,
    exitUsd: 90,
    priceImpactPct: 10,
    quoteState: 'ok',
    label: 'Costly Exit',
    routeLabels: [],
    isJunk: false,
    quoted: true,
    ...partial,
  };
}

describe('paper vs exit math', () => {
  it('converts raw token amounts using decimals', () => {
    expect(rawToUi('1500000', 6)).toBeCloseTo(1.5);
    expect(rawToUi('2500000000', 9)).toBeCloseTo(2.5);
  });

  it('computes paper value from ui amount and price', () => {
    expect(paperValueUsd(2.5, 150)).toBe(375);
    expect(paperValueUsd(2.5, null)).toBeNull();
  });

  it('treats Jupiter priceImpactPct as a fraction', () => {
    expect(jupiterImpactToPercent('0.00010882165330491534')).toBeCloseTo(0.010882, 5);
    expect(jupiterImpactToPercent(0.084)).toBeCloseTo(8.4);
  });

  it('converts a SOL sell quote into USD', () => {
    expect(quoteOutToUsd('1000000000', 150)).toBe(150);
  });

  it('computes gap dollars and percent', () => {
    expect(gapUsd(1000, 820)).toBe(180);
    expect(gapPct(1000, 820)).toBeCloseTo(18);
  });

  it('labels cash, easy, costly, and trapped exits', () => {
    expect(
      labelForHolding({
        isCash: true,
        paperUsd: 50,
        quoteState: 'cash',
        priceImpactPct: 0,
        exitUsd: 50,
      }),
    ).toBe('Cash');
    expect(
      labelForHolding({
        isCash: false,
        paperUsd: 50,
        quoteState: 'ok',
        priceImpactPct: 2.9,
        exitUsd: 48.6,
      }),
    ).toBe('Easy Exit');
    expect(
      labelForHolding({
        isCash: false,
        paperUsd: 50,
        quoteState: 'ok',
        priceImpactPct: 3,
        exitUsd: 48.5,
      }),
    ).toBe('Costly Exit');
    expect(
      labelForHolding({
        isCash: false,
        paperUsd: 50,
        quoteState: 'ok',
        priceImpactPct: 15,
        exitUsd: 42.5,
      }),
    ).toBe('Costly Exit');
    expect(
      labelForHolding({
        isCash: false,
        paperUsd: 50,
        quoteState: 'ok',
        priceImpactPct: 15.1,
        exitUsd: 40,
      }),
    ).toBe('Trapped');
    expect(
      labelForHolding({
        isCash: false,
        paperUsd: 50,
        quoteState: 'no_route',
        priceImpactPct: 100,
        exitUsd: 0,
      }),
    ).toBe('Trapped');
  });

  it('marks a near-zero dead pool as trapped', () => {
    expect(
      labelForHolding({
        isCash: false,
        paperUsd: 80,
        quoteState: 'ok',
        priceImpactPct: 4,
        exitUsd: 0.4,
      }),
    ).toBe('Trapped');
  });

  it('uses the worse of Jupiter impact and paper-vs-exit loss', () => {
    expect(
      labelForHolding({
        isCash: false,
        paperUsd: 100,
        quoteState: 'ok',
        priceImpactPct: 0,
        exitUsd: 70,
      }),
    ).toBe('Trapped');
    expect(
      labelForHolding({
        isCash: false,
        paperUsd: 100,
        quoteState: 'ok',
        priceImpactPct: 0,
        exitUsd: 92,
      }),
    ).toBe('Costly Exit');
    expect(
      labelForHolding({
        isCash: false,
        paperUsd: 100,
        quoteState: 'ok',
        priceImpactPct: 1.2,
        exitUsd: 99,
      }),
    ).toBe('Easy Exit');
  });

  it('does not turn a failed quote into a $0 trapped label', () => {
    expect(
      labelForHolding({
        isCash: false,
        paperUsd: 80,
        quoteState: 'failed',
        priceImpactPct: null,
        exitUsd: null,
      }),
    ).toBe('Quote failed');
  });

  it('summarizes paper vs exit and leaves the gap empty when quotes failed', () => {
    const ok = summarizeHoldings(
      [
        bag({ label: 'Cash', quoteState: 'cash', paperUsd: 100, exitUsd: 100, priceImpactPct: 0 }),
        bag({ paperUsd: 200, exitUsd: 170, priceImpactPct: 8, label: 'Costly Exit' }),
      ],
      false,
    );
    expect(ok.paperUsd).toBe(300);
    expect(ok.exitUsd).toBe(270);
    expect(ok.gapUsd).toBe(30);
    expect(ok.incomplete).toBe(false);

    const failed = summarizeHoldings(
      [bag({ quoteState: 'failed', exitUsd: null, label: 'Quote failed', priceImpactPct: null })],
      false,
    );
    expect(failed.incomplete).toBe(true);
    expect(failed.gapUsd).toBeNull();
    expect(failed.exitUsd).toBe(0);
  });

  it('explains a thin pool in plain English', () => {
    const text = plainTakeaway({ paperUsd: 1000, exitUsd: 700, incomplete: false, trappedCount: 1 });
    expect(text.toLowerCase()).toContain('pool is thin');
  });

  it('parses dollar amounts and round-trip loss', () => {
    expect(parseDollarAmount('$1,000')).toBe(1000);
    expect(parseDollarAmount('$100')).toBe(100);
    expect(usdToLamports(150, 150)).toBe('1000000000');
    expect(roundTripLoss(100, 91)).toEqual({ lossUsd: 9, lossPct: 9 });
    expect(derivedImpactPct(100, 85)).toBeCloseTo(15);
  });
});
