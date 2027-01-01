import { pathForHold } from './pricePath'
import type {
  AuditResult,
  AuditWindow,
  ClosedTrade,
  LedgerEvent,
  StripOutResult,
  WinRateResult,
} from './types'

interface Lot {
  qty: number
  costUsd: number
  time: number
  slot: number
  bought: boolean
  marketCapUsd?: number
  liquidityUsd?: number
}

export function windowSeconds(window: AuditWindow): number | null {
  if (window === '7d') return 7 * 86400
  if (window === '30d') return 30 * 86400
  if (window === '90d') return 90 * 86400
  return null
}

export function filterTradesByWindow(trades: ClosedTrade[], window: AuditWindow, nowSec: number): ClosedTrade[] {
  const span = windowSeconds(window)
  if (span === null) return [...trades]
  const cutoff = nowSec - span
  return trades.filter((trade) => trade.sellTime >= cutoff)
}

export function reconstructClosedTrades(events: LedgerEvent[]): ClosedTrade[] {
  const byMint = new Map<string, LedgerEvent[]>()
  const sorted = [...events].sort((a, b) => a.blockTime - b.blockTime || a.slot - b.slot)
  for (const event of sorted) {
    const list = byMint.get(event.mint) ?? []
    list.push(event)
    byMint.set(event.mint, list)
  }

  const closed: ClosedTrade[] = []

  for (const [mint, mintEvents] of byMint) {
    const lots: Lot[] = []
    let tradeIndex = 0
    for (const event of mintEvents) {
      if (event.side === 'buy' || event.side === 'transfer_in') {
        lots.push({
          qty: event.tokenAmount,
          costUsd: event.side === 'buy' ? event.quoteUsd : 0,
          time: event.blockTime,
          slot: event.slot,
          bought: event.side === 'buy',
          marketCapUsd: event.marketCapUsd,
          liquidityUsd: event.liquidityUsd,
        })
        continue
      }
      if (event.side === 'transfer_out') {
        let remaining = event.tokenAmount
        while (remaining > 1e-12 && lots.length > 0) {
          const lot = lots[0]
          if (!lot) break
          const take = Math.min(lot.qty, remaining)
          const frac = lot.qty === 0 ? 0 : take / lot.qty
          lot.qty -= take
          lot.costUsd -= lot.costUsd * frac
          remaining -= take
          if (lot.qty <= 1e-12) lots.shift()
        }
        continue
      }
      if (event.side !== 'sell') continue

      let remaining = event.tokenAmount
      let costUsd = 0
      let boughtQty = 0
      let transferredQty = 0
      let unmatchedQty = 0
      let earliestTime = event.blockTime
      let earliestSlot = event.slot
      let marketCapUsd = event.marketCapUsd
      let liquidityUsd = event.liquidityUsd

      while (remaining > 1e-12 && lots.length > 0) {
        const lot = lots[0]
        if (!lot) break
        const take = Math.min(lot.qty, remaining)
        const frac = lot.qty === 0 ? 0 : take / lot.qty
        costUsd += lot.costUsd * frac
        if (lot.bought) boughtQty += take
        else transferredQty += take
        earliestTime = Math.min(earliestTime, lot.time)
        earliestSlot = Math.min(earliestSlot, lot.slot)
        marketCapUsd = marketCapUsd ?? lot.marketCapUsd
        liquidityUsd = liquidityUsd ?? lot.liquidityUsd
        lot.qty -= take
        lot.costUsd -= lot.costUsd * frac
        remaining -= take
        if (lot.qty <= 1e-12) lots.shift()
      }

      if (remaining > 1e-12) {
        unmatchedQty += remaining
        remaining = 0
      }

      const filled = boughtQty + transferredQty + unmatchedQty
      if (filled <= 1e-12) continue
      const proceedsUsd = event.quoteUsd * (filled / event.tokenAmount)
      const basisKnown = unmatchedQty <= 1e-12
      const pnlUsd = basisKnown ? proceedsUsd - costUsd : 0
      const returnPct = !basisKnown ? 0 : costUsd > 0 ? pnlUsd / costUsd : proceedsUsd > 0 ? 1 : 0
      const holdSeconds = Math.max(0, event.blockTime - earliestTime)
      const holdBlocks = Math.max(0, event.slot - earliestSlot)
      const entry = filled > 0 && costUsd > 0 ? costUsd / filled : event.priceUsd
      const exit = filled > 0 ? proceedsUsd / filled : event.priceUsd
      tradeIndex += 1
      closed.push({
        id: `${mint}-${tradeIndex}-${event.id}`,
        mint,
        symbol: event.symbol,
        buyTime: earliestTime,
        sellTime: event.blockTime,
        buySlot: earliestSlot,
        sellSlot: event.slot,
        holdSeconds,
        holdBlocks,
        tokenAmount: filled,
        costUsd,
        proceedsUsd,
        pnlUsd,
        returnPct,
        bought: basisKnown && transferredQty <= 1e-12 && costUsd > 0,
        transferredIn: transferredQty > 1e-12,
        basisKnown,
        marketCapUsd,
        liquidityUsd,
        pricePath: pathForHold(Math.max(entry, 1e-12), Math.max(exit, 1e-12), holdSeconds, holdBlocks),
      })
    }
  }

  return closed.sort((a, b) => a.sellTime - b.sellTime || a.buyTime - b.buyTime)
}

export function knownBasisTrades(trades: ClosedTrade[]): ClosedTrade[] {
  return trades.filter((trade) => trade.basisKnown)
}

export function realizedPnl(trades: ClosedTrade[]): number {
  return knownBasisTrades(trades).reduce((sum, trade) => sum + trade.pnlUsd, 0)
}

export function winRate(trades: ClosedTrade[]): WinRateResult {
  const known = knownBasisTrades(trades)
  const wins = known.filter((trade) => trade.pnlUsd > 0).length
  const losses = known.filter((trade) => trade.pnlUsd < 0).length
  return {
    closedCount: known.length,
    wins,
    losses,
    winRate: known.length === 0 ? 0 : wins / known.length,
    realizedPnlUsd: realizedPnl(known),
  }
}

export function stripBestTrade(trades: ClosedTrade[]): StripOutResult {
  const totalPnlUsd = realizedPnl(trades)
  if (trades.length === 0) {
    return {
      totalPnlUsd: 0,
      bestTradePnlUsd: 0,
      bestTradeId: null,
      bestTradeSymbol: null,
      pnlWithoutBestUsd: 0,
      pctOfProfitFromBest: 0,
    }
  }
  let best = trades[0]!
  for (const trade of trades) {
    if (trade.pnlUsd > best.pnlUsd) best = trade
  }
  const grossProfit = trades.filter((trade) => trade.pnlUsd > 0).reduce((sum, trade) => sum + trade.pnlUsd, 0)
  const denom = totalPnlUsd > 0 ? totalPnlUsd : grossProfit
  const pctOfProfitFromBest = denom > 0 && best.pnlUsd > 0 ? best.pnlUsd / denom : 0
  return {
    totalPnlUsd,
    bestTradePnlUsd: best.pnlUsd,
    bestTradeId: best.id,
    bestTradeSymbol: best.symbol,
    pnlWithoutBestUsd: totalPnlUsd - best.pnlUsd,
    pctOfProfitFromBest,
  }
}

export function adjustedPnlExcludingUnbought(trades: ClosedTrade[]): number {
  return trades.filter((trade) => trade.basisKnown && !trade.transferredIn).reduce((sum, trade) => sum + trade.pnlUsd, 0)
}

export function buildAudit(trades: ClosedTrade[], window: AuditWindow, nowSec: number, flags: AuditResult['flags']): AuditResult {
  const windowed = filterTradesByWindow(trades, window, nowSec)
  return {
    window,
    trades: windowed,
    winRate: winRate(windowed),
    stripOut: stripBestTrade(windowed),
    flags,
    adjustedPnlUsd: adjustedPnlExcludingUnbought(windowed),
    headlinePnlUsd: realizedPnl(windowed),
  }
}
