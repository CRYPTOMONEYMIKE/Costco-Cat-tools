import { describe, expect, it } from 'vitest';
import { SOL_MINT } from '../src/constants';
import { checkRoundTrip, formatRoundTripMessage } from '../src/lib/roundTrip';

describe('round-trip check', () => {
  it('short-circuits SOL mint without quoting a swap', async () => {
    let called = false;
    const fetchImpl: typeof fetch = async () => {
      called = true;
      throw new Error('SOL round-trip should not hit the network');
    };

    const result = await checkRoundTrip(SOL_MINT, '$100', { fetchImpl });
    expect(called).toBe(false);
    expect(result.mint).toBe(SOL_MINT);
    expect(result.symbol).toBe('SOL');
    expect(result.buyState).toBe('skipped');
    expect(result.message.toLowerCase()).toContain('base cash coin');
    expect(result.message.toLowerCase()).not.toContain('not tradable');
  });

  it('formats the takeaway in CAD when asked', () => {
    const message = formatRoundTripMessage(100, 91, 'CAD', 50, 70);
    expect(message).toContain('140.00');
    expect(message).toContain('127.40');
    expect(message).not.toContain('100.00');
  });
});
