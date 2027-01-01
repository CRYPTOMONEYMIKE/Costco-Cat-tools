import { isSolanaPublicKey } from './base58'
import { fetchSolPriceUsd, fetchTokenMarkets } from './dexscreener'
import { reconstructClosedTrades } from './pnl'
import type { LedgerEvent, TradeSide, WalletAudit } from './types'

const RPCS = ['https://solana-rpc.publicnode.com', 'https://api.mainnet-beta.solana.com']
const WSOL = 'So11111111111111111111111111111111111111112'
const USDC = 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v'
const USDT = 'Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB'
const QUOTES = new Set([WSOL, USDC, USDT])
const MAX_SIGNATURES = 60
const MAX_EVENTS = 50

export class ScanError extends Error {
  readonly code: 'invalid' | 'rate_limit' | 'empty' | 'rpc' | 'aborted'

  constructor(code: ScanError['code'], message: string) {
    super(message)
    this.code = code
  }
}

interface RpcSig {
  signature: string
  slot: number
  blockTime: number | null
  err: unknown
}

interface TokenBal {
  mint?: string
  owner?: string
  uiTokenAmount?: { uiAmount?: number | null; decimals?: number }
}

export interface ParsedTx {
  slot: number
  blockTime: number | null
  signature: string
  err: unknown
  accountKeys: string[]
  preBalances: number[]
  postBalances: number[]
  preTokenBalances: TokenBal[]
  postTokenBalances: TokenBal[]
  fee: number
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms)
    signal?.addEventListener(
      'abort',
      () => {
        clearTimeout(timer)
        reject(new ScanError('aborted', 'Scan cancelled.'))
      },
      { once: true },
    )
  })
}

async function rpcCall<T>(method: string, params: unknown[], signal?: AbortSignal): Promise<T> {
  let lastError: Error | null = null
  for (const url of RPCS) {
    for (let attempt = 0; attempt < 3; attempt += 1) {
      if (signal?.aborted) throw new ScanError('aborted', 'Scan cancelled.')
      try {
        const res = await fetch(url, {
          method: 'POST',
          signal,
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ jsonrpc: '2.0', id: 1, method, params }),
        })
        if (res.status === 429) {
          lastError = new ScanError('rate_limit', 'Public Solana RPC is rate-limited. Wait a few seconds and try again, or open an educational preset.')
          await sleep(400 * (attempt + 1), signal)
          continue
        }
        if (res.status === 403) {
          lastError = new ScanError('rpc', 'Public RPC refused this request. Trying another public endpoint…')
          break
        }
        if (!res.ok) {
          lastError = new ScanError('rpc', `Public RPC returned HTTP ${res.status}.`)
          continue
        }
        const body = (await res.json()) as { result?: T; error?: { message?: string; code?: number } }
        if (body.error) {
          const msg = body.error.message ?? 'RPC error'
          if (/rate|limit|429/i.test(msg) || body.error.code === 429) {
            lastError = new ScanError('rate_limit', 'Public Solana RPC is rate-limited. Wait a few seconds and try again, or open an educational preset.')
            await sleep(400 * (attempt + 1), signal)
            continue
          }
          lastError = new ScanError('rpc', msg)
          continue
        }
        return body.result as T
      } catch (err) {
        if (signal?.aborted || (err instanceof DOMException && err.name === 'AbortError')) {
          throw new ScanError('aborted', 'Scan cancelled.')
        }
        lastError = err instanceof Error ? err : new Error('RPC request failed')
      }
    }
  }
  throw lastError ?? new ScanError('rpc', 'Public Solana RPC is unavailable right now.')
}

function keyList(raw: unknown): string[] {
  if (!Array.isArray(raw)) return []
  return raw.map((item) => {
    if (typeof item === 'string') return item
    if (item && typeof item === 'object' && 'pubkey' in item) return String((item as { pubkey: string }).pubkey)
    return ''
  })
}

export function normalizeTransaction(signature: string, raw: unknown): ParsedTx | null {
  if (!raw || typeof raw !== 'object') return null
  const rec = raw as {
    slot?: number
    blockTime?: number | null
    meta?: {
      err?: unknown
      fee?: number
      preBalances?: number[]
      postBalances?: number[]
      preTokenBalances?: TokenBal[]
      postTokenBalances?: TokenBal[]
    }
    transaction?: { message?: { accountKeys?: unknown } }
  }
  if (!rec.meta || !rec.transaction?.message) return null
  return {
    slot: rec.slot ?? 0,
    blockTime: rec.blockTime ?? null,
    signature,
    err: rec.meta.err ?? null,
    accountKeys: keyList(rec.transaction.message.accountKeys),
    preBalances: rec.meta.preBalances ?? [],
    postBalances: rec.meta.postBalances ?? [],
    preTokenBalances: rec.meta.preTokenBalances ?? [],
    postTokenBalances: rec.meta.postTokenBalances ?? [],
    fee: rec.meta.fee ?? 0,
  }
}

function tokenMap(bals: TokenBal[], owner: string): Map<string, number> {
  const map = new Map<string, number>()
  for (const bal of bals) {
    if (bal.owner !== owner || !bal.mint) continue
    const amt = bal.uiTokenAmount?.uiAmount ?? 0
    map.set(bal.mint, (map.get(bal.mint) ?? 0) + amt)
  }
  return map
}

export function eventsFromTransaction(
  tx: ParsedTx,
  wallet: string,
  solPriceUsd: number,
): LedgerEvent[] {
  if (tx.err) return []
  const idx = tx.accountKeys.indexOf(wallet)
  const preSol = idx >= 0 ? (tx.preBalances[idx] ?? 0) / 1e9 : 0
  const postSol = idx >= 0 ? (tx.postBalances[idx] ?? 0) / 1e9 : 0
  const feeSol = idx === 0 ? tx.fee / 1e9 : 0
  const solDelta = postSol - preSol + feeSol

  const pre = tokenMap(tx.preTokenBalances, wallet)
  const post = tokenMap(tx.postTokenBalances, wallet)
  const mints = new Set([...pre.keys(), ...post.keys()])
  const deltas: { mint: string; delta: number }[] = []
  for (const mint of mints) {
    const delta = (post.get(mint) ?? 0) - (pre.get(mint) ?? 0)
    if (Math.abs(delta) > 1e-9) deltas.push({ mint, delta })
  }

  const quoteDeltaUsd =
    solDelta * solPriceUsd +
    ((post.get(USDC) ?? 0) - (pre.get(USDC) ?? 0)) +
    ((post.get(USDT) ?? 0) - (pre.get(USDT) ?? 0))

  const interesting = deltas.filter((row) => !QUOTES.has(row.mint))
  if (interesting.length === 0) return []

  interesting.sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta))
  const main = interesting[0]
  if (!main) return []

  let side: TradeSide
  if (main.delta > 0 && quoteDeltaUsd < -1) side = 'buy'
  else if (main.delta < 0 && quoteDeltaUsd > 1) side = 'sell'
  else if (main.delta > 0) side = 'transfer_in'
  else side = 'transfer_out'

  const tokenAmount = Math.abs(main.delta)
  const quoteUsd = side === 'buy' || side === 'sell' ? Math.abs(quoteDeltaUsd) : 0
  const blockTime = tx.blockTime ?? Math.floor(Date.now() / 1000)

  return [
    {
      id: `${tx.signature}-${main.mint}`,
      signature: tx.signature,
      slot: tx.slot,
      blockTime,
      mint: main.mint,
      symbol: main.mint.slice(0, 4),
      side,
      tokenAmount,
      quoteUsd,
      priceUsd: tokenAmount > 0 && quoteUsd > 0 ? quoteUsd / tokenAmount : 0,
    },
  ]
}

export async function scanWallet(
  address: string,
  signal: AbortSignal,
  onProgress?: (message: string) => void,
): Promise<WalletAudit> {
  const wallet = address.trim()
  if (!isSolanaPublicKey(wallet)) {
    throw new ScanError('invalid', 'That does not look like a public Solana wallet address.')
  }

  onProgress?.('Reading recent signatures from public RPC…')
  const signatures = await rpcCall<RpcSig[]>(
    'getSignaturesForAddress',
    [wallet, { limit: MAX_SIGNATURES }],
    signal,
  )
  const okSigs = (signatures ?? []).filter((row) => !row.err)
  if (okSigs.length === 0) {
    throw new ScanError('empty', 'No recent transactions found for this wallet in the public RPC window.')
  }

  onProgress?.('Pricing SOL from DexScreener…')
  const solPriceUsd = await fetchSolPriceUsd(signal)

  const events: LedgerEvent[] = []
  let fetched = 0
  for (const row of okSigs) {
    if (signal.aborted) throw new ScanError('aborted', 'Scan cancelled.')
    if (events.length >= MAX_EVENTS) break
    onProgress?.(`Reading transaction ${fetched + 1} of ${okSigs.length} (recent window)…`)
    const raw = await rpcCall<unknown>(
      'getTransaction',
      [row.signature, { encoding: 'jsonParsed', maxSupportedTransactionVersion: 1, commitment: 'confirmed' }],
      signal,
    )
    fetched += 1
    const parsed = normalizeTransaction(row.signature, raw)
    if (!parsed) continue
    if (parsed.blockTime === null && row.blockTime) parsed.blockTime = row.blockTime
    events.push(...eventsFromTransaction(parsed, wallet, solPriceUsd))
    await sleep(80, signal)
  }

  if (events.length === 0) {
    throw new ScanError('empty', 'Recent history had no token buys, sells, or transfers this scanner could read.')
  }

  onProgress?.('Looking up token names and liquidity on DexScreener…')
  const markets = await fetchTokenMarkets(
    events.map((event) => event.mint),
    signal,
  )
  for (const event of events) {
    const market = markets.get(event.mint)
    if (!market) continue
    event.symbol = market.symbol
    event.marketCapUsd = market.marketCapUsd
    event.liquidityUsd = market.liquidityUsd
    if (event.priceUsd <= 0 && market.priceUsd > 0) event.priceUsd = market.priceUsd
  }

  const trades = reconstructClosedTrades(events)
  return {
    meta: {
      source: 'live',
      label: 'Live public scan',
      address: wallet,
      partialHistory: true,
      windowNote: `Recent window / partial history: last ${fetched} confirmed transactions, capped at ${MAX_SIGNATURES} signatures and ${MAX_EVENTS} token events. Public RPC is not a full archive.`,
      txCount: fetched,
      eventCount: events.length,
      solPriceUsd,
      scannedAt: Date.now(),
    },
    events,
    trades,
  }
}
