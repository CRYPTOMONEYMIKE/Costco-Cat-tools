import { isValidSolanaAddress, normalizeAddressInput } from './address.ts'
import { detectSecretInput, type SecretDetection } from './secretGuard.ts'

export type PreflightResult =
  | { ok: true; address: string }
  | { ok: false; reason: 'empty' }
  | { ok: false; reason: 'secret'; secret: SecretDetection }
  | { ok: false; reason: 'invalid' }

export function preflightLookupInput(raw: string): PreflightResult {
  const trimmed = raw.trim()
  if (trimmed.length === 0) return { ok: false, reason: 'empty' }

  const secret = detectSecretInput(raw)
  if (secret) return { ok: false, reason: 'secret', secret }

  const address = normalizeAddressInput(raw)
  if (!isValidSolanaAddress(address)) return { ok: false, reason: 'invalid' }
  return { ok: true, address }
}

