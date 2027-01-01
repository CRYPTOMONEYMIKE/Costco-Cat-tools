import { decodeBase58 } from "./base58";
import { encodeBase64 } from "./base64";
import { concatBytes, u32LE, u64LE } from "./bytes";
import { analyzeRawBytes } from "./analyze";
import {
  encodeLegacyTransaction,
  fakePubkey,
  type EncodeInstruction,
} from "./encodeTx";
import {
  COMPUTE_BUDGET_PROGRAM,
  JUPITER_V6_PROGRAM,
  MEMO_PROGRAM,
  SYSTEM_PROGRAM,
  TOKEN_PROGRAM,
} from "./programs";
import type { AnalysisResult } from "./types";

const BLOCKHASH = fakePubkey(90);
const VICTIM = fakePubkey(1);
const ATTACKER = fakePubkey(2);
const VICTIM_TOKEN = fakePubkey(3);
const USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v";
const NONCE = fakePubkey(5);
const JUPITER_USER_DEST = fakePubkey(6);

function systemTransfer(from: string, to: string, lamports: bigint): EncodeInstruction {
  return {
    programId: SYSTEM_PROGRAM,
    accounts: [
      { pubkey: from, signer: true, writable: true },
      { pubkey: to, writable: true },
    ],
    data: concatBytes([u32LE(2), u64LE(lamports)]),
  };
}

function systemAssign(account: string, owner: string): EncodeInstruction {
  return {
    programId: SYSTEM_PROGRAM,
    accounts: [{ pubkey: account, signer: true, writable: true }],
    data: concatBytes([u32LE(1), decodeBase58(owner)]),
  };
}

function authorizeNonce(nonce: string, authority: string, newAuthority: string): EncodeInstruction {
  return {
    programId: SYSTEM_PROGRAM,
    accounts: [
      { pubkey: nonce, writable: true },
      { pubkey: "SysvarRecentB1ockHashes11111111111111111111" },
      { pubkey: authority, signer: true },
    ],
    data: concatBytes([u32LE(7), decodeBase58(newAuthority)]),
  };
}

function setAuthority(account: string, current: string, next: string): EncodeInstruction {
  return {
    programId: TOKEN_PROGRAM,
    accounts: [
      { pubkey: account, writable: true },
      { pubkey: current, signer: true },
    ],
    data: concatBytes([Uint8Array.of(6, 2, 1), decodeBase58(next)]),
  };
}

function approveChecked(
  source: string,
  mint: string,
  delegate: string,
  owner: string,
  amount: bigint,
  decimals: number,
): EncodeInstruction {
  return {
    programId: TOKEN_PROGRAM,
    accounts: [
      { pubkey: source, writable: true },
      { pubkey: mint },
      { pubkey: delegate },
      { pubkey: owner, signer: true },
    ],
    data: concatBytes([Uint8Array.of(13), u64LE(amount), Uint8Array.of(decimals)]),
  };
}

function memo(text: string): EncodeInstruction {
  return {
    programId: MEMO_PROGRAM,
    accounts: [],
    data: new TextEncoder().encode(text),
  };
}

function computeLimit(units: number): EncodeInstruction {
  return {
    programId: COMPUTE_BUDGET_PROGRAM,
    accounts: [],
    data: concatBytes([Uint8Array.of(2), u32LE(units)]),
  };
}

function computePrice(microLamports: bigint): EncodeInstruction {
  return {
    programId: COMPUTE_BUDGET_PROGRAM,
    accounts: [],
    data: concatBytes([Uint8Array.of(3), u64LE(microLamports)]),
  };
}

function tokenTransferChecked(
  source: string,
  mint: string,
  dest: string,
  owner: string,
  amount: bigint,
  decimals: number,
): EncodeInstruction {
  return {
    programId: TOKEN_PROGRAM,
    accounts: [
      { pubkey: source, writable: true },
      { pubkey: mint },
      { pubkey: dest, writable: true },
      { pubkey: owner, signer: true },
    ],
    data: concatBytes([Uint8Array.of(12), u64LE(amount), Uint8Array.of(decimals)]),
  };
}

export interface Scenario {
  id: string;
  title: string;
  blurb: string;
  build: () => Uint8Array;
}

export const SCENARIOS: Scenario[] = [
  {
    id: "fake-airdrop",
    title: "Fake Airdrop Claim",
    blurb: "A friendly “Claim 5,000 $BONK” memo hiding a SOL drain and a token takeover.",
    build: () =>
      encodeLegacyTransaction({
        feePayer: VICTIM,
        recentBlockhash: BLOCKHASH,
        instructions: [
          memo("Claim 5,000 $BONK"),
          systemTransfer(VICTIM, ATTACKER, 2_500_000_000n),
          setAuthority(VICTIM_TOKEN, VICTIM, ATTACKER),
        ],
      }),
  },
  {
    id: "wallet-takeover",
    title: "Wallet Takeover",
    blurb: "System Assign plus AuthorizeNonce: a durable nonce trap that can empty a wallet later.",
    build: () =>
      encodeLegacyTransaction({
        feePayer: VICTIM,
        recentBlockhash: BLOCKHASH,
        instructions: [
          authorizeNonce(NONCE, VICTIM, ATTACKER),
          systemAssign(VICTIM, ATTACKER),
        ],
      }),
  },
  {
    id: "unlimited-delegate",
    title: "Unlimited Token Delegate",
    blurb: "ApproveChecked lets a spender move all of your USDC later, without another signature.",
    build: () =>
      encodeLegacyTransaction({
        feePayer: VICTIM,
        recentBlockhash: BLOCKHASH,
        instructions: [
          approveChecked(VICTIM_TOKEN, USDC_MINT, ATTACKER, VICTIM, 2n ** 64n - 1n, 6),
        ],
      }),
  },
  {
    id: "clean-jupiter",
    title: "Clean Jupiter Swap",
    blurb: "A normal swap: compute budget, a Jupiter route, and a token transfer. Learn the difference.",
    build: () =>
      encodeLegacyTransaction({
        feePayer: VICTIM,
        recentBlockhash: BLOCKHASH,
        instructions: [
          computeLimit(200_000),
          computePrice(5_000n),
          {
            programId: JUPITER_V6_PROGRAM,
            accounts: [
              { pubkey: VICTIM, signer: true, writable: true },
              { pubkey: VICTIM_TOKEN, writable: true },
              { pubkey: JUPITER_USER_DEST, writable: true },
            ],
            data: Uint8Array.of(0xe5, 0x17, 0xcb, 0x97, 0x7a, 0xe3, 0xad, 0x2a, 1, 0, 0, 0),
          },
          tokenTransferChecked(VICTIM_TOKEN, USDC_MINT, JUPITER_USER_DEST, VICTIM, 25_000_000n, 6),
        ],
      }),
  },
];

export function loadScenario(id: string): { scenario: Scenario; analysis: AnalysisResult; base64: string } {
  const scenario = SCENARIOS.find((item) => item.id === id);
  if (!scenario) throw new Error(`Unknown scenario ${id}`);
  const bytes = scenario.build();
  const analysis = analyzeRawBytes(bytes, {
    source: "scenario",
    scenarioId: scenario.id,
    scenarioTitle: scenario.title,
  });
  return { scenario, analysis, base64: encodeBase64(bytes) };
}
