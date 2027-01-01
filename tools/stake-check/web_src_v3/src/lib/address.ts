import { decodeBase58 } from './base58.ts'

export const SYSTEM_PROGRAM_ID = '11111111111111111111111111111111'
export const STAKE_PROGRAM_ID = 'Stake11111111111111111111111111111111111111'
export const VOTE_PROGRAM_ID = 'Vote111111111111111111111111111111111111111'

export function normalizeAddressInput(raw: string): string {
  return raw.trim()
}

export function isValidSolanaAddress(raw: string): boolean {
  const value = normalizeAddressInput(raw)
  if (value.length < 32 || value.length > 44) return false
  const decoded = decodeBase58(value)
  return decoded !== null && decoded.length === 32
}

export function decodedByteLength(raw: string): number | null {
  const decoded = decodeBase58(normalizeAddressInput(raw))
  return decoded === null ? null : decoded.length
}

