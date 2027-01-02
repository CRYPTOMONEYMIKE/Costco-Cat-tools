import { formatPct, formatUsd, formatUsdSigned, formatWinRate } from './format'
import type { AuditResult, CopySimResult, ScanMeta } from './types'

export function buildVerdict(audit: AuditResult, sim: CopySimResult, meta: ScanMeta): { headline: string; detail: string } {
  const pnl = formatUsdSigned(audit.headlinePnlUsd)
  const win = formatWinRate(audit.winRate.winRate)
  const bestShare = audit.stripOut.pctOfProfitFromBest
  const copierMedian = sim.medianCopierReturnPct
  const unbought = audit.flags.find((flag) => flag.id === 'sold_without_buy')
  const snipes = audit.flags.find((flag) => flag.id === 'ultra_short_hold')

  if (unbought && audit.headlinePnlUsd > 0 && audit.adjustedPnlUsd < audit.headlinePnlUsd * 0.45) {
    return {
      headline: `Looks like ${pnl}, but a lot of that came from selling tokens this wallet never bought.`,
      detail: `${unbought.count} exits used transferred-in coins. If you ignore those sales, realized PnL drops to ${formatUsdSigned(audit.adjustedPnlUsd)}. Copying a transfer-and-dump wallet does not copy a real entry.`,
    }
  }

  const unmatched = audit.trades.filter((trade) => !trade.basisKnown).length
  if (unmatched > audit.winRate.closedCount && unmatched > 0) {
    return {
      headline: `This recent window shows ${unmatched} sell${unmatched === 1 ? '' : 's'} whose matching buys are not in the scanned history.`,
      detail: `Public RPC only returns a recent slice. Those sells are not counted as profit, because the buy may simply be older than this window. Known-basis closed trades in this window: ${audit.winRate.closedCount}.`,
    }
  }

  if (bestShare >= 0.8 && audit.stripOut.pnlWithoutBestUsd < 0 && audit.headlinePnlUsd >= 1 && audit.winRate.closedCount >= 3) {
    return {
      headline: `Looks like ${pnl}, but ${Math.round(bestShare * 100)}% of the profit came from one trade. Without it, the wallet is ${formatUsdSigned(audit.stripOut.pnlWithoutBestUsd)}.`,
      detail: `Win rate is ${win} across ${audit.winRate.closedCount} closed trades in this window. One lucky ticket can make a wallet look like a genius. Strip that trade out before you copy.`,
    }
  }

  if (snipes && copierMedian < 0 && audit.winRate.winRate >= 0.9) {
    return {
      headline: `Looks like a ${win} win rate and ${pnl}, but copiers ${sim.delaySeconds < 1 ? 'a couple of blocks' : 'a few seconds'} late lost money.`,
      detail: `Median copied trade: ${formatPct(copierMedian)}. This wallet sells almost immediately. If you are even 1–2 blocks behind, you often become the exit liquidity.`,
    }
  }

  if (copierMedian >= 0 && audit.headlinePnlUsd > 0 && !unbought && bestShare < 0.55) {
    return {
      headline: `This one looks copyable. Leader ${pnl}, and a delayed copy still has a median trade of ${formatPct(copierMedian)}.`,
      detail: `Holds are longer, entries repeat, and stripping the best trade still leaves ${formatUsdSigned(audit.stripOut.pnlWithoutBestUsd)}. Fees and size still matter, but the pattern is not a one-block trap.`,
    }
  }

  if (audit.winRate.closedCount === 0 && unmatched > 0) {
    return {
      headline: `This recent window shows ${unmatched} sell${unmatched === 1 ? '' : 's'}, but the matching buys are not in the scanned history.`,
      detail: 'Public RPC only returns a recent slice. Those sells are not counted as profit, because the buy may simply be older than this window.',
    }
  }

  if (audit.winRate.closedCount === 0) {
    return {
      headline: 'No closed trades showed up in this recent window.',
      detail: meta.partialHistory
        ? 'This scan only covers recent public history. Try a wider window, another wallet, or an educational preset.'
        : 'There is nothing closed to replay yet.',
    }
  }

  return {
    headline: `Headline result: ${pnl} with a ${win} win rate. Check the strip-out and the copy delay before you trust it.`,
    detail: `Without the best trade, PnL is ${formatUsdSigned(audit.stripOut.pnlWithoutBestUsd)}. Median copied trade at the current delay: ${formatPct(copierMedian)}. ${meta.windowNote}`,
  }
}

export function windowLabel(window: AuditResult['window']): string {
  if (window === 'all') return 'All recent'
  return window
}

export function formatBestShare(audit: AuditResult): string {
  if (audit.stripOut.bestTradePnlUsd <= 0) return 'No winning trade to strip'
  return `${Math.round(audit.stripOut.pctOfProfitFromBest * 100)}% of profit from ${audit.stripOut.bestTradeSymbol ?? 'one trade'} (${formatUsd(audit.stripOut.bestTradePnlUsd)})`
}
