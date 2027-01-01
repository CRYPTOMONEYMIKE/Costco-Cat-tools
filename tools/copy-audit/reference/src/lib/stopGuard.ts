import { BIP39_ENGLISH_SET } from './bip39English'
import { isBase58 } from './base58'
import type { SecretHit } from './types'

const HEX_RE = /^(?:0x)?[0-9a-fA-F]+$/
const BASE58_SECRET_RE = /^[1-9A-HJ-NP-Za-km-z]{87,88}$/

function wordsOf(text: string): string[] {
  return text
    .trim()
    .toLowerCase()
    .split(/[^a-z]+/)
    .filter(Boolean)
}

function looksLikeSeed(text: string): boolean {
  const words = wordsOf(text)
  if (words.length === 12 || words.length === 24) {
    return words.every((word) => BIP39_ENGLISH_SET.has(word))
  }
  if (words.length < 12) return false
  for (let i = 0; i <= words.length - 12; i += 1) {
    const slice12 = words.slice(i, i + 12)
    if (slice12.every((word) => BIP39_ENGLISH_SET.has(word))) {
      if (words.length >= i + 24) {
        const slice24 = words.slice(i, i + 24)
        if (slice24.every((word) => BIP39_ENGLISH_SET.has(word))) return true
      }
      if (words.length === 12 || words.length - i === 12) return true
    }
  }
  for (let i = 0; i <= words.length - 24; i += 1) {
    const slice24 = words.slice(i, i + 24)
    if (slice24.every((word) => BIP39_ENGLISH_SET.has(word))) return true
  }
  return false
}

function looksLikeJsonKeypair(text: string): boolean {
  const trimmed = text.trim()
  const start = trimmed.indexOf('[')
  const end = trimmed.lastIndexOf(']')
  if (start === -1 || end <= start) return false
  const slice = trimmed.slice(start, end + 1)
  try {
    const parsed: unknown = JSON.parse(slice)
    if (!Array.isArray(parsed) || parsed.length !== 64) return false
    return parsed.every((n) => Number.isInteger(n) && n >= 0 && n <= 255)
  } catch {
    const parts = slice
      .slice(1, -1)
      .split(',')
      .map((part) => part.trim())
      .filter(Boolean)
    if (parts.length !== 64) return false
    return parts.every((part) => /^(?:25[0-5]|2[0-4]\d|1?\d?\d)$/.test(part))
  }
}

function looksLikeHexKey(text: string): boolean {
  const compact = text.trim().replace(/\s+/g, '')
  if (!HEX_RE.test(compact)) {
    const tokens = text.split(/[^0-9a-fA-Fx]+/).filter(Boolean)
    return tokens.some((token) => {
      const hex = token.startsWith('0x') || token.startsWith('0X') ? token.slice(2) : token
      return (hex.length === 64 || hex.length === 128) && /^[0-9a-fA-F]+$/.test(hex)
    })
  }
  const hex = compact.startsWith('0x') || compact.startsWith('0X') ? compact.slice(2) : compact
  return hex.length === 64 || hex.length === 128
}

function looksLikeBase58Secret(text: string): boolean {
  const tokens = text.trim().split(/\s+/)
  return tokens.some((token) => BASE58_SECRET_RE.test(token) && isBase58(token))
}

export function detectSecretMaterial(raw: string): SecretHit | null {
  const text = raw ?? ''
  if (!text.trim()) return null

  if (/xprv/i.test(text)) {
    return {
      kind: 'xprv',
      message: 'STOP: that looks like an extended private key. This audit only needs a public wallet address.',
    }
  }

  if (looksLikeJsonKeypair(text)) {
    return {
      kind: 'json_keypair',
      message: 'STOP: that looks like a Solana JSON keypair. Never paste secret keys here.',
    }
  }

  if (looksLikeHexKey(text)) {
    return {
      kind: 'hex_key',
      message: 'STOP: that looks like a 64- or 128-character hex private key. Paste a public address only.',
    }
  }

  if (looksLikeBase58Secret(text)) {
    return {
      kind: 'base58_secret',
      message: 'STOP: that looks like a Solana private key. This page never asks for secret keys.',
    }
  }

  if (looksLikeSeed(text)) {
    return {
      kind: 'seed',
      message: 'STOP: that looks like a 12- or 24-word seed phrase. Clear it and paste a public address instead.',
    }
  }

  return null
}

export function sanitizePublicInput(raw: string): { value: string; blocked: SecretHit | null } {
  const blocked = detectSecretMaterial(raw)
  if (blocked) return { value: '', blocked }
  return { value: raw, blocked: null }
}
