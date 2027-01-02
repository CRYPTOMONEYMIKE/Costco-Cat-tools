export type FearGreedPoint = {
  value: number;
  classification: string;
  timestamp: number;
};

export type FearGreedView = {
  value: number;
  classification: string;
  timestamp: number;
  isoDate: string;
  dayLabel: string;
  isToday: boolean;
  stale: boolean;
  futureDated: boolean;
  history: Array<{ value: number; classification: string; isoDate: string; dayLabel: string }>;
};

function utcDay(ms: number): string {
  return new Date(ms).toISOString().slice(0, 10);
}

function formatDay(isoDate: string): string {
  const date = new Date(`${isoDate}T00:00:00.000Z`);
  return date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
}

export function parseFearGreedPayload(payload: unknown): FearGreedPoint[] {
  if (!payload || typeof payload !== "object") throw new Error("bad payload");
  const data = (payload as { data?: unknown }).data;
  if (!Array.isArray(data) || data.length === 0) throw new Error("empty");
  const points: FearGreedPoint[] = [];
  for (const row of data) {
    if (!row || typeof row !== "object") continue;
    const value = Number((row as { value?: unknown }).value);
    const classification = String((row as { value_classification?: unknown }).value_classification ?? "").trim();
    const timestamp = Number((row as { timestamp?: unknown }).timestamp);
    if (!Number.isFinite(value) || value < 0 || value > 100) continue;
    if (!Number.isFinite(timestamp) || timestamp <= 0) continue;
    if (!classification) continue;
    points.push({ value, classification, timestamp });
  }
  if (points.length === 0) throw new Error("no usable rows");
  points.sort((a, b) => b.timestamp - a.timestamp);
  return points;
}

export function labelFearGreedDay(timestampSec: number, nowMs: number): {
  isoDate: string;
  dayLabel: string;
  isToday: boolean;
  stale: boolean;
  futureDated: boolean;
} {
  const tsMs = timestampSec * 1000;
  const isoDate = utcDay(tsMs);
  const today = utcDay(nowMs);
  const futureDated = tsMs > nowMs + 5 * 60 * 1000 || isoDate > today;
  const ageMs = nowMs - tsMs;
  const stale = !futureDated && (isoDate !== today || ageMs > 36 * 60 * 60 * 1000);
  const isToday = !futureDated && !stale && isoDate === today;
  let dayLabel: string;
  if (futureDated) dayLabel = `Future-dated (${formatDay(isoDate)})`;
  else if (isToday) dayLabel = "Today";
  else dayLabel = formatDay(isoDate);
  return { isoDate, dayLabel, isToday, stale, futureDated };
}

export function interpretFearGreed(payload: unknown, nowMs = Date.now()): FearGreedView {
  const points = parseFearGreedPayload(payload);
  const latest = points[0]!;
  const labeled = labelFearGreedDay(latest.timestamp, nowMs);
  return {
    value: latest.value,
    classification: latest.classification,
    timestamp: latest.timestamp,
    ...labeled,
    history: points.slice(0, 7).map((point) => {
      const day = labelFearGreedDay(point.timestamp, nowMs);
      return {
        value: point.value,
        classification: point.classification,
        isoDate: day.isoDate,
        dayLabel: day.dayLabel,
      };
    }),
  };
}
