import { decodeBase58 } from './base58.ts'

export type SecretKind = 'seed-phrase' | 'json-keypair' | 'base58-private-key'

export interface SecretDetection {
  kind: SecretKind
  message: string
}

const SECRET_WARNING =
  'That looks like a secret. Never paste a seed phrase or private key into any website, including this one. The field was cleared and nothing was sent over the network.'

function wordTokens(raw: string): string[] {
  return raw
    .trim()
    .split(/[\s,]+/)
    .map((token) => token.replace(/^[^A-Za-z]+|[^A-Za-z]+$/g, ''))
    .filter((token) => token.length > 0)
}

export function looksLikeSeedPhrase(raw: string): boolean {
  const words = wordTokens(raw)
  if (words.length < 12 || words.length > 24) return false
  return words.every((word) => /^[A-Za-z]+$/.test(word) && word.length >= 2 && word.length <= 12)
}

export function looksLikeJsonKeypair(raw: string): boolean {
  const trimmed = raw.trim()
  if (!trimmed.startsWith('[') || !trimmed.endsWith(']')) return false
  try {
    const parsed: unknown = JSON.parse(trimmed)
    if (!Array.isArray(parsed)) return false
    if (parsed.length !== 32 && parsed.length !== 64) return false
    return parsed.every(
      (value) => typeof value === 'number' && Number.isInteger(value) && value >= 0 && value <= 255,
    )
  } catch {
    return false
  }
}

export function looksLikeBase58PrivateKey(raw: string): boolean {
  const compact = raw.trim().replace(/\s+/g, '')
  if (compact.length < 80 || compact.length > 90) return false
  const decoded = decodeBase58(compact)
  return decoded !== null && decoded.length === 64
}

export function detectSecretInput(raw: string): SecretDetection | null {
  if (looksLikeJsonKeypair(raw)) {
    return { kind: 'json-keypair', message: SECRET_WARNING }
  }
  if (looksLikeSeedPhrase(raw)) {
    return { kind: 'seed-phrase', message: SECRET_WARNING }
  }
  if (looksLikeBase58PrivateKey(raw)) {
    return { kind: 'base58-private-key', message: SECRET_WARNING }
  }
  return null
}

