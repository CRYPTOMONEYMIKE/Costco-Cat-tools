import { shortenMint } from './base58'
import { formatTimestamp } from './format'
import type { Scorecard } from './types'

export const DISCLAIMER = 'NFA · Research aid only'
export const PNG_DISCLAIMER = DISCLAIMER

export function buildShareSummary(card: Scorecard): string {
  const checks = card.checks
    .map((check) => `• ${check.title}: ${check.score}/20 — ${check.plain}`)
    .join('\n')

  return [
    'Costco Cat Rug-Check',
    `${card.name} ($${card.symbol})`,
    `CA: ${shortenMint(card.mint, 4)}`,
    `Grade ${card.grade} · ${card.score}/100`,
    card.demoLabel ? `Mode: ${card.demoLabel}` : `Mode: ${card.source} public scan`,
    '',
    checks,
    '',
    card.takeaway,
    `Scanned: ${formatTimestamp(card.fetchedAt)}`,
    DISCLAIMER,
    'costcocat.com',
  ].join('\n')
}
