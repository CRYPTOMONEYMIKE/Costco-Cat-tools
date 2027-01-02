import { isValidSolanaMint } from './base58'
import { demoScorecardForMint } from './demos'
import { scoreSnapshot } from './scoring'
import type { HolderRow, LookupResult, RiskFlag, TokenSnapshot } from './types'

export const LOOKUP_TIMEOUT_MS = 8_000
export const RUGCHECK_REPORT_URL = 'https://api.rugcheck.xyz/v1/tokens'
export const DEXSCREENER_TOKEN_URL = 'https://api.dexscreener.com/latest/dex/tokens'

export function buildPublicLookupUrls(mint: string): string[] {
  if (!isValidSolanaMint(mint)) {
    throw new Error('Refusing lookup for an invalid mint.')
  }
  return [
    `${RUGCHECK_REPORT_URL}/${mint}/report`,
    `${RUGCHECK_REPORT_URL}/${mint}/report/summary`,
    `${DEXSCREENER_TOKEN_URL}/${mint}`,
  ]
}

export function isAllowedPublicLookupUrl(url: string): boolean {
  return (
    /^https:\/\/api\.rugcheck\.xyz\/v1\/tokens\/[1-9A-HJ-NP-Za-km-z]{32,44}\/report(?:\/summary)?$/.test(url) ||
    /^https:\/\/api\.dexscreener\.com\/latest\/dex\/tokens\/[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(url)
  )
}

export interface LookupOptions {
  fetchImpl?: typeof fetch
  timeoutMs?: number
  now?: number
}

interface DexPair {
  chainId?: string
  pairAddress?: string
  dexId?: string
  baseToken?: { address?: string; name?: string; symbol?: string }
  quoteToken?: { address?: string; name?: string; symbol?: string }
  liquidity?: { usd?: number }
  fdv?: number
  marketCap?: number
  pairCreatedAt?: number
  volume?: { h24?: number }
  txns?: { h24?: { buys?: number; sells?: number } }
}

interface RugcheckHolder {
  pct?: number
  insider?: boolean
  owner?: string
  address?: string
}

interface RugcheckMarket {
  pubkey?: string
  lp?: { lpLockedPct?: number; quoteUSD?: number; baseUSD?: number }
}

interface RugcheckReport {
  mint?: string
  creator?: string | null
  creatorBalance?: number
  token?: {
    mintAuthority?: string | null
    freezeAuthority?: string | null
    supply?: number
    decimals?: number
  }
  tokenMeta?: { name?: string; symbol?: string; mutable?: boolean }
  topHolders?: RugcheckHolder[] | null
  mintAuthority?: unknown
  freezeAuthority?: unknown
  risks?: Array<{ name?: string; level?: string; description?: string; value?: string }> | null
  score_normalised?: number
  markets?: RugcheckMarket[] | null
  totalMarketLiquidity?: number
  knownAccounts?: Record<string, { name?: string; type?: string }> | null
  graphInsidersDetected?: number
  rugged?: boolean
  verification?: { jup_verified?: boolean; jup_strict?: boolean }
}

interface RugcheckSummary {
  risks?: RugcheckReport['risks']
  score_normalised?: number
  lpLockedPct?: number
}

async function fetchJson<T>(
  url: string,
  fetchImpl: typeof fetch,
  timeoutMs: number,
): Promise<{ ok: true; data: T } | { ok: false; error: string }> {
  if (!isAllowedPublicLookupUrl(url)) {
    return { ok: false, error: 'blocked' }
  }
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetchImpl(url, {
      signal: controller.signal,
      headers: { Accept: 'application/json' },
    })
    if (!response.ok) {
      return { ok: false, error: `HTTP ${response.status}` }
    }
    return { ok: true, data: (await response.json()) as T }
  } catch (error) {
    const aborted = error instanceof Error && error.name === 'AbortError'
    return { ok: false, error: aborted ? 'timed out' : 'unavailable' }
  } finally {
    clearTimeout(timer)
  }
}

function authorityValue(report: RugcheckReport | null, key: 'mintAuthority' | 'freezeAuthority'): {
  known: boolean
  value: string | null
} {
  if (!report) return { known: false, value: null }
  const tokenValue = report.token?.[key]
  if (tokenValue === null || typeof tokenValue === 'string') {
    return { known: true, value: tokenValue }
  }
  const top = report[key]
  if (top === null || typeof top === 'string') {
    return { known: true, value: top }
  }
  return { known: false, value: null }
}

function lpAddresses(report: RugcheckReport | null): Set<string> {
  const addresses = new Set<string>()
  if (!report) return addresses
  for (const [address, info] of Object.entries(report.knownAccounts ?? {})) {
    const type = (info.type ?? '').toUpperCase()
    if (type.includes('AMM') || type.includes('LOCKER') || type.includes('POOL')) {
      addresses.add(address)
    }
  }
  for (const market of report.markets ?? []) {
    if (market.pubkey) addresses.add(market.pubkey)
  }
  return addresses
}

function mapHolders(report: RugcheckReport | null): { known: boolean; holders: HolderRow[] } {
  if (!report?.topHolders || report.topHolders.length === 0) {
    return { known: false, holders: [] }
  }
  const lp = lpAddresses(report)
  return {
    known: true,
    holders: report.topHolders.map((holder) => ({
      pct: Number(holder.pct ?? 0),
      insider: Boolean(holder.insider),
      isLp: Boolean((holder.owner && lp.has(holder.owner)) || (holder.address && lp.has(holder.address))),
      owner: holder.owner,
    })),
  }
}

function weightedLpLockedPct(report: RugcheckReport | null, summary: RugcheckSummary | null): number | null {
  if (typeof summary?.lpLockedPct === 'number') return summary.lpLockedPct
  const markets = report?.markets ?? []
  let lockedUsd = 0
  let totalUsd = 0
  for (const market of markets) {
    const usd = (market.lp?.quoteUSD ?? 0) + (market.lp?.baseUSD ?? 0)
    const pct = market.lp?.lpLockedPct
    if (usd > 0 && typeof pct === 'number') {
      lockedUsd += usd * (pct / 100)
      totalUsd += usd
    }
  }
  if (totalUsd <= 0) return null
  return (lockedUsd / totalUsd) * 100
}

function pickDexPair(mint: string, pairs: DexPair[]): DexPair | null {
  const solana = pairs.filter((pair) => pair.chainId === 'solana')
  const asBase = solana.filter((pair) => pair.baseToken?.address === mint)
  const pool = asBase.length > 0 ? asBase : solana.filter((pair) => pair.quoteToken?.address === mint)
  if (pool.length === 0) return solana[0] ?? pairs[0] ?? null
  return [...pool].sort((a, b) => (b.liquidity?.usd ?? 0) - (a.liquidity?.usd ?? 0))[0] ?? null
}

function mapRisks(report: RugcheckReport | null, summary: RugcheckSummary | null): RiskFlag[] {
  const source = report?.risks ?? summary?.risks ?? []
  return source.map((risk) => ({
    name: risk.name ?? 'Unknown risk',
    level: risk.level ?? 'warn',
    description: risk.description ?? '',
    value: risk.value,
  }))
}

function creatorBalancePct(report: RugcheckReport | null): number | null {
  if (!report?.token?.supply || report.creatorBalance === undefined) return null
  if (report.token.supply <= 0) return null
  return (report.creatorBalance / report.token.supply) * 100
}

export function buildLiveSnapshot(args: {
  mint: string
  report: RugcheckReport | null
  summary: RugcheckSummary | null
  pairs: DexPair[] | null
  notes: string[]
  fetchedAt: string
}): TokenSnapshot {
  const { mint, report, summary, pairs, notes, fetchedAt } = args
  const pair = pairs ? pickDexPair(mint, pairs) : null
  const tokenIsBase = pair?.baseToken?.address === mint
  const name =
    report?.tokenMeta?.name ||
    (tokenIsBase ? pair?.baseToken?.name : pair?.quoteToken?.name) ||
    'Unknown token'
  const symbol =
    report?.tokenMeta?.symbol ||
    (tokenIsBase ? pair?.baseToken?.symbol : pair?.quoteToken?.symbol) ||
    'UNKNOWN'
  const mintAuth = authorityValue(report, 'mintAuthority')
  const freezeAuth = authorityValue(report, 'freezeAuthority')
  const holders = mapHolders(report)
  const dexLiquidity = pair?.liquidity?.usd ?? null
  const rugLiquidity = report?.totalMarketLiquidity && report.totalMarketLiquidity > 0 ? report.totalMarketLiquidity : null
  const source = report && pairs ? 'live' : 'partial'

  return {
    mint,
    name,
    symbol,
    source,
    notes,
    mintAuthority: mintAuth.value,
    freezeAuthority: freezeAuth.value,
    authoritiesKnown: mintAuth.known && freezeAuth.known,
    topHolders: holders.holders,
    holdersKnown: holders.known,
    graphInsidersDetected: report?.graphInsidersDetected ?? null,
    liquidityUsd: dexLiquidity ?? rugLiquidity,
    lpLockedPct: weightedLpLockedPct(report, summary),
    marketCapUsd: pair?.marketCap ?? pair?.fdv ?? null,
    pairCreatedAt: pair?.pairCreatedAt ?? null,
    volumeH24: pair?.volume?.h24 ?? null,
    buysH24: pair?.txns?.h24?.buys ?? null,
    sellsH24: pair?.txns?.h24?.sells ?? null,
    risks: mapRisks(report, summary),
    risksKnown: Boolean(report?.risks || summary?.risks),
    rugged: Boolean(report?.rugged),
    jupVerified: Boolean(report?.verification?.jup_verified),
    jupStrict: Boolean(report?.verification?.jup_strict),
    creator: report?.creator ?? null,
    creatorBalancePct: creatorBalancePct(report),
    mutableMetadata: report?.tokenMeta?.mutable ?? null,
    rugcheckScoreNormalised: report?.score_normalised ?? summary?.score_normalised ?? null,
    fetchedAt,
  }
}

export async function lookupToken(mint: string, options: LookupOptions = {}): Promise<LookupResult> {
  if (!isValidSolanaMint(mint)) {
    return {
      ok: false,
      error: 'That mint address is not valid base58.',
      notes: [],
    }
  }

  const now = options.now ?? Date.now()
  const demo = demoScorecardForMint(mint, now)
  if (demo) {
    return { ok: true, card: demo }
  }

  const fetchImpl = options.fetchImpl ?? fetch
  const timeoutMs = options.timeoutMs ?? LOOKUP_TIMEOUT_MS
  const notes: string[] = []

  const [reportUrl, summaryUrl, dexUrl] = buildPublicLookupUrls(mint)
  const [reportResult, summaryResult, dexResult] = await Promise.all([
    fetchJson<RugcheckReport>(reportUrl, fetchImpl, timeoutMs),
    fetchJson<RugcheckSummary>(summaryUrl, fetchImpl, timeoutMs),
    fetchJson<{ pairs?: DexPair[] | null }>(dexUrl, fetchImpl, timeoutMs),
  ])

  if (!reportResult.ok) {
    notes.push(`RugCheck report ${reportResult.error}. Scoring will use whatever public data is still available.`)
  }
  if (!summaryResult.ok) {
    notes.push(`RugCheck summary ${summaryResult.error}.`)
  }
  if (!dexResult.ok) {
    notes.push(`DexScreener ${dexResult.error}. Liquidity and trading checks may be incomplete.`)
  }

  const report = reportResult.ok ? reportResult.data : null
  const summary = summaryResult.ok ? summaryResult.data : null
  const pairs = dexResult.ok ? (dexResult.data.pairs ?? []) : null

  if (!report && !summary && (!pairs || pairs.length === 0)) {
    return {
      ok: false,
      error: 'Public scanners did not return data for this mint. Try again in a moment, or use a demo button.',
      notes,
    }
  }

  if (pairs && pairs.length === 0) {
    notes.push('DexScreener found no Solana pairs for this mint.')
  }

  const snapshot = buildLiveSnapshot({
    mint,
    report,
    summary,
    pairs,
    notes,
    fetchedAt: new Date(now).toISOString(),
  })

  return { ok: true, card: scoreSnapshot(snapshot, now) }
}
