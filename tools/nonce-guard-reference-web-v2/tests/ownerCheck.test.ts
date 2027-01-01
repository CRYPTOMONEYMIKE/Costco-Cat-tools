import { describe, expect, it } from "vitest";
import { SYSTEM_PROGRAM_ID } from "../src/lib/constants";
import { classifyOwner, isTakeover, ownerHeadline } from "../src/lib/ownerCheck";
import { decideVerdict } from "../src/lib/verdict";

describe("owner takeover detection", () => {
  it("treats System Program ownership as a normal wallet", () => {
    const status = classifyOwner({
      owner: SYSTEM_PROGRAM_ID,
      lamports: 10,
      executable: false,
      space: 0,
      dataPreview: "",
      parsedProgram: null,
    });
    expect(status).toBe("system");
    expect(isTakeover(status)).toBe(false);
    expect(
      decideVerdict({ ownerStatus: status, nonceTransactions: [], nonceAccounts: [] }),
    ).toBe("safe");
  });

  it("flags a reassigned owner as a takeover / compromised verdict", () => {
    const status = classifyOwner({
      owner: "563aTZEbHpc6JNLfzyT69c9C2qGYGtc7jXAXa9uEReHB",
      lamports: 10,
      executable: false,
      space: 0,
      dataPreview: "",
      parsedProgram: null,
    });
    expect(status).toBe("reassigned");
    expect(isTakeover(status)).toBe(true);
    expect(ownerHeadline(status, "563aTZEbHpc6JNLfzyT69c9C2qGYGtc7jXAXa9uEReHB")).toContain(
      "reassigned",
    );
    expect(
      decideVerdict({ ownerStatus: status, nonceTransactions: [], nonceAccounts: [] }),
    ).toBe("compromised");
  });
});

describe("unfunded wallet handling", () => {
  it("treats a missing account as unfunded, not compromised", () => {
    const status = classifyOwner(null);
    expect(status).toBe("unfunded");
    expect(isTakeover(status)).toBe(false);
    expect(ownerHeadline(status, null)).toBe("Unfunded / never used on-chain");
    expect(
      decideVerdict({ ownerStatus: status, nonceTransactions: [], nonceAccounts: [] }),
    ).toBe("unfunded");
  });
});
