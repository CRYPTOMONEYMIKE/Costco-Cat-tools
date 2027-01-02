import { mergeSignals } from './rpc.ts'

export const PRICE_TIMEOUT_MS = 3_500

export async function fetchSolUsd(options: {
  signal?: AbortSignal
  fetchImpl?: typeof fetch
  timeoutMs?: number
} = {}): Promise<number | null> {
  const fetchImpl = options.fetchImpl ?? fetch
  const merged = mergeSignals(options.signal, options.timeoutMs ?? PRICE_TIMEOUT_MS)
  try {
    const response = await fetchImpl(
      'https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd',
      { signal: merged.signal },
    )
    if (!response.ok) return null
    const payload: unknown = await response.json()
    if (typeof payload !== 'object' || payload === null || !('solana' in payload)) return null
    const solana = (payload as { solana?: { usd?: unknown } }).solana
    return typeof solana?.usd === 'number' && Number.isFinite(solana.usd) ? solana.usd : null
  } catch {
    return null
  } finally {
    merged.cleanup()
  }
}

