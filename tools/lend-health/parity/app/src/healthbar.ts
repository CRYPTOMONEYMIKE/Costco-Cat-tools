export function healthBarFillPercent(band: string, dropBuffer: number): number {
  if (band === "liquidatable") return 4;
  const pct = dropBuffer * 100;
  if (!Number.isFinite(pct)) return 4;
  return Math.max(4, Math.min(100, pct));
}

