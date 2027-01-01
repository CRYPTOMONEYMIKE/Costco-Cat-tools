import { describe, expect, it, vi } from 'vitest'
import { analyzeProgram } from './analyze.ts'
import { FALLBACK_RPC, PRIMARY_RPC } from './constants.ts'
import { RpcUnavailableError, SolanaRpcClient } from './rpc.ts'

function jsonResponse(result: unknown): Response {
  return new Response(JSON.stringify({ jsonrpc: '2.0', id: 1, result }), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('RPC timeout, fallback, and cancellation', () => {
  it('falls back to the second public RPC after the first fails', async () => {
    const fetchImpl = vi.fn(async (url: string) => {
      if (url === PRIMARY_RPC) throw new Error('primary down')
      return jsonResponse(123)
    })
    const rpc = new SolanaRpcClient({ fetchImpl, timeoutMs: 50 })
    const slot = await rpc.call<number>('getSlot', [], new AbortController().signal)
    expect(slot).toBe(123)
    expect(fetchImpl.mock.calls.map((call) => call[0])).toEqual([PRIMARY_RPC, FALLBACK_RPC])
  })

  it('times out a hung primary and still tries the fallback', async () => {
    const fetchImpl = vi.fn((url: string, init?: RequestInit) => {
      if (url === PRIMARY_RPC) {
        return new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => {
            reject(new DOMException('Aborted', 'AbortError'))
          })
        })
      }
      return Promise.resolve(jsonResponse(456))
    })
    const rpc = new SolanaRpcClient({ fetchImpl, timeoutMs: 30 })
    const slot = await rpc.call<number>('getSlot', [], new AbortController().signal)
    expect(slot).toBe(456)
  })

  it('reports Couldn\'t Check when both RPCs fail, never Immutable', async () => {
    const fetchImpl = vi.fn(async () => {
      throw new Error('offline')
    })
    const result = await analyzeProgram('SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf', {
      rpc: new SolanaRpcClient({ fetchImpl, timeoutMs: 20 }),
      signal: new AbortController().signal,
    })
    expect(result.ok).toBe(false)
    expect(result.verdict).toBe('rpc-unavailable')
    expect(result.title).toBe("Couldn't Check (RPC Unavailable)")
    expect(result.title).not.toMatch(/Immutable/)
  })

  it('cancels in-flight work when the AbortController aborts', async () => {
    const fetchImpl = vi.fn((_url: string, init?: RequestInit) => {
      return new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => {
          reject(new DOMException('Aborted', 'AbortError'))
        })
      })
    })
    const rpc = new SolanaRpcClient({ fetchImpl, timeoutMs: 1000 })
    const controller = new AbortController()
    const pending = rpc.call('getSlot', [], controller.signal)
    controller.abort()
    await expect(pending).rejects.toSatisfy((error: unknown) => {
      return error instanceof DOMException && error.name === 'AbortError'
    })
  })

  it('uses base64 encoding when dataSlice is passed', async () => {
    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as {
        method: string
        params: [string, { encoding: string; dataSlice?: { offset: number; length: number } }]
      }
      expect(body.method).toBe('getAccountInfo')
      expect(body.params[1].encoding).toBe('base64')
      expect(body.params[1].dataSlice).toEqual({ offset: 0, length: 45 })
      return jsonResponse({
        context: { slot: 1 },
        value: {
          executable: false,
          owner: 'BPFLoaderUpgradeab1e11111111111111111111111',
          lamports: 1,
          data: ['AwAAAAAAAAAAAAAAAAAAAAAAAAA=', 'base64'],
        },
      })
    })
    const rpc = new SolanaRpcClient({ fetchImpl, timeoutMs: 50 })
    const account = await rpc.getAccountInfo(
      'Fy3YMJCvwbAXUgUM5b91ucUVA3jYzwWLHL3MwBqKsh8n',
      new AbortController().signal,
      { offset: 0, length: 45 },
    )
    expect(account?.data).toEqual(['AwAAAAAAAAAAAAAAAAAAAAAAAAA=', 'base64'])
    expect(fetchImpl).toHaveBeenCalledTimes(1)
  })

  it('uses jsonParsed encoding when dataSlice is omitted', async () => {
    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as {
        params: [string, { encoding: string; dataSlice?: unknown }]
      }
      expect(body.params[1].encoding).toBe('jsonParsed')
      expect(body.params[1].dataSlice).toBeUndefined()
      return jsonResponse({ context: { slot: 1 }, value: null })
    })
    const rpc = new SolanaRpcClient({ fetchImpl, timeoutMs: 50 })
    await rpc.getAccountInfo('SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf', new AbortController().signal)
    expect(fetchImpl).toHaveBeenCalledTimes(1)
  })

  it('throws RpcUnavailableError after both endpoints fail', async () => {
    const fetchImpl = vi.fn(async () => {
      throw new Error('offline')
    })
    const rpc = new SolanaRpcClient({ fetchImpl, timeoutMs: 20 })
    await expect(rpc.call('getSlot', [], new AbortController().signal)).rejects.toBeInstanceOf(
      RpcUnavailableError,
    )
  })
})

