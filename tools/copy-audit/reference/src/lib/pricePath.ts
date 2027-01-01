import type { PricePoint } from './types'

export const SLOT_SECONDS = 0.4

export function interpolatePrice(path: PricePoint[], t: number): number {
  if (path.length === 0) return 0
  if (t <= (path[0]?.t ?? 0)) return path[0]?.price ?? 0
  const last = path[path.length - 1]
  if (!last) return 0
  if (t >= last.t) return last.price
  for (let i = 1; i < path.length; i += 1) {
    const prev = path[i - 1]
    const next = path[i]
    if (!prev || !next) continue
    if (t <= next.t) {
      const span = next.t - prev.t || 1
      const w = (t - prev.t) / span
      return prev.price + (next.price - prev.price) * w
    }
  }
  return last.price
}

export function snipePricePath(entry: number, exit: number, holdSeconds: number): PricePoint[] {
  const hold = Math.max(holdSeconds, SLOT_SECONDS)
  const peak = Math.max(exit, entry * 1.02)
  return [
    { t: 0, price: entry },
    { t: hold * 0.5, price: entry + (peak - entry) * 0.7 },
    { t: hold, price: exit },
    { t: hold + SLOT_SECONDS, price: exit * 0.985 },
    { t: hold + SLOT_SECONDS * 2, price: Math.min(entry * 0.99, exit * 0.94) },
    { t: hold + 5, price: Math.min(entry * 0.95, exit * 0.91) },
    { t: hold + 15, price: Math.min(entry * 0.9, exit * 0.86) },
    { t: hold + 16, price: Math.min(entry * 0.84, exit * 0.8) },
    { t: hold + 30, price: Math.min(entry * 0.78, exit * 0.74) },
    { t: hold + 46, price: Math.min(entry * 0.72, exit * 0.68) },
  ]
}

export function swingPricePath(entry: number, exit: number, holdSeconds: number): PricePoint[] {
  const hold = Math.max(holdSeconds, 60)
  return [
    { t: 0, price: entry },
    { t: Math.min(15, hold * 0.05), price: entry * 1.002 },
    { t: hold * 0.35, price: entry + (exit - entry) * 0.4 },
    { t: hold, price: exit },
    { t: hold + 15, price: exit * 1.001 },
    { t: hold + 60, price: exit },
  ]
}

export function pathForHold(entry: number, exit: number, holdSeconds: number, holdBlocks: number): PricePoint[] {
  if (holdBlocks <= 2 || holdSeconds <= 8) return snipePricePath(entry, exit, holdSeconds)
  return swingPricePath(entry, exit, holdSeconds)
}
