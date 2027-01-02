import { describe, expect, it } from "vitest";
import { loadDemo } from "../src/lib/demos";
import {
  formatVerdictCard,
  shortAddress,
  VERDICT_CARD_HEIGHT,
  VERDICT_CARD_WIDTH,
} from "../src/lib/verdictCard";

describe("verdict card formatting", () => {
  it("uses a 1200×630 card size", () => {
    expect(VERDICT_CARD_WIDTH).toBe(1200);
    expect(VERDICT_CARD_HEIGHT).toBe(630);
  });

  it("formats a Safe card for the clean demo", () => {
    const card = formatVerdictCard(loadDemo("clean"));
    expect(card.title).toBe("Costco Cat Nonce Guard");
    expect(card.badge).toBe("Safe");
    expect(card.ownerStatus).toContain("System Program");
    expect(card.nonceTxCountLabel).toBe("Recent nonce transactions: 0");
    expect(card.addressShort).toBe(shortAddress(loadDemo("clean").address));
    expect(card.demoLabel).toBe("DEMO");
  });

  it("formats a Compromised card for the takeover demo", () => {
    const card = formatVerdictCard(loadDemo("takeover"));
    expect(card.badge).toBe("Compromised");
    expect(card.ownerStatus.toLowerCase()).toContain("reassigned");
    expect(card.nonceTxCountLabel).toBe("Recent nonce transactions: 0");
  });

  it("formats a Caution card for the durable-nonce demo", () => {
    const card = formatVerdictCard(loadDemo("nonce"));
    expect(card.badge).toBe("Caution");
    expect(card.ownerStatus).toContain("System Program");
    expect(card.nonceTxCountLabel).toBe("Recent nonce transactions: 1");
    expect(card.demoLabel).toBe("DEMO");
  });

  it("sizes the badge pill from measured text width", async () => {
    const { badgePillWidth } = await import("../src/lib/verdictCard");
    expect(badgePillWidth(100)).toBe(156);
    expect(badgePillWidth(180)).toBeGreaterThan(badgePillWidth(80));
  });
});
