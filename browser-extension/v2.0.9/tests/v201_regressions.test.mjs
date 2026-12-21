import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import { read } from "./helpers.mjs";
import { analyzeWalletRequest, ACTION, SEVERITY, SOLANA_PROGRAMS } from "../lib/presign_analyzer.js";
import { evaluateTokenSafety } from "../lib/token_badge_analyzer.js";
import { evaluateFrontendSnapshot, HIJACK_STATUS } from "../lib/frontend_hijack.js";
import { verifySignedThreatList, fetchVerifiedThreatList, canonicalJson } from "../lib/threat_list.js";

const frontendManifest = JSON.parse(read("data/frontend_manifest.json").toString("utf8"));
const bundledThreat = JSON.parse(read("data/threat_list_fallback.json").toString("utf8"));
const ffManifest = JSON.parse(read("manifest.firefox.json").toString("utf8"));

// Helper: decode base58 into 32 bytes for building real binary Solana transactions
const B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
function decodeBase58(str) {
  let bytes = [0];
  for (const ch of str) {
    let carry = B58.indexOf(ch);
    for (let j = 0; j < bytes.length; j++) {
      carry += bytes[j] * 58;
      bytes[j] = carry & 0xff;
      carry >>= 8;
    }
    while (carry > 0) {
      bytes.push(carry & 0xff);
      carry >>= 8;
    }
  }
  for (let i = 0; i < str.length && str[i] === "1"; i++) bytes.push(0);
  return new Uint8Array(bytes.reverse());
}

function buildLegacySolanaSetAuthorityTx(extraAccountB58 = null) {
  const sigCount = [1];
  const sig = new Array(64).fill(0);
  const header = [1, 0, 1];
  const keys = [
    new Uint8Array(32).fill(7), // fee payer
    decodeBase58(SOLANA_PROGRAMS.TOKEN), // SPL Token program (index 1)
  ];
  if (extraAccountB58) keys.push(decodeBase58(extraAccountB58));
  const blockhash = new Array(32).fill(2);
  // 1 instruction: programIdIndex=1, 1 account [0], data=[6, 2, 1, ...32 bytes] (SetAuthority AccountOwner)
  const ixData = [6, 2, 1, ...new Array(32).fill(9)];
  const ix = [1, 1, 0, ixData.length, ...ixData];
  const parts = [
    ...sigCount, ...sig,
    ...header,
    keys.length, ...keys.flatMap((k) => Array.from(k)),
    ...blockhash,
    1, ...ix,
  ];
  return new Uint8Array(parts);
}

function buildV0SolanaAltTx(ixDataBytes) {
  const sigCount = [1];
  const sig = new Array(64).fill(0);
  const versionPrefix = [0x80]; // v0
  const header = [1, 0, 0];
  const key0 = new Array(32).fill(5); // only 1 static account key (index 0)
  const blockhash = new Array(32).fill(3);
  // 1 instruction referencing programIdIndex = 1 (>= static keys length 1 => loaded via ALT!)
  const ix = [1, 1, 0, ixDataBytes.length, ...ixDataBytes];
  // 1 address table lookup entry
  const atl = [1, ...new Array(32).fill(4), 1, 0, 0];
  return new Uint8Array([
    ...sigCount, ...sig,
    ...versionPrefix, ...header,
    1, ...key0,
    ...blockhash,
    1, ...ix,
    ...atl,
  ]);
}

test("B2/C1: Serialized Solana SetAuthority as flat number[], base64 tag, and Uint8Array all BLOCK", () => {
  const bytes = buildLegacySolanaSetAuthorityTx();
  const flatArr = Array.from(bytes);
  const b64Obj = { __ccat_bytes_b64: Buffer.from(bytes).toString("base64") };

  for (const payload of [bytes, flatArr, b64Obj]) {
    const r1 = analyzeWalletRequest({ chain: "solana", method: "signTransaction", params: payload });
    assert.equal(r1.action, ACTION.BLOCK_RECOMMENDED);
    assert.equal(r1.category, "SOLANA_SET_AUTHORITY");

    const r2 = analyzeWalletRequest({ chain: "solana", method: "signAndSendTransaction", params: payload });
    assert.equal(r2.action, ACTION.BLOCK_RECOMMENDED);
    assert.equal(r2.category, "SOLANA_SET_AUTHORITY");
  }
});

test("C1 + Medium #1: Solana signMessage as flat number[] and base64 tag catches 'claim airdrop' and 'seed phrase'", () => {
  const bytes = Array.from(new TextEncoder().encode("Sign to claim airdrop now"));
  const r1 = analyzeWalletRequest({ chain: "solana", method: "signMessage", params: bytes });
  assert.equal(r1.action, ACTION.WARN);
  assert.equal(r1.category, "SOLANA_SIGN_MESSAGE_SUSPICIOUS");

  const b64 = { __ccat_bytes_b64: Buffer.from("Enter your seed phrase to verify").toString("base64") };
  const r2 = analyzeWalletRequest({ chain: "solana", method: "signMessage", params: b64 });
  assert.equal(r2.action, ACTION.WARN);
});

test("Medium #2: drainerAddressesSolana is checked in analyzeSolanaTransactions", () => {
  const drainer = "Drain11111111111111111111111111111111111111";
  const tx = {
    instructions: [{
      programId: SOLANA_PROGRAMS.SYSTEM,
      keys: [{ pubkey: drainer }],
      data: new Uint8Array([2, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0]), // benign transfer to drainer
    }],
  };
  const res = analyzeWalletRequest(
    { chain: "solana", method: "signTransaction", params: tx },
    { drainerAddressesSolana: new Set([drainer]) }
  );
  assert.equal(res.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(res.severity, SEVERITY.CRITICAL);
  assert.equal(res.category, "SOLANA_KNOWN_DRAINER");
});

test("Medium #8: Solana v0 Address Lookup Table (ALT) unresolved program ID is blocked", () => {
  const setAuthAlt = buildV0SolanaAltTx([6, 2, 1, ...new Array(32).fill(9)]);
  const r1 = analyzeWalletRequest({ chain: "solana", method: "signTransaction", params: setAuthAlt });
  assert.equal(r1.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(r1.severity, SEVERITY.CRITICAL);
  assert.equal(r1.category, "SOLANA_V0_ALT_DANGEROUS");

  const genericAlt = buildV0SolanaAltTx([99, 1, 2, 3]);
  const r2 = analyzeWalletRequest({ chain: "solana", method: "signTransaction", params: genericAlt });
  assert.equal(r2.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(r2.severity, SEVERITY.HIGH);
  assert.equal(r2.category, "SOLANA_V0_ALT_UNRESOLVED_PROGRAM");
});

test("B4/C4: EIP-5792 wallet_sendCalls inspects all batched calls & unserializable payloads fail closed", () => {
  const approveMax = "0x095ea7b3" + "0".repeat(24) + "1234567890abcdef1234567890abcdef12345678" + "f".repeat(64);
  const res = analyzeWalletRequest({
    chain: "evm",
    method: "wallet_sendCalls",
    params: [{
      calls: [
        { to: "0x1111111111111111111111111111111111111111", data: "0x" },
        { to: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", data: approveMax },
      ],
    }],
  });
  assert.equal(res.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(res.category, "ERC20_UNLIMITED_APPROVE");
  assert.equal(res.technicalDetails.flaggedCallIndex, 1);

  const unserializable = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sendTransaction",
    params: { __ccat_unserializable: true },
  });
  assert.equal(unserializable.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(unserializable.category, "UNSERIALIZABLE_PAYLOAD");
});

test("Medium #7: Uniswap multicall, Permit2 on-chain approve, increaseAllowance unknown spender, unparseable typed data, DAI Permit, personal_sign fixes", () => {
  // 1. Uniswap multicall(bytes[]) wrapping approve selector
  const uniMc = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sendTransaction",
    params: [{ to: "0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45", data: "0xac9650d8" + "0".repeat(64) + "095ea7b3" + "f".repeat(64) }],
  });
  assert.equal(uniMc.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(uniMc.category, "DANGEROUS_MULTICALL");

  // 2. multicall(uint256,bytes[])
  const uniMc2 = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sendTransaction",
    params: [{ to: "0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45", data: "0x5ae401dc" + "0".repeat(64) + "a22cb465" + "0".repeat(64) }],
  });
  assert.equal(uniMc2.action, ACTION.BLOCK_RECOMMENDED);

  // 3. Permit2 on-chain approve (0x87517c45) with unlimited uint160
  const p2 = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sendTransaction",
    params: [{
      to: "0x000000000022d473030f116ddee9f6b43ac78ba3",
      data: "0x87517c45" + "0".repeat(24) + "a0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
        + "0".repeat(24) + "9999999999999999999999999999999999999999"
        + "0".repeat(24) + "f".repeat(40)
        + "0".repeat(64),
    }],
  });
  assert.equal(p2.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(p2.severity, SEVERITY.CRITICAL);
  assert.equal(p2.category, "PERMIT2_ONCHAIN_APPROVE");

  // 4. increaseAllowance to unknown spender for small amount
  const inc = analyzeWalletRequest({
    chain: "evm",
    method: "eth_sendTransaction",
    params: [{
      to: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
      data: "0x39509351" + "0".repeat(24) + "9999999999999999999999999999999999999999" + "0".repeat(60) + "03e8",
    }],
  });
  assert.equal(inc.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(inc.category, "ERC20_UNKNOWN_APPROVE");

  // 5. Unparseable EIP-712 typed data
  const badTd = analyzeWalletRequest({
    chain: "evm",
    method: "eth_signTypedData_v4",
    params: ["0xabc", "{not-valid-json"],
  });
  assert.equal(badTd.action, ACTION.WARN);
  assert.equal(badTd.category, "EIP712_UNPARSEABLE");

  // 6. DAI-style Permit (allowed: true) -> CRITICAL
  const dai = analyzeWalletRequest({
    chain: "evm",
    method: "eth_signTypedData_v4",
    params: ["0xabc", JSON.stringify({
      primaryType: "Permit",
      domain: { name: "Dai Stablecoin" },
      message: { holder: "0x1111111111111111111111111111111111111111", spender: "0x9999999999999999999999999999999999999999", allowed: true },
    })],
  });
  assert.equal(dai.action, ACTION.BLOCK_RECOMMENDED);
  assert.equal(dai.severity, SEVERITY.CRITICAL);

  // 7. personal_sign: legacy [address, message] order, unprefixed 32-byte hash, and fixed \s+ regex
  const psLegacy = analyzeWalletRequest({
    chain: "evm",
    method: "personal_sign",
    params: ["0x1111111111111111111111111111111111111111", "Please sign to claim airdrop now"],
  });
  assert.equal(psLegacy.action, ACTION.WARN);
  assert.equal(psLegacy.category, "PERSONAL_SIGN_SUSPICIOUS_TEXT");

  const psUnprefixedHash = analyzeWalletRequest({
    chain: "evm",
    method: "personal_sign",
    params: ["a".repeat(64), "0x1111111111111111111111111111111111111111"],
  });
  assert.equal(psUnprefixedHash.action, ACTION.WARN);
  assert.equal(psUnprefixedHash.category, "PERSONAL_SIGN_RAW_HASH");
});

test("C2: RugCheck /report/summary never shows false green Revoked; parses risks & score_normalised & full /report", () => {
  // /report/summary response (no mintAuthority / freezeAuthority fields!)
  const summaryRes = evaluateTokenSafety({
    address: "SomeMint11111111111111111111111111111111111",
    chain: "solana",
    rugData: { tokenProgram: "Tokenkeg...", tokenType: "", risks: [], score: 1, score_normalised: 1, lpLockedPct: 100 },
  });
  assert.equal(summaryRes.indicators.some(i => i.name === "Mint Auth" && i.text === "Revoked"), false, "Must NOT falsely show Mint Auth Revoked");
  assert.equal(summaryRes.indicators.some(i => i.name === "Freeze Auth" && i.text === "Revoked"), false, "Must NOT falsely show Freeze Auth Revoked");

  // /report/summary with danger risks + high score_normalised -> HIGH_RISK
  const summaryDanger = evaluateTokenSafety({
    address: "ScamMint11111111111111111111111111111111111",
    chain: "solana",
    rugData: {
      risks: [{ name: "Mint Authority still enabled", level: "danger" }],
      score_normalised: 80,
      lpLockedPct: 5,
    },
  });
  assert.equal(summaryDanger.level, "HIGH_RISK");

  // Full /report schema with nested token.mintAuthority + topHolders[]
  const fullReport = evaluateTokenSafety({
    address: "Rug2222222222222222222222222222222222222222",
    chain: "solana",
    rugData: {
      token: { mintAuthority: "DevPubkey111", freezeAuthority: null },
      topHolders: [{ pct: 35 }, { pct: 25 }],
      rugged: false,
    },
  });
  assert.equal(fullReport.level, "HIGH_RISK");
  assert.ok(fullReport.indicators.some(i => i.name === "Mint Auth" && i.status === "DANGER"));
  assert.ok(fullReport.indicators.some(i => i.name === "Freeze Auth" && i.status === "OK" && i.text === "Revoked"));
  assert.ok(fullReport.indicators.some(i => i.name === "Top Holders" && i.status === "DANGER"));
});

test("Medium #9: Hijack Guard flags data:, blob:, unpkg.com scripts, and <iframe srcdoc>", () => {
  const rData = evaluateFrontendSnapshot({ hostname: "jup.ag", scripts: [{ src: "data:text/javascript,alert(1)" }] }, frontendManifest);
  assert.equal(rData.status, HIJACK_STATUS.HIJACK_SUSPECTED);

  const rUnpkg = evaluateFrontendSnapshot({ hostname: "jup.ag", scripts: [{ src: "https://unpkg.com/evil-drainer@1.0.0/index.js" }] }, frontendManifest);
  assert.equal(rUnpkg.status, HIJACK_STATUS.HIJACK_SUSPECTED);

  const rSrcdoc = evaluateFrontendSnapshot({ hostname: "jup.ag", scripts: [], iframes: [{ hasSrcdoc: true, src: "" }] }, frontendManifest);
  assert.equal(rSrcdoc.status, HIJACK_STATUS.HIJACK_SUSPECTED);
});

test("C5/Medium #6/#10: keyId check + persisted minVersion anti-rollback floor + Firefox manifest validation", async () => {
  // Wrong keyId on production embedded key is rejected
  const badKeyId = structuredClone(bundledThreat);
  badKeyId.keyId = "attacker-key";
  const keyRes = await verifySignedThreatList(badKeyId);
  assert.equal(keyRes.valid, false);
  assert.match(keyRes.reason, /Unexpected keyId/);

  // Persisted minVersion > fallback.version blocks rollback to version between fallback and persisted floor
  const { publicKey, privateKey } = crypto.generateKeyPairSync("ed25519");
  const pubB64 = publicKey.export({ type: "spki", format: "der" }).toString("base64");
  const sign = (payload) => ({
    algorithm: "Ed25519",
    keyId: "test-key",
    payload,
    signature: crypto.sign(null, Buffer.from(canonicalJson(payload), "utf8"), privateKey).toString("base64"),
  });
  const fb = sign({ ...bundledThreat.payload, version: 100 });
  const staleRemote = sign({ ...bundledThreat.payload, version: 105 });
  const rb = await fetchVerifiedThreatList({
    fallbackManifest: fb,
    minVersion: 110, // persisted highest version from earlier sync
    publicKeySpkiB64: pubB64,
    fetchImpl: async () => ({ ok: true, status: 200, json: async () => staleRemote }),
  });
  assert.equal(rb.source, "bundled_fallback");
  assert.match(rb.fallbackReason, /Rollback rejected/);

  // Firefox manifest checks
  assert.equal(ffManifest.version, "2.0.9");
  assert.ok(ffManifest.description.length <= 132);
  assert.equal(ffManifest.browser_specific_settings.gecko.id, "safety-guard@costcocat.com");
  assert.ok(parseFloat(ffManifest.browser_specific_settings.gecko.strict_min_version) >= 129);
  assert.deepEqual(ffManifest.browser_specific_settings.gecko.data_collection_permissions.required, ["none"]);
  assert.equal(ffManifest.content_scripts[0].all_frames, true);
  assert.equal(ffManifest.content_scripts[1].all_frames, true);
});
