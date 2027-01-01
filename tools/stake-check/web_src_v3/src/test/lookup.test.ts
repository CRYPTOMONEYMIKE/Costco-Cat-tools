import { describe, expect, it, vi } from 'vitest'
import { checkStakeAccount, checkValidator } from '../lib/lookup.ts'
import { rpcCall } from '../lib/rpc.ts'

function jsonResponse(result: unknown): Response {
  return new Response(JSON.stringify({ jsonrpc: '2.0', id: 1, result }), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('RPC failure and cancellation', () => {
  it('returns Couldn\'t Check when every RPC endpoint fails', async () => {
    const fetchImpl = vi.fn(async () => {
      throw new Error('network down')
    })

    const report = await checkStakeAccount('1vqy1P5Dc867hPrH4vHkwgpxFy6qabwfTb38E3hWT7', {
      fetchImpl: fetchImpl as unknown as typeof fetch,
      includePrice: false,
    })

    expect(report.kind).toBe('rpc-unavailable')
    expect(report.verdict.title).toBe("Couldn't Check (RPC Unavailable)")
    expect(report.verdict.title).not.toBe('Healthy')
    expect(fetchImpl).toHaveBeenCalled()
  })

  it('returns Couldn\'t Check for validator lookups when RPC fails', async () => {
    const fetchImpl = vi.fn(async () => new Response('nope', { status: 503 }))
    const report = await checkValidator('he1iusunGwqrNtafDtLdhsUQDFvo13z9sUa36PauBtk', {
      fetchImpl: fetchImpl as unknown as typeof fetch,
      includePrice: false,
    })
    expect(report.kind).toBe('rpc-unavailable')
    expect(report.verdict.title).toBe("Couldn't Check (RPC Unavailable)")
  })

  it('cancels an in-flight lookup when the AbortController aborts', async () => {
    const fetchImpl = vi.fn((_input: RequestInfo | URL, init?: RequestInit) => {
      return new Promise<Response>((_resolve, reject) => {
        const signal = init?.signal
        if (!signal) {
          reject(new Error('missing abort signal'))
          return
        }
        if (signal.aborted) {
          reject(new DOMException('The lookup was cancelled.', 'AbortError'))
          return
        }
        signal.addEventListener('abort', () => {
          reject(new DOMException('The lookup was cancelled.', 'AbortError'))
        })
      })
    })

    const controller = new AbortController()
    const pending = rpcCall('getEpochInfo', [], {
      signal: controller.signal,
      fetchImpl: fetchImpl as unknown as typeof fetch,
      timeoutMs: 5_000,
    })

    controller.abort()
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  })

  it('does not start a fallback RPC call after abort', async () => {
    const fetchImpl = vi.fn((_input: RequestInfo | URL, init?: RequestInit) => {
      return new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => {
          reject(new DOMException('The lookup was cancelled.', 'AbortError'))
        })
      })
    })
    const controller = new AbortController()
    const pending = checkStakeAccount('1vqy1P5Dc867hPrH4vHkwgpxFy6qabwfTb38E3hWT7', {
      signal: controller.signal,
      fetchImpl: fetchImpl as unknown as typeof fetch,
      includePrice: false,
    })
    controller.abort()
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
    expect(fetchImpl.mock.calls.length).toBeLessThanOrEqual(3)
  })

  it('parses a live-shaped stake account from mocked RPC data', async () => {
    const fetchImpl = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.includes('coingecko')) {
        return new Response(JSON.stringify({ solana: { usd: 58.95 } }), { status: 200 })
      }
      const body = JSON.parse(String(init?.body)) as { method: string }
      if (body.method === 'getAccountInfo') {
        return jsonResponse({
          value: {
            lamports: 5_002_282_880,
            owner: 'Stake11111111111111111111111111111111111111',
            data: {
              program: 'stake',
              parsed: {
                type: 'delegated',
                info: {
                  meta: {
                    authorized: {
                      staker: 'D4pdUpnjfr55EBrkcgKg2SWRVaLSwNaAMtKrZknoNP9D',
                      withdrawer: 'D4pdUpnjfr55EBrkcgKg2SWRVaLSwNaAMtKrZknoNP9D',
                    },
                    lockup: {
                      custodian: '11111111111111111111111111111111',
                      epoch: 0,
                      unixTimestamp: 0,
                    },
                    rentExemptReserve: '2282880',
                  },
                  stake: {
                    delegation: {
                      activationEpoch: '900',
                      deactivationEpoch: '18446744073709551615',
                      stake: '5000000000',
                      voter: 'Ah3EqrA2aD8ZdiNVyvFmWMvHFSHg2UZhKDi2a6FwEJB7',
                    },
                  },
                },
              },
            },
          },
        })
      }
      if (body.method === 'getEpochInfo') {
        return jsonResponse({ epoch: 1100 })
      }
      if (body.method === 'getVoteAccounts') {
        return jsonResponse({
          current: [
            {
              votePubkey: 'Ah3EqrA2aD8ZdiNVyvFmWMvHFSHg2UZhKDi2a6FwEJB7',
              nodePubkey: 'GUj7pKr72rAsV8rwyGFis9vL73mHBA5h7VGvapr4RQt9',
              activatedStake: 2_500_000_000_000,
              commission: 5,
              lastVote: 1,
              rootSlot: 1,
              epochCredits: [[1099, 20, 10]],
            },
          ],
          delinquent: [],
        })
      }
      throw new Error(`unexpected method ${body.method}`)
    })

    const report = await checkStakeAccount('7P8iENh4jaRDPbMo34513X9B87MwMQqNdpwAyL2VNRGe', {
      fetchImpl: fetchImpl as unknown as typeof fetch,
      includePrice: false,
    })

    expect(report.kind).toBe('stake')
    if (report.kind === 'stake') {
      expect(report.stakeState).toBe('Active')
      expect(report.verdict.title).toBe('Healthy')
      expect(report.validator?.commission).toBe(5)
    }
  })
})

