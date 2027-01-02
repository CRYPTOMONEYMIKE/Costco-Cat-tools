import { USDC_MINT } from './base58'
import { clamp, formatAge, formatPct, formatUsd } from './format'
import type { CheckResult, Grade, Scorecard, TokenSnapshot } from './types'

const VERIFIED_MAJOR_MINTS = new Set([
  USDC_MINT,
  'Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB',
  'So11111111111111111111111111111111111111112',
])

export function gradeFromScore(score: number): Grade {
  if (score >= 90) return 'A'
  if (score >= 75) return 'B'
  if (score >= 60) return 'C'
  if (score >= 40) return 'D'
  return 'F'
}

export function isVerifiedMajor(snapshot: TokenSnapshot): boolean {
  if (VERIFIED_MAJOR_MINTS.has(snapshot.mint)) return true
  const deepLiquidity = (snapshot.liquidityUsd ?? 0) >= 1_000_000
  const lowRugcheckRisk =
    snapshot.rugcheckScoreNormalised === null || snapshot.rugcheckScoreNormalised <= 15
  return snapshot.jupStrict && deepLiquidity && lowRugcheckRisk
}

function statusFromScore(score: number): CheckResult['status'] {
  if (score >= 16) return 'pass'
  if (score >= 9) return 'warn'
  return 'fail'
}

function top10ExcludingLp(snapshot: TokenSnapshot): number | null {
  if (!snapshot.holdersKnown || snapshot.topHolders.length === 0) return null
  const holders = snapshot.topHolders.filter((holder) => !holder.isLp)
  const top = holders.slice(0, 10)
  return top.reduce((sum, holder) => sum + holder.pct, 0)
}

function scoreAuthority(snapshot: TokenSnapshot): CheckResult {
  const technical = [
    `Mint authority: ${snapshot.authoritiesKnown ? snapshot.mintAuthority ?? 'renounced' : 'unknown'}`,
    `Freeze authority: ${snapshot.authoritiesKnown ? snapshot.freezeAuthority ?? 'renounced' : 'unknown'}`,
  ]

  if (!snapshot.authoritiesKnown) {
    return {
      id: 'authority',
      title: 'Mint & Freeze Authority',
      score: 10,
      max: 20,
      status: 'unknown',
      plain: 'We could not confirm who can print more tokens or freeze wallets. Treat that as a missing puzzle piece.',
      technical,
    }
  }

  const mintOn = Boolean(snapshot.mintAuthority)
  const freezeOn = Boolean(snapshot.freezeAuthority)
  const verifiedMajor = isVerifiedMajor(snapshot)

  if (!mintOn && !freezeOn) {
    return {
      id: 'authority',
      title: 'Mint & Freeze Authority',
      score: 20,
      max: 20,
      status: 'pass',
      plain: 'Nobody can print extra tokens, and nobody can freeze wallets. That is the safer setup.',
      technical,
    }
  }

  if (verifiedMajor) {
    return {
      id: 'authority',
      title: 'Mint & Freeze Authority',
      score: 16,
      max: 20,
      status: 'warn',
      plain:
        'The official issuer can still mint or freeze this token. For a verified dollar-style token that is normal, not a hidden meme-coin trap.',
      technical: [...technical, 'Verified major token: issuer controls are expected.'],
    }
  }

  if (mintOn && freezeOn) {
    return {
      id: 'authority',
      title: 'Mint & Freeze Authority',
      score: 2,
      max: 20,
      status: 'fail',
      plain:
        'Someone can still print more tokens and freeze wallets. That is like leaving the cash register and the lock keys with one person.',
      technical,
    }
  }

  return {
    id: 'authority',
    title: 'Mint & Freeze Authority',
    score: 8,
    max: 20,
    status: 'warn',
    plain: mintOn
      ? 'Mint authority is still on, so someone can print more tokens and shrink everyone else’s share.'
      : 'Freeze authority is still on, so someone can lock wallets and stop people from selling.',
    technical,
  }
}

function scoreHolders(snapshot: TokenSnapshot): CheckResult {
  const top10 = top10ExcludingLp(snapshot)
  const insiderCount = snapshot.topHolders.filter((holder) => holder.insider && !holder.isLp).length
  const technical = [
    `Top 10 holders excluding LP: ${formatPct(top10)}`,
    `Insider flags in top holders: ${insiderCount}`,
    `RugCheck insider accounts: ${snapshot.graphInsidersDetected ?? 'unknown'}`,
  ]

  if (top10 === null) {
    const verifiedMajor = isVerifiedMajor(snapshot)
    return {
      id: 'holders',
      title: 'Top Holders & Insiders',
      score: verifiedMajor ? 16 : 10,
      max: 20,
      status: verifiedMajor ? 'pass' : 'unknown',
      plain: verifiedMajor
        ? 'A full holder list was not available, but this is a widely verified token with deep public markets.'
        : 'Holder data was missing, so we cannot tell if a few wallets own most of the supply.',
      technical,
    }
  }

  let score = 20
  if (top10 >= 80) score = 2
  else if (top10 >= 60) score = 6
  else if (top10 >= 40) score = 10
  else if (top10 >= 25) score = 14
  else if (top10 >= 15) score = 17

  if (insiderCount > 0) score -= 4
  if ((snapshot.graphInsidersDetected ?? 0) >= 50) score -= 3
  else if ((snapshot.graphInsidersDetected ?? 0) >= 10) score -= 1
  score = clamp(score, 0, 20)

  let plain = `The top 10 wallets, not counting the trading pool, hold about ${formatPct(top10)} of the tokens.`
  if (top10 >= 60) {
    plain += ' That is a lot of power in a few hands. They could dump and crash the price.'
  } else if (top10 >= 30) {
    plain += ' A few wallets still own a big slice, so watch for sudden sells.'
  } else {
    plain += ' Ownership looks more spread out, which is healthier.'
  }
  if (insiderCount > 0) {
    plain += ' RugCheck also marked some top wallets as insiders.'
  }

  return {
    id: 'holders',
    title: 'Top Holders & Insiders',
    score,
    max: 20,
    status: statusFromScore(score),
    plain,
    technical,
  }
}

function scoreLiquidity(snapshot: TokenSnapshot): CheckResult {
  const verifiedMajor = isVerifiedMajor(snapshot)
  const liq = snapshot.liquidityUsd
  const locked = snapshot.lpLockedPct
  const mcap = snapshot.marketCapUsd
  const ratio = liq && mcap && liq > 0 ? mcap / liq : null
  const technical = [
    `USD liquidity: ${formatUsd(liq)}`,
    `LP locked or burned: ${formatPct(locked)}`,
    `Market cap to LP ratio: ${ratio === null ? 'unknown' : ratio.toFixed(1)}x`,
  ]

  if (verifiedMajor && (liq ?? 0) >= 200_000) {
    return {
      id: 'liquidity',
      title: 'Liquidity & LP Lock',
      score: 20,
      max: 20,
      status: 'pass',
      plain: `There is deep public liquidity (${formatUsd(liq)}). For a verified major token, that matters more than a single locked meme-coin pool.`,
      technical,
    }
  }

  if (liq === null) {
    return {
      id: 'liquidity',
      title: 'Liquidity & LP Lock',
      score: 8,
      max: 20,
      status: 'unknown',
      plain: 'We could not read pool liquidity. Without that, it is hard to know if you could sell without crashing the price.',
      technical,
    }
  }

  let score = 2
  if (liq >= 200_000) score = 18
  else if (liq >= 50_000) score = 14
  else if (liq >= 20_000) score = 10
  else if (liq >= 5_000) score = 6

  if (locked !== null) {
    if (locked >= 90) score += 2
    else if (locked >= 50) score += 1
    else if (locked < 20) score -= 6
  }

  if (ratio !== null) {
    if (ratio > 100) score -= 4
    else if (ratio > 50) score -= 2
  }

  score = clamp(score, 0, 20)

  let plain = `The main pool has about ${formatUsd(liq)} of liquidity.`
  if (liq < 10_000) {
    plain += ' That is thin. A small sell can move the price a lot, and a rug is easier.'
  } else if (liq < 50_000) {
    plain += ' That is modest. Bigger trades can still slip.'
  } else {
    plain += ' That is enough for more normal trading.'
  }
  if (locked === null) {
    plain += ' LP lock data was missing.'
  } else if (locked >= 90) {
    plain += ` About ${formatPct(locked)} of the LP looks locked or burned.`
  } else if (locked < 20) {
    plain += ' Most LP tokens look unlocked, so the pool could be pulled.'
  } else {
    plain += ` About ${formatPct(locked)} of the LP looks locked.`
  }

  return {
    id: 'liquidity',
    title: 'Liquidity & LP Lock',
    score,
    max: 20,
    status: statusFromScore(score),
    plain,
    technical,
  }
}

function scoreAge(snapshot: TokenSnapshot, now = Date.now()): CheckResult {
  const ageLabel = formatAge(snapshot.pairCreatedAt, now)
  const buys = snapshot.buysH24
  const sells = snapshot.sellsH24
  const volume = snapshot.volumeH24
  const technical = [
    `Pair age: ${ageLabel}`,
    `24h volume: ${formatUsd(volume)}`,
    `24h buys / sells: ${buys ?? 'unknown'} / ${sells ?? 'unknown'}`,
  ]

  if (snapshot.pairCreatedAt === null && volume === null) {
    return {
      id: 'age',
      title: 'Token Age & Trading',
      score: 8,
      max: 20,
      status: 'unknown',
      plain: 'Age and trading data were missing, so we cannot tell if this market is brand new or under heavy sell pressure.',
      technical,
    }
  }

  let score = 10
  if (snapshot.pairCreatedAt !== null) {
    const hours = (now - snapshot.pairCreatedAt) / 3_600_000
    if (hours >= 24 * 30) score = 18
    else if (hours >= 24 * 7) score = 16
    else if (hours >= 24) score = 12
    else if (hours >= 1) score = 8
    else score = 4
  }

  if (buys !== null && sells !== null) {
    if (sells > buys * 2 && sells >= 20) score -= 6
    else if (sells > buys * 1.3 && sells >= 10) score -= 3
    else score += 2
  }

  if (volume !== null && volume <= 0) score -= 4
  score = clamp(score, 0, 20)

  let plain = snapshot.pairCreatedAt
    ? `This trading pair is about ${ageLabel} old.`
    : 'Pair age was unknown.'
  if (snapshot.pairCreatedAt && now - snapshot.pairCreatedAt < 3_600_000) {
    plain += ' Brand-new coins can vanish in minutes.'
  } else if (snapshot.pairCreatedAt && now - snapshot.pairCreatedAt > 30 * 24 * 3_600_000) {
    plain += ' It has been trading for a while, which is a better sign than a same-hour launch.'
  }
  if (buys !== null && sells !== null) {
    plain += ` In the last day there were ${buys} buys and ${sells} sells.`
    if (sells > buys * 1.3) plain += ' More people are selling than buying.'
  }
  if (volume !== null) plain += ` 24h volume is ${formatUsd(volume)}.`

  return {
    id: 'age',
    title: 'Token Age & Trading',
    score,
    max: 20,
    status: statusFromScore(score),
    plain,
    technical,
  }
}

function translateRisk(name: string, description: string): string {
  const key = `${name} ${description}`.toLowerCase()
  if (key.includes('mint')) return 'Someone may still be able to print more tokens.'
  if (key.includes('freeze')) return 'Someone may still be able to freeze wallets.'
  if (key.includes('liquidity') || key.includes('lp')) return 'The trading pool looks thin or easy to pull.'
  if (key.includes('holder') || key.includes('concentrat')) return 'A few wallets may own too much of the supply.'
  if (key.includes('mutable') || key.includes('metadata')) return 'The token name or picture can still be changed.'
  if (key.includes('copycat') || key.includes('impersonat')) return 'This token may be copying a more famous name.'
  if (key.includes('creator')) return 'The creator history has a warning sign.'
  if (key.includes('insider') || key.includes('bundle')) return 'Linked wallets may have bought together at launch.'
  if (key.includes('fee') || key.includes('tax')) return 'Trades may take an extra fee.'
  return description || name
}

function scoreFlags(snapshot: TokenSnapshot): CheckResult {
  const dangers = snapshot.risks.filter((risk) => risk.level.toLowerCase() === 'danger')
  const warns = snapshot.risks.filter((risk) => risk.level.toLowerCase() !== 'danger')
  const technical = [
    `RugCheck normalised risk: ${snapshot.rugcheckScoreNormalised ?? 'unknown'} (higher = riskier)`,
    `Danger flags: ${dangers.length}`,
    `Warn flags: ${warns.length}`,
    `Creator: ${snapshot.creator ?? 'unknown'}`,
    `Creator still holds: ${formatPct(snapshot.creatorBalancePct)}`,
    ...snapshot.risks.map((risk) => `${risk.level}: ${risk.name}${risk.value ? ` (${risk.value})` : ''}`),
  ]

  if (snapshot.rugged) {
    return {
      id: 'flags',
      title: 'Creator & Risk Flags',
      score: 0,
      max: 20,
      status: 'fail',
      plain: 'This token is marked as rugged. Treat it as already broken.',
      technical,
    }
  }

  if (!snapshot.risksKnown && !isVerifiedMajor(snapshot)) {
    return {
      id: 'flags',
      title: 'Creator & Risk Flags',
      score: 10,
      max: 20,
      status: 'unknown',
      plain: 'Risk-flag data was missing. That does not mean the token is safe. It means this check could not finish.',
      technical,
    }
  }

  let score = 20
  score -= dangers.length * 8
  score -= warns.length * 3
  if ((snapshot.creatorBalancePct ?? 0) >= 10) score -= 4
  else if ((snapshot.creatorBalancePct ?? 0) >= 5) score -= 2
  if (snapshot.mutableMetadata && !warns.some((risk) => risk.name.toLowerCase().includes('mutable'))) {
    score -= 2
  }
  if (isVerifiedMajor(snapshot) && dangers.length === 0) score = Math.max(score, 18)
  score = clamp(score, 0, 20)

  let plain: string
  if (dangers.length === 0 && warns.length === 0) {
    plain = isVerifiedMajor(snapshot)
      ? 'No danger flags showed up, and this token is on a verified list.'
      : 'No danger or warning flags showed up in the public report.'
  } else {
    const translated = [...dangers, ...warns].slice(0, 3).map((risk) => translateRisk(risk.name, risk.description))
    plain = `Public scanners raised ${dangers.length} danger flag(s) and ${warns.length} warning(s). ${translated.join(' ')}`
  }
  if ((snapshot.creatorBalancePct ?? 0) >= 5) {
    plain += ` The creator still holds about ${formatPct(snapshot.creatorBalancePct)}.`
  }

  return {
    id: 'flags',
    title: 'Creator & Risk Flags',
    score,
    max: 20,
    status: statusFromScore(score),
    plain,
    technical,
  }
}

function takeawayFor(card: Omit<Scorecard, 'takeaway'>): string {
  if (card.source === 'demo' && card.grade === 'F') {
    return 'This fictional demo is a trap pattern: live mint/freeze keys, whale wallets, thin unlocked liquidity, and a brand-new pair.'
  }
  if (card.grade === 'A') {
    return 'The public checks look healthy. Still do your own research before you trust any token.'
  }
  if (card.grade === 'B') {
    return 'Most checks look okay, with a few caution signs. Read the warnings before you treat this as safe.'
  }
  if (card.grade === 'C') {
    return 'This is a mixed picture. Some safety switches look fine, but other checks need a closer look.'
  }
  if (card.grade === 'D') {
    return 'Several warning signs showed up. Slow down and read every check before you go further.'
  }
  return 'This scorecard found serious risk signs. Treat the token as unsafe until proven otherwise.'
}

export function scoreSnapshot(snapshot: TokenSnapshot, now = Date.now()): Scorecard {
  const checks = [
    scoreAuthority(snapshot),
    scoreHolders(snapshot),
    scoreLiquidity(snapshot),
    scoreAge(snapshot, now),
    scoreFlags(snapshot),
  ]
  const score = clamp(
    checks.reduce((sum, check) => sum + check.score, 0),
    0,
    100,
  )
  const partial: Omit<Scorecard, 'takeaway'> = {
    mint: snapshot.mint,
    name: snapshot.name,
    symbol: snapshot.symbol,
    score,
    grade: gradeFromScore(score),
    checks,
    source: snapshot.source,
    notes: snapshot.notes,
    fetchedAt: snapshot.fetchedAt,
    demoLabel: snapshot.demoLabel,
    snapshot,
  }
  return { ...partial, takeaway: takeawayFor(partial) }
}
