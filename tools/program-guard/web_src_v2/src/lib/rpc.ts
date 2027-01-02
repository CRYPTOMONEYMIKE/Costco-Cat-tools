import { FALLBACK_RPC, PRIMARY_RPC, RPC_TIMEOUT_MS } from './constants.ts'
import type { AccountSnapshot } from './types.ts'

export class RpcUnavailableError extends Error {
  constructor(message = 'RPC unavailable') {
    super(message)
    this.name = 'RpcUnavailableError'
  }
}

export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>

export type RpcClientOptions = {
  fetchImpl?: FetchLike
  timeoutMs?: number
  endpoints?: string[]
}

type JsonRpcSuccess<T> = {
  jsonrpc: '2.0'
  id: number
  result: T
}

type JsonRpcFailure = {
  jsonrpc: '2.0'
  id: number
  error: { code: number; message: string }
}

function isAbortError(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === 'AbortError') ||
    (error instanceof Error && error.name === 'AbortError')
  )
}

function mergeSignals(parent: AbortSignal, timeout: AbortSignal): AbortSignal {
  const controller = new AbortController()
  const abort = () => controller.abort()
  if (parent.aborted || timeout.aborted) {
    controller.abort()
    return controller.signal
  }
  parent.addEventListener('abort', abort, { once: true })
  timeout.addEventListener('abort', abort, { once: true })
  return controller.signal
}

async function postJson(
  url: string,
  body: unknown,
  signal: AbortSignal,
  timeoutMs: number,
  fetchImpl: FetchLike,
): Promise<unknown> {
  const timeout = new AbortController()
  const timer = setTimeout(() => timeout.abort(), timeoutMs)
  try {
    const response = await fetchImpl(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: mergeSignals(signal, timeout.signal),
    })
    if (!response.ok) {
      throw new RpcUnavailableError(`RPC HTTP ${response.status}`)
    }
    return (await response.json()) as unknown
  } catch (error) {
    if (signal.aborted) {
      throw error instanceof Error ? error : new DOMException('Aborted', 'AbortError')
    }
    if (isAbortError(error) || timeout.signal.aborted) {
      throw new RpcUnavailableError('RPC timeout')
    }
    throw error instanceof RpcUnavailableError ? error : new RpcUnavailableError('RPC request failed')
  } finally {
    clearTimeout(timer)
  }
}

function readResult<T>(payload: unknown): T {
  if (typeof payload !== 'object' || payload === null) {
    throw new RpcUnavailableError('RPC returned an unreadable response')
  }
  const record = payload as JsonRpcSuccess<T> | JsonRpcFailure
  if ('error' in record && record.error) {
    throw new RpcUnavailableError(record.error.message || 'RPC error')
  }
  if (!('result' in record)) {
    throw new RpcUnavailableError('RPC response missing result')
  }
  return record.result
}

export class SolanaRpcClient {
  private readonly fetchImpl: FetchLike
  private readonly timeoutMs: number
  private readonly endpoints: string[]
  private nextId = 1

  constructor(options: RpcClientOptions = {}) {
    this.fetchImpl = options.fetchImpl ?? fetch
    this.timeoutMs = options.timeoutMs ?? RPC_TIMEOUT_MS
    this.endpoints = options.endpoints ?? [PRIMARY_RPC, FALLBACK_RPC]
  }

  async call<T>(method: string, params: unknown[], signal: AbortSignal): Promise<T> {
    let lastError: unknown
    for (const endpoint of this.endpoints) {
      if (signal.aborted) {
        throw new DOMException('Aborted', 'AbortError')
      }
      try {
        const payload = await postJson(
          endpoint,
          { jsonrpc: '2.0', id: this.nextId++, method, params },
          signal,
          this.timeoutMs,
          this.fetchImpl,
        )
        return readResult<T>(payload)
      } catch (error) {
        if (signal.aborted || isAbortError(error)) throw error
        lastError = error
      }
    }
    throw lastError instanceof Error ? lastError : new RpcUnavailableError()
  }

  async getAccountInfo(pubkey: string, signal: AbortSignal, dataSlice?: { offset: number; length: number }): Promise<AccountSnapshot | null> {
    const config: Record<string, unknown> = {
      encoding: dataSlice ? 'base64' : 'jsonParsed',
      commitment: 'confirmed',
    }
    if (dataSlice) config.dataSlice = dataSlice

    const result = await this.call<{ value: AccountSnapshot | null }>(
      'getAccountInfo',
      [pubkey, config],
      signal,
    )
    return result.value
  }

  async getBlockTime(slot: number, signal: AbortSignal): Promise<number | null> {
    try {
      const result = await this.call<number | null>('getBlockTime', [slot], signal)
      return typeof result === 'number' ? result : null
    } catch (error) {
      if (signal.aborted || isAbortError(error)) throw error
      return null
    }
  }
}

export function isAbortErrorPublic(error: unknown): boolean {
  return isAbortError(error)
}

