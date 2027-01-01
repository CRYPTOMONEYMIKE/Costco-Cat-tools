import { shortenMint } from './base58'
import { formatTimestamp } from './format'
import { PNG_DISCLAIMER } from './summary'
import type { Scorecard } from './types'

export type PngFormat = 'x' | 'telegram'

const SIZES: Record<PngFormat, { width: number; height: number }> = {
  x: { width: 1200, height: 675 },
  telegram: { width: 1080, height: 1350 },
}

function gradeColor(grade: Scorecard['grade']): string {
  if (grade === 'A') return '#3dd68c'
  if (grade === 'B') return '#8bd450'
  if (grade === 'C') return '#e8b84a'
  if (grade === 'D') return '#f08a3a'
  return '#ef5b5b'
}

function wrapText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
  const words = text.split(/\s+/)
  const lines: string[] = []
  let current = ''
  for (const word of words) {
    const next = current ? `${current} ${word}` : word
    if (ctx.measureText(next).width <= maxWidth) {
      current = next
    } else {
      if (current) lines.push(current)
      current = word
    }
  }
  if (current) lines.push(current)
  return lines
}

function roundRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
) {
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + w, y, x + w, y + h, r)
  ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r)
  ctx.arcTo(x, y, x + w, y, r)
  ctx.closePath()
}

export async function renderScorecardPng(card: Scorecard, format: PngFormat): Promise<Blob> {
  if (typeof document !== 'undefined' && document.fonts?.ready) {
    await document.fonts.ready
  }

  const { width, height } = SIZES[format]
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Canvas is not available in this browser.')

  ctx.fillStyle = '#071018'
  ctx.fillRect(0, 0, width, height)

  const pad = format === 'x' ? 48 : 56
  ctx.fillStyle = '#e8b84a'
  ctx.font = '600 22px "IBM Plex Sans", sans-serif'
  ctx.fillText('COSTCO CAT  ·  15-SECOND RUG-CHECK', pad, pad + 8)

  ctx.fillStyle = '#f4f7fb'
  ctx.font = `700 ${format === 'x' ? 48 : 54}px "IBM Plex Sans", sans-serif`
  ctx.fillText(`${card.name}  $${card.symbol}`, pad, pad + 72)

  ctx.fillStyle = '#9db0c7'
  ctx.font = '500 22px "IBM Plex Mono", monospace'
  ctx.fillText(`CA  ${shortenMint(card.mint, 6)}`, pad, pad + 108)

  const badgeX = format === 'x' ? width - 280 : pad
  const badgeY = format === 'x' ? 56 : 230
  roundRect(ctx, badgeX, badgeY, 220, 150, 20)
  ctx.fillStyle = '#102033'
  ctx.fill()
  ctx.fillStyle = gradeColor(card.grade)
  ctx.font = '700 84px "IBM Plex Sans", sans-serif'
  ctx.fillText(card.grade, badgeX + 28, badgeY + 92)
  ctx.fillStyle = '#f4f7fb'
  ctx.font = '600 28px "IBM Plex Sans", sans-serif'
  ctx.fillText(`${card.score}/100`, badgeX + 112, badgeY + 88)

  const checksTop = format === 'x' ? 250 : 420
  card.checks.forEach((check, index) => {
    const col = format === 'x' ? index : 0
    const x = format === 'x' ? pad + col * 220 : pad
    const y = format === 'x' ? checksTop : checksTop + index * 92
    const w = format === 'x' ? 208 : width - pad * 2
    const h = format === 'x' ? 150 : 80
    roundRect(ctx, x, y, w, h, 16)
    ctx.fillStyle = '#102033'
    ctx.fill()
    ctx.fillStyle = gradeColor(card.grade)
    ctx.font = '700 28px "IBM Plex Sans", sans-serif'
    ctx.fillText(`${check.score}/20`, x + 16, y + 38)
    ctx.fillStyle = '#f4f7fb'
    ctx.font = '600 18px "IBM Plex Sans", sans-serif'
    const titleLines = wrapText(ctx, check.title, w - 32)
    titleLines.slice(0, 2).forEach((line, lineIndex) => {
      ctx.fillText(line, x + 16, y + 68 + lineIndex * 22)
    })
  })

  const takeawayTop = format === 'x' ? 430 : 900
  ctx.fillStyle = '#d5deea'
  ctx.font = '500 24px "IBM Plex Sans", sans-serif'
  wrapText(ctx, card.takeaway, width - pad * 2)
    .slice(0, format === 'x' ? 3 : 4)
    .forEach((line, index) => {
      ctx.fillText(line, pad, takeawayTop + index * 32)
    })

  ctx.fillStyle = '#9db0c7'
  ctx.font = '500 18px "IBM Plex Sans", sans-serif'
  ctx.fillText(`Scanned ${formatTimestamp(card.fetchedAt)}`, pad, height - 78)
  ctx.fillText('costcocat.com', pad, height - 50)
  ctx.fillStyle = '#e8b84a'
  ctx.fillText(PNG_DISCLAIMER, pad, height - 22)

  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/png'))
  if (!blob) throw new Error('Could not create the PNG receipt.')
  return blob
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
