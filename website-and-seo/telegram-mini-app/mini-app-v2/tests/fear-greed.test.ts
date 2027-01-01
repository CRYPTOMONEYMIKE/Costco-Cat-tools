import { describe, expect, it } from "vitest";
import { interpretFearGreed, labelFearGreedDay } from "../src/lib/sources/fear-greed";

const todayUtc = Date.parse("2026-12-30T15:00:00.000Z");

describe("Fear & Greed date labels", () => {
  it("labels a same-day UTC print as Today", () => {
    const labeled = labelFearGreedDay(Date.parse("2026-12-30T00:00:00.000Z") / 1000, todayUtc);
    expect(labeled.isToday).toBe(true);
    expect(labeled.dayLabel).toBe("Today");
    expect(labeled.stale).toBe(false);
    expect(labeled.futureDated).toBe(false);
  });

  it("never labels yesterday as Today", () => {
    const labeled = labelFearGreedDay(Date.parse("2026-12-29T00:00:00.000Z") / 1000, todayUtc);
    expect(labeled.isToday).toBe(false);
    expect(labeled.dayLabel).not.toBe("Today");
    expect(labeled.stale).toBe(true);
    expect(labeled.dayLabel).toContain("29");
  });

  it("never labels a future-dated print as Today", () => {
    const labeled = labelFearGreedDay(Date.parse("2026-12-31T00:00:00.000Z") / 1000, todayUtc);
    expect(labeled.isToday).toBe(false);
    expect(labeled.futureDated).toBe(true);
    expect(labeled.dayLabel).not.toBe("Today");
    expect(labeled.dayLabel.toLowerCase()).toContain("future-dated");
  });

  it("never labels a stale multi-day-old print as Today", () => {
    const labeled = labelFearGreedDay(Date.parse("2026-12-20T00:00:00.000Z") / 1000, todayUtc);
    expect(labeled.dayLabel).not.toBe("Today");
    expect(labeled.stale).toBe(true);
  });

  it("uses the newest payload row and keeps history labels honest", () => {
    const view = interpretFearGreed(
      {
        data: [
          { value: "10", value_classification: "Extreme Fear", timestamp: String(Date.parse("2026-12-30T00:00:00.000Z") / 1000) },
          { value: "12", value_classification: "Extreme Fear", timestamp: String(Date.parse("2026-12-29T00:00:00.000Z") / 1000) },
        ],
      },
      todayUtc,
    );
    expect(view.dayLabel).toBe("Today");
    expect(view.history[1]?.dayLabel).not.toBe("Today");
  });

  it("does not call a future newest row Today even if the API returns it first", () => {
    const view = interpretFearGreed(
      {
        data: [
          { value: "40", value_classification: "Fear", timestamp: String(Date.parse("2027-01-02T00:00:00.000Z") / 1000) },
        ],
      },
      todayUtc,
    );
    expect(view.isToday).toBe(false);
    expect(view.dayLabel).not.toBe("Today");
  });
});
