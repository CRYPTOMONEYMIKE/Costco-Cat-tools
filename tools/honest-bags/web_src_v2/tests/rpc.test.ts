import { describe, expect, it } from 'vitest';
import { isTransientRpcFailure, mergeTokenAccounts } from '../src/lib/rpc';

describe('rpc helpers', () => {
  it('treats -32010 and 5xx as transient', () => {
    expect(isTransientRpcFailure(200, { error: { code: -32010 } }, false)).toBe(true);
    expect(isTransientRpcFailure(503, null, false)).toBe(true);
    expect(isTransientRpcFailure(null, null, true)).toBe(true);
    expect(isTransientRpcFailure(200, { result: {} }, false)).toBe(false);
  });

  it('merges duplicate mint accounts by raw amount', () => {
    const merged = mergeTokenAccounts([
      { mint: 'MintA', amountRaw: '10', decimals: 0, tokenProgram: 'spl-token' },
      { mint: 'MintA', amountRaw: '15', decimals: 0, tokenProgram: 'spl-token' },
      { mint: 'MintA', amountRaw: '3', decimals: 0, tokenProgram: 'spl-token-2022' },
    ]);
    expect(merged).toHaveLength(2);
    expect(merged.find((row) => row.tokenProgram === 'spl-token')?.amountRaw).toBe('25');
  });
});
