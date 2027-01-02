import { detectInput, type DetectedInput, type ToolId } from "./detect";
import { defangForDisplay } from "./defang";
import { inspectUrl, type UrlCheckResult } from "./urlcheck";
import { formatUtc } from "./time";

export interface QuickCheckResult {
  detected: DetectedInput;
  fictionalDemo: boolean;
  checkedAt: string;
  verdict: "STOP" | "CAUTION" | "INFO";
  kidSummary: string;
  routeLabel: string;
  tool: ToolId | null;
  displayValue: string;
  bullets: string[];
  technical: string[];
  url?: UrlCheckResult;
}

const OFFICIAL_CCAT_CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH";

export function runQuickCheck(raw: string, fictionalDemo = false): QuickCheckResult | null {
  const detected = detectInput(raw);
  if (detected.kind === "empty" || detected.kind === "secret") return null;

  const checkedAt = formatUtc();

  if (detected.kind === "url") {
    const url = inspectUrl(detected.normalized);
    return {
      detected,
      fictionalDemo,
      checkedAt,
      verdict: url.verdict === "LOOKS_LOCAL_OK" ? "INFO" : url.verdict,
      kidSummary: url.kidSummary,
      routeLabel: "Phishing Link & Fake Airdrop X-Ray",
      tool: "xray",
      displayValue: url.defanged,
      bullets: url.findings.map((finding) => `${finding.title}: ${finding.detail}`),
      technical: url.technical,
      url,
    };
  }

  if (detected.kind === "solana") {
    const official = detected.normalized === OFFICIAL_CCAT_CA;
    return {
      detected,
      fictionalDemo,
      checkedAt,
      verdict: "INFO",
      kidSummary: official
        ? "This matches the official Costco Cat contract listed on costcocat.com. Still open a full scorecard before you trade."
        : "This is a Solana address shape. It might be a token mint or a wallet. The hub did not look it up on the internet.",
      routeLabel: official ? "Copycat check + Rug-Check Scorecard" : "15-Second Rug-Check Scorecard",
      tool: official ? "copycat" : "rug-check",
      displayValue: detected.normalized,
      bullets: [
        "Format: valid Solana base58 public key (32 bytes).",
        "This hub stays local, so mint authority, freeze authority, and holders are not fetched here.",
        "Open the live Rug-Check Scorecard for a full Solana token read.",
        "If this is a wallet, use Wallet Radar next. Never paste a secret key.",
      ],
      technical: [
        `Decoded length: 32 bytes`,
        `Routed as: ${detected.label}`,
        "Network: none",
      ],
    };
  }

  if (detected.kind === "evm") {
    return {
      detected,
      fictionalDemo,
      checkedAt,
      verdict: "INFO",
      kidSummary:
        "This is a public 0x wallet shape. You can share a public address. You must never share the private key that controls it.",
      routeLabel: "Wallet Radar (Solana + EVM)",
      tool: "wallet",
      displayValue: detected.normalized,
      bullets: [
        "Format: 0x plus 40 hex characters.",
        "Wallet Radar is read-only: look at leftover delegates and unlimited approvals.",
        "This hub does not connect to MetaMask or any other wallet.",
        "If a site asks you to “verify” this wallet by signing, stop.",
      ],
      technical: ["EVM address length: 20 bytes", "Network: none"],
    };
  }

  if (detected.kind === "ticker") {
    const ticker = detected.normalized;
    return {
      detected,
      fictionalDemo,
      checkedAt,
      verdict: "CAUTION",
      kidSummary: `$${ticker} is only a nickname. Many coins can use the same ticker. Find the contract address on the official website.`,
      routeLabel: "Copycat & Serial-Rugger Radar",
      tool: "copycat",
      displayValue: `$${ticker}`,
      bullets: [
        "Tickers are not unique on Solana or EVM chains.",
        "Ask for the full contract address, then compare it with the official site.",
        ticker === "CCAT"
          ? `Official Costco Cat contract: ${OFFICIAL_CCAT_CA}`
          : "If two coins share a ticker, the contract address is the only ID that matters.",
        "Copycat Radar looks for clone names and reused creator patterns.",
      ],
      technical: [`Normalized ticker: ${ticker}`, "Network: none"],
    };
  }

  return {
    detected,
    fictionalDemo,
    checkedAt,
    verdict: "CAUTION",
    kidSummary: "The hub could not tell what this is. Try a Solana CA, a 0x wallet, a $TICKER, or a URL.",
    routeLabel: "Pick a tool below",
    tool: null,
    displayValue: detected.normalized,
    bullets: ["Unknown shapes are not sent anywhere.", "Check the 30-second checklist if you feel rushed."],
    technical: ["Detector: unknown"],
  };
}

export function summarizeCheck(result: QuickCheckResult): string {
  const demo = result.fictionalDemo ? "FICTIONAL DEMO\n" : "";
  const lines = [
    "Costco Cat Safety Hub",
    demo + `Checked: ${result.checkedAt}`,
    `Input: ${result.displayValue.startsWith("http") ? defangForDisplay(result.displayValue) : result.displayValue}`,
    `Detected: ${result.detected.label}`,
    `Verdict: ${result.verdict}`,
    result.kidSummary,
    ...result.bullets.map((bullet) => `• ${bullet}`),
    "NFA · Research aid only",
    "Not affiliated with Costco Wholesale.",
  ];
  return lines.filter(Boolean).join("\n");
}
