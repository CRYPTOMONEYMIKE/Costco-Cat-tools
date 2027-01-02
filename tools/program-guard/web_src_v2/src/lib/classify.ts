import {
  BPF_LOADER_1,
  BPF_LOADER_2,
  BPF_LOADER_UPGRADEABLE,
  NATIVE_LOADER,
  SPL_GOVERNANCE,
  SQUADS_V3,
  SQUADS_V4,
  SYSTEM_PROGRAM,
} from './constants.ts'
import { decodeBase58, encodeBase58 } from './base58.ts'
import { isOnCurveAddress } from './ed25519.ts'
import type { AccountSnapshot, AuthorityKind, AuthorityReport, LoaderKind } from './types.ts'

export function classifyLoader(owner: string): LoaderKind {
  if (owner === BPF_LOADER_UPGRADEABLE) return 'upgradeable'
  if (owner === BPF_LOADER_2) return 'bpf-loader-2'
  if (owner === BPF_LOADER_1) return 'bpf-loader-1'
  if (owner === NATIVE_LOADER) return 'native'
  return 'other'
}

export function isNonUpgradeableLoader(kind: LoaderKind): boolean {
  return kind === 'bpf-loader-2' || kind === 'bpf-loader-1' || kind === 'native'
}

function asRecord(value: unknown): Record<string, unknown> | null {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return null
  return value as Record<string, unknown>
}

function parsedInfo(data: unknown): { type: string | null; info: Record<string, unknown> | null } {
  const record = asRecord(data)
  if (!record) return { type: null, info: null }
  const parsed = asRecord(record.parsed)
  if (!parsed) return { type: null, info: null }
  const type = typeof parsed.type === 'string' ? parsed.type : null
  const info = asRecord(parsed.info)
  return { type, info }
}

function rawAccountBytes(data: unknown): Uint8Array | null {
  if (Array.isArray(data) && typeof data[0] === 'string') {
    try {
      const binary = atob(data[0])
      const bytes = new Uint8Array(binary.length)
      for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i)
      return bytes
    } catch {
      return null
    }
  }
  const record = asRecord(data)
  if (record && Array.isArray(record.data) && typeof record.data[0] === 'string') {
    return rawAccountBytes(record.data)
  }
  return null
}

export function extractProgramDataAddress(account: AccountSnapshot): string | null {
  const parsed = parsedInfo(account.data)
  if (parsed.type === 'program' && parsed.info && typeof parsed.info.programData === 'string') {
    return parsed.info.programData
  }

  const bytes = rawAccountBytes(account.data)
  if (!bytes || bytes.length < 36) return null
  const b0 = bytes[0]
  const b1 = bytes[1]
  const b2 = bytes[2]
  const b3 = bytes[3]
  if (b0 === undefined || b1 === undefined || b2 === undefined || b3 === undefined) return null
  const state = b0 | (b1 << 8) | (b2 << 16) | (b3 << 24)
  if (state !== 2) return null
  return encodeBase58(bytes.slice(4, 36))
}

export type ProgramDataHeader = {
  slot: number
  authority: string | null
}

export function extractProgramDataHeader(account: AccountSnapshot): ProgramDataHeader | null {
  const parsed = parsedInfo(account.data)
  if (parsed.type === 'programData' && parsed.info) {
    const slotValue = parsed.info.slot
    const slot = typeof slotValue === 'number' ? slotValue : Number(slotValue)
    if (!Number.isFinite(slot)) return null
    const authorityRaw = parsed.info.authority
    const authority =
      authorityRaw === null || authorityRaw === undefined
        ? null
        : typeof authorityRaw === 'string'
          ? authorityRaw
          : null
    return { slot, authority }
  }

  const bytes = rawAccountBytes(account.data)
  if (!bytes || bytes.length < 13) return null
  const b0 = bytes[0]
  const b1 = bytes[1]
  const b2 = bytes[2]
  const b3 = bytes[3]
  if (b0 === undefined || b1 === undefined || b2 === undefined || b3 === undefined) return null
  const state = b0 | (b1 << 8) | (b2 << 16) | (b3 << 24)
  if (state !== 3) return null

  let slot = 0
  for (let i = 0; i < 8; i += 1) {
    const part = bytes[4 + i]
    if (part === undefined) return null
    slot += part * 2 ** (8 * i)
  }

  const option = bytes[12]
  if (option === 0) return { slot, authority: null }
  if (option !== 1 || bytes.length < 45) return null
  return { slot, authority: encodeBase58(bytes.slice(13, 45)) }
}

export function describeNonProgram(account: AccountSnapshot): string {
  const parsed = parsedInfo(account.data)
  if (parsed.type === 'mint') {
    return 'This address is a token mint, not an executable Solana program. Token mints hold supply rules, but they are not the app code itself. Paste the Program ID of the app you want to inspect.'
  }
  if (parsed.type === 'account') {
    return 'This address is a token account, not an executable Solana program. Paste the Program ID of the app or vault you want to inspect.'
  }
  if (account.owner === SYSTEM_PROGRAM) {
    return 'This address looks like a wallet, not an executable Solana program. Wallets hold SOL. Programs hold app code. Paste the Program ID of the app you want to inspect.'
  }
  return 'This address is a Solana account, but it is not an executable program. Beginners often paste a wallet or token mint by mistake. Look for the Program ID in the app docs or explorer, then try again.'
}

const PDA_SUMMARY =
  'This upgrade authority is an off-curve Program Derived Address (PDA). A PDA has no private key, so it is not a single wallet. PDAs are commonly a multisig vault or governance treasury. You should still verify which program or multisig controls it.'

function classifySystemOrMissingAuthority(
  authority: string,
  account: AccountSnapshot | null,
): AuthorityReport {
  const onCurve = isOnCurveAddress(authority)
  if (!onCurve) {
    return {
      address: authority,
      kind: 'off-curve-pda',
      ownerProgram: account?.owner ?? null,
      accountExists: account !== null,
      recognizedName: null,
      summary: PDA_SUMMARY,
    }
  }

  if (account === null) {
    return {
      address: authority,
      kind: 'single-wallet',
      ownerProgram: null,
      accountExists: false,
      recognizedName: null,
      summary:
        'This upgrade authority address has no on-chain account yet. That often means a single wallet that has not been funded. Treat it as one-key risk until you verify who holds the key.',
    }
  }

  return {
    address: authority,
    kind: 'single-wallet',
    ownerProgram: SYSTEM_PROGRAM,
    accountExists: true,
    recognizedName: null,
    summary: 'One wallet can rewrite this program\'s code.',
  }
}

export function classifyAuthorityAccount(
  authority: string,
  account: AccountSnapshot | null,
): AuthorityReport {
  if (account === null || account.owner === SYSTEM_PROGRAM) {
    return classifySystemOrMissingAuthority(authority, account)
  }

  const recognized = recognizedAuthorityProgram(account.owner)
  if (recognized) {
    return {
      address: authority,
      kind: recognized.kind,
      ownerProgram: account.owner,
      accountExists: true,
      recognizedName: recognized.name,
      summary: `This upgrade authority is owned by ${recognized.name}, a recognized on-chain admin program. That is stronger than a single wallet, but you should still verify who controls that program.`,
    }
  }

  return {
    address: authority,
    kind: 'program-controlled',
    ownerProgram: account.owner,
    accountExists: true,
    recognizedName: null,
    summary:
      'Controlled by an on-chain program (often a multisig or governance) — not a single wallet, though you should still verify who controls that program.',
  }
}

export function recognizedAuthorityProgram(
  owner: string,
): { kind: AuthorityKind; name: string } | null {
  if (owner === SQUADS_V4) return { kind: 'recognized-squads-v4', name: 'Squads v4' }
  if (owner === SQUADS_V3) return { kind: 'recognized-squads-v3', name: 'Squads v3' }
  if (owner === SPL_GOVERNANCE) return { kind: 'recognized-spl-governance', name: 'SPL Governance' }
  return null
}

export function loaderLabel(kind: LoaderKind, owner: string): string {
  if (kind === 'upgradeable') return 'Upgradeable BPF Loader'
  if (kind === 'bpf-loader-2') return 'BPF Loader 2 (non-upgradeable)'
  if (kind === 'bpf-loader-1') return 'BPF Loader 1 (non-upgradeable)'
  if (kind === 'native') return 'Native Loader (built-in, non-upgradeable)'
  return owner
}

export function isLikelyProgramId(value: string): boolean {
  return decodeBase58(value.trim())?.length === 32
}

