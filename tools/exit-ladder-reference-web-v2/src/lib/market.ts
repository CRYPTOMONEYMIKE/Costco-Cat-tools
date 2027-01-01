export const SOL_MINT = 'So11111111111111111111111111111111111111112'
const USDC_MINT = 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v'
const FETCH_TIMEOUT_MS = 8000

export interface TokenSnapshot {
  mint: string
  symbol: string
  name: string
  priceUsd: number | null
  marketCapUsd: number | null
  liquidityUsd: number | null
  volume24hUsd: number | null
  dexId: string | null
  pairUrl: string | null
  decimals: number | null
}

export interface DexPair {
  chainId?: string
  dexId?: string
  url?: string
  priceUsd?: string
  priceNative?: string
  marketCap?: number
  fdv?: number
  liquidity?: { usd?: number }
  volume?: { h24?: number }
  baseToken?: { address?: string; name?: string; symbol?: string }
  quoteToken?: { address?: string; name?: string; symbol?: string }
}

export function isSolanaMint(value: string): boolean {
  return /^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(value.trim())
}

export function requestSignal(signal?: AbortSignal, timeoutMs = FETCH_TIMEOUT_MS): AbortSignal {
  const timeout = AbortSignal.timeout(timeoutMs)
  return signal ? AbortSignal.any([signal, timeout]) : timeout
}

export function selectPairForMint(pairs: DexPair[], mint: string): DexPair | null {
  const matching = pairs.filter((pair) => pair.baseToken?.address === mint || pair.quoteToken?.address === mint)
  if (matching.length === 0) return null
  return matching.slice().sort((a, b) => (b.liquidity?.usd ?? 0) - (a.liquidity?.usd ?? 0))[0] ?? null
}

export function priceUsdForMint(pair: DexPair, mint: string): number | null {
  const basePrice = positiveNumber(pair.priceUsd)
  if (pair.baseToken?.address === mint) return basePrice
  if (pair.quoteToken?.address !== mint || basePrice === null) return null
  const priceNative = positiveNumber(pair.priceNative)
  if (priceNative === null) return null
  const quotePrice = basePrice / priceNative
  return Number.isFinite(quotePrice) && quotePrice > 0 ? quotePrice : null
}

export function snapshotFromPair(mint: string, pair: DexPair, decimals: number | null): TokenSnapshot {
  const mintIsBase = pair.baseToken?.address === mint
  const token = mintIsBase ? pair.baseToken : pair.quoteToken?.address === mint ? pair.quoteToken : undefined
  return {
    mint,
    symbol: token?.symbol || 'TOKEN',
    name: token?.name || 'Unknown token',
    priceUsd: priceUsdForMint(pair, mint),
    marketCapUsd: mintIsBase ? finiteNumber(pair.marketCap) ?? finiteNumber(pair.fdv) : null,
    liquidityUsd: finiteNumber(pair.liquidity?.usd),
    volume24hUsd: finiteNumber(pair.volume?.h24),
    dexId: pair.dexId ?? null,
    pairUrl: pair.url ?? null,
    decimals,
  }
}

export function clampImpactPct(priceImpactPct: string | number | undefined): number {
  const impact = typeof priceImpactPct === 'number' ? priceImpactPct : Number(priceImpactPct ?? '0')
  if (!Number.isFinite(impact) || impact < 0) return 0
  return impact * 100
}

export async function lookupSolanaToken(mint: string, signal?: AbortSignal): Promise<TokenSnapshot> {
  const clean = mint.trim()
  if (!isSolanaMint(clean)) {
    throw new Error('Paste a Solana mint address, 32 to 44 base58 characters.')
  }

  const response = await fetch(`https://api.dexscreener.com/tokens/v1/solana/${encodeURIComponent(clean)}`, {
    signal: requestSignal(signal),
  })
  if (!response.ok) {
    throw new Error(`DexScreener lookup failed (${response.status}).`)
  }
  const pairs = (await response.json()) as DexPair[]
  if (!Array.isArray(pairs) || pairs.length === 0) {
    throw new Error('DexScreener has no Solana pair for that mint yet.')
  }

  const pair = selectPairForMint(pairs, clean)
  if (!pair) {
    throw new Error('DexScreener returned pairs that do not include that mint.')
  }

  let decimals: number | null = null
  try {
    decimals = await lookupDecimals(clean, signal)
  } catch (error) {
    if (isAbortError(error)) throw error
    decimals = null
  }

  return snapshotFromPair(clean, pair, decimals)
}

export async function lookupSolPriceUsd(signal?: AbortSignal): Promise<number | null> {
  try {
    const snapshot = await lookupSolanaToken(SOL_MINT, signal)
    return snapshot.priceUsd
  } catch (error) {
    if (isAbortError(error)) throw error
    return null
  }
}

export interface SlippageQuote {
  priceImpactPct: number
  inAmountSol: number
  outAmountRaw: string
  routeLabels: string[]
}

export async function quoteBuySlippage(
  mint: string,
  positionUsd: number,
  solPriceUsd: number,
  signal?: AbortSignal,
): Promise<SlippageQuote> {
  const clean = mint.trim()
  if (clean === SOL_MINT) {
    throw new Error('SOL quoted against SOL has no token slippage. Paste the token mint you plan to buy.')
  }
  if (!isSolanaMint(clean)) {
    throw new Error('Paste a Solana mint address before quoting slippage.')
  }
  if (!(positionUsd > 0) || !(solPriceUsd > 0)) {
    throw new Error('Need a position size and SOL price before quoting slippage.')
  }

  const lamports = Math.max(1, Math.round((positionUsd / solPriceUsd) * 1_000_000_000))
  const url = new URL('https://lite-api.jup.ag/swap/v1/quote')
  url.searchParams.set('inputMint', SOL_MINT)
  url.searchParams.set('outputMint', clean)
  url.searchParams.set('amount', String(lamports))
  url.searchParams.set('slippageBps', '50')
  const response = await fetch(url, { signal: requestSignal(signal) })
  if (!response.ok) {
    throw new Error(`Jupiter quote failed (${response.status}).`)
  }
  const quote = (await response.json()) as {
    priceImpactPct?: string
    outAmount?: string
    routePlan?: Array<{ swapInfo?: { label?: string } }>
    error?: string
  }
  if (!quote.outAmount) {
    throw new Error(quote.error || 'Jupiter returned no route for that size.')
  }
  return {
    priceImpactPct: clampImpactPct(quote.priceImpactPct),
    inAmountSol: lamports / 1_000_000_000,
    outAmountRaw: quote.outAmount,
    routeLabels: (quote.routePlan ?? []).map((step) => step.swapInfo?.label).filter((label): label is string => Boolean(label)),
  }
}

async function lookupDecimals(mint: string, signal?: AbortSignal): Promise<number | null> {
  if (mint === SOL_MINT) return 9
  if (mint === USDC_MINT) return 6
  const response = await fetch(`https://lite-api.jup.ag/tokens/v2/search?query=${encodeURIComponent(mint)}`, {
    signal: requestSignal(signal),
  })
  if (!response.ok) return null
  const rows = (await response.json()) as Array<{ id?: string; decimals?: number }>
  const match = Array.isArray(rows) ? rows.find((row) => row.id === mint) : null
  return typeof match?.decimals === 'number' ? match.decimals : null
}

function finiteNumber(value: number | undefined): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function positiveNumber(value: string | undefined): number | null {
  if (!value) return null
  const parsed = Number(value)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && (error.name === 'AbortError' || error.name === 'TimeoutError')
}
