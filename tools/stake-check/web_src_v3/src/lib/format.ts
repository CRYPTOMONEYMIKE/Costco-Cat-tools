export const LAMPORTS_PER_SOL = 1_000_000_000n
export const U64_MAX = 18446744073709551615n

export function asBigInt(value: string | number | bigint | null | undefined): bigint | null {
  if (value === null || value === undefined) return null
  try {
    return BigInt(value)
  } catch {
    return null
  }
}

export function asNumber(value: string | number | bigint | null | undefined): number | null {
  if (value === null || value === undefined) return null
  const numeric = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(numeric) ? numeric : null
}

export function lamportsToSol(lamports: bigint): number {
  return Number(lamports) / 1_000_000_000
}

export function formatSol(lamports: bigint, digits = 6): string {
  const sol = lamportsToSol(lamports)
  return `${sol.toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: digits,
  })} SOL`
}

export function formatUsd(solAmount: number, solUsd: number): string {
  return (solAmount * solUsd).toLocaleString('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 2,
  })
}

export function shortenAddress(address: string, size = 4): string {
  if (address.length <= size * 2 + 1) return address
  return `${address.slice(0, size)}…${address.slice(-size)}`
}

export function formatUnixTimestamp(unixTimestamp: number): string {
  if (unixTimestamp <= 0) return 'None'
  return new Date(unixTimestamp * 1000).toISOString().replace('.000Z', ' UTC')
}

