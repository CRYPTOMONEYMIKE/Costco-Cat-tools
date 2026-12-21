import test from "node:test";
import assert from "node:assert/strict";
import { analyzeWalletRequest, ACTION, SEVERITY, SOLANA_PROGRAMS, encodeBase58 } from "../lib/presign_analyzer.js";

const MAX_UINT256_HEX = "f".repeat(64);
const UNKNOWN_SPENDER = "0x1234567890abcdef1234567890abcdef12345678";
const PAD_SPENDER = "000000000000000000000000" + UNKNOWN_SPENDER.slice(2);
const SAFE_ROUTER = "0x3fc91a3afd70395cd496c647d5a6cc9d4b2b7fad";
const PAD_SAFE_ROUTER = "000000000000000000000000" + SAFE_ROUTER.slice(2);
const DRAINER_EVM = "0xdeadbeef0000000000000000000000000000d4a1";

const threatCtx = {
  drainerAddressesEvm: new Set([DRAINER_EVM]),
  drainerAddressesSolana: new Set(["Drain11111111111111111111111111111111111111"]),
};

test("EVM: blind eth_sign is CRITICAL BLOCK_RECOMMENDED", () => {
  const res = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sign",
    origin: "https://evil.example",
    params: ["0xabc", "0x" + "11".repeat(32)],
  });
  assert.equal(res.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(res.severity, SEVERITY.CRITICAL);
  assert.equal(res.category, "BLIND_ETH_SIGN");
});

test("EVM: personal_sign normal login is ALLOW; raw 32-byte hex is WARN", () => {
  const ok = analyzeWalletRequest({
    chain: "evm",
    method: "personal_sign",
    params: ["Sign in to Costco Cat\nNonce: 12345", "0xabc"],
  });
  assert.equal(ok.action, ACTION.ALLOW);

  const rawHash = analyzeWalletRequest({
    chain: "evm",
    method: "personal_sign",
    params: ["0x" + "ab".repeat(32), "0xabc"],
  });
  assert.equal(rawHash.action, ACTION.WARN);
  assert.equal(rawHash.category, "PERSONAL_SIGN_RAW_HASH");
});

test("EVM: EIP-712 Permit unlimited / unknown spender is CRITICAL BLOCK_RECOMMENDED", () => {
  const typed = JSON.stringify({
    primaryType: "Permit",
    domain: { name: "USD Coin", version: "2", chainId: 1 },
    message: {
      owner: "0x1111111111111111111111111111111111111111",
      spender: UNKNOWN_SPENDER,
      value: "115792089237316195423570985008687907853269984665640564039457584007913129639935",
      nonce: 0,
      deadline: 9999999999,
    },
  });
  const res = analyzeWalletRequest({ chain: "evm", method: "eth_signTypedData_v4", params: ["0x111", typed] });
  assert.equal(res.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(res.severity, SEVERITY.CRITICAL);
  assert.equal(res.category, "EIP712_PERMIT_DANGEROUS");
});

test("EVM: Permit2 PermitSingle / PermitBatch / PermitTransferFrom unlimited is CRITICAL", () => {
  const permitSingle = {
    primaryType: "PermitSingle",
    domain: { name: "Permit2", chainId: 1 },
    message: {
      details: { token: "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", amount: "1461501637330902918203684832716283019655932542975", expiration: 9999999999, nonce: 0 },
      spender: UNKNOWN_SPENDER,
      sigDeadline: 9999999999,
    },
  };
  const r1 = analyzeWalletRequest({ chain: "evm", method: "eth_signTypedData_v4", params: ["0x1", JSON.stringify(permitSingle)] });
  assert.equal(r1.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(r1.severity, SEVERITY.CRITICAL);
  assert.equal(r1.category, "PERMIT2_DANGEROUS_SIGN");

  const permitBatch = {
    primaryType: "PermitBatch",
    domain: { name: "Permit2", chainId: 1 },
    message: {
      details: [{ token: "0xA0b8", amount: "1000000" }, { token: "0xC02a", amount: "5000000" }],
      spender: UNKNOWN_SPENDER,
    },
  };
  const r2 = analyzeWalletRequest({ chain: "evm", method: "eth_signTypedData_v4", params: ["0x1", JSON.stringify(permitBatch)] });
  assert.equal(r2.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(r2.severity, SEVERITY.CRITICAL);

  const permitTransfer = {
    primaryType: "PermitTransferFrom",
    domain: { name: "Permit2", chainId: 1 },
    message: {
      permitted: { token: "0xA0b8", amount: "1461501637330902918203684832716283019655932542975" },
      spender: UNKNOWN_SPENDER,
    },
  };
  const r3 = analyzeWalletRequest({ chain: "evm", method: "eth_signTypedData_v4", params: ["0x1", JSON.stringify(permitTransfer)] });
  assert.equal(r3.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(r3.severity, SEVERITY.CRITICAL);
});

test("EVM: ERC-20 approve(MAX_UINT256) blocked; approve(0) revoke allowed", () => {
  const unlimited = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sendTransaction",
    params: [{ to: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", data: "0x095ea7b3" + PAD_SPENDER + MAX_UINT256_HEX }],
  });
  assert.equal(unlimited.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(unlimited.severity, SEVERITY.CRITICAL);
  assert.equal(unlimited.category, "ERC20_UNLIMITED_APPROVE");

  const revoke = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sendTransaction",
    params: [{ to: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", data: "0x095ea7b3" + PAD_SPENDER + "0".repeat(64) }],
  });
  assert.equal(revoke.action, ACTION.ALLOW);

  const boundedSafe = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sendTransaction",
    params: [{ to: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", data: "0x095ea7b3" + PAD_SAFE_ROUTER + "0".repeat(60) + "03e8" }],
  });
  assert.equal(boundedSafe.action, ACTION.ALLOW);
});

test("EVM: setApprovalForAll(..., true) blocked; setApprovalForAll(..., false) allowed", () => {
  const approveAll = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sendTransaction",
    params: [{ to: "0xbc4ca0eda7647a8ab7c2061c2e118a18a936f13d", data: "0xa22cb465" + PAD_SPENDER + "0".repeat(63) + "1" }],
  });
  assert.equal(approveAll.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(approveAll.severity, SEVERITY.CRITICAL);
  assert.equal(approveAll.category, "NFT_SET_APPROVAL_FOR_ALL");

  const revokeAll = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sendTransaction",
    params: [{ to: "0xbc4ca0eda7647a8ab7c2061c2e118a18a936f13d", data: "0xa22cb465" + PAD_SPENDER + "0".repeat(64) }],
  });
  assert.equal(revokeAll.action, ACTION.ALLOW);
});

test("EVM: Seaport & Blur zero-consideration drainers blocked; fair sale allowed", () => {
  const seaportDrain = {
    primaryType: "OrderComponents",
    domain: { name: "Seaport", version: "1.5" },
    message: {
      offerer: "0x1111111111111111111111111111111111111111",
      offer: [{ itemType: 2, token: "0xbc4c", identifierOrCriteria: "123", startAmount: "1", endAmount: "1" }],
      consideration: [],
    },
  };
  const r1 = analyzeWalletRequest({ chain: "evm", method: "eth_signTypedData_v4", params: ["0x1", JSON.stringify(seaportDrain)] });
  assert.equal(r1.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(r1.category, "SEAPORT_ZERO_CONSIDERATION");

  const seaportFair = {
    primaryType: "OrderComponents",
    domain: { name: "Seaport", version: "1.5" },
    message: {
      offerer: "0x1111111111111111111111111111111111111111",
      offer: [{ itemType: 2, token: "0xbc4c", identifierOrCriteria: "123", startAmount: "1", endAmount: "1" }],
      consideration: [{ itemType: 0, startAmount: "1000000000000000000", endAmount: "1000000000000000000", recipient: "0x1111111111111111111111111111111111111111" }],
    },
  };
  const r2 = analyzeWalletRequest({ chain: "evm", method: "eth_signTypedData_v4", params: ["0x1", JSON.stringify(seaportFair)] });
  assert.equal(r2.action, ACTION.ALLOW);

  const blurDrain = {
    primaryType: "Order",
    domain: { name: "Blur Exchange" },
    message: { trader: "0x111", collection: "0xbc4c", side: 1, price: "0" },
  };
  const r3 = analyzeWalletRequest({ chain: "evm", method: "eth_signTypedData_v4", params: ["0x1", JSON.stringify(blurDrain)] });
  assert.equal(r3.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(r3.category, "BLUR_ZERO_CONSIDERATION");
});

test("EVM: dangerous multicall / aggregate3Value (0x174dea71 & 0x1f0464d1) blocked", () => {
  const r1 = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sendTransaction",
    params: [{ to: UNKNOWN_SPENDER, value: "0xde0b6b3a7640000", data: "0x174dea71" + "00".repeat(64) }],
  });
  assert.equal(r1.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(r1.category, "DANGEROUS_MULTICALL");

  const r2 = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sendTransaction",
    params: [{ to: UNKNOWN_SPENDER, data: "0x1f0464d1" + "00".repeat(64) }],
  });
  assert.equal(r2.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(r2.category, "DANGEROUS_MULTICALL");
});

test("EVM: known drainer address from threat context is blocked", () => {
  const res = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sendTransaction",
    params: [{ to: DRAINER_EVM, value: "0x100" }],
  }, threatCtx);
  assert.equal(res.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(res.category, "KNOWN_DRAINER_ADDRESS");
});

test("Solana: SetAuthority (AccountOwner & CloseAccount) blocked (structured + serialized binary Legacy & v0)", () => {
  // Structured tx
  const r1 = analyzeWalletRequest({
    chain: "solana",
    method: "signTransaction",
    params: {
      instructions: [{ programId: SOLANA_PROGRAMS.TOKEN, data: new Uint8Array([6, 2, 1, ...new Uint8Array(32)]) }],
    },
  });
  assert.equal(r1.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(r1.severity, SEVERITY.CRITICAL);
  assert.equal(r1.category, "SOLANA_SET_AUTHORITY");

  // CloseAccount (authType 3) on Token-2022
  const r2 = analyzeWalletRequest({
    chain: "solana",
    method: "signTransaction",
    params: {
      instructions: [{ programId: SOLANA_PROGRAMS.TOKEN_2022, data: new Uint8Array([6, 3, 1, ...new Uint8Array(32)]) }],
    },
  });
  assert.equal(r2.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(r2.category, "SOLANA_SET_AUTHORITY");

  // Build real serialized Solana Legacy binary transaction containing SPL Token SetAuthority(AccountOwner)
  // Decode TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA to 32 bytes
  const b58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
  function decodeBase58(s) {
    let bytes = [0];
    for (const c of s) {
      let carry = b58.indexOf(c);
      for (let j = 0; j < bytes.length; j++) {
        carry += bytes[j] * 58;
        bytes[j] = carry & 0xff;
        carry >>= 8;
      }
      while (carry > 0) { bytes.push(carry & 0xff); carry >>= 8; }
    }
    for (const c of s) { if (c === "1") bytes.push(0); else break; }
    return new Uint8Array(bytes.reverse());
  }
  const tokenProgBytes = decodeBase58(SOLANA_PROGRAMS.TOKEN);
  assert.equal(encodeBase58(tokenProgBytes), SOLANA_PROGRAMS.TOKEN);

  const legacyTx = new Uint8Array([
    1, ...new Uint8Array(64), // 1 signature
    1, 0, 1,                  // header
    2,                        // 2 account keys
    ...new Uint8Array(32).fill(7), // payer
    ...tokenProgBytes,        // index 1 = SPL Token program
    ...new Uint8Array(32).fill(9), // recent blockhash
    1,                        // 1 instruction
    1,                        // programIdIndex = 1
    1, 0,                     // 1 account index [0]
    3, 6, 2, 0,               // data len 3: SetAuthority(6), AccountOwner(2), None(0)
  ]);
  const rBin = analyzeWalletRequest({ chain: "solana", method: "signTransaction", params: legacyTx });
  assert.equal(rBin.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(rBin.category, "SOLANA_SET_AUTHORITY");

  // Versioned v0 transaction (high bit 0x80 set on message)
  const v0Tx = new Uint8Array([
    1, ...new Uint8Array(64),
    0x80,                     // v0 prefix
    1, 0, 1,
    2,
    ...new Uint8Array(32).fill(7),
    ...tokenProgBytes,
    ...new Uint8Array(32).fill(9),
    1,
    1,
    1, 0,
    3, 6, 3, 0,               // SetAuthority(6), CloseAccount(3)
  ]);
  const rV0 = analyzeWalletRequest({ chain: "solana", method: "signTransaction", params: v0Tx });
  assert.equal(rV0.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(rV0.category, "SOLANA_SET_AUTHORITY");
});

test("Solana: Approve (4), ApproveChecked (13), System Assign (1), and signAllTransactions", () => {
  const approve = analyzeWalletRequest({
    chain: "solana",
    method: "signTransaction",
    params: { instructions: [{ programId: SOLANA_PROGRAMS.TOKEN, data: new Uint8Array([4, 1, 0, 0, 0, 0, 0, 0, 0]) }] },
  });
  assert.equal(approve.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(approve.category, "SOLANA_APPROVE");

  const approveChecked = analyzeWalletRequest({
    chain: "solana",
    method: "signTransaction",
    params: { instructions: [{ programId: SOLANA_PROGRAMS.TOKEN_2022, data: new Uint8Array([13, 1, 0, 0, 0, 0, 0, 0, 0, 6]) }] },
  });
  assert.equal(approveChecked.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(approveChecked.category, "SOLANA_APPROVE");

  const sysAssign = analyzeWalletRequest({
    chain: "solana",
    method: "signTransaction",
    params: { instructions: [{ programId: SOLANA_PROGRAMS.SYSTEM, data: new Uint8Array([1, 0, 0, 0, ...new Uint8Array(32)]) }] },
  });
  assert.equal(sysAssign.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(sysAssign.category, "SOLANA_SYSTEM_ASSIGN");

  // signAllTransactions: 1 clean + 1 drainer
  const batch = analyzeWalletRequest({
    chain: "solana",
    method: "signAllTransactions",
    params: [
      { instructions: [{ programId: SOLANA_PROGRAMS.TOKEN, data: new Uint8Array([3, 100, 0, 0, 0, 0, 0, 0, 0]) }] }, // normal transfer
      { instructions: [{ programId: SOLANA_PROGRAMS.TOKEN, data: new Uint8Array([6, 2, 1]) }] }, // SetAuthority
    ],
  });
  assert.equal(batch.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(batch.category, "SOLANA_SET_AUTHORITY");

  // Clean transfer allowed
  const clean = analyzeWalletRequest({
    chain: "solana",
    method: "signTransaction",
    params: { instructions: [{ programId: SOLANA_PROGRAMS.TOKEN, data: new Uint8Array([3, 100, 0, 0, 0, 0, 0, 0, 0]) }] },
  });
  assert.equal(clean.action, ACTION.ALLOW);
});
