import { compactUsd, mult, pct, usd } from './format'
import type { TradePlan } from './types'

const WIDTH = 1200
const HEIGHT = 1600

export async function downloadTradePlanPng(plan: TradePlan): Promise<void> {
  const canvas = document.createElement('canvas')
  canvas.width = WIDTH
  canvas.height = HEIGHT
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Canvas is not available in this browser.')
  drawCard(ctx, plan)
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/png'))
  if (!blob) throw new Error('Could not render the trade-plan PNG.')
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  const symbol = (plan.inputs.tokenSymbol || 'plan').replace(/[^a-z0-9_-]/gi, '')
  link.href = url
  link.download = `costco-cat-exit-ladder-${symbol || 'plan'}.png`
  link.click()
  revokeObjectUrlLater(url)
}

export function revokeObjectUrlLater(url: string, delayMs = 1000): void {
  window.setTimeout(() => URL.revokeObjectURL(url), delayMs)
}

export function fitCanvasText(
  text: string,
  maxWidth: number,
  measure: (value: string) => number,
): string {
  if (maxWidth <= 0) return ''
  if (measure(text) <= maxWidth) return text
  const ellipsis = '…'
  if (measure(ellipsis) > maxWidth) return ''
  let low = 0
  let high = text.length
  while (low < high) {
    const mid = Math.ceil((low + high) / 2)
    const candidate = `${text.slice(0, mid)}${ellipsis}`
    if (measure(candidate) <= maxWidth) low = mid
    else high = mid - 1
  }
  return low === 0 ? ellipsis : `${text.slice(0, low)}${ellipsis}`
}

function drawFitted(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
): void {
  ctx.fillText(fitCanvasText(text, maxWidth, (value) => ctx.measureText(value).width), x, y)
}

function drawCard(ctx: CanvasRenderingContext2D, plan: TradePlan): void {
  ctx.fillStyle = '#0b0f14'
  ctx.fillRect(0, 0, WIDTH, HEIGHT)

  ctx.fillStyle = '#e31837'
  ctx.fillRect(0, 0, WIDTH, 18)
  ctx.fillStyle = '#1f6feb'
  ctx.fillRect(0, 18, WIDTH, 8)

  drawCat(ctx, 72, 78)

  ctx.fillStyle = '#f4efe6'
  ctx.font = '700 42px "Trebuchet MS", "Segoe UI", sans-serif'
  drawFitted(ctx, 'Costco Cat Trade Plan', 150, 78, 980)
  ctx.fillStyle = '#9fb0c3'
  ctx.font = '500 22px "Trebuchet MS", "Segoe UI", sans-serif'
  drawFitted(ctx, 'Position size  ·  Take-profit ladder  ·  Rug survival', 150, 112, 980)

  ctx.fillStyle = '#f0b429'
  ctx.font = '700 20px "Trebuchet MS", "Segoe UI", sans-serif'
  drawFitted(ctx, '100% READ-ONLY  ·  NO WALLET NEEDED', 150, 146, 980)

  roundRect(ctx, 48, 180, 1104, 150, 18, '#151c26')
  ctx.fillStyle = '#f4efe6'
  ctx.font = '700 28px "Trebuchet MS", "Segoe UI", sans-serif'
  wrapText(ctx, plan.headline, 76, 230, 1048, 36)

  const symbol = plan.inputs.tokenSymbol || 'TOKEN'
  const stats: Array<[string, string]> = [
    ['Token', symbol],
    ['Bankroll', usd(plan.inputs.bankrollUsd, 0)],
    ['Position', usd(plan.position.positionUsd)],
    ['Max loss', usd(plan.position.maxLossUsd)],
    ['Cash outlay', usd(plan.position.cashOutlayUsd)],
    ['Fee drag', `${usd(plan.fees.roundTripDragUsd)}  (${pct(plan.fees.roundTripDragPctOfPosition)})`],
    ['House money', plan.ladder.houseMoneyMultiplier ? mult(plan.ladder.houseMoneyMultiplier) : 'Not reached'],
    ['Moonbag', pct(plan.ladder.moonbagPct, 0)],
  ]

  stats.forEach((stat, index) => {
    const col = index % 4
    const row = Math.floor(index / 4)
    const x = 48 + col * 276
    const y = 356 + row * 118
    roundRect(ctx, x, y, 260, 102, 16, '#151c26')
    ctx.fillStyle = '#9fb0c3'
    ctx.font = '600 18px "Trebuchet MS", "Segoe UI", sans-serif'
    drawFitted(ctx, stat[0].toUpperCase(), x + 18, y + 34, 224)
    ctx.fillStyle = '#f4efe6'
    ctx.font = '700 28px "Trebuchet MS", "Segoe UI", sans-serif'
    drawFitted(ctx, stat[1], x + 18, y + 72, 224)
  })

  ctx.fillStyle = '#f4efe6'
  ctx.font = '700 28px "Trebuchet MS", "Segoe UI", sans-serif'
  ctx.fillText('Take-profit ladder', 48, 630)

  roundRect(ctx, 48, 652, 1104, 56, 12, '#1b2430')
  ctx.fillStyle = '#9fb0c3'
  ctx.font = '700 18px "Trebuchet MS", "Segoe UI", sans-serif'
  const headers = ['Rung', 'Target', 'Sell', 'Net proceeds', 'Cash back', 'Moonbag left']
  const cols = [68, 280, 430, 560, 780, 980]
  const colWidths = [200, 140, 120, 210, 190, 160]
  headers.forEach((header, i) => drawFitted(ctx, header, cols[i], 688, colWidths[i] ?? 140))

  const rungs = plan.ladder.rungs.slice(0, 6)
  rungs.forEach((rung, index) => {
    const y = 724 + index * 78
    roundRect(ctx, 48, y, 1104, 68, 12, rung.isHouseMoney ? '#24351f' : '#151c26')
    ctx.fillStyle = '#f4efe6'
    ctx.font = '700 22px "Trebuchet MS", "Segoe UI", sans-serif'
    drawFitted(ctx, rung.label, cols[0], y + 42, colWidths[0])
    drawFitted(ctx, mult(rung.multiplier), cols[1], y + 42, colWidths[1])
    drawFitted(ctx, pct(rung.sellPct, 0), cols[2], y + 42, colWidths[2])
    drawFitted(ctx, usd(rung.netProceedsUsd), cols[3], y + 42, colWidths[3])
    drawFitted(ctx, usd(rung.cumulativeNetUsd), cols[4], y + 42, colWidths[4])
    drawFitted(ctx, compactUsd(rung.moonbagMidValueUsd), cols[5], y + 42, colWidths[5])
  })

  const afterLadder = 724 + Math.max(rungs.length, 1) * 78 + 24
  roundRect(ctx, 48, afterLadder, 1104, 210, 18, '#151c26')
  ctx.fillStyle = '#f4efe6'
  ctx.font = '700 26px "Trebuchet MS", "Segoe UI", sans-serif'
  drawFitted(ctx, 'Rug survival at this size', 76, afterLadder + 46, 1048)
  ctx.font = '500 22px "Trebuchet MS", "Segoe UI", sans-serif'
  ctx.fillStyle = '#d5deea'
  const lines = [
    `One full rug costs ${usd(plan.survival.lossPerFullRugUsd)} and leaves ${usd(plan.survival.bankrollAfterOneRugUsd)}.`,
    `Full rugs before a 25% bankroll drop: ${formatCount(plan.survival.rugsBeforeDrop25)}`,
    `Full rugs before a 50% bankroll drop: ${formatCount(plan.survival.rugsBeforeDrop50)}`,
    `Full rugs before a 75% bankroll drop: ${formatCount(plan.survival.rugsBeforeDrop75)}`,
    'A 50% drop needs a 100% gain to break even. A 90% drop needs a 900% gain.',
  ]
  lines.forEach((line, i) => drawFitted(ctx, line, 76, afterLadder + 86 + i * 28, 1048))

  ctx.fillStyle = '#9fb0c3'
  ctx.font = '600 20px "Trebuchet MS", "Segoe UI", sans-serif'
  drawFitted(ctx, 'costcocat.com   ·   exit-ladder.apps.grok.bot', 48, 1548, 1104)
  drawFitted(ctx, 'Planning tool only. Not financial advice. Not affiliated with Costco Wholesale.', 48, 1576, 1104)
}

function formatCount(value: number): string {
  return Number.isFinite(value) ? String(value) : 'No limit at this size'
}

function drawCat(ctx: CanvasRenderingContext2D, x: number, y: number): void {
  ctx.fillStyle = '#e31837'
  ctx.beginPath()
  ctx.moveTo(x - 22, y - 8)
  ctx.lineTo(x - 10, y - 34)
  ctx.lineTo(x + 2, y - 10)
  ctx.fill()
  ctx.beginPath()
  ctx.moveTo(x + 22, y - 8)
  ctx.lineTo(x + 10, y - 34)
  ctx.lineTo(x - 2, y - 10)
  ctx.fill()
  ctx.fillStyle = '#f4efe6'
  ctx.beginPath()
  ctx.arc(x, y, 26, 0, Math.PI * 2)
  ctx.fill()
  ctx.fillStyle = '#0b0f14'
  ctx.beginPath()
  ctx.arc(x - 9, y - 2, 3.2, 0, Math.PI * 2)
  ctx.arc(x + 9, y - 2, 3.2, 0, Math.PI * 2)
  ctx.fill()
  ctx.fillStyle = '#e31837'
  ctx.beginPath()
  ctx.moveTo(x, y + 4)
  ctx.lineTo(x - 5, y + 11)
  ctx.lineTo(x + 5, y + 11)
  ctx.fill()
}

function roundRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
  fill: string,
): void {
  ctx.fillStyle = fill
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + w, y, x + w, y + h, r)
  ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r)
  ctx.arcTo(x, y, x + w, y, r)
  ctx.closePath()
  ctx.fill()
}

function wrapText(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
  lineHeight: number,
): void {
  const words = text.split(' ')
  let line = ''
  let cursor = y
  for (const word of words) {
    const next = line ? `${line} ${word}` : word
    if (ctx.measureText(next).width > maxWidth && line) {
      drawFitted(ctx, line, x, cursor, maxWidth)
      line = word
      cursor += lineHeight
    } else {
      line = next
    }
  }
  if (line) drawFitted(ctx, line, x, cursor, maxWidth)
}
