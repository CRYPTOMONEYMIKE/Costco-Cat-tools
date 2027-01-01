import { describe, expect, it } from 'vitest';
import { scanWallet } from '../src/lib/scan';
import { WALLET_READ_ERROR } from '../src/constants';

const WALLET = 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v';

describe('wallet scan failure handling', () => {
  it('refuses a seed phrase before calling fetch', async () => {
    let called = false;
    const fetchImpl: typeof fetch = async () => {
      called = true;
      throw new Error('network should not run');
    };
    await expect(
      scanWallet(
        'abandon ability able about above absent absorb abstract absurd abuse access accident',
        { fetchImpl },
      ),
    ).rejects.toMatchObject({ name: 'SecretInputError' });
    expect(called).toBe(false);
  });

  it('does not report an empty $0 wallet when token RPC fails', async () => {
    const fetchImpl: typeof fetch = async (input) => {
      const url = String(input);
      if (url.includes('coingecko.com')) {
        return new Response(JSON.stringify({ solana: { usd: 150, cad: 210 } }), { status: 200 });
      }
      if (url.includes('publicnode.com')) {
        return new Response(JSON.stringify({ jsonrpc: '2.0', result: { value: 1_000_000_000 }, id: 1 }), {
          status: 200,
        });
      }
      if (url.includes('pocket.network')) {
        return new Response(JSON.stringify({ jsonrpc: '2.0', error: { code: -32010, message: 'behind' }, id: 1 }), {
          status: 200,
        });
      }
      return new Response('nope', { status: 500 });
    };

    await expect(scanWallet(WALLET, { fetchImpl, quoteMinIntervalMs: 0 })).rejects.toThrow(WALLET_READ_ERROR);
  }, 20000);
});
