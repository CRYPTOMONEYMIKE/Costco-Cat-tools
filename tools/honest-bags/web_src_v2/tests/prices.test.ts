import { describe, expect, it } from 'vitest';
import { pickDexPrice } from '../src/lib/prices';

describe('DexScreener price picking', () => {
  it('uses priceUsd when the mint is the base token', () => {
    const picked = pickDexPrice(
      [
        {
          baseToken: { address: 'MintA', symbol: 'AAA', name: 'Alpha' },
          quoteToken: { address: 'USDC' },
          priceUsd: '1.25',
          priceNative: '1.25',
          liquidity: { usd: 50_000 },
        },
      ],
      'MintA',
    );
    expect(picked?.usd).toBe(1.25);
    expect(picked?.symbol).toBe('AAA');
  });

  it('inverts price when the mint is the quote token', () => {
    const picked = pickDexPrice(
      [
        {
          baseToken: { address: 'SOL', symbol: 'SOL' },
          quoteToken: { address: 'USDC', symbol: 'USDC', name: 'USD Coin' },
          priceUsd: '150',
          priceNative: '150',
          liquidity: { usd: 1_000_000 },
        },
      ],
      'USDC',
    );
    expect(picked?.usd).toBeCloseTo(1);
  });
});
