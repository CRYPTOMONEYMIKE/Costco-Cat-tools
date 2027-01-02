import { median } from './format'
import { interpolatePrice, SLOT_SECONDS } from './pricePath'
import type { ClosedTrade, CopyDelayId, CopySimResult } from './types'

export const COPY_DELAYS: { id: CopyDelayId; label: string; seconds: number }[] = [
  { id: '1b', label: '1 block', seconds: SLOT_SECONDS },
  { id: '2b', label: '2 blocks', seconds: SLOT_SECONDS * 2 },
  { id: '5s', label: '5 seconds', seconds: 5 },
  { id: '15s', label: '15 seconds', seconds: 15 },
]

export function delaySecondsFor(id: CopyDelayId): number {
  return COPY_DELAYS.find((item) => item.id === id)?.seconds ?? SLOT_SECONDS
}

export function applyRoundTripFees(rawReturn: number, feeSlippagePct: number): number {
  const fee = Math.max(0, feeSlippagePct) / 100
  const entryMult = 1 + fee
  const exitMult = 1 - fee
  return (1 + rawReturn) * (exitMult / entryMult) - 1
}

export function simulateCopyTrade(
  trade: ClosedTrade,
  delaySeconds: number,
  buySizeUsd: number,
  feeSlippagePct: number,
): { leaderReturnPct: number; copierReturnPct: number; leaderPnlUsd: number; copierPnlUsd: number } {
  const path = trade.pricePath
  const entry = interpolatePrice(path, 0)
  const exit = interpolatePrice(path, trade.holdSeconds)
  const leaderRaw = entry > 0 ? exit / entry - 1 : trade.returnPct
  const copierEntry = interpolatePrice(path, delaySeconds)
  const copierExit = interpolatePrice(path, trade.holdSeconds + delaySeconds)
  const copierRaw = copierEntry > 0 ? copierExit / copierEntry - 1 : 0
  const leaderReturnPct = applyRoundTripFees(leaderRaw, feeSlippagePct)
  const copierReturnPct = applyRoundTripFees(copierRaw, feeSlippagePct)
  return {
    leaderReturnPct,
    copierReturnPct,
    leaderPnlUsd: buySizeUsd * leaderReturnPct,
    copierPnlUsd: buySizeUsd * copierReturnPct,
  }
}

export function simulateCopyReplay(
  trades: ClosedTrade[],
  delaySeconds: number,
  buySizeUsd: number,
  feeSlippagePct: number,
): CopySimResult {
  const ordered = [...trades].sort((a, b) => a.sellTime - b.sellTime)
  const leaderCurve = [0]
  const copierCurve = [0]
  const rows = ordered.map((trade) => {
    const sim = simulateCopyTrade(trade, delaySeconds, buySizeUsd, feeSlippagePct)
    leaderCurve.push((leaderCurve[leaderCurve.length - 1] ?? 0) + sim.leaderPnlUsd)
    copierCurve.push((copierCurve[copierCurve.length - 1] ?? 0) + sim.copierPnlUsd)
    return {
      tradeId: trade.id,
      symbol: trade.symbol,
      ...sim,
    }
  })

  return {
    delaySeconds,
    buySizeUsd,
    feeSlippagePct,
    leaderCurve,
    copierCurve,
    leaderPnlUsd: leaderCurve[leaderCurve.length - 1] ?? 0,
    copierPnlUsd: copierCurve[copierCurve.length - 1] ?? 0,
    medianCopierReturnPct: median(rows.map((row) => row.copierReturnPct)),
    medianLeaderReturnPct: median(rows.map((row) => row.leaderReturnPct)),
    trades: rows,
  }
}
