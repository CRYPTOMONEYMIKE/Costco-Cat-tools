import { isBase58SecretKey } from './base58.ts'

export type SecretKind = 'seed-phrase' | 'json-keypair' | 'base58-private-key' | 'hex-private-key'

export type SecretGuardResult =
  | { blocked: false }
  | { blocked: true; kind: SecretKind; message: string }

const SECRET_WARNING =
  'That looks like a secret (a seed phrase or private key). This checker never needs secrets. The field was cleared and nothing was sent. Never paste a seed phrase or private key into any website.'

function wordsOf(value: string): string[] {
  return value
    .trim()
    .split(/[\s,]+/)
    .map((word) => word.trim())
    .filter((word) => word.length > 0)
}

function looksLikeSeedPhrase(value: string): boolean {
  const words = wordsOf(value)
  if (words.length < 12 || words.length > 24) return false
  return words.every((word) => /^[A-Za-z]+$/.test(word) && word.length >= 2 && word.length <= 12)
}

function looksLikeJsonKeypair(value: string): boolean {
  const trimmed = value.trim()
  if (!trimmed.startsWith('[') || !trimmed.endsWith(']')) return false
  try {
    const parsed: unknown = JSON.parse(trimmed)
    if (!Array.isArray(parsed) || parsed.length !== 64) return false
    return parsed.every(
      (item) => typeof item === 'number' && Number.isInteger(item) && item >= 0 && item <= 255,
    )
  } catch {
    return false
  }
}

function looksLikeHexPrivateKey(value: string): boolean {
  const trimmed = value.trim().replace(/^0x/i, '')
  return /^[0-9a-fA-F]{64}$|^[0-9a-fA-F]{128}$/.test(trimmed)
}

export function inspectSecretInput(value: string): SecretGuardResult {
  if (looksLikeJsonKeypair(value)) {
    return { blocked: true, kind: 'json-keypair', message: SECRET_WARNING }
  }
  if (looksLikeSeedPhrase(value)) {
    return { blocked: true, kind: 'seed-phrase', message: SECRET_WARNING }
  }
  if (isBase58SecretKey(value)) {
    return { blocked: true, kind: 'base58-private-key', message: SECRET_WARNING }
  }
  if (looksLikeHexPrivateKey(value)) {
    return { blocked: true, kind: 'hex-private-key', message: SECRET_WARNING }
  }
  return { blocked: false }
}

export function secretWarningMessage(): string {
  return SECRET_WARNING
}

