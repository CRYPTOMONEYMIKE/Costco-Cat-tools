import { formatPct, formatUsdSigned, formatWinRate, utcStamp } from './format'
import type { AuditResult, CopySimResult, ScanMeta } from './types'

export function buildPlainSummary(
  meta: ScanMeta,
  audit: AuditResult,
  sim: CopySimResult,
  verdict: string,
): string {
  return [
    'Costco Cat Copy-Trader Wallet Audit',
    `Wallet: ${meta.label} (${meta.address})`,
    `Audited ${utcStamp(meta.scannedAt)}`,
    meta.windowNote,
    '',
    verdict,
    '',
    `Window: ${audit.window}`,
    `Realized PnL: ${formatUsdSigned(audit.headlinePnlUsd)}`,
    `Win rate: ${formatWinRate(audit.winRate.winRate)} (${audit.winRate.wins}/${audit.winRate.closedCount})`,
    `PnL without best trade: ${formatUsdSigned(audit.stripOut.pnlWithoutBestUsd)}`,
    `Best trade share: ${Math.round(audit.stripOut.pctOfProfitFromBest * 100)}%`,
    `Flags: ${audit.flags.map((flag) => flag.title).join('; ') || 'none'}`,
    `Copy delay: ${sim.delaySeconds}s · buy size ${formatUsdSigned(sim.buySizeUsd).replace('+', '')} · fees+slippage ${sim.feeSlippagePct}%`,
    `Leader replay PnL: ${formatUsdSigned(sim.leaderPnlUsd)}`,
    `Your simulated copy PnL: ${formatUsdSigned(sim.copierPnlUsd)}`,
    `Median copied trade: ${formatPct(sim.medianCopierReturnPct)}`,
    '',
    'NFA · Research aid only. Not affiliated with Costco Wholesale.',
  ].join('\n')
}

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    try {
      const area = document.createElement('textarea')
      area.value = text
      area.setAttribute('readonly', 'true')
      area.className = 'sr-only'
      document.body.appendChild(area)
      area.select()
      const ok = document.execCommand('copy')
      document.body.removeChild(area)
      return ok
    } catch {
      return false
    }
  }
}
