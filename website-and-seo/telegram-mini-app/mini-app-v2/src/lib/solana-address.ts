import bs58 from "bs58";

const BASE58 = /^[1-9A-HJ-NP-Za-km-z]+$/;

export function isSolanaAddress(value: string): boolean {
  if (!BASE58.test(value) || value.length < 32 || value.length > 44) return false;
  try {
    const decoded = bs58.decode(value);
    return decoded.length === 32;
  } catch {
    return false;
  }
}

export type ParsedLookup =
  | { ok: true; kind: "mint" | "pair" | "unknown"; address: string }
  | { ok: false; error: string };

export function parseTokenLookup(raw: string): ParsedLookup {
  const input = raw.trim();
  if (!input) return { ok: false, error: "Paste a Solana contract address or a DexScreener link." };
  if (input.length > 300) return { ok: false, error: "That input is too long." };

  if (/^https?:\/\//i.test(input) || input.toLowerCase().includes("dexscreener.com")) {
    let url: URL;
    try {
      const withScheme = /^https?:\/\//i.test(input) ? input : `https://${input}`;
      url = new URL(withScheme);
    } catch {
      return { ok: false, error: "That DexScreener link is not valid." };
    }
    if (url.protocol.toLowerCase() !== "https:") {
      return { ok: false, error: "Only https DexScreener links are accepted." };
    }
    const host = url.hostname.replace(/^www\./, "").toLowerCase();
    if (host !== "dexscreener.com") {
      return { ok: false, error: "Only DexScreener links are accepted." };
    }
    const parts = url.pathname.split("/").filter(Boolean);
    if (parts.length < 2) return { ok: false, error: "That DexScreener link is missing a pair or token." };
    const chain = parts[0]?.toLowerCase();
    const address = parts[1] ?? "";
    if (chain !== "solana") {
      return { ok: false, error: "This checker is for Solana tokens only." };
    }
    if (!isSolanaAddress(address)) {
      return { ok: false, error: "That Solana address is not valid." };
    }
    return { ok: true, kind: "unknown", address };
  }

  if (!isSolanaAddress(input)) {
    return { ok: false, error: "That does not look like a Solana contract address." };
  }
  return { ok: true, kind: "mint", address: input };
}
