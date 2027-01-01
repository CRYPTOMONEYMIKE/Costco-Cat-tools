export const RPC_ENDPOINTS = [
  'https://solana-rpc.publicnode.com',
  'https://solana.api.pocket.network',
] as const

export class RpcError extends Error {
  readonly unavailable: boolean

  constructor(message: string, unavailable = true) {
    super(message)
    this.name = 'RpcError'
    this.unavailable = unavailable
  }
}

export function isAbortError(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === 'AbortError') ||
    (error instanceof Error && error.name === 'AbortError')
  )
}

export interface MergedSignal {
  signal: AbortSignal
  cleanup: () => void
}

export function mergeSignals(signal: AbortSignal | undefined, timeoutMs: number): MergedSignal {
  const timeout = AbortSignal.timeout(timeoutMs)
  if (!signal) {
    return { signal: timeout, cleanup: () => undefined }
  }
  if (typeof AbortSignal.any === 'function') {
    return { signal: AbortSignal.any([signal, timeout]), cleanup: () => undefined }
  }

  const controller = new AbortController()
  const abort = () => controller.abort()
  const cleanup = () => {
    signal.removeEventListener('abort', abort)
    timeout.removeEventListener('abort', abort)
  }

  if (signal.aborted || timeout.aborted) {
    controller.abort()
    return { signal: controller.signal, cleanup }
  }

  signal.addEventListener('abort', abort, { once: true })
  timeout.addEventListener('abort', abort, { once: true })
  return { signal: controller.signal, cleanup }
}

interface JsonRpcSuccess<T> {
  result: T
}

interface JsonRpcFailure {
  error: { message?: string }
}

function isRpcFailure(value: unknown): value is JsonRpcFailure {
  return typeof value === 'object' && value !== null && 'error' in value
}

function isRpcSuccess<T>(value: unknown): value is JsonRpcSuccess<T> {
  return typeof value === 'object' && value !== null && 'result' in value
}

export async function rpcCall<T>(
  method: string,
  params: unknown[],
  options: {
    signal?: AbortSignal
    fetchImpl?: typeof fetch
    timeoutMs?: number
  } = {},
): Promise<T> {
  const fetchImpl = options.fetchImpl ?? fetch
  const timeoutMs = options.timeoutMs ?? 12_000
  let lastError: unknown

  for (const endpoint of RPC_ENDPOINTS) {
    if (options.signal?.aborted) {
      throw new DOMException('The lookup was cancelled.', 'AbortError')
    }

    const merged = mergeSignals(options.signal, timeoutMs)
    try {
      const response = await fetchImpl(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          jsonrpc: '2.0',
          id: 1,
          method,
          params,
        }),
        signal: merged.signal,
      })

      if (!response.ok) {
        lastError = new RpcError(`RPC ${endpoint} returned HTTP ${response.status}`)
        continue
      }

      const payload: unknown = await response.json()
      if (isRpcFailure(payload)) {
        lastError = new RpcError(payload.error.message ?? `RPC ${method} failed`)
        continue
      }
      if (!isRpcSuccess<T>(payload)) {
        lastError = new RpcError(`RPC ${method} returned an unexpected payload`)
        continue
      }
      return payload.result
    } catch (error) {
      if (options.signal?.aborted) {
        throw error instanceof Error ? error : new DOMException('The lookup was cancelled.', 'AbortError')
      }
      lastError = error
    } finally {
      merged.cleanup()
    }
  }

  const message =
    lastError instanceof Error ? lastError.message : 'Public Solana RPC endpoints did not respond.'
  throw new RpcError(message, true)
}

