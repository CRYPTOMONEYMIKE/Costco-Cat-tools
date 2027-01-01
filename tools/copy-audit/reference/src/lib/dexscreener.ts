export interface TokenMarket {
  mint: string
  symbol: string
  name: string
  priceUsd: number
  marketCapUsd?: number
  liquidityUsd?: number
}

interface DexPair {
  chainId?: string
  baseToken?: { address?: string; symbol?: string; name?: string }
  quoteToken?: { address?: string; symbol?: string; name?: string }
  priceUsd?: string
  marketCap?: number
  fdv?: number
  liquidity?: { usd?: number }
}

const SOL_MINT = 'So11111111111111111111111111111111111111112'

async function fetchJson(url: string, signal?: AbortSignal): Promise<unknown> {
  const res = await fetch(url, { signal, headers: { accept: 'application/json' } })
  if (!res.ok) throw new Error(`DexScreener HTTP ${res.status}`)
  return res.json() as Promise<unknown>
}

function pairsFrom(payload: unknown): DexPair[] {
  if (!payload || typeof payload !== 'object') return []
  const rec = payload as { pairs?: DexPair[] }
  return Array.isArray(rec.pairs) ? rec.pairs : []
}

function bestPair(pairs: DexPair[], mint: string): DexPair | undefined {
  const sol = pairs.filter((pair) => pair.chainId === 'solana')
  const matched = sol.filter(
    (pair) => pair.baseToken?.address === mint || pair.quoteToken?.address === mint,
  )
  const pool = matched.length > 0 ? matched : sol
  return [...pool].sort((a, b) => (b.liquidity?.usd ?? 0) - (a.liquidity?.usd ?? 0))[0]
}

export async function fetchSolPriceUsd(signal?: AbortSignal): Promise<number> {
  try {
    const payload = await fetchJson(`https://api.dexscreener.com/latest/dex/tokens/${SOL_MINT}`, signal)
    const pair = bestPair(pairsFrom(payload), SOL_MINT)
    const price = Number(pair?.priceUsd ?? 0)
    return price > 0 ? price : 150
  } catch {
    return 150
  }
}

export async function fetchTokenMarkets(mints: string[], signal?: AbortSignal): Promise<Map<string, TokenMarket>> {
  const unique: string[] = []
  for (const mint of mints) {
    if (mint && !unique.includes(mint)) unique.push(mint)
  }
  const out = new Map<string, TokenMarket>()
  for (const mint of unique) {
    await Promise.resolve().then(async () => {
      try {
          const payload = await fetchJson(`https://api.dexscreener.com/latest/dex/tokens/${mint}`, signal)
          const pair = bestPair(pairsFrom(payload), mint)
          if (!pair) return
          const baseIsMint = pair.baseToken?.address === mint
          const token = baseIsMint ? pair.baseToken : pair.quoteToken
          const priceUsd = Number(pair.priceUsd ?? 0)
          out.set(mint, {
            mint,
            symbol: token?.symbol || mint.slice(0, 4),
            name: token?.name || token?.symbol || mint.slice(0, 6),
            priceUsd: Number.isFinite(priceUsd) ? priceUsd : 0,
            marketCapUsd: pair.marketCap ?? pair.fdv,
            liquidityUsd: pair.liquidity?.usd,
          })
        } catch {
          // Keep going: missing metadata should not fail the whole scan.
        }
    })
  }
  return out
}
