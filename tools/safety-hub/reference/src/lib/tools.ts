import type { ToolId } from "./detect";

export interface SafetyTool {
  id: ToolId;
  name: string;
  badge: string;
  status: "Live" | "In this hub";
  bestFor: string;
  blurb: string;
  href?: string;
}

export const TOOLS: SafetyTool[] = [
  {
    id: "rug-check",
    name: "15-Second Rug-Check Scorecard",
    badge: "Solana",
    status: "Live",
    bestFor: "Best for a fast Solana token safety score",
    blurb: "Paste a mint and read mint/freeze, liquidity, and holder flags in plain words.",
    href: "https://rug-check.apps.grok.bot",
  },
  {
    id: "copycat",
    name: "Copycat & Serial-Rugger Radar",
    badge: "Ticker",
    status: "In this hub",
    bestFor: "Best for lookalike clones and reused creator wallets",
    blurb: "Tickers are not unique. Compare the full contract, not the name on a chart.",
  },
  {
    id: "wallet",
    name: "Wallet Radar (Solana + EVM)",
    badge: "Read-only",
    status: "In this hub",
    bestFor: "Best for delegate and unlimited-approval hygiene",
    blurb: "Paste a public address only. This hub never connects a wallet.",
  },
  {
    id: "xray",
    name: "Phishing Link & Fake Airdrop X-Ray",
    badge: "Local-only",
    status: "In this hub",
    bestFor: "Best for punycode, homoglyph, typosquat, and drainer links",
    blurb: "URL checks stay in your browser. The hub never fetches the suspicious site.",
  },
  {
    id: "academy",
    name: "Scam Survival Academy",
    badge: "Training",
    status: "Live",
    bestFor: "Best for practicing scam-spotting before real money is involved",
    blurb: "Short interactive lessons for claim traps, fake support, and rushed signatures.",
    href: "https://scam-academy.apps.grok.bot",
  },
];

export const CHECKLIST = [
  {
    title: "Never paste seeds",
    detail: "No real helper needs your 12/24 words or private key. This hub will STOP and clear the box.",
  },
  {
    title: "Verify CA, not ticker",
    detail: "Anyone can reuse a ticker. Copy the contract from the official site and compare every character.",
  },
  {
    title: "Check delegates and approvals",
    detail: "A leftover unlimited approval can drain tokens later. Review public wallet permissions.",
  },
  {
    title: "Inspect URLs before clicking",
    detail: "Look for punycode, lookalike letters, extra words, and shortened links.",
  },
  {
    title: "Never rush a claim",
    detail: "Fake airdrops create panic. If a page says “claim now or lose it,” close it.",
  },
];
