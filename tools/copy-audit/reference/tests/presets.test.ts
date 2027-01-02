import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { simulateCopyReplay } from '../src/lib/copyReplay'
import { collectTrapFlags, detectSoldWithoutBuy } from '../src/lib/detectors'
import { stripBestTrade, winRate } from '../src/lib/pnl'
import { loadPreset, lotterySmallPnlSum, PRESETS } from '../src/lib/presets'

const NOW = 1_800_000_000

function walk(dir: string, files: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) walk(path, files)
    else files.push(path)
  }
  return files
}

describe('preset integrity', () => {
  it('ships four educational presets with the required stories', () => {
    expect(PRESETS).toHaveLength(4)
    expect(PRESETS.map((preset) => preset.id)).toEqual(['exit-trap', 'lottery', 'transfer-dump', 'swing'])
  })

  it('exit-liquidity trap wins about 97% of the time and hurts 2-block copiers', () => {
    const preset = loadPreset('exit-trap', NOW)
    const stats = winRate(preset.trades)
    expect(stats.closedCount).toBe(33)
    expect(stats.winRate).toBeCloseTo(32 / 33, 5)
    expect(Math.round(stats.winRate * 100)).toBe(97)
    expect(preset.trades.every((trade) => trade.holdBlocks <= 2)).toBe(true)
    const sim = simulateCopyReplay(preset.trades, 0.8, 200, 1.5)
    expect(sim.medianCopierReturnPct).toBeLessThan(-0.09)
    expect(sim.medianCopierReturnPct).toBeGreaterThan(-0.15)
    const late = simulateCopyReplay(preset.trades, 15, 200, 1.5)
    expect(late.medianCopierReturnPct).toBeLessThan(0)
    expect(sim.medianLeaderReturnPct).toBeGreaterThan(0)
  })

  it('lottery ticket looks like +$180K until the best trade is stripped', () => {
    expect(lotterySmallPnlSum()).toBe(-14_000)
    const preset = loadPreset('lottery', NOW)
    const strip = stripBestTrade(preset.trades)
    expect(strip.totalPnlUsd).toBe(180_000)
    expect(strip.pnlWithoutBestUsd).toBe(-14_000)
    expect(strip.bestTradePnlUsd).toBe(194_000)
  })

  it('transfer dumper sells tokens it never bought', () => {
    const preset = loadPreset('transfer-dump', NOW)
    const unbought = detectSoldWithoutBuy(preset.trades)
    expect(unbought.length).toBeGreaterThanOrEqual(8)
    expect(collectTrapFlags(preset.trades).some((flag) => flag.id === 'sold_without_buy')).toBe(true)
    expect(preset.trades.some((trade) => trade.bought)).toBe(true)
  })

  it('steady swing trader stays copyable after a short delay', () => {
    const preset = loadPreset('swing', NOW)
    expect(preset.trades.every((trade) => trade.holdSeconds >= 8 * 3600)).toBe(true)
    const sim = simulateCopyReplay(preset.trades, 15, 200, 1.5)
    expect(sim.medianCopierReturnPct).toBeGreaterThan(0)
    expect(sim.copierPnlUsd).toBeGreaterThan(0)
    expect(winRate(preset.trades).realizedPnlUsd).toBeGreaterThan(0)
  })
})

describe('copy rules', () => {
  it('never uses banned example language in UI, presets, or tests', () => {
    const roots = ['src', 'tests', 'index.html']
    const files = roots.flatMap((root) => {
      const path = join(process.cwd(), root)
      return statSync(path).isDirectory() ? walk(path) : [path]
    })
    const banned = ['$' + 'CCAT', 'dox' + 'xed', 'dox' + 'ed', 'zero ' + 'minimum']
    for (const file of files) {
      if (!/\.(ts|tsx|css|html|svg)$/.test(file)) continue
      const text = readFileSync(file, 'utf8').toLowerCase()
      for (const phrase of banned) {
        expect(text.includes(phrase.toLowerCase()), `${file} contains banned phrase`).toBe(false)
      }
    }
  })
})
