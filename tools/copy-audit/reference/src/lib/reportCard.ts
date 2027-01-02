import { formatPct, formatUsdSigned, formatWinRate, utcStamp } from './format'
import type { AuditResult, CopySimResult, ScanMeta } from './types'

function wrapText(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, maxWidth: number, lineHeight: number, maxLines: number): number {
  const words = text.split(/\s+/)
  let line = ''
  let used = 0
  let cursor = y
  for (const word of words) {
    const next = line ? `${line} ${word}` : word
    if (ctx.measureText(next).width > maxWidth && line) {
      ctx.fillText(line, x, cursor)
      used += 1
      cursor += lineHeight
      line = word
      if (used >= maxLines - 1) break
    } else {
      line = next
    }
  }
  if (line && used < maxLines) {
    ctx.fillText(line, x, cursor)
    cursor += lineHeight
  }
  return cursor
}

export function drawReportCard(
  canvas: HTMLCanvasElement,
  meta: ScanMeta,
  audit: AuditResult,
  sim: CopySimResult,
  verdict: string,
): void {
  canvas.width = 1200
  canvas.height = 675
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Canvas is unavailable')

  ctx.fillStyle = '#0d0f14'
  ctx.fillRect(0, 0, 1200, 675)
  ctx.fillStyle = '#e23b4a'
  ctx.fillRect(0, 0, 16, 675)
  ctx.fillStyle = '#e6b325'
  ctx.fillRect(16, 0, 8, 675)

  ctx.fillStyle = '#f3f0e8'
  ctx.font = '700 36px ui-sans-serif, system-ui, sans-serif'
  ctx.fillText('Costco Cat Copy-Trader Wallet Audit', 56, 64)
  ctx.fillStyle = '#a7adbb'
  ctx.font = '500 20px ui-sans-serif, system-ui, sans-serif'
  ctx.fillText('Would YOU have made money copying this wallet?', 56, 96)

  ctx.fillStyle = '#1a1d27'
  roundRect(ctx, 56, 120, 1088, 120, 16)
  ctx.fill()
  ctx.fillStyle = '#f3f0e8'
  ctx.font = '600 24px ui-sans-serif, system-ui, sans-serif'
  wrapText(ctx, verdict, 80, 164, 1040, 32, 3)

  const cards = [
    ['Realized PnL', formatUsdSigned(audit.headlinePnlUsd)],
    ['Win rate', formatWinRate(audit.winRate.winRate)],
    ['Without best trade', formatUsdSigned(audit.stripOut.pnlWithoutBestUsd)],
    ['Leader replay', formatUsdSigned(sim.leaderPnlUsd)],
    ['Your copy PnL', formatUsdSigned(sim.copierPnlUsd)],
    ['Median copy trade', formatPct(sim.medianCopierReturnPct)],
  ]
  cards.forEach((card, i) => {
    const col = i % 3
    const row = Math.floor(i / 3)
    const x = 56 + col * 364
    const y = 268 + row * 130
    ctx.fillStyle = '#171a22'
    roundRect(ctx, x, y, 344, 114, 14)
    ctx.fill()
    ctx.fillStyle = '#a7adbb'
    ctx.font = '600 16px ui-sans-serif, system-ui, sans-serif'
    ctx.fillText(card[0] ?? '', x + 20, y + 36)
    ctx.fillStyle = '#f3f0e8'
    ctx.font = '700 32px ui-sans-serif, system-ui, sans-serif'
    ctx.fillText(card[1] ?? '', x + 20, y + 80)
  })

  ctx.fillStyle = '#a7adbb'
  ctx.font = '500 16px ui-sans-serif, system-ui, sans-serif'
  ctx.fillText(`${meta.label} · ${meta.address}`, 56, 548)
  ctx.fillText(`Audited ${utcStamp(Date.now())}`, 56, 574)
  ctx.fillText(meta.partialHistory ? 'Recent window / partial history' : 'Educational preset · full built-in list', 56, 600)
  ctx.fillStyle = '#e6b325'
  ctx.fillText('NFA · Research aid only. Not affiliated with Costco Wholesale.', 56, 640)
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number): void {
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + w, y, x + w, y + h, r)
  ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r)
  ctx.arcTo(x, y, x + w, y, r)
  ctx.closePath()
}

export async function exportReportPng(
  meta: ScanMeta,
  audit: AuditResult,
  sim: CopySimResult,
  verdict: string,
): Promise<void> {
  const canvas = document.createElement('canvas')
  drawReportCard(canvas, meta, audit, sim, verdict)
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/png'))
  if (!blob) throw new Error('Could not build the PNG report card.')
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `copy-audit-${meta.address.slice(0, 6)}.png`
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  window.setTimeout(() => URL.revokeObjectURL(url), 5000)
}
