const BASE58_ALPHABET = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
const BASE58_MAP = new Map([...BASE58_ALPHABET].map((char, index) => [char, index]))

export const USDC_MINT = 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v'

export function decodeBase58(value: string): Uint8Array | null {
  if (!value) return null

  let zeros = 0
  while (zeros < value.length && value[zeros] === '1') zeros += 1

  const bytes: number[] = []
  for (const char of value) {
    const digit = BASE58_MAP.get(char)
    if (digit === undefined) return null

    let carry = digit
    for (let i = 0; i < bytes.length; i += 1) {
      const next = bytes[i] * 58 + carry
      bytes[i] = next & 0xff
      carry = next >> 8
    }
    while (carry > 0) {
      bytes.push(carry & 0xff)
      carry >>= 8
    }
  }

  const decoded = new Uint8Array(zeros + bytes.length)
  for (let i = 0; i < bytes.length; i += 1) {
    decoded[decoded.length - 1 - i] = bytes[i]
  }
  return decoded
}

export function isValidSolanaMint(value: string): boolean {
  const trimmed = value.trim()
  if (trimmed.length < 32 || trimmed.length > 44) return false
  const decoded = decodeBase58(trimmed)
  return decoded !== null && decoded.length === 32
}

export const SECRET_STOP_MESSAGE =
  'STOP. That looks like a seed phrase or private key. This app never asks for wallet secrets. Paste only a public token mint address.'

const KNOWN_EXPLORER_HOSTS = [
  'rugcheck.xyz',
  'www.rugcheck.xyz',
  'dexscreener.com',
  'www.dexscreener.com',
  'solscan.io',
  'www.solscan.io',
  'birdeye.so',
  'www.birdeye.so',
]

export function looksLikeWalletSecret(raw: string): boolean {
  const trimmed = raw.trim()
  if (!trimmed) return false

  const words = trimmed.split(/\s+/).filter(Boolean)
  if ([12, 15, 18, 21, 24].includes(words.length) && words.every((word) => /^[a-z]+$/i.test(word))) {
    return true
  }

  if (/^\s*\[\s*\d+(?:\s*,\s*\d+){31,}\s*\]\s*$/.test(trimmed)) {
    return true
  }

  const compact = trimmed.replace(/\s+/g, '')
  if (/^(?:0x)?[0-9a-fA-F]{64,128}$/.test(compact)) {
    return true
  }

  const decoded = decodeBase58(compact)
  if (decoded && (decoded.length === 64 || (decoded.length > 32 && compact.length >= 80))) {
    return true
  }

  return false
}

function parseLocalUrl(raw: string): URL | null {
  try {
    return new URL(raw)
  } catch {
    try {
      return new URL(`https://${raw}`)
    } catch {
      return null
    }
  }
}

export function extractMintCandidate(raw: string): string {
  const trimmed = raw.trim()
  if (!trimmed) return ''

  const looksLikeUrl = /^https?:\/\//i.test(trimmed) || /^[a-z0-9.-]+\.[a-z]{2,}\//i.test(trimmed)
  if (looksLikeUrl) {
    const parsed = parseLocalUrl(trimmed)
    if (!parsed) return ''
    const host = parsed.hostname.toLowerCase()
    if (!KNOWN_EXPLORER_HOSTS.includes(host)) return ''

    const pathMatch = parsed.pathname.match(
      /\/(?:tokens|token|solana)\/([1-9A-HJ-NP-Za-km-z]{32,44})/i,
    )
    if (pathMatch?.[1]) return pathMatch[1]

    for (const key of ['mint', 'token', 'address']) {
      const value = parsed.searchParams.get(key)
      if (value && isValidSolanaMint(value)) return value
    }
    return ''
  }

  return trimmed.replace(/\s+/g, '')
}

export function shortenMint(mint: string, size = 4): string {
  if (mint.length <= size * 2 + 1) return mint
  return `${mint.slice(0, size)}…${mint.slice(-size)}`
}

export function validateMintInput(raw: string): { ok: true; mint: string } | { ok: false; error: string } {
  if (looksLikeWalletSecret(raw)) {
    return { ok: false, error: SECRET_STOP_MESSAGE }
  }

  const mint = extractMintCandidate(raw)
  if (!mint) {
    const trimmed = raw.trim()
    if (/^https?:\/\//i.test(trimmed) || /^[a-z0-9.-]+\.[a-z]{2,}\//i.test(trimmed)) {
      return {
        ok: false,
        error: 'Paste a mint address, or a RugCheck / DexScreener / Solscan / Birdeye link. Links are read locally and never fetched.',
      }
    }
    return { ok: false, error: 'Paste a Solana token mint address, or tap a demo button.' }
  }
  if (!isValidSolanaMint(mint)) {
    return {
      ok: false,
      error: 'That does not look like a Solana mint. Use the long token address (usually 32–44 characters).',
    }
  }
  return { ok: true, mint }
}
