export function shortenAddress(value: string, size = 4): string {
  if (value.length <= size * 2 + 1) return value
  return `${value.slice(0, size)}…${value.slice(-size)}`
}

export function formatUtc(unixSeconds: number): string {
  return new Date(unixSeconds * 1000).toISOString().replace('T', ' ').replace(/\.\d{3}Z$/, ' UTC')
}

export function formatLocal(unixSeconds: number): string {
  return new Date(unixSeconds * 1000).toLocaleString()
}

export function solscanAccountUrl(address: string): string {
  return `https://solscan.io/account/${address}`
}

