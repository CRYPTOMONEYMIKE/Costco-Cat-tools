import { SYSTEM_PROGRAM_ID } from "./constants";
import type { ScanSuccess } from "./types";

export const DEMO_CLEAN_ADDRESS = "GDSgESGNYEJFmYpRecA1yuG8t1rcyJnuwUpMqMztGsk9";
export const DEMO_TAKEOVER_ADDRESS = "6mboRAMkbkE4LTheduDyxNLdDNPqf7kw15RXkLwGs5A6";
export const DEMO_NONCE_ADDRESS = "7TenxrBq49rka8UX9tWZJLsaoKUGRJPuieHV3ztG9vEQ";
export const DEMO_UNKNOWN_PROGRAM = "563aTZEbHpc6JNLfzyT69c9C2qGYGtc7jXAXa9uEReHB";
export const DEMO_NONCE_ACCOUNT = "HgddiNb3Se6hVUWY2geEcNPfHRfS5mJg5MUKuovJh8TL";
export const DEMO_EXTERNAL_AUTHORITY = "FBzupAuWEF8tEQn8skjLHvu5BSUmWFTf9QdFfpedRBNe";

export type DemoId = "clean" | "takeover" | "nonce";

export function loadDemo(id: DemoId): ScanSuccess {
  if (id === "clean") {
    return {
      ok: true,
      demo: true,
      address: DEMO_CLEAN_ADDRESS,
      verdict: "safe",
      ownerStatus: "system",
      ownerProgram: SYSTEM_PROGRAM_ID,
      account: {
        owner: SYSTEM_PROGRAM_ID,
        lamports: 1_250_000_000,
        executable: false,
        space: 0,
        dataPreview: "",
        parsedProgram: null,
      },
      nonceTxCount: 0,
      nonceTransactions: [],
      nonceAccounts: [],
      signaturesChecked: 8,
      rpcEndpoint: null,
      historyIncomplete: false,
    };
  }

  if (id === "takeover") {
    return {
      ok: true,
      demo: true,
      address: DEMO_TAKEOVER_ADDRESS,
      verdict: "compromised",
      ownerStatus: "reassigned",
      ownerProgram: DEMO_UNKNOWN_PROGRAM,
      account: {
        owner: DEMO_UNKNOWN_PROGRAM,
        lamports: 420_000_000,
        executable: false,
        space: 0,
        dataPreview: "",
        parsedProgram: null,
      },
      nonceTxCount: 0,
      nonceTransactions: [],
      nonceAccounts: [],
      signaturesChecked: 4,
      rpcEndpoint: null,
      historyIncomplete: false,
    };
  }

  return {
    ok: true,
    demo: true,
    address: DEMO_NONCE_ADDRESS,
    verdict: "caution",
    ownerStatus: "system",
    ownerProgram: SYSTEM_PROGRAM_ID,
    account: {
      owner: SYSTEM_PROGRAM_ID,
      lamports: 880_000_000,
      executable: false,
      space: 0,
      dataPreview: "",
      parsedProgram: null,
    },
    nonceTxCount: 1,
    nonceTransactions: [
      {
        signature:
          "DemoNonceAdvance1111111111111111111111111111111111111111111111111",
        kinds: ["advanceNonce"],
        firstInstructionIsAdvanceNonce: true,
        nonceAccounts: [DEMO_NONCE_ACCOUNT],
        authorities: [DEMO_EXTERNAL_AUTHORITY],
      },
    ],
    nonceAccounts: [
      {
        address: DEMO_NONCE_ACCOUNT,
        exists: true,
        authority: DEMO_EXTERNAL_AUTHORITY,
        blockhash: "DemoBlockhash1111111111111111111111111111111",
        lamports: 1_500_000,
        authorityIsWallet: false,
        externalAuthority: true,
      },
    ],
    signaturesChecked: 12,
    rpcEndpoint: null,
    historyIncomplete: false,
  };
}
