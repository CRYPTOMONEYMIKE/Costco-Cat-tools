import type { ClosedTrade, TrapFlag } from './types'

export function detectSoldWithoutBuy(trades: ClosedTrade[]): ClosedTrade[] {
  return trades.filter((trade) => trade.basisKnown && (trade.transferredIn || !trade.bought))
}

export function detectUnmatchedSells(trades: ClosedTrade[]): ClosedTrade[] {
  return trades.filter((trade) => !trade.basisKnown)
}

export function detectUltraShortHolds(trades: ClosedTrade[]): ClosedTrade[] {
  return trades.filter((trade) => trade.bought && (trade.holdBlocks <= 2 || trade.holdSeconds <= 8))
}

export function detectMicrocapExits(trades: ClosedTrade[]): ClosedTrade[] {
  return trades.filter((trade) => {
    const microCap = (trade.marketCapUsd ?? Number.POSITIVE_INFINITY) < 1_000_000
    const thinBook = (trade.liquidityUsd ?? Number.POSITIVE_INFINITY) < 80_000
    const sizeVsLiq =
      trade.liquidityUsd && trade.liquidityUsd > 0 ? trade.proceedsUsd / trade.liquidityUsd >= 0.02 : false
    return trade.bought && (microCap || thinBook || sizeVsLiq)
  })
}

export function collectTrapFlags(trades: ClosedTrade[]): TrapFlag[] {
  const flags: TrapFlag[] = []
  const unbought = detectSoldWithoutBuy(trades)
  if (unbought.length > 0) {
    flags.push({
      id: 'sold_without_buy',
      title: 'Sold tokens it never bought',
      detail: `${unbought.length} exit${unbought.length === 1 ? '' : 's'} used inventory that arrived by transfer, so the headline profit can be fake.`,
      count: unbought.length,
      severity: 'high',
    })
  }
  const unmatched = detectUnmatchedSells(trades)
  if (unmatched.length > 0) {
    flags.push({
      id: 'unmatched_sell',
      title: 'No matching buy in this recent window',
      detail: `${unmatched.length} sell${unmatched.length === 1 ? '' : 's'} had no buy in the scanned history. The buy may be older than this partial window, so those exits are not counted as profit.`,
      count: unmatched.length,
      severity: 'medium',
    })
  }
  const snipes = detectUltraShortHolds(trades)
  if (snipes.length > 0) {
    flags.push({
      id: 'ultra_short_hold',
      title: 'First-block / ultra-short holds',
      detail: `${snipes.length} trade${snipes.length === 1 ? '' : 's'} closed in about 1–2 blocks. Copiers who arrive late often buy the exit.`,
      count: snipes.length,
      severity: 'high',
    })
  }
  const micros = detectMicrocapExits(trades)
  if (micros.length > 0) {
    flags.push({
      id: 'microcap_exit',
      title: 'High-slippage microcap exits',
      detail: `${micros.length} exit${micros.length === 1 ? '' : 's'} hit thin or tiny markets, where a copy order can move the price against you.`,
      count: micros.length,
      severity: 'medium',
    })
  }
  return flags
}
