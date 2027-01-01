import { describe, expect, it } from "vitest";
import { concatBytes, u32LE, u64LE } from "../src/lib/bytes";
import { decodeBase58 } from "../src/lib/base58";
import { analyzeRawBytes } from "../src/lib/analyze";
import { encodeLegacyTransaction, fakePubkey } from "../src/lib/encodeTx";
import { parseInstruction } from "../src/lib/explain";
import { SYSTEM_PROGRAM, TOKEN_PROGRAM } from "../src/lib/programs";
import { analyzeRisk } from "../src/lib/risk";

const payer = fakePubkey(21);
const other = fakePubkey(22);
const token = fakePubkey(23);
const blockhash = fakePubkey(24);

function analyzeIxs(instructions: Parameters<typeof encodeLegacyTransaction>[0]["instructions"]) {
  return analyzeRawBytes(
    encodeLegacyTransaction({
      feePayer: payer,
      recentBlockhash: blockhash,
      instructions,
    }),
  );
}

describe("dangerous instruction detectors", () => {
  it("flags System Assign as takeover risk", () => {
    const parsed = parseInstruction({
      index: 0,
      programId: SYSTEM_PROGRAM,
      accounts: [payer],
      data: concatBytes([u32LE(1), decodeBase58(other)]),
    });
    expect(parsed.kind).toBe("system.assign");
    expect(parsed.risk).toBe("critical");
    const risk = analyzeRisk([parsed], null);
    expect(risk.verdict).toBe("stop");
  });

  it("flags AuthorizeNonce as a durable nonce trap", () => {
    const parsed = parseInstruction({
      index: 0,
      programId: SYSTEM_PROGRAM,
      accounts: [fakePubkey(25), payer],
      data: concatBytes([u32LE(7), decodeBase58(other)]),
    });
    expect(parsed.kind).toBe("system.authorizeNonce");
    expect(analyzeRisk([parsed], null).verdict).toBe("stop");
  });

  it("flags SPL SetAuthority as account takeover", () => {
    const parsed = parseInstruction({
      index: 0,
      programId: TOKEN_PROGRAM,
      accounts: [token, payer],
      data: concatBytes([Uint8Array.of(6, 2, 1), decodeBase58(other)]),
    });
    expect(parsed.kind).toBe("token.setAuthority");
    expect(analyzeRisk([parsed], null).verdict).toBe("stop");
  });

  it("flags Approve and ApproveChecked as high-risk delegates", () => {
    const approve = parseInstruction({
      index: 0,
      programId: TOKEN_PROGRAM,
      accounts: [token, other, payer],
      data: concatBytes([Uint8Array.of(4), u64LE(2n ** 64n - 1n)]),
    });
    const approveChecked = parseInstruction({
      index: 1,
      programId: TOKEN_PROGRAM,
      accounts: [token, fakePubkey(26), other, payer],
      data: concatBytes([Uint8Array.of(13), u64LE(2n ** 64n - 1n), Uint8Array.of(6)]),
    });
    expect(approve.kind).toBe("token.approve");
    expect(approveChecked.kind).toBe("token.approveChecked");
    expect(analyzeRisk([approve], null).verdict).toBe("caution");
    expect(analyzeRisk([approveChecked], null).verdict).toBe("caution");
  });

  it("flags CloseAccount as high risk", () => {
    const parsed = parseInstruction({
      index: 0,
      programId: TOKEN_PROGRAM,
      accounts: [token, other, payer],
      data: Uint8Array.of(9),
    });
    expect(parsed.kind).toBe("token.closeAccount");
    expect(analyzeRisk([parsed], null).verdict).toBe("caution");
  });

  it("decodes a full Assign transaction to a STOP verdict", () => {
    const analysis = analyzeIxs([
      {
        programId: SYSTEM_PROGRAM,
        accounts: [{ pubkey: payer, signer: true, writable: true }],
        data: concatBytes([u32LE(1), decodeBase58(other)]),
      },
    ]);
    expect(analysis.verdict).toBe("stop");
    expect(analysis.verdictTitle).toContain("STOP");
  });
});
