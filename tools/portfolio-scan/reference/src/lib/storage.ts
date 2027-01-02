const KEY = "portfolio-scan:last-public-wallet";

export function readLastWallet(): string {
  try {
    return localStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
}

export function writeLastWallet(value: string): void {
  try {
    if (!value) localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, value);
  } catch {
    // Private mode or blocked storage should never break the scanner.
  }
}
