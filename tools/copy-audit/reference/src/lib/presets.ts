import { reconstructClosedTrades } from './pnl'
import { snipePricePath, swingPricePath } from './pricePath'
import type { ClosedTrade, LedgerEvent, WalletAudit } from './types'

export interface PresetInfo {
  id: string
  name: string
  blurb: string
  address: string
}

export const PRESETS: PresetInfo[] = [
  {
    id: 'exit-trap',
    name: 'The 97%-Win-Rate Exit-Liquidity Trap',
    blurb: 'Sells in block 1–2. Looks brilliant. Copiers lose about 12% median per trade.',
    address: 'Trap111111111111111111111111111111111111111',
  },
  {
    id: 'lottery',
    name: 'The One-Hit Lottery Ticket',
    blurb: 'Looks like +$180K PnL. Strip out 1 lucky trade and it is -$14K.',
    address: 'Lotto11111111111111111111111111111111111111',
  },
  {
    id: 'transfer-dump',
    name: 'The Fake PnL Transfer Dumper',
    blurb: 'Sells tokens it never bought. Inventory arrived by wallet transfer.',
    address: 'Dump111111111111111111111111111111111111111',
  },
  {
    id: 'swing',
    name: 'Steady Swing Trader',
    blurb: 'Longer holds, repeatable entries, and a copy delay that still leaves room.',
    address: 'Swing11111111111111111111111111111111111111',
  },
]

const SOL_PRICE = 148

function event(partial: Omit<LedgerEvent, 'priceUsd'> & { priceUsd?: number }): LedgerEvent {
  const priceUsd = partial.priceUsd ?? (partial.tokenAmount > 0 ? partial.quoteUsd / partial.tokenAmount : 0)
  return { ...partial, priceUsd }
}

function roundTrip(opts: {
  prefix: string
  mint: string
  symbol: string
  buyTime: number
  holdSeconds: number
  buySlot: number
  holdBlocks: number
  costUsd: number
  proceedsUsd: number
  marketCapUsd: number
  liquidityUsd: number
  bought?: boolean
}): LedgerEvent[] {
  const qty = 1000
  const bought = opts.bought ?? true
  return [
    event({
      id: `${opts.prefix}-in`,
      slot: opts.buySlot,
      blockTime: opts.buyTime,
      mint: opts.mint,
      symbol: opts.symbol,
      side: bought ? 'buy' : 'transfer_in',
      tokenAmount: qty,
      quoteUsd: bought ? opts.costUsd : 0,
      marketCapUsd: opts.marketCapUsd,
      liquidityUsd: opts.liquidityUsd,
    }),
    event({
      id: `${opts.prefix}-out`,
      slot: opts.buySlot + opts.holdBlocks,
      blockTime: opts.buyTime + opts.holdSeconds,
      mint: opts.mint,
      symbol: opts.symbol,
      side: 'sell',
      tokenAmount: qty,
      quoteUsd: opts.proceedsUsd,
      marketCapUsd: opts.marketCapUsd,
      liquidityUsd: opts.liquidityUsd,
    }),
  ]
}

function withCustomPath(trades: ClosedTrade[], kind: 'snipe' | 'swing'): ClosedTrade[] {
  return trades.map((trade) => {
    const entry = trade.costUsd > 0 ? trade.costUsd / trade.tokenAmount : trade.proceedsUsd / trade.tokenAmount
    const exit = trade.proceedsUsd / trade.tokenAmount
    return {
      ...trade,
      pricePath: kind === 'snipe' ? snipePricePath(entry, exit, trade.holdSeconds) : swingPricePath(entry, exit, trade.holdSeconds),
    }
  })
}

function trapEvents(nowSec: number): LedgerEvent[] {
  const events: LedgerEvent[] = []
  for (let i = 0; i < 33; i += 1) {
    const win = i !== 17
    const holdBlocks = i % 2 === 0 ? 1 : 2
    const holdSeconds = holdBlocks * 0.4
    const costUsd = 220
    const proceedsUsd = win ? 220 * (1.11 + (i % 5) * 0.01) : 220 * 0.93
    const ageDays = 18 - (i % 18)
    events.push(
      ...roundTrip({
        prefix: `trap-${i}`,
        mint: `TrapMint${String(i).padStart(2, '0')}111111111111111111111111111`,
        symbol: `SNP${i + 1}`,
        buyTime: nowSec - ageDays * 86400 - i * 90,
        holdSeconds,
        buySlot: 280_000_000 + i * 40,
        holdBlocks,
        costUsd,
        proceedsUsd,
        marketCapUsd: 180_000 + i * 4_000,
        liquidityUsd: 22_000 + i * 300,
      }),
    )
  }
  return events
}

function lotteryEvents(nowSec: number): LedgerEvent[] {
  const smallPnls = [
    -1800, -1600, 900, -1400, -1200, 700, -1500, -1100, -900, 600, -1300, -800, -1700, 500, -1000, -700, -1250, 450, -900,
  ]
  const events: LedgerEvent[] = []
  smallPnls.forEach((pnl, i) => {
    const costUsd = 4000
    events.push(
      ...roundTrip({
        prefix: `lotto-${i}`,
        mint: `LottoMint${String(i).padStart(2, '0')}11111111111111111111111111`,
        symbol: `TIX${i + 1}`,
        buyTime: nowSec - (70 - i * 3) * 86400,
        holdSeconds: 6 * 3600 + i * 400,
        buySlot: 270_000_000 + i * 8000,
        holdBlocks: 40_000 + i * 100,
        costUsd,
        proceedsUsd: costUsd + pnl,
        marketCapUsd: 4_500_000,
        liquidityUsd: 320_000,
      }),
    )
  })
  events.push(
    ...roundTrip({
      prefix: 'lotto-jackpot',
      mint: 'LottoMintJackpot1111111111111111111111111',
      symbol: 'JACKPOT',
      buyTime: nowSec - 12 * 86400,
      holdSeconds: 11 * 86400,
      buySlot: 275_000_000,
      holdBlocks: 2_200_000,
      costUsd: 6000,
      proceedsUsd: 200_000,
      marketCapUsd: 9_000_000,
      liquidityUsd: 20_000_000,
    }),
  )
  return events
}

function transferEvents(nowSec: number): LedgerEvent[] {
  const events: LedgerEvent[] = []
  for (let i = 0; i < 8; i += 1) {
    events.push(
      ...roundTrip({
        prefix: `dump-gift-${i}`,
        mint: `GiftMint${String(i).padStart(2, '0')}111111111111111111111111111`,
        symbol: `GIFT${i + 1}`,
        buyTime: nowSec - (40 - i * 3) * 86400,
        holdSeconds: 2 * 3600,
        buySlot: 260_000_000 + i * 5000,
        holdBlocks: 18_000,
        costUsd: 0,
        proceedsUsd: 18_000 + i * 1500,
        marketCapUsd: 900_000,
        liquidityUsd: 70_000,
        bought: false,
      }),
    )
  }
  const real = [
    { pnl: 820, symbol: 'REAL1' },
    { pnl: -410, symbol: 'REAL2' },
    { pnl: 260, symbol: 'REAL3' },
    { pnl: -190, symbol: 'REAL4' },
  ]
  real.forEach((row, i) => {
    events.push(
      ...roundTrip({
        prefix: `dump-real-${i}`,
        mint: `RealMint${String(i).padStart(2, '0')}111111111111111111111111111`,
        symbol: row.symbol,
        buyTime: nowSec - (10 - i) * 86400,
        holdSeconds: 9 * 3600,
        buySlot: 276_000_000 + i * 3000,
        holdBlocks: 70_000,
        costUsd: 2500,
        proceedsUsd: 2500 + row.pnl,
        marketCapUsd: 6_000_000,
        liquidityUsd: 410_000,
      }),
    )
  })
  return events
}

function swingEvents(nowSec: number): LedgerEvent[] {
  const rows = [
    { pnl: 420, holdH: 18, symbol: 'RVR1' },
    { pnl: -160, holdH: 30, symbol: 'RVR2' },
    { pnl: 310, holdH: 22, symbol: 'RVR3' },
    { pnl: 540, holdH: 40, symbol: 'RVR4' },
    { pnl: -210, holdH: 16, symbol: 'RVR5' },
    { pnl: 280, holdH: 28, symbol: 'RVR6' },
    { pnl: 190, holdH: 36, symbol: 'RVR7' },
    { pnl: -140, holdH: 20, symbol: 'RVR8' },
    { pnl: 360, holdH: 44, symbol: 'RVR9' },
    { pnl: 250, holdH: 26, symbol: 'RVR10' },
    { pnl: -180, holdH: 14, symbol: 'RVR11' },
    { pnl: 470, holdH: 52, symbol: 'RVR12' },
    { pnl: 150, holdH: 19, symbol: 'RVR13' },
    { pnl: -90, holdH: 24, symbol: 'RVR14' },
    { pnl: 330, holdH: 33, symbol: 'RVR15' },
    { pnl: 210, holdH: 29, symbol: 'RVR16' },
  ]
  const events: LedgerEvent[] = []
  rows.forEach((row, i) => {
    const costUsd = 1800
    events.push(
      ...roundTrip({
        prefix: `swing-${i}`,
        mint: `SwingMint${String(i).padStart(2, '0')}11111111111111111111111111`,
        symbol: row.symbol,
        buyTime: nowSec - (48 - i * 2.5) * 86400,
        holdSeconds: row.holdH * 3600,
        buySlot: 250_000_000 + i * 20_000,
        holdBlocks: Math.round((row.holdH * 3600) / 0.4),
        costUsd,
        proceedsUsd: costUsd + row.pnl,
        marketCapUsd: 12_000_000,
        liquidityUsd: 900_000,
      }),
    )
  })
  return events
}

export function loadPreset(id: string, nowSec = Math.floor(Date.now() / 1000)): WalletAudit {
  const info = PRESETS.find((preset) => preset.id === id) ?? PRESETS[0]!
  let events: LedgerEvent[]
  let pathKind: 'snipe' | 'swing' = 'swing'
  if (info.id === 'exit-trap') {
    events = trapEvents(nowSec)
    pathKind = 'snipe'
  } else if (info.id === 'lottery') {
    events = lotteryEvents(nowSec)
  } else if (info.id === 'transfer-dump') {
    events = transferEvents(nowSec)
  } else {
    events = swingEvents(nowSec)
  }

  const trades = withCustomPath(reconstructClosedTrades(events), pathKind)
  return {
    meta: {
      source: 'preset',
      label: info.name,
      address: info.address,
      partialHistory: false,
      windowNote: 'Educational reconstruction with a full built-in trade list. Not a live wallet.',
      txCount: events.length,
      eventCount: events.length,
      solPriceUsd: SOL_PRICE,
      scannedAt: nowSec * 1000,
    },
    events,
    trades,
  }
}

export function lotterySmallPnlSum(): number {
  return [-1800, -1600, 900, -1400, -1200, 700, -1500, -1100, -900, 600, -1300, -800, -1700, 500, -1000, -700, -1250, 450, -900].reduce(
    (sum, n) => sum + n,
    0,
  )
}
