import { describe, expect, it } from 'vitest';
import { classifyQuoteResponse } from '../src/lib/quotes';

describe('3-state quote handling', () => {
  it('classifies a successful quote as ok', () => {
    const result = classifyQuoteResponse(200, {
      outAmount: '16928681',
      inAmount: '1000000',
      priceImpactPct: '0.00010882165330491534',
      routePlan: [{ swapInfo: { label: 'BisonFi' } }],
    });
    expect(result.state).toBe('ok');
    if (result.state === 'ok') {
      expect(result.outAmount).toBe('16928681');
      expect(result.routeLabels).toEqual(['BisonFi']);
      expect(result.priceImpactPct).toBeGreaterThan(0);
    }
  });

  it('classifies HTTP 400 as no sell route, not as $0 success', () => {
    const result = classifyQuoteResponse(400, {
      error: 'The token is not tradable',
      errorCode: 'TOKEN_NOT_TRADABLE',
    });
    expect(result).toEqual({
      state: 'no_route',
      message: 'No sell route found (HTTP 400)',
    });
  });

  it('classifies rate limits, 500s, and malformed bodies as retryable failures', () => {
    expect(classifyQuoteResponse(429, { error: 'rate limited' }).state).toBe('failed');
    expect(classifyQuoteResponse(503, null).state).toBe('failed');
    expect(classifyQuoteResponse(200, { foo: 'bar' }).state).toBe('failed');
    expect(classifyQuoteResponse(200, { outAmount: 0 }).state).toBe('failed');
    const failed = classifyQuoteResponse(0, null);
    expect(failed.state).toBe('failed');
    if (failed.state === 'failed') {
      expect(failed.message).toContain('retry');
    }
  });

  it('never maps an error body to an ok quote with outAmount 0', () => {
    const result = classifyQuoteResponse(500, { outAmount: '0' });
    expect(result.state).not.toBe('ok');
  });
});
