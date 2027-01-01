import { afterEach, describe, expect, it, vi } from 'vitest'
import { copyText } from '../lib/clipboard.ts'
import { EXAMPLE_CASES, EXAMPLE_VALIDATORS } from '../lib/examples.ts'
import { checkStakeAccount } from '../lib/lookup.ts'
import { fetchSolUsd } from '../lib/price.ts'
import { rpcCall } from '../lib/rpc.ts'
import { buildStakeVerdict } from '../lib/verdict.ts'
import type { StakeReport } from '../lib/types.ts'
import appSource from '../App.tsx?raw'
import verdictSource from '../lib/verdict.ts?raw'
import indexHtml from '../../index.html?raw'
import packageJson from '../../package.json'

function jsonResponse(result: unknown): Response {
  return new Response(JSON.stringify({ jsonrpc: '2.0', id: 1, result }), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

function healthyDraft(): Omit<StakeReport, 'verdict'> {
  const healthy = EXAMPLE_CASES[0]?.report
  if (!healthy) throw new Error('missing healthy example')
  const { verdict: _verdict, ...draft } = healthy
  return draft
}

describe('must-fix: missing validator does not skip later checks', () => {
  it('still returns Action Needed when the validator is missing and withdrawer differs', () => {
    const verdict = buildStakeVerdict({
      ...healthyDraft(),
      source: 'live',
      validator: null,
      validatorMissing: true,
      authoritiesMatch: false,
    })
    expect(verdict.title).toBe('Action Needed')
    expect(verdict.reasons.join(' ')).toMatch(/withdraw authority/i)
    expect(verdict.reasons.join(' ')).toMatch(/vote account was not in the live validator list/)
  })

  it('still flags an active lockup when the validator is missing', () => {
    const verdict = buildStakeVerdict({
      ...healthyDraft(),
      source: 'live',
      validator: null,
      validatorMissing: true,
      lockup: {
        custodian: '48hACSnf6HmkTFqUR6LoNc5AVMqjzneAg4eR9FQ4XoUe',
        epoch: 1200,
        unixTimestamp: 1_830_297_600,
        active: true,
      },
    })
    expect(verdict.title).toBe('Caution')
    expect(verdict.reasons.join(' ')).toMatch(/active lockup/i)
  })
})

describe('must-fix: CoinGecko price timeout', () => {
  it('returns null when the price request exceeds the short timeout', async () => {
    const fetchImpl = vi.fn((_input: RequestInfo | URL, init?: RequestInit) => {
      return new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => {
          reject(new DOMException('The price lookup timed out.', 'AbortError'))
        })
      })
    })

    const started = Date.now()
    const price = await fetchSolUsd({
      fetchImpl: fetchImpl as unknown as typeof fetch,
      timeoutMs: 40,
    })
    expect(price).toBeNull()
    expect(Date.now() - started).toBeLessThan(1_000)
  })

  it('does not let a hanging price request stall a stake lookup', async () => {
    const fetchImpl = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.includes('coingecko')) {
        return new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => {
            reject(new DOMException('The price lookup timed out.', 'AbortError'))
          })
        })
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
                    lockup: { custodian: '11111111111111111111111111111111', epoch: 0, unixTimestamp: 0 },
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
      if (body.method === 'getEpochInfo') return jsonResponse({ epoch: 1100 })
      if (body.method === 'getVoteAccounts') {
        return jsonResponse({
          current: [
            {
              votePubkey: 'Ah3EqrA2aD8ZdiNVyvFmWMvHFSHg2UZhKDi2a6FwEJB7',
              nodePubkey: 'GUj7pKr72rAsV8rwyGFis9vL73mHBA5h7VGvapr4RQt9',
              activatedStake: 1,
              commission: 5,
              lastVote: 1,
              rootSlot: 1,
              epochCredits: [[1099, 20, 10]],
            },
          ],
          delinquent: [],
        })
      }
      throw new Error(`unexpected ${body.method}`)
    })

    const started = Date.now()
    const report = await checkStakeAccount('7P8iENh4jaRDPbMo34513X9B87MwMQqNdpwAyL2VNRGe', {
      fetchImpl: fetchImpl as unknown as typeof fetch,
      includePrice: true,
      priceTimeoutMs: 40,
    })
    expect(report.kind).toBe('stake')
    if (report.kind === 'stake') {
      expect(report.solUsd).toBeNull()
      expect(report.verdict.title).toBe('Healthy')
    }
    expect(Date.now() - started).toBeLessThan(1_000)
  })
})

describe('must-fix: RPC timeout falls back without AbortSignal.any', () => {
  const originalAny = AbortSignal.any

  afterEach(() => {
    Object.defineProperty(AbortSignal, 'any', {
      configurable: true,
      writable: true,
      value: originalAny,
    })
  })

  it('retries the backup RPC after a per-endpoint timeout', async () => {
    Object.defineProperty(AbortSignal, 'any', {
      configurable: true,
      writable: true,
      value: undefined,
    })

    const fetchImpl = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.includes('publicnode')) {
        return new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => {
            reject(new DOMException('The endpoint timed out.', 'AbortError'))
          })
        })
      }
      return Promise.resolve(jsonResponse({ epoch: 1122 }))
    })

    const result = await rpcCall<{ epoch: number }>('getEpochInfo', [], {
      fetchImpl: fetchImpl as unknown as typeof fetch,
      timeoutMs: 40,
    })
    expect(result.epoch).toBe(1122)
    expect(fetchImpl).toHaveBeenCalledTimes(2)
  })

  it('still cancels immediately when the caller abort signal fires', async () => {
    Object.defineProperty(AbortSignal, 'any', {
      configurable: true,
      writable: true,
      value: undefined,
    })
    const fetchImpl = vi.fn((_input: RequestInfo | URL, init?: RequestInit) => {
      return new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => {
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
    expect(fetchImpl).toHaveBeenCalledTimes(1)
  })
})

describe('must-fix: non-stake accounts are not treated as wallets', () => {
  it('returns kind other for a vote program account', async () => {
    const fetchImpl = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).includes('coingecko')) {
        return new Response(JSON.stringify({ solana: { usd: 58 } }), { status: 200 })
      }
      const body = JSON.parse(String(init?.body)) as { method: string }
      if (body.method === 'getAccountInfo') {
        return jsonResponse({
          value: {
            lamports: 1,
            owner: 'Vote111111111111111111111111111111111111111',
            data: ['c29sYW5h', 'base64'],
          },
        })
      }
      if (body.method === 'getEpochInfo') return jsonResponse({ epoch: 1122 })
      throw new Error(`unexpected ${body.method}`)
    })

    const report = await checkStakeAccount('Vote111111111111111111111111111111111111111', {
      fetchImpl: fetchImpl as unknown as typeof fetch,
      includePrice: false,
    })
    expect(report.kind).toBe('other')
    if (report.kind === 'other') {
      expect(report.isVoteAccount).toBe(true)
      expect(report.verdict.summary).toMatch(/vote account/i)
      expect(report.verdict.summary).not.toMatch(/regular wallet/i)
    }
  })

  it('returns kind other for an SPL token account', async () => {
    const fetchImpl = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as { method: string }
      if (body.method === 'getAccountInfo') {
        return jsonResponse({
          value: {
            lamports: 2_039_280,
            owner: 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA',
            data: { program: 'spl-token', parsed: { type: 'account' } },
          },
        })
      }
      if (body.method === 'getEpochInfo') return jsonResponse({ epoch: 1122 })
      throw new Error(`unexpected ${body.method}`)
    })

    const report = await checkStakeAccount('7P8iENh4jaRDPbMo34513X9B87MwMQqNdpwAyL2VNRGe', {
      fetchImpl: fetchImpl as unknown as typeof fetch,
      includePrice: false,
    })
    expect(report.kind).toBe('other')
    if (report.kind === 'other') {
      expect(report.isVoteAccount).toBe(false)
      expect(report.verdict.summary).toMatch(/not a stake account/i)
    }
  })
})

describe('should-fix: inactive stake verdict', () => {
  it('does not raise Action Needed just because a historical validator has 100% commission', () => {
    const trap = EXAMPLE_CASES[1]?.report
    if (!trap) throw new Error('missing trap example')
    const { verdict: _verdict, ...draft } = trap
    const verdict = buildStakeVerdict({
      ...draft,
      stakeState: 'Inactive',
      authoritiesMatch: true,
      lockup: {
        custodian: '11111111111111111111111111111111',
        epoch: 0,
        unixTimestamp: 0,
        active: false,
      },
    })
    expect(verdict.title).toBe('Caution')
    expect(verdict.summary).toMatch(/already inactive/i)
    expect(verdict.reasons.join(' ')).toMatch(/do not need to deactivate/i)
    expect(verdict.reasons.join(' ')).not.toMatch(/100% Commission Trap/)
  })

  it('warns that an active lockup can still block withdrawal of an inactive stake', () => {
    const healthy = EXAMPLE_CASES[0]?.report
    if (!healthy) throw new Error('missing healthy example')
    const { verdict: _verdict, ...draft } = healthy
    const verdict = buildStakeVerdict({
      ...draft,
      stakeState: 'Inactive',
      authoritiesMatch: true,
      lockup: {
        custodian: '48hACSnf6HmkTFqUR6LoNc5AVMqjzneAg4eR9FQ4XoUe',
        epoch: 1200,
        unixTimestamp: 1_830_297_600,
        active: true,
      },
    })
    expect(verdict.title).toBe('Caution')
    expect(verdict.level).toBe('caution')
    expect(verdict.summary).toBe(
      'This stake is inactive, but an active lockup can still block withdrawals until it expires or the custodian signs.',
    )
    expect(verdict.summary).not.toMatch(/withdraw it when you are ready/i)
    expect(verdict.reasons.join(' ')).toMatch(/active lockup/i)
  })
})

describe('polish and policy checks', () => {
  it('keeps the demo lockup timestamp in the future', () => {
    const lockup = EXAMPLE_CASES[2]?.report.lockup
    expect(lockup?.unixTimestamp).toBeGreaterThan(Math.floor(Date.now() / 1000))
    expect(lockup?.active).toBe(true)
  })

  it('adds the requested CSP and lint script', () => {
    expect(indexHtml).toContain(
      "default-src 'self'; connect-src https://solana-rpc.publicnode.com https://solana.api.pocket.network https://api.coingecko.com; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'",
    )
    expect(packageJson.scripts.lint).toBe('oxlint src')
  })

  it('removes the duplicate Helius button and unused verdict helper', () => {
    expect(EXAMPLE_VALIDATORS.some((item) => item.label === 'Helius vote account')).toBe(true)
    expect(appSource).toContain('EXAMPLE_VALIDATORS')
    expect(appSource).not.toContain('Try Helius live')
    expect(verdictSource).not.toContain('unavailableIfRpcFailed')
  })

  it('copies text and reports clipboard failure', async () => {
    await expect(copyText('abc', async () => undefined)).resolves.toBe(true)
    await expect(
      copyText('abc', async () => {
        throw new Error('denied')
      }),
    ).resolves.toBe(false)
  })
})

