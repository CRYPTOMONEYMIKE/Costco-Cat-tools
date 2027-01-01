/** User-facing copy. Kept in one module so tests can enforce branding rules. */

export const APP_NAME = "Costco Cat Crypto First-Aid Emergency Kit";
export const APP_SHORT = "Crypto First-Aid";
export const NFA_LINE = "NFA · Research aid only";
export const AFFILIATION_LINE = "Not affiliated with Costco Wholesale.";
export const SITE_LINE = "costcocat.com";

export const ANTI_RECOVERY_BANNER =
  "Nobody in DMs can reverse a blockchain transaction — anyone offering paid recovery is a second scam.";

export const STOP_WARNING =
  "That looked like a seed phrase or private key. The field was cleared immediately. Never paste a seed phrase, private key, WIF, or JSON keypair into this incident log or any website, chat, or form.";

export const SOLANA_TX_NOTE =
  "Paste a Solana transaction signature only. Never paste an exported Phantom or Solflare private key.";

export const URL_INVALID_NOTE =
  "That URL was cleared. Use a plain http or https scammer site URL, with no login details.";

export const PRIVACY_LINE =
  "Read-only and local-only. This page never connects a wallet, never sends a transaction, and never makes a network call. Incident notes stay in this browser tab.";

export const CHAIN_LABEL: Record<"solana" | "ethereum" | "base", string> = {
  solana: "Solana",
  ethereum: "Ethereum",
  base: "Base",
};

export const INCIDENT_LABEL: Record<"clicked" | "signed" | "draining" | "seed", string> = {
  clicked: "I clicked a suspicious link / connected my wallet",
  signed: "I signed an unknown approval or transaction",
  draining: "Funds are actively leaving my wallet right now",
  seed: "I accidentally typed or pasted my seed phrase / private key",
};

export const FOOTER_LINKS = [
  { label: "costcocat.com", href: "https://costcocat.com" },
  { label: "Safety Hub", href: "https://safety-hub.apps.grok.bot" },
  { label: "Rug-Check", href: "https://rug-check.apps.grok.bot" },
  { label: "Launch Radar", href: "https://launch-radar.apps.grok.bot" },
] as const;

export const REPORT_DESTINATIONS = [
  { label: "Chainabuse", href: "https://www.chainabuse.com" },
  { label: "IC3", href: "https://www.ic3.gov" },
  { label: "revoke.cash", href: "https://revoke.cash" },
] as const;
