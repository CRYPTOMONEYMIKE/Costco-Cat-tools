import { describe, expect, it } from 'vitest';
import { fetchWithTimeout } from '../src/lib/http';

describe('fetch timeouts', () => {
  it('aborts a hung request after the timeout', async () => {
    const fetchImpl: typeof fetch = (_input, init) =>
      new Promise((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => {
          const error = new Error('Aborted');
          error.name = 'AbortError';
          reject(error);
        });
      });

    await expect(fetchWithTimeout(fetchImpl, 'https://example.test', {}, 20)).rejects.toMatchObject({
      name: 'AbortError',
    });
  });
});
