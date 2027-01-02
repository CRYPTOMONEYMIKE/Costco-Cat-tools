import { decodeBase58, encodeBase58 } from "./base58";
import { bytesToHex, readU32LE, readU64LE, shortKey, U64_MAX } from "./bytes";
import {
  ATA_PROGRAM,
  COMPUTE_BUDGET_PROGRAM,
  JUPITER_V6_PROGRAM,
  KNOWN_MINTS,
  MEMO_PROGRAM,
  MEMO_PROGRAM_V1,
  METAPLEX_PROGRAM,
  programName,
  PUMPFUN_PROGRAM,
  RAYDIUM_AMM_PROGRAM,
  RAYDIUM_CLMM_PROGRAM,
  RAYDIUM_CPMM_PROGRAM,
  STAKE_PROGRAM,
  SYSTEM_PROGRAM,
  TOKEN_2022_PROGRAM,
  TOKEN_PROGRAM,
} from "./programs";
import type { ParsedInstruction } from "./types";

const SYSTEM_IX = [
  "CreateAccount",
  "Assign",
  "Transfer",
  "CreateAccountWithSeed",
  "AdvanceNonceAccount",
  "WithdrawNonceAccount",
  "InitializeNonceAccount",
  "AuthorizeNonceAccount",
  "Allocate",
  "AllocateWithSeed",
  "AssignWithSeed",
  "TransferWithSeed",
  "UpgradeNonceAccount",
] as const;

const TOKEN_IX = [
  "InitializeMint",
  "InitializeAccount",
  "InitializeMultisig",
  "Transfer",
  "Approve",
  "Revoke",
  "SetAuthority",
  "MintTo",
  "Burn",
  "CloseAccount",
  "FreezeAccount",
  "ThawAccount",
  "TransferChecked",
  "ApproveChecked",
  "MintToChecked",
  "BurnChecked",
  "InitializeAccount2",
  "SyncNative",
  "InitializeAccount3",
  "InitializeMultisig2",
  "InitializeMint2",
] as const;

const AUTHORITY_TYPES = ["Mint tokens", "Freeze account", "Account owner", "Close account"];

function lamportsToSol(lamports: bigint): string {
  const negative = lamports < 0n;
  const value = negative ? -lamports : lamports;
  const whole = value / 1_000_000_000n;
  const frac = (value % 1_000_000_000n).toString().padStart(9, "0").replace(/0+$/, "");
  return `${negative ? "-" : ""}${whole}${frac ? `.${frac}` : ""} SOL`;
}

function formatAmount(amount: bigint, decimals: number, symbol?: string): string {
  if (amount === U64_MAX) return `UNLIMITED${symbol ? ` ${symbol}` : ""}`;
  const base = 10n ** BigInt(decimals);
  const whole = amount / base;
  const frac = (amount % base).toString().padStart(decimals, "0").replace(/0+$/, "");
  const qty = `${whole}${frac ? `.${frac}` : ""}`;
  return symbol ? `${qty} ${symbol}` : qty;
}

function account(accounts: string[], index: number): string {
  return accounts[index] ?? `account[${index}]`;
}

function mintLabel(mint: string | undefined): { symbol?: string; decimals: number } {
  if (!mint) return { decimals: 0 };
  return KNOWN_MINTS[mint] ?? { decimals: 0 };
}

function result(
  partial: Omit<ParsedInstruction, "programName" | "dataBase58">,
): ParsedInstruction {
  return {
    ...partial,
    programName: programName(partial.programId),
    dataBase58: encodeBase58(partial.data),
  };
}

function parseSystem(
  base: Omit<ParsedInstruction, "kind" | "title" | "explanation" | "risk" | "fields" | "programName" | "dataBase58">,
): ParsedInstruction {
  const data = base.data;
  if (data.length < 4) {
    return result({
      ...base,
      kind: "unknown",
      title: "System instruction",
      explanation: "This System Program instruction is too short to decode.",
      risk: "info",
      fields: {},
    });
  }
  const [ix] = readU32LE(data, 0);
  const name = SYSTEM_IX[ix] ?? `Unknown(${ix})`;
  const accounts = base.accounts;

  if (name === "Transfer" && data.length >= 12) {
    const [lamports] = readU64LE(data, 4);
    return result({
      ...base,
      kind: "system.transfer",
      title: "Transfer SOL",
      explanation: `Moves ${lamportsToSol(lamports)} from ${shortKey(account(accounts, 0))} to ${shortKey(account(accounts, 1))}. Check that you meant to send this amount to this address.`,
      risk: null,
      fields: {
        from: account(accounts, 0),
        to: account(accounts, 1),
        lamports: lamports.toString(),
        sol: lamportsToSol(lamports),
      },
    });
  }

  if (name === "Assign" && data.length >= 36) {
    const owner = encodeBase58(data.slice(4, 36));
    return result({
      ...base,
      kind: "system.assign",
      title: "Assign account owner — TAKEOVER RISK",
      explanation: `Changes who owns account ${shortKey(account(accounts, 0))} to program ${shortKey(owner)}. If this is your wallet, a drainer can take control of it. Do not sign.`,
      risk: "critical",
      fields: { account: account(accounts, 0), newOwner: owner },
    });
  }

  if (name === "AssignWithSeed") {
    return result({
      ...base,
      kind: "system.assignWithSeed",
      title: "Assign account owner with seed — TAKEOVER RISK",
      explanation: "AssignWithSeed can change the owner of an account. Treat this like a wallet takeover unless you fully understand it.",
      risk: "critical",
      fields: {},
    });
  }

  if (name === "AuthorizeNonceAccount" && data.length >= 36) {
    const authorized = encodeBase58(data.slice(4, 36));
    return result({
      ...base,
      kind: "system.authorizeNonce",
      title: "Authorize durable nonce — DELAYED DRAIN TRAP",
      explanation: `Gives ${shortKey(authorized)} control of durable nonce ${shortKey(account(accounts, 0))}. A drainer can wait and empty the wallet hours later, even after you think the session is over.`,
      risk: "critical",
      fields: { nonceAccount: account(accounts, 0), newAuthority: authorized },
    });
  }

  if (name === "CreateAccount" && data.length >= 52) {
    const [lamports] = readU64LE(data, 4);
    const [space] = readU64LE(data, 12);
    const owner = encodeBase58(data.slice(20, 52));
    return result({
      ...base,
      kind: "system.createAccount",
      title: "Create account",
      explanation: `Creates a new account funded with ${lamportsToSol(lamports)} and owned by ${shortKey(owner)}.`,
      risk: null,
      fields: {
        from: account(accounts, 0),
        newAccount: account(accounts, 1),
        lamports: lamports.toString(),
        space: space.toString(),
        owner,
      },
    });
  }

  if (name === "AdvanceNonceAccount") {
    return result({
      ...base,
      kind: "system.advanceNonce",
      title: "Advance durable nonce",
      explanation: "Advances a durable nonce. This is normal for offline signing, but it is also used in delayed-drain traps. Check the other instructions.",
      risk: "info",
      fields: { nonceAccount: account(accounts, 0) },
    });
  }

  if (name === "TransferWithSeed" && data.length >= 12) {
    const [lamports] = readU64LE(data, 4);
    return result({
      ...base,
      kind: "system.transferWithSeed",
      title: "Transfer SOL with seed",
      explanation: `Moves ${lamportsToSol(lamports)} using a seeded address. Verify the destination.`,
      risk: null,
      fields: { lamports: lamports.toString(), sol: lamportsToSol(lamports) },
    });
  }

  if (name === "WithdrawNonceAccount" && data.length >= 12) {
    const [lamports] = readU64LE(data, 4);
    return result({
      ...base,
      kind: "system.withdrawNonce",
      title: "Withdraw from nonce account",
      explanation: `Withdraws ${lamportsToSol(lamports)} from a nonce account. Confirm the destination is yours.`,
      risk: "high",
      fields: { lamports: lamports.toString() },
    });
  }

  return result({
    ...base,
    kind: `system.${name}`,
    title: `System: ${name}`,
    explanation: `System Program instruction ${name}. Read the accounts carefully before signing.`,
    risk: name === "InitializeNonceAccount" ? "info" : null,
    fields: {},
  });
}

function parseToken(
  base: Omit<ParsedInstruction, "kind" | "title" | "explanation" | "risk" | "fields" | "programName" | "dataBase58">,
  token2022: boolean,
): ParsedInstruction {
  const data = base.data;
  const label = token2022 ? "Token-2022" : "SPL Token";
  if (data.length < 1) {
    return result({
      ...base,
      kind: "unknown",
      title: `${label} instruction`,
      explanation: "This token instruction is empty.",
      risk: "info",
      fields: {},
    });
  }
  const ix = data[0];
  const name = TOKEN_IX[ix] ?? `Unknown(${ix})`;
  const accounts = base.accounts;

  if ((name === "Transfer" && data.length >= 9) || (name === "TransferChecked" && data.length >= 10)) {
    const [amount] = readU64LE(data, 1);
    const decimals = name === "TransferChecked" ? data[9] : 0;
    const mint = name === "TransferChecked" ? account(accounts, 1) : undefined;
    const known = mintLabel(mint);
    const dest = name === "TransferChecked" ? account(accounts, 2) : account(accounts, 1);
    const source = account(accounts, 0);
    return result({
      ...base,
      kind: name === "TransferChecked" ? "token.transferChecked" : "token.transfer",
      title: `Transfer ${label}`,
      explanation: `Moves ${formatAmount(amount, name === "TransferChecked" ? decimals : known.decimals, known.symbol)} tokens from ${shortKey(source)} to ${shortKey(dest)}.`,
      risk: null,
      fields: {
        source,
        destination: dest,
        amount: amount.toString(),
        mint: mint ?? "",
      },
    });
  }

  if ((name === "Approve" && data.length >= 9) || (name === "ApproveChecked" && data.length >= 10)) {
    const [amount] = readU64LE(data, 1);
    const decimals = name === "ApproveChecked" ? data[9] : 0;
    const mint = name === "ApproveChecked" ? account(accounts, 1) : undefined;
    const known = mintLabel(mint);
    const delegate = name === "ApproveChecked" ? account(accounts, 2) : account(accounts, 1);
    const unlimited = amount === U64_MAX;
    return result({
      ...base,
      kind: name === "ApproveChecked" ? "token.approveChecked" : "token.approve",
      title: unlimited ? "Unlimited token delegate — HIGH RISK" : "Token delegate — HIGH RISK",
      explanation: `Lets ${shortKey(delegate)} spend ${formatAmount(amount, name === "ApproveChecked" ? decimals : known.decimals, known.symbol)} from token account ${shortKey(account(accounts, 0))} later, without asking you again. Drainers use this to empty USDC and other tokens after you leave the site.`,
      risk: "high",
      fields: {
        source: account(accounts, 0),
        delegate,
        amount: amount.toString(),
        unlimited: unlimited ? "yes" : "no",
        mint: mint ?? "",
      },
    });
  }

  if (name === "SetAuthority" && data.length >= 2) {
    const authorityType = data[1];
    const hasNew = data[2] === 1;
    const newAuthority = hasNew && data.length >= 35 ? encodeBase58(data.slice(3, 35)) : "(cleared)";
    const typeLabel = AUTHORITY_TYPES[authorityType] ?? `type ${authorityType}`;
    return result({
      ...base,
      kind: "token.setAuthority",
      title: "Set token authority — TAKEOVER RISK",
      explanation: `Changes the ${typeLabel.toLowerCase()} of ${shortKey(account(accounts, 0))} to ${shortKey(newAuthority)}. This can hand your tokens or mint to someone else. Do not sign unless you started this change yourself.`,
      risk: "critical",
      fields: {
        target: account(accounts, 0),
        authorityType: typeLabel,
        newAuthority,
      },
    });
  }

  if (name === "CloseAccount") {
    return result({
      ...base,
      kind: "token.closeAccount",
      title: "Close token account — HIGH RISK",
      explanation: `Closes token account ${shortKey(account(accounts, 0))} and sends leftover rent SOL to ${shortKey(account(accounts, 1))}. If the destination is not your wallet, this can steal funds.`,
      risk: "high",
      fields: {
        account: account(accounts, 0),
        destination: account(accounts, 1),
        owner: account(accounts, 2),
      },
    });
  }

  if ((name === "Burn" && data.length >= 9) || (name === "BurnChecked" && data.length >= 10)) {
    const [amount] = readU64LE(data, 1);
    return result({
      ...base,
      kind: "token.burn",
      title: "Burn tokens",
      explanation: `Destroys ${amount.toString()} tokens from ${shortKey(account(accounts, 0))}. Burned tokens cannot be recovered.`,
      risk: "high",
      fields: { account: account(accounts, 0), amount: amount.toString() },
    });
  }

  return result({
    ...base,
    kind: `token.${name}`,
    title: `${label}: ${name}`,
    explanation: `${label} instruction ${name}.`,
    risk: name === "Revoke" ? null : null,
    fields: {},
  });
}

function parseCompute(
  base: Omit<ParsedInstruction, "kind" | "title" | "explanation" | "risk" | "fields" | "programName" | "dataBase58">,
): ParsedInstruction {
  const data = base.data;
  const ix = data[0] ?? -1;
  if (ix === 2 && data.length >= 5) {
    const units = data[1] | (data[2] << 8) | (data[3] << 16) | (data[4] << 24);
    return result({
      ...base,
      kind: "compute.unitLimit",
      title: "Set compute unit limit",
      explanation: `Asks the network for up to ${units >>> 0} compute units. This is a fee setting, not a transfer.`,
      risk: null,
      fields: { units: String(units >>> 0) },
    });
  }
  if (ix === 3 && data.length >= 9) {
    const [price] = readU64LE(data, 1);
    const extreme = price >= 1_000_000n;
    return result({
      ...base,
      kind: "compute.unitPrice",
      title: extreme ? "Extreme priority fee" : "Set priority fee",
      explanation: extreme
        ? `Sets a very high priority fee of ${price.toString()} micro-lamports per compute unit. You could overpay a lot just to land this transaction.`
        : `Sets a priority fee of ${price.toString()} micro-lamports per compute unit.`,
      risk: extreme ? "high" : null,
      fields: { microLamports: price.toString() },
    });
  }
  return result({
    ...base,
    kind: "compute.other",
    title: "Compute budget",
    explanation: "Adjusts compute budget settings for this transaction.",
    risk: null,
    fields: {},
  });
}

function parseStake(
  base: Omit<ParsedInstruction, "kind" | "title" | "explanation" | "risk" | "fields" | "programName" | "dataBase58">,
): ParsedInstruction {
  if (base.data.length < 4) {
    return result({
      ...base,
      kind: "stake.unknown",
      title: "Stake instruction",
      explanation: "Could not decode this stake instruction.",
      risk: "info",
      fields: {},
    });
  }
  const [ix] = readU32LE(base.data, 0);
  if (ix === 1 || ix === 8 || ix === 10 || ix === 11) {
    return result({
      ...base,
      kind: "stake.authorize",
      title: "Stake authorize — HIGH RISK",
      explanation: "Changes who can control a stake account. If this is your stake, a stranger could take it over.",
      risk: "high",
      fields: { stakeAccount: account(base.accounts, 0) },
    });
  }
  if (ix === 4) {
    const lamports = base.data.length >= 12 ? readU64LE(base.data, 4)[0] : 0n;
    return result({
      ...base,
      kind: "stake.withdraw",
      title: "Stake withdraw — HIGH RISK",
      explanation: `Withdraws ${lamportsToSol(lamports)} from a stake account. Confirm the destination is yours.`,
      risk: "high",
      fields: { lamports: lamports.toString() },
    });
  }
  return result({
    ...base,
    kind: `stake.${ix}`,
    title: "Stake instruction",
    explanation: "This instruction talks to the Stake Program. Check amounts and authorities.",
    risk: null,
    fields: {},
  });
}

function parseMemo(
  base: Omit<ParsedInstruction, "kind" | "title" | "explanation" | "risk" | "fields" | "programName" | "dataBase58">,
): ParsedInstruction {
  const text = new TextDecoder().decode(base.data);
  return result({
    ...base,
    kind: "memo",
    title: "Memo note",
    explanation: `On-chain note: “${text}”. A memo cannot give you tokens by itself. Scams often hide a drain behind a friendly memo.`,
    risk: null,
    fields: { memo: text },
  });
}

function parseKnownProgram(
  base: Omit<ParsedInstruction, "kind" | "title" | "explanation" | "risk" | "fields" | "programName" | "dataBase58">,
  title: string,
  explanation: string,
  kind: string,
): ParsedInstruction {
  return result({
    ...base,
    kind,
    title,
    explanation,
    risk: null,
    fields: { dataHex: bytesToHex(base.data.slice(0, 16)) },
  });
}

export function parseInstruction(input: {
  index: number;
  inner?: boolean;
  parentIndex?: number;
  programId: string;
  accounts: string[];
  data: Uint8Array;
}): ParsedInstruction {
  const base = {
    index: input.index,
    inner: Boolean(input.inner),
    parentIndex: input.parentIndex,
    programId: input.programId,
    accounts: input.accounts,
    data: input.data,
  };

  if (input.programId === SYSTEM_PROGRAM) return parseSystem(base);
  if (input.programId === TOKEN_PROGRAM) return parseToken(base, false);
  if (input.programId === TOKEN_2022_PROGRAM) return parseToken(base, true);
  if (input.programId === COMPUTE_BUDGET_PROGRAM) return parseCompute(base);
  if (input.programId === STAKE_PROGRAM) return parseStake(base);
  if (input.programId === MEMO_PROGRAM || input.programId === MEMO_PROGRAM_V1) return parseMemo(base);
  if (input.programId === ATA_PROGRAM) {
    return parseKnownProgram(
      base,
      "Associated token account",
      "Creates or recovers a token account so a wallet can hold a token. This is common and usually low risk.",
      "ata",
    );
  }
  if (input.programId === JUPITER_V6_PROGRAM) {
    return parseKnownProgram(
      base,
      "Jupiter swap",
      "Jupiter route instruction. A normal swap still moves tokens, so check the amounts you send and receive. Watch for hidden approve or set-authority instructions next to the swap.",
      "jupiter.swap",
    );
  }
  if (
    input.programId === RAYDIUM_AMM_PROGRAM ||
    input.programId === RAYDIUM_CLMM_PROGRAM ||
    input.programId === RAYDIUM_CPMM_PROGRAM
  ) {
    return parseKnownProgram(
      base,
      "Raydium swap or liquidity",
      "Raydium program instruction. Confirm the tokens and amounts before signing.",
      "raydium",
    );
  }
  if (input.programId === PUMPFUN_PROGRAM) {
    return parseKnownProgram(
      base,
      "Pump.fun trade",
      "Pump.fun buy or sell instruction. Meme-coin trades can move fast; check the token mint and spend amount.",
      "pumpfun",
    );
  }
  if (input.programId === METAPLEX_PROGRAM) {
    return parseKnownProgram(
      base,
      "Metaplex NFT instruction",
      "Metaplex metadata instruction. NFT sales should not change your wallet owner or token authorities.",
      "metaplex",
    );
  }

  return result({
    ...base,
    kind: "unknown",
    title: programName(input.programId),
    explanation: `Calls program ${shortKey(input.programId)}. This decoder does not fully know this program, so read every account and any inner token instructions.`,
    risk: "info",
    fields: { dataHex: bytesToHex(input.data.slice(0, 24)) },
  });
}

export function decodeInstructionData(dataBase58: string): Uint8Array {
  try {
    return decodeBase58(dataBase58);
  } catch {
    return new Uint8Array();
  }
}

export function formatSol(lamports: bigint): string {
  return lamportsToSol(lamports);
}

export function formatTokenAmount(amount: bigint, decimals: number, symbol?: string): string {
  return formatAmount(amount, decimals, symbol);
}
