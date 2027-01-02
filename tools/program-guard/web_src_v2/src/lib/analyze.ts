import { isSolanaPubkey } from './base58.ts'
import {
  classifyAuthorityAccount,
  classifyLoader,
  describeNonProgram,
  extractProgramDataAddress,
  extractProgramDataHeader,
  isNonUpgradeableLoader,
} from './classify.ts'
import { inspectSecretInput } from './secretGuard.ts'
import { isAbortErrorPublic, RpcUnavailableError, type SolanaRpcClient } from './rpc.ts'
import type { AnalysisResult } from './types.ts'

export type AnalyzeOptions = {
  rpc: SolanaRpcClient
  signal: AbortSignal
  programLabel?: string | null
}

function rpcFailure(programId: string | null, detail?: string): AnalysisResult {
  return {
    ok: false,
    source: 'live',
    verdict: 'rpc-unavailable',
    title: "Couldn't Check (RPC Unavailable)",
    kidSummary:
      "The public Solana servers did not answer in time, so this tool cannot say whether the program is frozen or upgradeable. Try again in a minute. A failed check is never treated as Immutable.",
    programId,
    notes: detail ? [detail] : ['Both public RPC endpoints failed or timed out.'],
  }
}

export async function analyzeProgram(rawInput: string, options: AnalyzeOptions): Promise<AnalysisResult> {
  const secret = inspectSecretInput(rawInput)
  if (secret.blocked) {
    return {
      ok: false,
      source: 'live',
      verdict: 'secret-blocked',
      title: 'Secret blocked',
      kidSummary: secret.message,
      programId: null,
      notes: ['No network request was made.'],
    }
  }

  const programId = rawInput.trim()
  if (!isSolanaPubkey(programId)) {
    return {
      ok: false,
      source: 'live',
      verdict: 'invalid-input',
      title: 'That is not a Program ID',
      kidSummary:
        'A Solana Program ID is a public address: usually 32 to 44 letters and numbers. Check for typos, then try again. This is a public address, never a seed phrase.',
      programId: programId || null,
      notes: ['Base58 validation failed, so no RPC call was made.'],
    }
  }

  try {
    const programAccount = await options.rpc.getAccountInfo(programId, options.signal)
    if (programAccount === null) {
      return {
        ok: true,
        source: 'live',
        verdict: 'not-found',
        title: 'No account found',
        kidSummary:
          'Nothing is stored at this address on Solana mainnet. Double-check the Program ID. An unused address is not a frozen program.',
        programId,
        programLabel: options.programLabel ?? null,
        executable: null,
        bpfLoader: null,
        loaderKind: null,
        programData: null,
        upgradeAuthority: null,
        authority: null,
        lastUpgradedSlot: null,
        lastUpgradedUnix: null,
        notes: ['getAccountInfo returned null.'],
      }
    }

    if (!programAccount.executable) {
      return {
        ok: true,
        source: 'live',
        verdict: 'not-program',
        title: 'Not a Solana program',
        kidSummary: describeNonProgram(programAccount),
        programId,
        programLabel: options.programLabel ?? null,
        executable: false,
        bpfLoader: programAccount.owner,
        loaderKind: classifyLoader(programAccount.owner),
        programData: null,
        upgradeAuthority: null,
        authority: null,
        lastUpgradedSlot: null,
        lastUpgradedUnix: null,
        notes: ['The account exists, but executable is false.'],
      }
    }

    const loaderKind = classifyLoader(programAccount.owner)
    if (isNonUpgradeableLoader(loaderKind) || loaderKind === 'other') {
      const frozen = isNonUpgradeableLoader(loaderKind)
      return {
        ok: true,
        source: 'live',
        verdict: frozen ? 'immutable' : 'not-program',
        title: frozen ? 'Immutable (Frozen Forever)' : 'Not a standard upgradeable program',
        kidSummary: frozen
          ? 'This program is locked by a non-upgradeable loader. Nobody can swap in new code later. The rules you see now are the rules that stay.'
          : 'This account is executable, but it is not owned by the usual Solana program loaders. Treat the result carefully and inspect the owner program in the forensics panel.',
        programId,
        programLabel: options.programLabel ?? null,
        executable: true,
        bpfLoader: programAccount.owner,
        loaderKind,
        programData: null,
        upgradeAuthority: null,
        authority: null,
        lastUpgradedSlot: null,
        lastUpgradedUnix: null,
        notes: frozen
          ? ['Owner is a non-upgradeable loader, so there is no upgrade authority.']
          : [`Unexpected executable owner: ${programAccount.owner}`],
      }
    }

    const programDataAddress = extractProgramDataAddress(programAccount)
    if (!programDataAddress) {
      return rpcFailure(programId, 'The program account did not include a programData address.')
    }

    const programDataAccount = await options.rpc.getAccountInfo(programDataAddress, options.signal, {
      offset: 0,
      length: 45,
    })
    if (programDataAccount === null) {
      return rpcFailure(programId, 'The programData account could not be loaded.')
    }

    const header = extractProgramDataHeader(programDataAccount)
    if (!header) {
      return rpcFailure(programId, 'The programData account could not be parsed.')
    }

    const lastUpgradedUnix = await options.rpc.getBlockTime(header.slot, options.signal)

    if (header.authority === null) {
      return {
        ok: true,
        source: 'live',
        verdict: 'immutable',
        title: 'Immutable (Frozen Forever)',
        kidSummary:
          'The upgrade authority was removed. Nobody can rewrite this program later — not a developer, not a company, not a wallet. The code is frozen forever.',
        programId,
        programLabel: options.programLabel ?? null,
        executable: true,
        bpfLoader: programAccount.owner,
        loaderKind,
        programData: programDataAddress,
        upgradeAuthority: null,
        authority: null,
        lastUpgradedSlot: header.slot,
        lastUpgradedUnix,
        notes: ['programData.authority is null.'],
      }
    }

    const authorityAccount = await options.rpc.getAccountInfo(header.authority, options.signal)
    const authority = classifyAuthorityAccount(header.authority, authorityAccount)
    const walletAdmin = authority.kind === 'single-wallet'

    return {
      ok: true,
      source: 'live',
      verdict: walletAdmin ? 'upgradeable-wallet' : 'upgradeable-program',
      title: walletAdmin
        ? 'Upgradeable (Single Wallet Admin — Caution)'
        : 'Upgradeable (Program-Controlled Admin)',
      kidSummary: walletAdmin
        ? 'This program can still be changed, and one wallet holds the admin key. That wallet could rewrite the app tomorrow. Only use it if you trust that key holder and you understand the risk.'
        : authority.summary,
      programId,
      programLabel: options.programLabel ?? null,
      executable: true,
      bpfLoader: programAccount.owner,
      loaderKind,
      programData: programDataAddress,
      upgradeAuthority: header.authority,
      authority,
      lastUpgradedSlot: header.slot,
      lastUpgradedUnix,
      notes: [
        'The program is still upgradeable.',
        walletAdmin
          ? 'Admin is an on-curve address owned by the System Program, or an unfunded on-curve address.'
          : authority.kind === 'off-curve-pda'
            ? 'Admin is an off-curve PDA with no private key.'
            : 'Admin account is owned by another on-chain program.',
      ],
    }
  } catch (error) {
    if (options.signal.aborted || isAbortErrorPublic(error)) {
      throw error
    }
    const detail = error instanceof RpcUnavailableError ? error.message : 'RPC unavailable'
    return rpcFailure(programId, detail)
  }
}

