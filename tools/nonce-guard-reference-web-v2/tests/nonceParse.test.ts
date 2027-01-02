import { describe, expect, it } from "vitest";
import { SYSTEM_PROGRAM_ID } from "../src/lib/constants";
import {
  parseNonceInstruction,
  parseNonceTransaction,
} from "../src/lib/nonceParse";

function systemIx(type: string, info: Record<string, string>) {
  return {
    program: "system",
    programId: SYSTEM_PROGRAM_ID,
    parsed: { type, info },
  };
}

describe("durable-nonce transaction parsing", () => {
  it("detects advanceNonce as the first instruction", () => {
    const tx = {
      transaction: {
        message: {
          instructions: [
            systemIx("advanceNonce", {
              nonceAccount: "HgddiNb3Se6hVUWY2geEcNPfHRfS5mJg5MUKuovJh8TL",
              nonceAuthority: "FBzupAuWEF8tEQn8skjLHvu5BSUmWFTf9QdFfpedRBNe",
            }),
            { program: "system", parsed: { type: "transfer", info: {} } },
          ],
        },
      },
      meta: { innerInstructions: [] },
    };
    const hit = parseNonceTransaction("sig-advance", tx);
    expect(hit).not.toBeNull();
    expect(hit?.kinds).toContain("advanceNonce");
    expect(hit?.firstInstructionIsAdvanceNonce).toBe(true);
    expect(hit?.nonceAccounts).toEqual([
      "HgddiNb3Se6hVUWY2geEcNPfHRfS5mJg5MUKuovJh8TL",
    ]);
  });

  it("detects initializeNonceAccount aliases, including when it is not first", () => {
    const tx = {
      transaction: {
        message: {
          instructions: [
            systemIx("createAccount", { newAccount: "abc" }),
            {
              programId: SYSTEM_PROGRAM_ID,
              parsed: {
                type: "initializeNonceAccount",
                info: {
                  nonceAccount: "HgddiNb3Se6hVUWY2geEcNPfHRfS5mJg5MUKuovJh8TL",
                  nonceAuthority: "GDSgESGNYEJFmYpRecA1yuG8t1rcyJnuwUpMqMztGsk9",
                },
              },
            },
          ],
        },
      },
    };
    const hit = parseNonceTransaction("sig-init", tx);
    expect(hit?.kinds).toContain("initializeNonce");
    expect(hit?.firstInstructionIsAdvanceNonce).toBe(false);
  });

  it("detects authorizeNonceAccount and the new authority", () => {
    const parsed = parseNonceInstruction(
      systemIx("authorizeNonceAccount", {
        nonceAccount: "HgddiNb3Se6hVUWY2geEcNPfHRfS5mJg5MUKuovJh8TL",
        nonceAuthority: "GDSgESGNYEJFmYpRecA1yuG8t1rcyJnuwUpMqMztGsk9",
        newAuthorized: "FBzupAuWEF8tEQn8skjLHvu5BSUmWFTf9QdFfpedRBNe",
      }),
      false,
    );
    expect(parsed?.kind).toBe("authorizeNonce");
    expect(parsed?.newAuthorized).toBe(
      "FBzupAuWEF8tEQn8skjLHvu5BSUmWFTf9QdFfpedRBNe",
    );

    const tx = {
      transaction: {
        message: {
          instructions: [
            systemIx("authorizeNonce", {
              nonceAccount: "HgddiNb3Se6hVUWY2geEcNPfHRfS5mJg5MUKuovJh8TL",
              nonceAuthority: "GDSgESGNYEJFmYpRecA1yuG8t1rcyJnuwUpMqMztGsk9",
              newAuthorized: "FBzupAuWEF8tEQn8skjLHvu5BSUmWFTf9QdFfpedRBNe",
            }),
          ],
        },
      },
    };
    const hit = parseNonceTransaction("sig-auth", tx);
    expect(hit?.kinds).toContain("authorizeNonce");
    expect(hit?.authorities).toContain(
      "FBzupAuWEF8tEQn8skjLHvu5BSUmWFTf9QdFfpedRBNe",
    );
  });

  it("ignores ordinary transfers", () => {
    const tx = {
      transaction: {
        message: {
          instructions: [
            systemIx("transfer", {
              source: "GDSgESGNYEJFmYpRecA1yuG8t1rcyJnuwUpMqMztGsk9",
            }),
          ],
        },
      },
    };
    expect(parseNonceTransaction("sig-transfer", tx)).toBeNull();
  });
});
