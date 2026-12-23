// Costco Cat Pre-Sign Firewall v2.0.9 - pure, read-only transaction & signature analyzer.
// Zero network calls, zero storage, zero logging of user addresses or keys.
// Inspects EVM (EIP-1193 / EIP-6963) and Solana (window.solana / Wallet Standard) payloads
// BEFORE they reach the user's wallet.

export const SEVERITY = Object.freeze({
  NONE: "NONE",
  LOW: "LOW",
  MEDIUM: "MEDIUM",
  HIGH: "HIGH",
  CRITICAL: "CRITICAL",
});

export const ACTION = Object.freeze({
  ALLOW: "ALLOW",
  WARN: "WARN",
  BLOCK_RECOMMENDED: "BLOCK_RECOMMENDED",
});

// Thresholds for unlimited / huge approvals
// uint256 max = 2^256 - 1; anything >= 2^250 is effectively unlimited
const HUGE_UINT256 = (1n << 250n);
// Permit2 uses uint160 max = 2^160 - 1; anything >= 2^155 is effectively unlimited
const HUGE_UINT160 = (1n << 155n);

// Function selectors (4 bytes, lowercase)
export const SELECTORS = Object.freeze({
  ERC20_APPROVE: "0x095ea7b3",          // approve(address,uint256)
  ERC20_INCREASE_ALLOWANCE: "0x39509351", // increaseAllowance(address,uint256)
  SET_APPROVAL_FOR_ALL: "0xa22cb465",   // setApprovalForAll(address,bool)
  AGGREGATE3_VALUE: "0x174dea71",       // Multicall3 aggregate3Value((address,bool,uint256,bytes)[])
  MULTICALL_ALT: "0x1f0464d1",          // Drainer / multicall batch selector
  UNISWAP_MULTICALL: "0xac9650d8",      // multicall(bytes[])
  MULTICALL_DEADLINE: "0x5ae401dc",     // multicall(uint256,bytes[])
  PERMIT2_APPROVE: "0x87517c45",        // Permit2 approve(address,address,uint160,uint48)
  TRANSFER_FROM: "0x23b872dd",          // transferFrom(address,address,uint256)
});

// Well-known Solana Program IDs
export const SOLANA_PROGRAMS = Object.freeze({
  SYSTEM: "11111111111111111111111111111111",
  TOKEN: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
  TOKEN_2022: "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
});

// Well-known benign routers/spenders (lowercase EVM addresses)
const KNOWN_SAFE_SPENDERS = new Set([
  "0x000000000022d473030f116ddee9f6b43ac78ba3", // Canonical Permit2
  "0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45", // Uniswap SwapRouter02
  "0x3fc91a3afd70395cd496c647d5a6cc9d4b2b7fad", // Uniswap Universal Router
  "0xef1c6e67703c7bd7107eed8303fbe6ec2554bf6b", // Uniswap Universal Router (old)
  "0x1111111254eeb25477b68fb85ed929f73a960582", // 1inch v5 Router
  "0x111111125421ca6dc452d289314280a0f8842a65", // 1inch v6 Router
  "0xdef1c0ded9bec7f1a1670819833240f027b25eff", // 0x Exchange Proxy
]);

const ZERO_ADDRESS = "0x0000000000000000000000000000000000000000";

function normalizeHex(val) {
  if (typeof val !== "string") return "";
  const s = val.trim().toLowerCase();
  if (!s) return "";
  return s.startsWith("0x") ? s : "0x" + s;
}

function parseBigIntSafe(val) {
  if (typeof val === "bigint") return val;
  if (typeof val === "number" && Number.isFinite(val) && val >= 0) {
    try { return BigInt(Math.trunc(val)); } catch { return null; }
  }
  if (typeof val === "string") {
    const s = val.trim();
    if (!s) return null;
    try {
      if (/^0x[0-9a-f]+$/i.test(s)) return BigInt(s);
      if (/^\d+$/.test(s)) return BigInt(s);
    } catch { return null; }
  }
  return null;
}

function shortAddr(addr) {
  if (!addr || typeof addr !== "string") return "unknown";
  if (addr.length <= 14) return addr;
  return addr.slice(0, 6) + "..." + addr.slice(-4);
}

function decodeAbiAddress(wordHex) {
  if (!wordHex || wordHex.length < 64) return null;
  const addr = "0x" + wordHex.slice(24, 64).toLowerCase();
  return /^0x[0-9a-f]{40}$/.test(addr) ? addr : null;
}

function decodeAbiUint(wordHex) {
  if (!wordHex || wordHex.length < 64) return null;
  return parseBigIntSafe("0x" + wordHex.slice(0, 64));
}

function makeResult({ action, severity, category, plainTitle, plainSummary, technicalDetails }) {
  return {
    action,
    severity,
    category,
    plainTitle,
    plainSummary,
    technicalDetails: technicalDetails || {},
  };
}

function allowResult(method, chain, extra = {}) {
  return makeResult({
    action: ACTION.ALLOW,
    severity: SEVERITY.NONE,
    category: "SAFE_OR_STANDARD",
    plainTitle: "No High-Risk Drainer Patterns Detected",
    plainSummary: "This request did not match any known wallet-drainer signatures.",
    technicalDetails: { method, chain, ...extra },
  });
}

function isFlaggedAddress(addr, threatContext) {
  if (!addr || !threatContext) return false;
  const norm = String(addr).toLowerCase();
  const evmList = threatContext.drainerAddressesEvm;
  if (evmList && (evmList instanceof Set ? evmList.has(norm) : Array.isArray(evmList) && evmList.some(a => String(a).toLowerCase() === norm))) {
    return true;
  }
  const solList = threatContext.drainerAddressesSolana;
  if (solList && (solList instanceof Set ? solList.has(String(addr)) : Array.isArray(solList) && solList.includes(String(addr)))) {
    return true;
  }
  return false;
}

// ---------- EVM Analysis ----------

function analyzeEthSign(params, origin, threatContext) {
  const rawHash = Array.isArray(params) ? (params[1] || params[0] || "") : "";
  return makeResult({
    action: ACTION.BLOCK_RECOMMENDED,
    severity: SEVERITY.CRITICAL,
    category: "BLIND_ETH_SIGN",
    plainTitle: "🚨 STOP! Blind Signature (eth_sign) Can Drain Your Whole Wallet",
    plainSummary:
      "This site is asking you to sign a raw, unreadable code using eth_sign. " +
      "Real crypto apps almost never use eth_sign anymore because scammers use it to trick you into signing hidden transfers that empty your wallet. " +
      "Unless you are a developer testing your own contract, press Block & Cancel.",
    technicalDetails: {
      chain: "EVM",
      method: "eth_sign",
      origin: origin || "",
      payloadPreview: String(rawHash).slice(0, 80),
      findings: ["Deprecated blind raw-hash signing (eth_sign) — highest-risk phishing vector"],
    },
  });
}

function analyzePersonalSign(params, origin) {
  let raw = "";
  if (Array.isArray(params)) {
    const p0 = String(params[0] ?? "");
    const p1 = String(params[1] ?? "");
    // Support both standard [message, address] and legacy [address, message] ordering
    if (/^0x[0-9a-f]{40}$/i.test(p0.trim()) && p1.trim().length > 0 && !/^0x[0-9a-f]{40}$/i.test(p1.trim())) {
      raw = p1;
    } else {
      raw = p0;
    }
  } else if (typeof params === "string") {
    raw = params;
  }

  // Decode hex message if possible
  let decoded = raw;
  const trimmed = raw.trim();
  if (/^0x[0-9a-f]+$/i.test(trimmed) && trimmed.length % 2 === 0 && trimmed.length <= 4096) {
    try {
      const bytes = new Uint8Array((trimmed.length - 2) / 2);
      for (let i = 0; i < bytes.length; i++) {
        bytes[i] = parseInt(trimmed.slice(2 + i * 2, 4 + i * 2), 16);
      }
      decoded = new TextDecoder("utf-8", { fatal: false }).decode(bytes);
    } catch { /* keep raw */ }
  }

  // Flag if personal_sign is being abused to sign a raw 32-byte hash (0x-prefixed or unprefixed)
  if (/^(0x)?[0-9a-f]{64}$/i.test(trimmed)) {
    return makeResult({
      action: ACTION.WARN,
      severity: SEVERITY.MEDIUM,
      category: "PERSONAL_SIGN_RAW_HASH",
      plainTitle: "⚠️ Unreadable Hex Code Signature Request",
      plainSummary:
        "This site is asking you to sign a raw 32-byte hex code instead of a normal login message. " +
        "Make sure you trust this exact website before signing.",
      technicalDetails: {
        chain: "EVM",
        method: "personal_sign",
        origin: origin || "",
        payloadPreview: trimmed.slice(0, 80),
        findings: ["Raw 32-byte hex payload passed to personal_sign"],
      },
    });
  }

  // Check for suspicious social-engineering lures in message text
  if (/(claim\s+airdrop|verify\s+wallet\s+ownership\s+to\s+prevent|sync\s+seed|seed\s+phrase|recovery\s+phrase|permit2|setapprovalforall)/i.test(decoded)) {
    return makeResult({
      action: ACTION.WARN,
      severity: SEVERITY.MEDIUM,
      category: "PERSONAL_SIGN_SUSPICIOUS_TEXT",
      plainTitle: "⚠️ Suspicious Wallet Message Prompt",
      plainSummary:
        "This signature message mentions high-risk keywords often used in scam lures. " +
        "Double-check the website URL before signing anything.",
      technicalDetails: {
        chain: "EVM",
        method: "personal_sign",
        origin: origin || "",
        payloadPreview: decoded.slice(0, 160),
        findings: ["Suspicious lure language detected in personal_sign text"],
      },
    });
  }

  return allowResult("personal_sign", "EVM", { origin: origin || "" });
}

function parseTypedDataParam(params) {
  if (!Array.isArray(params)) return null;
  for (const p of params) {
    if (typeof p === "string" && p.trim().startsWith("{")) {
      try { return JSON.parse(p); } catch { /* ignore */ }
    } else if (p && typeof p === "object" && (p.primaryType || p.message || p.domain)) {
      return p;
    }
  }
  return null;
}

function analyzeTypedData(method, params, origin, threatContext) {
  const data = parseTypedDataParam(params);
  if (!data || typeof data !== "object") {
    return makeResult({
      action: ACTION.WARN,
      severity: SEVERITY.HIGH,
      category: "EIP712_UNPARSEABLE",
      plainTitle: "⚠️ Unreadable Structured Signature Request",
      plainSummary:
        "This site sent a typed signature request that could not be parsed cleanly. " +
        "Scammers sometimes send malformed payloads to bypass wallet previews. Press Block & Cancel unless you trust this site.",
      technicalDetails: {
        chain: "EVM",
        method,
        origin: origin || "",
        findings: ["EIP-712 typed data payload could not be parsed"],
      },
    });
  }

  const primaryType = String(data.primaryType || "");
  const domain = data.domain || {};
  const msg = data.message || {};
  const domainName = String(domain.name || "");

  // 1. Permit / Permit2 detection
  const isPermitType = /^(Permit|PermitSingle|PermitBatch|PermitTransferFrom|PermitBatchTransferFrom|PermitWitnessTransferFrom|PermitBatchWitnessTransferFrom)$/i.test(primaryType)
    || /permit2/i.test(domainName);

  if (isPermitType) {
    const spender = String(msg.spender || msg.to || "").toLowerCase();
    const flagged = isFlaggedAddress(spender, threatContext);
    const knownSafe = KNOWN_SAFE_SPENDERS.has(spender);

    // Inspect amounts (single or batch)
    let maxAmt = 0n;
    const amountsToCheck = [];
    if (msg.value !== undefined) amountsToCheck.push(msg.value);
    if (msg.amount !== undefined) amountsToCheck.push(msg.amount);
    if (msg.details && typeof msg.details === "object") {
      if (Array.isArray(msg.details)) {
        for (const d of msg.details) if (d && d.amount !== undefined) amountsToCheck.push(d.amount);
      } else if (msg.details.amount !== undefined) {
        amountsToCheck.push(msg.details.amount);
      }
    }
    if (msg.permitted) {
      const list = Array.isArray(msg.permitted) ? msg.permitted : [msg.permitted];
      for (const p of list) if (p && p.amount !== undefined) amountsToCheck.push(p.amount);
    }

    for (const a of amountsToCheck) {
      const bi = parseBigIntSafe(a);
      if (bi !== null && bi > maxAmt) maxAmt = bi;
    }

    const isDaiUnlimited = msg.allowed === true || msg.allowed === "true" || msg.allowed === 1;
    const isUnlimited = maxAmt >= HUGE_UINT160 || isDaiUnlimited;
    const findings = [];
    if (flagged) findings.push("Spender address is on the Costco Cat known drainer list");
    if (isUnlimited) findings.push("Unlimited or near-max token spending allowance requested");
    if (spender && !knownSafe) findings.push(`Unknown spender contract: ${spender}`);
    if (primaryType === "PermitBatch" || primaryType === "PermitBatchTransferFrom") {
      findings.push("Batch Permit requests permission over MULTIPLE tokens at once");
    }

    if (flagged || isUnlimited || !knownSafe || /Batch/i.test(primaryType)) {
      return makeResult({
        action: ACTION.BLOCK_RECOMMENDED,
        severity: flagged || isUnlimited || /Batch/i.test(primaryType) ? SEVERITY.CRITICAL : SEVERITY.HIGH,
        category: /Permit2|Single|Batch|TransferFrom/i.test(primaryType) || /permit2/i.test(domainName)
          ? "PERMIT2_DANGEROUS_SIGN"
          : "EIP712_PERMIT_DANGEROUS",
        plainTitle: isUnlimited
          ? "🚨 STOP! Gasless Unlimited Token Permission (Permit)"
          : "🚨 STOP! Gasless Token Spending Approval (Permit)",
        plainSummary:
          "This pop-up looks like a free signature, NOT a transaction — but signing it lets another address (" +
          shortAddr(spender) +
          ") pull your tokens out of your wallet later without asking again! " +
          (isUnlimited ? "It is asking for an UNLIMITED amount. " : "") +
          "Scammers love Permit signatures because they cost $0 in gas. Press Block & Cancel unless you 100% initiated this trade.",
        technicalDetails: {
          chain: "EVM",
          method,
          origin: origin || "",
          primaryType,
          domainName,
          spender: spender || "unspecified",
          maxAmount: maxAmt.toString(),
          isUnlimited,
          findings,
        },
      });
    }
  }

  // 2. Seaport / Blur Zero-Consideration NFT & Token Drainer detection
  const isSeaport = /seaport/i.test(domainName) || /^(OrderComponents|BulkOrder)$/i.test(primaryType);
  const isBlur = /blur/i.test(domainName) || (primaryType === "Order" && msg.trader && msg.collection);

  if (isSeaport) {
    const orders = primaryType === "BulkOrder" && Array.isArray(msg.tree)
      ? msg.tree.flat(Infinity).filter(o => o && typeof o === "object" && (o.offer || o.consideration))
      : [msg];

    for (const order of orders) {
      const offer = Array.isArray(order.offer) ? order.offer : [];
      const consideration = Array.isArray(order.consideration) ? order.consideration : [];
      const offerer = String(order.offerer || "").toLowerCase();

      if (offer.length > 0) {
        // Check if offerer receives 0 consideration (or empty consideration array, or all amounts 0, or all sent to someone else)
        const totalToOfferer = consideration.reduce((acc, c) => {
          const recipient = String((c && c.recipient) || "").toLowerCase();
          const startAmt = parseBigIntSafe(c && c.startAmount) ?? 0n;
          const endAmt = parseBigIntSafe(c && c.endAmount) ?? 0n;
          const amt = startAmt < endAmt ? startAmt : endAmt;
          if (!offerer || recipient === offerer) return acc + amt;
          return acc;
        }, 0n);

        if (consideration.length === 0 || totalToOfferer === 0n) {
          return makeResult({
            action: ACTION.BLOCK_RECOMMENDED,
            severity: SEVERITY.CRITICAL,
            category: "SEAPORT_ZERO_CONSIDERATION",
            plainTitle: "🚨 STOP! Zero-Price NFT / Token Drainer (Seaport)",
            plainSummary:
              "This Seaport signature lists your NFTs or tokens for FREE (0 payment back to you)! " +
              "If you sign this, a scammer can instantly take your items and pay you nothing. Press Block & Cancel immediately.",
            technicalDetails: {
              chain: "EVM",
              method,
              origin: origin || "",
              primaryType,
              domainName,
              offerCount: offer.length,
              considerationCount: consideration.length,
              findings: ["Seaport order offers user assets with zero consideration returned to offerer"],
            },
          });
        }
      }
    }
  }

  if (isBlur) {
    const price = parseBigIntSafe(msg.price);
    const side = Number(msg.side); // Blur: side 1 = Sell
    if (price !== null && price === 0n && (side === 1 || msg.side === undefined)) {
      return makeResult({
        action: ACTION.BLOCK_RECOMMENDED,
        severity: SEVERITY.CRITICAL,
        category: "BLUR_ZERO_CONSIDERATION",
        plainTitle: "🚨 STOP! Zero-Price NFT Drainer (Blur)",
        plainSummary:
          "This Blur signature sells your NFT for 0 ETH (FREE)! " +
          "Scammers use fake Blur signatures to steal NFTs without paying anything. Press Block & Cancel.",
        technicalDetails: {
          chain: "EVM",
          method,
          origin: origin || "",
          primaryType,
          domainName,
          price: "0",
          findings: ["Blur order specifies price = 0 (zero-consideration drainer)"],
        },
      });
    }
  }

  return allowResult(method, "EVM", { origin: origin || "", primaryType });
}

function analyzeEthSendTransaction(params, origin, threatContext) {
  const tx = Array.isArray(params) && params[0] && typeof params[0] === "object" ? params[0] : null;
  if (!tx) return allowResult("eth_sendTransaction", "EVM", { origin: origin || "" });

  const to = String(tx.to || "").toLowerCase();
  const data = normalizeHex(tx.data || tx.input || "");
  const selector = data.length >= 10 ? data.slice(0, 10) : "";
  const argHex = data.length > 10 ? data.slice(10) : "";
  const value = parseBigIntSafe(tx.value) ?? 0n;

  // 0. Known drainer target address
  if (to && isFlaggedAddress(to, threatContext)) {
    return makeResult({
      action: ACTION.BLOCK_RECOMMENDED,
      severity: SEVERITY.CRITICAL,
      category: "KNOWN_DRAINER_ADDRESS",
      plainTitle: "🚨 STOP! Known Scam / Drainer Address",
      plainSummary:
        `This transaction sends data or funds directly to ${shortAddr(to)}, which is on the Costco Cat verified drainer list. ` +
        "Press Block & Cancel immediately.",
      technicalDetails: {
        chain: "EVM",
        method: "eth_sendTransaction",
        origin: origin || "",
        to,
        selector,
        value: value.toString(),
        findings: ["Destination address matches verified drainer list"],
      },
    });
  }

  // 1. ERC-20 approve(address,uint256) - 0x095ea7b3
  if (selector === SELECTORS.ERC20_APPROVE && argHex.length >= 128) {
    const spender = decodeAbiAddress(argHex.slice(0, 64));
    const amount = decodeAbiUint(argHex.slice(64, 128));
    const flagged = isFlaggedAddress(spender, threatContext);
    const isUnlimited = amount !== null && amount >= HUGE_UINT256;
    const isRevoke = amount === 0n;

    if (!isRevoke && (flagged || isUnlimited || (spender && !KNOWN_SAFE_SPENDERS.has(spender)))) {
      const severity = flagged || isUnlimited ? SEVERITY.CRITICAL : SEVERITY.HIGH;
      return makeResult({
        action: ACTION.BLOCK_RECOMMENDED,
        severity,
        category: isUnlimited ? "ERC20_UNLIMITED_APPROVE" : "ERC20_UNKNOWN_APPROVE",
        plainTitle: isUnlimited
          ? "🚨 STOP! Unlimited Token Approval (approve MAX_UINT256)"
          : "⚠️ Token Approval to Unknown Address",
        plainSummary: isUnlimited
          ? `This transaction gives ${shortAddr(spender)} UNLIMITED permission to spend ALL of this token in your wallet — even later without asking you. ` +
            "If this site is a scam or gets hacked, your entire balance can be drained. Press Block & Cancel unless you 100% trust this contract."
          : `This transaction gives an unknown address (${shortAddr(spender)}) permission to spend your tokens. Double-check that you trust this app.`,
        technicalDetails: {
          chain: "EVM",
          method: "eth_sendTransaction",
          origin: origin || "",
          to,
          selector,
          functionName: "approve(address,uint256)",
          spender: spender || "unknown",
          amount: amount !== null ? amount.toString() : "unknown",
          isUnlimited,
          findings: [
            flagged ? "Spender is on verified drainer list" : null,
            isUnlimited ? "Allowance is MAX_UINT256 / effectively unlimited" : null,
            spender && !KNOWN_SAFE_SPENDERS.has(spender) ? `Unverified spender: ${spender}` : null,
          ].filter(Boolean),
        },
      });
    }
  }

  // 2. ERC-20 increaseAllowance(address,uint256) - 0x39509351
  if (selector === SELECTORS.ERC20_INCREASE_ALLOWANCE && argHex.length >= 128) {
    const spender = decodeAbiAddress(argHex.slice(0, 64));
    const amount = decodeAbiUint(argHex.slice(64, 128));
    const flagged = isFlaggedAddress(spender, threatContext);
    const isUnlimited = amount !== null && amount >= HUGE_UINT256;
    const isZero = amount === 0n;
    if (!isZero && (flagged || isUnlimited || (spender && !KNOWN_SAFE_SPENDERS.has(spender)))) {
      const severity = flagged || isUnlimited ? SEVERITY.CRITICAL : SEVERITY.HIGH;
      return makeResult({
        action: ACTION.BLOCK_RECOMMENDED,
        severity,
        category: isUnlimited ? "ERC20_UNLIMITED_APPROVE" : "ERC20_UNKNOWN_APPROVE",
        plainTitle: isUnlimited
          ? "🚨 STOP! Unlimited Token Allowance Increase"
          : "⚠️ Token Allowance Increase to Unknown Address",
        plainSummary: isUnlimited
          ? `This transaction raises ${shortAddr(spender)}'s spending permission to UNLIMITED. ` +
            "Press Block & Cancel unless you are 100% sure this contract is safe."
          : `This transaction increases an unknown address (${shortAddr(spender)})'s permission to spend your tokens. Double-check that you trust this app.`,
        technicalDetails: {
          chain: "EVM",
          method: "eth_sendTransaction",
          origin: origin || "",
          to,
          selector,
          functionName: "increaseAllowance(address,uint256)",
          spender: spender || "unknown",
          amount: amount !== null ? amount.toString() : "unknown",
          isUnlimited,
          findings: [
            flagged ? "Spender is on verified drainer list" : null,
            isUnlimited ? "Unlimited increaseAllowance detected" : null,
            spender && !KNOWN_SAFE_SPENDERS.has(spender) ? `Unverified spender: ${spender}` : null,
          ].filter(Boolean),
        },
      });
    }
  }

  // 2b. Permit2 on-chain approve(address token, address spender, uint160 amount, uint48 expiration) - 0x87517c45
  if (selector === SELECTORS.PERMIT2_APPROVE && argHex.length >= 192) {
    const token = decodeAbiAddress(argHex.slice(0, 64));
    const spender = decodeAbiAddress(argHex.slice(64, 128));
    const amount = decodeAbiUint(argHex.slice(128, 192));
    const flagged = isFlaggedAddress(spender, threatContext);
    const isUnlimited = amount !== null && amount >= HUGE_UINT160;
    const isRevoke = amount === 0n;
    if (!isRevoke && (flagged || isUnlimited || (spender && !KNOWN_SAFE_SPENDERS.has(spender)))) {
      const severity = flagged || isUnlimited ? SEVERITY.CRITICAL : SEVERITY.HIGH;
      return makeResult({
        action: ACTION.BLOCK_RECOMMENDED,
        severity,
        category: "PERMIT2_ONCHAIN_APPROVE",
        plainTitle: isUnlimited
          ? "🚨 STOP! Unlimited Permit2 Token Approval"
          : "⚠️ Permit2 Approval to Unknown Spender",
        plainSummary: isUnlimited
          ? `This Permit2 transaction gives ${shortAddr(spender)} UNLIMITED permission to spend your tokens. Press Block & Cancel unless you 100% trust this contract.`
          : `This Permit2 transaction gives an unknown address (${shortAddr(spender)}) permission to spend your tokens.`,
        technicalDetails: {
          chain: "EVM",
          method: "eth_sendTransaction",
          origin: origin || "",
          to,
          selector,
          functionName: "approve(address,address,uint160,uint48)",
          token: token || "unknown",
          spender: spender || "unknown",
          amount: amount !== null ? amount.toString() : "unknown",
          isUnlimited,
          findings: [
            flagged ? "Permit2 spender is on verified drainer list" : null,
            isUnlimited ? "Permit2 allowance is MAX_UINT160 / effectively unlimited" : null,
            spender && !KNOWN_SAFE_SPENDERS.has(spender) ? `Unverified Permit2 spender: ${spender}` : null,
          ].filter(Boolean),
        },
      });
    }
  }

  // 3. ERC-721 / ERC-1155 setApprovalForAll(address,bool) - 0xa22cb465
  if (selector === SELECTORS.SET_APPROVAL_FOR_ALL && argHex.length >= 128) {
    const operator = decodeAbiAddress(argHex.slice(0, 64));
    const approvedVal = decodeAbiUint(argHex.slice(64, 128));
    const isApproved = approvedVal !== null && approvedVal !== 0n;

    if (isApproved) {
      return makeResult({
        action: ACTION.BLOCK_RECOMMENDED,
        severity: SEVERITY.CRITICAL,
        category: "NFT_SET_APPROVAL_FOR_ALL",
        plainTitle: "🚨 STOP! Full NFT Collection Access (setApprovalForAll)",
        plainSummary:
          `This transaction gives ${shortAddr(operator)} permission to move EVERY NFT you own in this entire collection — not just one! ` +
          "This is the #1 way scammers steal whole NFT collections in one click. Press Block & Cancel unless you are intentionally listing on a trusted marketplace.",
        technicalDetails: {
          chain: "EVM",
          method: "eth_sendTransaction",
          origin: origin || "",
          to,
          selector,
          functionName: "setApprovalForAll(address,bool)",
          operator: operator || "unknown",
          approved: true,
          findings: ["setApprovalForAll(..., true) grants full transfer rights over entire NFT collection"],
        },
      });
    }
  }

  // 4. Dangerous multicall / aggregate3Value - 0x174dea71, 0x1f0464d1, 0xac9650d8, 0x5ae401dc
  const isUniswapMulticall = selector === SELECTORS.UNISWAP_MULTICALL || selector === SELECTORS.MULTICALL_DEADLINE;
  if (selector === SELECTORS.AGGREGATE3_VALUE || selector === SELECTORS.MULTICALL_ALT || isUniswapMulticall) {
    const containsNestedApproval =
      argHex.includes("095ea7b3") ||
      argHex.includes("39509351") ||
      argHex.includes("a22cb465") ||
      argHex.includes("87517c45");
    let containsFlaggedAddr = false;
    if (threatContext && threatContext.drainerAddressesEvm) {
      const list = threatContext.drainerAddressesEvm instanceof Set
        ? threatContext.drainerAddressesEvm
        : (Array.isArray(threatContext.drainerAddressesEvm) ? threatContext.drainerAddressesEvm : []);
      for (const a of list) {
        const clean = String(a || "").toLowerCase().replace(/^0x/, "");
        if (clean.length === 40 && argHex.includes(clean)) {
          containsFlaggedAddr = true;
          break;
        }
      }
    }
    if (!isUniswapMulticall || containsNestedApproval || containsFlaggedAddr || !KNOWN_SAFE_SPENDERS.has(to)) {
      return makeResult({
        action: ACTION.BLOCK_RECOMMENDED,
        severity: containsNestedApproval || containsFlaggedAddr || value > 0n ? SEVERITY.CRITICAL : SEVERITY.HIGH,
        category: "DANGEROUS_MULTICALL",
        plainTitle: "🚨 STOP! Bundled Multicall Transaction Can Hide Drainer Actions",
        plainSummary:
          "This transaction bundles multiple hidden actions together using a multicall contract (" +
          selector +
          "). Scammers use multicall / aggregate3Value to bundle fake claims with hidden fund transfers or token approvals. " +
          "Press Block & Cancel unless you know exactly what every bundled step does.",
        technicalDetails: {
          chain: "EVM",
          method: "eth_sendTransaction",
          origin: origin || "",
          to,
          selector,
          value: value.toString(),
          containsNestedApproval,
          containsFlaggedAddr,
          findings: [
            `Dangerous multicall selector detected (${selector})`,
            containsNestedApproval ? "Nested approve/increaseAllowance/Permit2/setApprovalForAll selector found inside calldata" : null,
            containsFlaggedAddr ? "Known drainer address embedded inside multicall calldata" : null,
            value > 0n ? `Sends native currency value (${value.toString()} wei)` : null,
          ].filter(Boolean),
        },
      });
    }
  }

  return allowResult("eth_sendTransaction", "EVM", { origin: origin || "", to, selector });
}

const SEVERITY_RANK = { NONE: 0, LOW: 1, MEDIUM: 2, HIGH: 3, CRITICAL: 4 };

function analyzeWalletSendCalls(params, origin, threatContext) {
  const first = Array.isArray(params) ? params[0] : params;
  const calls = first && typeof first === "object" && Array.isArray(first.calls) ? first.calls : null;
  if (!calls) {
    return makeResult({
      action: ACTION.WARN,
      severity: SEVERITY.HIGH,
      category: "WALLET_SEND_CALLS_MALFORMED",
      plainTitle: "⚠️ Unreadable Batch Wallet Call (wallet_sendCalls)",
      plainSummary:
        "This site requested a batched EIP-5792 wallet_sendCalls transaction that could not be inspected cleanly. Press Block & Cancel unless you trust this app.",
      technicalDetails: {
        chain: "EVM",
        method: "wallet_sendCalls",
        origin: origin || "",
        findings: ["Missing or malformed calls array in wallet_sendCalls"],
      },
    });
  }

  let worst = null;
  let worstIndex = -1;
  for (let i = 0; i < calls.length; i++) {
    const res = analyzeEthSendTransaction([calls[i]], origin, threatContext);
    if (res && res.action !== ACTION.ALLOW) {
      if (!worst || (SEVERITY_RANK[res.severity] || 0) > (SEVERITY_RANK[worst.severity] || 0)) {
        worst = res;
        worstIndex = i;
      }
    }
  }

  if (worst) {
    return makeResult({
      action: worst.action,
      severity: worst.severity,
      category: worst.category,
      plainTitle: worst.plainTitle,
      plainSummary: `(Inside batch call #${worstIndex + 1} of ${calls.length}) ` + worst.plainSummary,
      technicalDetails: {
        ...(worst.technicalDetails || {}),
        method: "wallet_sendCalls",
        batchCallCount: calls.length,
        flaggedCallIndex: worstIndex,
      },
    });
  }

  return allowResult("wallet_sendCalls", "EVM", { origin: origin || "", batchCallCount: calls.length });
}

// ---------- Solana Base58 & Transaction Binary Decoder ----------

const B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";

export function encodeBase58(bytes) {
  if (!bytes || bytes.length === 0) return "";
  let digits = [0];
  for (let i = 0; i < bytes.length; i++) {
    let carry = bytes[i];
    for (let j = 0; j < digits.length; j++) {
      carry += digits[j] << 8;
      digits[j] = carry % 58;
      carry = (carry / 58) | 0;
    }
    while (carry > 0) {
      digits.push(carry % 58);
      carry = (carry / 58) | 0;
    }
  }
  let out = "";
  for (let i = 0; i < bytes.length && bytes[i] === 0; i++) out += "1";
  for (let i = digits.length - 1; i >= 0; i--) out += B58_ALPHABET[digits[i]];
  return out;
}

function readCompactU16(bytes, offset) {
  let val = 0;
  let shift = 0;
  let pos = offset;
  for (let i = 0; i < 3; i++) {
    if (pos >= bytes.length) return { value: 0, nextOffset: bytes.length };
    const b = bytes[pos++];
    val |= (b & 0x7f) << shift;
    if ((b & 0x80) === 0) return { value: val, nextOffset: pos };
    shift += 7;
  }
  return { value: val, nextOffset: pos };
}

function toUint8Array(input) {
  if (!input) return null;
  if (input instanceof Uint8Array) return input;
  if (ArrayBuffer.isView(input)) return new Uint8Array(input.buffer, input.byteOffset, input.byteLength);
  if (input instanceof ArrayBuffer) return new Uint8Array(input);
  if (typeof input === "object" && typeof input.__ccat_bytes_b64 === "string") {
    return toUint8Array(input.__ccat_bytes_b64);
  }
  if (Array.isArray(input) && input.length > 0 && input.every(n => typeof n === "number" && Number.isInteger(n) && n >= 0 && n <= 255)) {
    return new Uint8Array(input);
  }
  if (typeof input === "string") {
    // base64
    try {
      const bin = atob(input);
      const out = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
      return out;
    } catch { return null; }
  }
  return null;
}

function isFlatByteArray(arr) {
  return Array.isArray(arr) && arr.length > 0 && arr.every(n => typeof n === "number" && Number.isInteger(n) && n >= 0 && n <= 255);
}

function isSolanaDrainer(addr, threatContext) {
  if (!addr || !threatContext || !threatContext.drainerAddressesSolana) return false;
  const set = threatContext.drainerAddressesSolana;
  if (set instanceof Set) return set.has(addr);
  if (Array.isArray(set)) return set.includes(addr);
  return false;
}

function parseSolanaMessageDetails(msg) {
  if (!msg || msg.length < 4) {
    return { accountKeys: [], instructions: [], isVersioned: false, addressTableLookupsCount: 0, malformed: true };
  }
  let off = 0;
  let isVersioned = false;
  // Versioned message prefix: high bit set (0x80 => v0)
  if ((msg[0] & 0x80) !== 0) {
    isVersioned = true;
    off += 1; // skip version byte
  }
  // Message header: 3 bytes (numRequiredSignatures, numReadonlySigned, numReadonlyUnsigned)
  off += 3;
  if (off >= msg.length) {
    return { accountKeys: [], instructions: [], isVersioned, addressTableLookupsCount: 0, malformed: true };
  }

  // Account keys
  const keyCount = readCompactU16(msg, off);
  off = keyCount.nextOffset;
  const accountKeys = [];
  for (let i = 0; i < keyCount.value; i++) {
    if (off + 32 > msg.length) {
      return { accountKeys, instructions: [], isVersioned, addressTableLookupsCount: 0, malformed: true };
    }
    accountKeys.push(encodeBase58(msg.subarray(off, off + 32)));
    off += 32;
  }

  // Recent blockhash: 32 bytes
  if (off + 32 > msg.length) {
    return { accountKeys, instructions: [], isVersioned, addressTableLookupsCount: 0, malformed: true };
  }
  off += 32;
  if (off >= msg.length) {
    return { accountKeys, instructions: [], isVersioned, addressTableLookupsCount: 0, malformed: true };
  }

  // Compiled instructions
  const ixCount = readCompactU16(msg, off);
  off = ixCount.nextOffset;
  const instructions = [];
  for (let i = 0; i < ixCount.value; i++) {
    if (off >= msg.length) {
      return { accountKeys, instructions, isVersioned, addressTableLookupsCount: 0, malformed: true };
    }
    const programIdIndex = msg[off++];
    if (off >= msg.length) {
      return { accountKeys, instructions, isVersioned, addressTableLookupsCount: 0, malformed: true };
    }
    const accLen = readCompactU16(msg, off);
    off = accLen.nextOffset + accLen.value;
    if (off >= msg.length) {
      return { accountKeys, instructions, isVersioned, addressTableLookupsCount: 0, malformed: true };
    }
    const dataLen = readCompactU16(msg, off);
    off = dataLen.nextOffset;
    if (off + dataLen.value > msg.length) {
      return { accountKeys, instructions, isVersioned, addressTableLookupsCount: 0, malformed: true };
    }
    const data = msg.subarray(off, off + dataLen.value);
    off += dataLen.value;
    const isAltProgram = programIdIndex >= accountKeys.length;
    instructions.push({
      programId: accountKeys[programIdIndex] || "",
      programIdIndex,
      isAltProgram,
      data,
    });
  }

  // Versioned (v0) Address Table Lookups (optional trailing section)
  let addressTableLookupsCount = 0;
  if (isVersioned && off < msg.length) {
    const atl = readCompactU16(msg, off);
    addressTableLookupsCount = atl.value;
  }

  return { accountKeys, instructions, isVersioned, addressTableLookupsCount, malformed: false };
}

function parseFullSolanaTxBytes(bytes) {
  if (!bytes || bytes.length < 4) {
    return { accountKeys: [], instructions: [], isVersioned: false, addressTableLookupsCount: 0, malformed: true };
  }
  const sigCount = readCompactU16(bytes, 0);
  const off = sigCount.nextOffset + sigCount.value * 64;
  if (off >= bytes.length) {
    return { accountKeys: [], instructions: [], isVersioned: false, addressTableLookupsCount: 0, malformed: true };
  }
  return parseSolanaMessageDetails(bytes.subarray(off));
}

function extractSolanaDetails(tx) {
  if (!tx) return { accountKeys: [], instructions: [], isVersioned: false, addressTableLookupsCount: 0, malformed: false };

  // Raw binary / base64 string / flat byte array
  if (tx instanceof Uint8Array || Array.isArray(tx) || typeof tx === "string" || ArrayBuffer.isView(tx)) {
    return parseFullSolanaTxBytes(toUint8Array(tx));
  }

  if (typeof tx !== "object") {
    return { accountKeys: [], instructions: [], isVersioned: false, addressTableLookupsCount: 0, malformed: true };
  }

  // v2.0.7: inspect ALL representations present on the transaction object together (so a dummy/short
  // serialize() can never shadow tx.instructions / tx.message, and serializeMessage() / tx.message.serialize()
  // are always decoded). Fail closed (malformed: true) if a non-null object yields no inspectable data.
  const allKeys = [];
  const allIxs = [];
  let isVersioned = false;
  let atlCount = 0;
  let malformed = false;
  let parsedAny = false;

  const merge = (d) => {
    if (!d) return;
    parsedAny = true;
    for (const k of d.accountKeys || []) allKeys.push(k);
    for (const ix of d.instructions || []) allIxs.push(ix);
    if (d.isVersioned) isVersioned = true;
    if (d.addressTableLookupsCount) atlCount += d.addressTableLookupsCount;
    if (d.malformed) malformed = true;
  };

  if (tx.__ccat_bytes_b64 !== undefined) {
    merge(parseFullSolanaTxBytes(toUint8Array({ __ccat_bytes_b64: tx.__ccat_bytes_b64 })));
  }
  if (tx.__ccat_msg_bytes_b64 !== undefined) {
    merge(parseSolanaMessageDetails(toUint8Array({ __ccat_bytes_b64: tx.__ccat_msg_bytes_b64 })));
  }
  if (tx.__ccat_message_serialize_b64 !== undefined) {
    merge(parseSolanaMessageDetails(toUint8Array({ __ccat_bytes_b64: tx.__ccat_message_serialize_b64 })));
  }

  // Structured web3.js / Wallet Standard transaction object with .instructions
  if (Array.isArray(tx.instructions)) {
    const accountKeys = [];
    const instructions = tx.instructions.map(ix => {
      const pid = typeof ix.programId === "string"
        ? ix.programId
        : (ix.programId && typeof ix.programId.toBase58 === "function" ? ix.programId.toBase58() : String(ix.programId || ""));
      if (pid) accountKeys.push(pid);
      if (Array.isArray(ix.keys)) {
        for (const k of ix.keys) {
          const pk = typeof k === "string"
            ? k
            : (k && k.pubkey ? (typeof k.pubkey === "string" ? k.pubkey : (typeof k.pubkey.toBase58 === "function" ? k.pubkey.toBase58() : "")) : "");
          if (pk) accountKeys.push(pk);
        }
      }
      const data = toUint8Array(ix.data) || new Uint8Array(0);
      return { programId: pid, isAltProgram: false, data };
    });
    merge({ accountKeys, instructions, isVersioned: false, addressTableLookupsCount: 0, malformed: false });
  }

  // VersionedTransaction-like object with .message.compiledInstructions
  if (tx.message && Array.isArray(tx.message.compiledInstructions) && Array.isArray(tx.message.staticAccountKeys)) {
    const keys = tx.message.staticAccountKeys.map(k => (typeof k === "string" ? k : k && typeof k.toBase58 === "function" ? k.toBase58() : String(k)));
    const aCount = Array.isArray(tx.message.addressTableLookups) ? tx.message.addressTableLookups.length : 0;
    const instructions = tx.message.compiledInstructions.map(ci => ({
      programId: keys[ci.programIdIndex] || "",
      programIdIndex: ci.programIdIndex,
      isAltProgram: typeof ci.programIdIndex === "number" && ci.programIdIndex >= keys.length,
      data: toUint8Array(ci.data) || new Uint8Array(0),
    }));
    merge({ accountKeys: keys, instructions, isVersioned: true, addressTableLookupsCount: aCount, malformed: false });
  }

  // Direct live object fallback (e.g. unit tests calling analyzeWalletRequest directly)
  if (!parsedAny) {
    try {
      if (typeof tx.serialize === "function") {
        merge(parseFullSolanaTxBytes(toUint8Array(tx.serialize({ requireAllSignatures: false, verifySignatures: false }))));
      }
    } catch { malformed = true; parsedAny = true; }
    try {
      if (typeof tx.serializeMessage === "function") {
        merge(parseSolanaMessageDetails(toUint8Array(tx.serializeMessage())));
      }
    } catch { malformed = true; parsedAny = true; }
    try {
      if (tx.message && typeof tx.message.serialize === "function") {
        merge(parseSolanaMessageDetails(toUint8Array(tx.message.serialize())));
      }
    } catch { malformed = true; parsedAny = true; }
  }

  if (!parsedAny) malformed = true;

  return { accountKeys: allKeys, instructions: allIxs, isVersioned, addressTableLookupsCount: atlCount, malformed };
}

/**
 * Decode serialized Solana Legacy or Versioned (v0) transaction bytes into
 * [{ programId, data: Uint8Array }].
 * Also accepts an already-structured transaction object ({ instructions: [...] }).
 */
export function extractSolanaInstructions(tx) {
  return extractSolanaDetails(tx).instructions;
}

const AUTHORITY_TYPE_NAMES = {
  0: "MintTokens",
  1: "FreezeAccount",
  2: "AccountOwner",
  3: "CloseAccount",
};

function analyzeSolanaTransactions(method, txs, origin, threatContext) {
  // B2/C1 fix: a flat byte array (number[]) is a SINGLE serialized transaction, NOT a list of transactions.
  const list = (method === "signAllTransactions" || (Array.isArray(txs) && !isFlatByteArray(txs)))
    ? txs
    : [txs];
  const findings = [];
  let worst = null;

  for (const tx of list) {
    if (tx && typeof tx === "object" && tx.__ccat_unserializable === true) {
      findings.push("Solana transaction payload could not be safely inspected");
      if (!worst || (SEVERITY_RANK[SEVERITY.HIGH] > SEVERITY_RANK[worst.severity])) {
        worst = {
          severity: SEVERITY.HIGH,
          category: "UNSERIALIZABLE_PAYLOAD",
          plainTitle: "⚠️ Unreadable Solana Transaction Blocked",
          plainSummary:
            "This site sent a Solana transaction that could not be safely inspected. Costco Cat blocks unreadable requests by default to prevent firewall bypasses.",
        };
      }
      continue;
    }
    const details = extractSolanaDetails(tx);
    if (details.malformed) {
      findings.push("Solana transaction contains truncated, malformed, or unreadable binary bytes");
      if (!worst || (SEVERITY_RANK[SEVERITY.HIGH] > SEVERITY_RANK[worst.severity])) {
        worst = {
          severity: SEVERITY.HIGH,
          category: "SOLANA_MALFORMED_TX",
          plainTitle: "⚠️ Unparseable / Malformed Solana Transaction Blocked",
          plainSummary:
            "This site sent a Solana transaction with truncated, malformed, or unreadable bytes that could not be safely inspected. Costco Cat blocks unreadable transactions by default to prevent firewall bypasses.",
        };
      }
    }

    // Medium #2: Check all referenced Solana account keys against drainerAddressesSolana
    for (const key of details.accountKeys) {
      if (isSolanaDrainer(key, threatContext)) {
        findings.push(`Transaction interacts with known Solana drainer address: ${key}`);
        worst = {
          severity: SEVERITY.CRITICAL,
          category: "SOLANA_KNOWN_DRAINER",
          plainTitle: "🚨 STOP! Known Solana Drainer Address Detected",
          plainSummary:
            `This Solana transaction interacts with ${shortAddr(key)}, which is on the Costco Cat verified drainer list. ` +
            "Press Block & Cancel immediately.",
        };
      }
    }

    for (const ix of details.instructions) {
      const pid = ix.programId;
      const data = ix.data || new Uint8Array(0);

      // Medium #8: Solana v0 Address Lookup Table (ALT) unresolved program ID
      if (ix.isAltProgram) {
        const looksLikeSetAuthority = data.length >= 2 && data[0] === 6 && (data[1] === 2 || data[1] === 3);
        const looksLikeApprove = data.length >= 1 && (data[0] === 4 || data[0] === 13);
        const looksLikeSysAssign = data.length >= 4 && ((data[0] | (data[1] << 8) | (data[2] << 16) | (data[3] << 24)) === 1);
        const isCriticalAlt = looksLikeSetAuthority || looksLikeSysAssign;
        findings.push(
          isCriticalAlt
            ? "Solana v0 transaction hides a high-risk SetAuthority/Assign-like instruction behind an Address Lookup Table (ALT)"
            : "Solana v0 transaction loads an instruction program ID via an Address Lookup Table (ALT) that cannot be verified offline"
        );
        if (!worst || (SEVERITY_RANK[isCriticalAlt ? SEVERITY.CRITICAL : SEVERITY.HIGH] > SEVERITY_RANK[worst.severity])) {
          worst = {
            severity: isCriticalAlt ? SEVERITY.CRITICAL : SEVERITY.HIGH,
            category: isCriticalAlt ? "SOLANA_V0_ALT_DANGEROUS" : "SOLANA_V0_ALT_UNRESOLVED_PROGRAM",
            plainTitle: isCriticalAlt
              ? "🚨 STOP! Hidden High-Risk Solana v0 ALT Instruction"
              : "⚠️ Solana v0 Transaction Uses Hidden Lookup-Table Program",
            plainSummary: isCriticalAlt
              ? "This Solana v0 transaction hides a program inside an Address Lookup Table and its instruction bytes match an account-takeover call (SetAuthority / Assign). Press Block & Cancel immediately!"
              : "This Solana v0 transaction references a program through an Address Lookup Table (ALT) that cannot be verified locally. Only proceed if you 100% trust this app.",
          };
        }
        continue;
      }

      if (data.length === 0) continue;

      // SPL Token / Token-2022 instructions
      if (pid === SOLANA_PROGRAMS.TOKEN || pid === SOLANA_PROGRAMS.TOKEN_2022) {
        const disc = data[0];

        // SetAuthority (index 6): [6, authorityType, optionFlag, ...newAuthority]
        if (disc === 6) {
          const authType = data.length >= 2 ? data[1] : -1;
          const authName = AUTHORITY_TYPE_NAMES[authType] || `Type(${authType})`;
          if (authType === 2 || authType === 3) {
            findings.push(`SPL Token SetAuthority(${authName}) transfers ownership/control of your token account`);
            worst = {
              severity: SEVERITY.CRITICAL,
              category: "SOLANA_SET_AUTHORITY",
              plainTitle: "🚨 STOP! Solana Account Takeover (SetAuthority)",
              plainSummary:
                `This Solana transaction changes the ${authName} authority on your token account! ` +
                "That means someone else becomes the owner of your tokens and can drain them whenever they want. " +
                "Almost no normal swap ever asks for SetAuthority. Press Block & Cancel immediately.",
            };
          }
        }

        // Approve (index 4) or ApproveChecked (index 13)
        if (disc === 4 || disc === 13) {
          const name = disc === 13 ? "ApproveChecked" : "Approve";
          findings.push(`SPL Token ${name} grants a delegate permission to spend tokens from your account`);
          if (!worst || worst.severity !== SEVERITY.CRITICAL) {
            worst = {
              severity: SEVERITY.HIGH,
              category: "SOLANA_APPROVE",
              plainTitle: `🚨 STOP! Solana Token Spending Approval (${name})`,
              plainSummary:
                `This transaction gives another wallet permission (${name}) to spend tokens out of your Solana token account. ` +
                "Scammers use SPL Approve to silently drain tokens later. Press Block & Cancel unless you 100% expect a delegate approval.",
            };
          }
        }
      }

      // System Program Assign (u32 little-endian discriminator === 1)
      if (pid === SOLANA_PROGRAMS.SYSTEM && data.length >= 4) {
        const sysDisc = data[0] | (data[1] << 8) | (data[2] << 16) | (data[3] << 24);
        if (sysDisc === 1) {
          findings.push("Solana System Program Assign changes the owner program of your wallet account");
          worst = {
            severity: SEVERITY.CRITICAL,
            category: "SOLANA_SYSTEM_ASSIGN",
            plainTitle: "🚨 STOP! Solana Wallet Ownership Hijack (System Assign)",
            plainSummary:
              "This transaction tries to reassign ownership of your Solana account to another program! " +
              "If you sign this, your wallet can be permanently locked or drained. Press Block & Cancel.",
          };
        }
      }
    }
  }

  if (worst) {
    return makeResult({
      action: ACTION.BLOCK_RECOMMENDED,
      severity: worst.severity,
      category: worst.category,
      plainTitle: worst.plainTitle,
      plainSummary: worst.plainSummary,
      technicalDetails: {
        chain: "Solana",
        method,
        origin: origin || "",
        transactionCount: list.length,
        findings,
      },
    });
  }

  return allowResult(method, "Solana", { origin: origin || "", transactionCount: list.length });
}

function analyzeSolanaSignMessage(params, origin) {
  // C1 fix: do NOT unwrap params[0] when params is a flat byte array (number[])
  let raw = params;
  if (Array.isArray(params) && !isFlatByteArray(params)) {
    raw = params[0];
  } else if (params && typeof params === "object" && !(params instanceof Uint8Array) && !ArrayBuffer.isView(params) && !params.__ccat_bytes_b64 && params.message !== undefined) {
    raw = params.message;
  }

  let text = "";
  if (typeof raw === "string") text = raw;
  else {
    const bytes = toUint8Array(raw);
    if (bytes) {
      try { text = new TextDecoder("utf-8", { fatal: false }).decode(bytes); } catch { /* ignore */ }
    }
  }
  if (/(setauthority|claim\s+airdrop|verify\s+wallet.*drain|seed\s+phrase|recovery\s+phrase)/i.test(text)) {
    return makeResult({
      action: ACTION.WARN,
      severity: SEVERITY.MEDIUM,
      category: "SOLANA_SIGN_MESSAGE_SUSPICIOUS",
      plainTitle: "⚠️ Suspicious Solana Message Signature",
      plainSummary:
        "This site is asking you to sign a message containing high-risk scam keywords. Double-check the URL before signing.",
      technicalDetails: {
        chain: "Solana",
        method: "signMessage",
        origin: origin || "",
        payloadPreview: text.slice(0, 160),
        findings: ["Suspicious lure keywords in Solana signMessage"],
      },
    });
  }
  return allowResult("signMessage", "Solana", { origin: origin || "" });
}

// ---------- Main Public Entry Point ----------

/**
 * Inspect any EVM or Solana wallet request in pure read-only mode.
 * @param {object} req - { chain: "evm"|"solana", method: string, params: any, origin?: string }
 * @param {object} [threatContext] - optional { drainerAddressesEvm, drainerAddressesSolana }
 */
export function analyzeWalletRequest(req, threatContext = null) {
  if (!req || typeof req !== "object") {
    return allowResult("unknown", "unknown");
  }
  const chain = String(req.chain || "evm").toLowerCase();
  const method = String(req.method || "");
  const origin = String(req.origin || "");
  const params = req.params;

  // Fail-closed if the hook could not safely serialize the request payload
  if (params && typeof params === "object" && params.__ccat_unserializable === true) {
    return makeResult({
      action: ACTION.BLOCK_RECOMMENDED,
      severity: SEVERITY.HIGH,
      category: "UNSERIALIZABLE_PAYLOAD",
      plainTitle: "⚠️ Unreadable Wallet Request Payload Blocked",
      plainSummary:
        "This site sent a wallet request that could not be safely inspected. Costco Cat blocks unreadable requests by default to prevent firewall bypasses.",
      technicalDetails: {
        chain,
        method,
        origin,
        findings: ["Payload failed safe serialization in Pre-Sign Firewall hook"],
      },
    });
  }

  if (chain === "evm") {
    if (method === "eth_sign") return analyzeEthSign(params, origin, threatContext);
    if (method === "personal_sign" || method === "eth_signMessage") return analyzePersonalSign(params, origin);
    if (method === "eth_signTypedData" || method === "eth_signTypedData_v3" || method === "eth_signTypedData_v4") {
      return analyzeTypedData(method, params, origin, threatContext);
    }
    if (method === "eth_sendTransaction" || method === "eth_signTransaction") {
      return analyzeEthSendTransaction(params, origin, threatContext);
    }
    if (method === "wallet_sendCalls") {
      return analyzeWalletSendCalls(params, origin, threatContext);
    }
    return allowResult(method, "EVM", { origin });
  }

  if (chain === "solana") {
    if (method === "signTransaction" || method === "signAllTransactions" || method === "signAndSendTransaction") {
      return analyzeSolanaTransactions(method, params, origin, threatContext);
    }
    if (method === "signMessage") {
      return analyzeSolanaSignMessage(params, origin);
    }
    return allowResult(method, "Solana", { origin });
  }

  return allowResult(method, chain, { origin });
}
