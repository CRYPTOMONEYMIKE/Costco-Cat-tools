const LAST_MINT_KEY = "bubble-xray:last-mint";

export function readLastMint(): string | null {
  try {
    const value = localStorage.getItem(LAST_MINT_KEY);
    return value && value.trim() ? value : null;
  } catch {
    return null;
  }
}

export function writeLastMint(mint: string): void {
  try {
    localStorage.setItem(LAST_MINT_KEY, mint);
  } catch {
    // Private mode or blocked storage should never break scanning.
  }
}

export function clearLastMint(): void {
  try {
    localStorage.removeItem(LAST_MINT_KEY);
  } catch {
    // Ignore storage failures.
  }
}
