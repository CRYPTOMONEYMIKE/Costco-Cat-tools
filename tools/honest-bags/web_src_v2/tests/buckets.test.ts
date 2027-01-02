import { describe, expect, it } from 'vitest';
import { isJunkHolding, pickTopProblemCoin, selectQuoteTargets, splitJunk } from '../src/lib/buckets';
import { SOL_MINT, USDC_MINT } from '../src/constants';
import type { Holding } from '../src/types';

function bag(partial: Partial<Holding>): Holding {
  return {
    mint: partial.mint ?? 'Mint1111111111111111111111111111111111111',
    symbol: partial.symbol ?? 'BAG',
    name: 'Bag',
    amountRaw: '1',
    decimals: 0,
    uiAmount: 1,
    tokenProgram: partial.tokenProgram ?? 'spl-token',
    paperUsd: 10,
    exitUsd: 10,
    priceImpactPct: 1,
    quoteState: 'ok',
    label: 'Easy Exit',
    routeLabels: [],
    isJunk: false,
    quoted: true,
    ...partial,
  };
}

describe('junk bucketing', () => {
  it('keeps cash out of the junk bucket even when small', () => {
    expect(
      isJunkHolding({ mint: SOL_MINT, tokenProgram: 'native', paperUsd: 0.1 }),
    ).toBe(false);
    expect(
      isJunkHolding({ mint: USDC_MINT, tokenProgram: 'spl-token', paperUsd: 0.2 }),
    ).toBe(false);
  });

  it('puts unpriced and sub-50-cent coins in junk', () => {
    expect(isJunkHolding({ mint: 'DustMint11111111111111111111111111111111', tokenProgram: 'spl-token', paperUsd: null })).toBe(
      true,
    );
    expect(isJunkHolding({ mint: 'DustMint11111111111111111111111111111111', tokenProgram: 'spl-token', paperUsd: 0.49 })).toBe(
      true,
    );
    expect(isJunkHolding({ mint: 'RealMint11111111111111111111111111111111', tokenProgram: 'spl-token', paperUsd: 0.5 })).toBe(
      false,
    );
  });

  it('splits junk away from the main totals list', () => {
    const { main, junk } = splitJunk([
      bag({ mint: SOL_MINT, tokenProgram: 'native', paperUsd: 20, label: 'Cash' }),
      bag({ mint: 'KeepMint1111111111111111111111111111111', paperUsd: 12 }),
      bag({ mint: 'DustMint11111111111111111111111111111111', paperUsd: 0.2 }),
      bag({ mint: 'NoneMint1111111111111111111111111111111', paperUsd: null }),
    ]);
    expect(main).toHaveLength(2);
    expect(junk).toHaveLength(2);
    expect(main.reduce((sum, row) => sum + (row.paperUsd ?? 0), 0)).toBe(32);
  });

  it('caps live quotes at the top 40 by paper value', () => {
    const rows = Array.from({ length: 45 }, (_, i) =>
      bag({ mint: `Mint${String(i).padStart(40, '1')}`, paperUsd: 100 - i, symbol: `T${i}` }),
    );
    const { targets, capped } = selectQuoteTargets(rows, 40);
    expect(capped).toBe(true);
    expect(targets).toHaveLength(40);
    expect(targets[0].paperUsd).toBe(100);
    expect(targets[39].paperUsd).toBe(61);
  });

  it('picks the top trapped coin ahead of a costlier paper bag that is only costly', () => {
    const top = pickTopProblemCoin([
      bag({ symbol: 'COST', label: 'Costly Exit', paperUsd: 900 }),
      bag({ symbol: 'TRAP', label: 'Trapped', paperUsd: 100 }),
    ]);
    expect(top?.symbol).toBe('TRAP');
  });
});
