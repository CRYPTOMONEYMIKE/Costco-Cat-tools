import { CHAIN_LABEL, INCIDENT_LABEL } from "./copy";
import type { Chain, ChecklistStep, Incident, TriagePlan } from "./types";
import { CHAINS, INCIDENTS } from "./types";

const REVOKE_CASH = { label: "Open revoke.cash", href: "https://revoke.cash" };
const PHANTOM = { label: "Phantom", href: "https://phantom.com" };
const SOLFLARE = { label: "Solflare", href: "https://solflare.com" };
const CHAINABUSE = { label: "Chainabuse", href: "https://www.chainabuse.com" };
const IC3 = { label: "IC3", href: "https://www.ic3.gov" };

function evidenceStep(id: string): ChecklistStep {
  return {
    id,
    title: "Save evidence, then report",
    detail:
      "Copy transaction hashes, the scammer address, and the site URL into the incident log below. Use that report for an exchange ticket, Chainabuse, IC3, or your own records. Never paste a seed phrase or private key.",
    links: [CHAINABUSE, IC3],
  };
}

function scamStep(id: string): ChecklistStep {
  return {
    id,
    title: "Ignore paid recovery offers",
    detail:
      "Nobody in DMs can reverse a blockchain transaction. Anyone offering paid recovery, a “sync”, or a refund after you share a seed is running a second scam.",
  };
}

function solanaDisconnect(id: string): ChecklistStep {
  return {
    id,
    title: "Disconnect dApps and revoke delegates",
    detail:
      "In Phantom or Solflare, open Connected Apps and disconnect every site you do not fully trust. Then revoke token delegates so a leftover approval cannot keep moving funds.",
    links: [PHANTOM, SOLFLARE],
  };
}

function evmRevoke(id: string, chain: Chain): ChecklistStep {
  const explorer =
    chain === "base"
      ? "On Base, confirm the same wallet on revoke.cash (switch the network to Base) and revoke token, NFT, and Permit2 allowances."
      : "On Ethereum, open revoke.cash with this wallet and revoke token, NFT, and Permit2 allowances you do not recognize.";
  return {
    id,
    title: "Revoke malicious approvals on revoke.cash",
    detail: `${explorer} Use only the official site. This kit never connects a wallet for you.`,
    links: [REVOKE_CASH],
  };
}

function newWalletStep(id: string, urgent: boolean): ChecklistStep {
  return {
    id,
    title: urgent
      ? "Move untouched assets to a brand-new wallet now"
      : "Move remaining assets to a brand-new wallet",
    detail:
      "Create a new wallet on a clean device with a new seed. Send remaining tokens and native coin there. NEVER reuse a compromised seed, and never import the old seed into the new wallet.",
  };
}

function sweeperStep(id: string, chain: Chain): ChecklistStep {
  const extra =
    chain === "solana"
      ? "On Solana, a sweeper often empties SOL the moment it arrives, which also blocks later rescue transfers."
      : "On EVM chains, watch for EIP-7702 delegations or a bot that forwards every incoming transfer in the next block.";
  return {
    id,
    title: "Check for sweeper bots",
    detail: `If a small test deposit disappears immediately, stop sending anything else to the old wallet. ${extra}`,
  };
}

function clickedPlan(chain: Chain): TriagePlan {
  const steps: ChecklistStep[] =
    chain === "solana"
      ? [
          {
            id: "c1",
            title: "Leave the site and disconnect",
            detail:
              "Close the suspicious tab. Do not sign anything else, even a “cancel” or “verify” prompt.",
          },
          solanaDisconnect("c2"),
          newWalletStep("c3", false),
          sweeperStep("c4", chain),
          evidenceStep("c5"),
          scamStep("c6"),
        ]
      : [
          {
            id: "c1",
            title: "Leave the site and disconnect",
            detail:
              "Close the suspicious tab. In your wallet, disconnect the site. Do not sign another prompt, including “revoke” pages you reached from the same link.",
          },
          evmRevoke("c2", chain),
          newWalletStep("c3", false),
          sweeperStep("c4", chain),
          evidenceStep("c5"),
          scamStep("c6"),
        ];
  return {
    chain,
    incident: "clicked",
    headline: `${CHAIN_LABEL[chain]}: suspicious link or wallet connect`,
    urgency: "Slow down. Disconnect first, then revoke, then move funds if anything still looks live.",
    steps,
  };
}

function signedPlan(chain: Chain): TriagePlan {
  const steps: ChecklistStep[] =
    chain === "solana"
      ? [
          {
            id: "s1",
            title: "Stop signing",
            detail:
              "Reject any further wallet prompts. A second signature will not undo the first one.",
          },
          solanaDisconnect("s2"),
          {
            id: "s3",
            title: "Check recent activity",
            detail:
              "Look at the wallet’s recent transactions. If tokens already moved, treat this as an active drain and continue with the rescue steps.",
          },
          newWalletStep("s4", false),
          sweeperStep("s5", chain),
          evidenceStep("s6"),
          scamStep("s7"),
        ]
      : [
          {
            id: "s1",
            title: "Stop signing",
            detail:
              "Reject any further wallet prompts. An unknown approval, Permit, or Permit2 signature can be used later.",
          },
          evmRevoke("s2", chain),
          {
            id: "s3",
            title: "Check recent activity",
            detail:
              "Review token transfers and NFT movements. If assets already left, switch to rescue mode and move what remains.",
          },
          newWalletStep("s4", false),
          sweeperStep("s5", chain),
          evidenceStep("s6"),
          scamStep("s7"),
        ];
  return {
    chain,
    incident: "signed",
    headline: `${CHAIN_LABEL[chain]}: unknown approval or signature`,
    urgency: "Revoke first. Then move remaining assets if the approval already started a drain.",
    steps,
  };
}

function drainingPlan(chain: Chain): TriagePlan {
  const revoke = chain === "solana" ? solanaDisconnect("d3") : evmRevoke("d3", chain);
  return {
    chain,
    incident: "draining",
    headline: `${CHAIN_LABEL[chain]}: funds are leaving right now`,
    urgency: "Act in this order. Rescue remaining assets first, then cut off the drain path.",
    steps: [
      {
        id: "d1",
        title: "Use a clean device if you can",
        detail:
          "If this phone or computer opened the scam link, switch to a different device before creating the rescue wallet.",
      },
      newWalletStep("d2", true),
      revoke,
      {
        id: "d4",
        title: "Do not top up the old wallet",
        detail:
          "Do not send more SOL, ETH, or tokens to the draining wallet to “pay fees” unless you already confirmed a sweeper is not taking every deposit.",
      },
      sweeperStep("d5", chain),
      evidenceStep("d6"),
      scamStep("d7"),
    ],
  };
}

function seedPlan(chain: Chain): TriagePlan {
  return {
    chain,
    incident: "seed",
    headline: `${CHAIN_LABEL[chain]}: seed phrase or private key exposed`,
    urgency:
      "Treat the wallet as fully compromised. Revoking approvals is not enough once the seed or key is known.",
    steps: [
      {
        id: "k1",
        title: "Stop typing the secret anywhere",
        detail:
          "Do not paste the seed or key into this page, a support chat, a “recovery” form, or a second wallet import on the same compromised device.",
      },
      {
        id: "k2",
        title: "Create a brand-new wallet on a clean device",
        detail:
          "Use a clean device that never saw the exposed seed. Write down the new seed offline. NEVER reuse the compromised seed.",
      },
      {
        id: "k3",
        title: "Move every remaining asset to the new public address",
        detail:
          "From a wallet app that still holds the old keys, send tokens and native coin to the new address as quickly as you can. Then abandon the old wallet.",
      },
      sweeperStep("k4", chain),
      {
        id: "k5",
        title: "Assume later deposits will be swept",
        detail:
          "Airdrops, refunds, or exchange withdrawals sent back to the old address can still be taken. Update every saved address to the new wallet.",
      },
      evidenceStep("k6"),
      scamStep("k7"),
    ],
  };
}

export function getTriagePlan(chain: Chain, incident: Incident): TriagePlan {
  switch (incident) {
    case "clicked":
      return clickedPlan(chain);
    case "signed":
      return signedPlan(chain);
    case "draining":
      return drainingPlan(chain);
    case "seed":
      return seedPlan(chain);
  }
}

export function allTriagePlans(): TriagePlan[] {
  const plans: TriagePlan[] = [];
  for (const chain of CHAINS) {
    for (const incident of INCIDENTS) {
      plans.push(getTriagePlan(chain, incident));
    }
  }
  return plans;
}

export function incidentTitle(incident: Incident): string {
  return INCIDENT_LABEL[incident];
}

export function progressLabel(done: number, total: number): string {
  return `Completed ${done} of ${total}`;
}

export function progressPercent(done: number, total: number): number {
  if (total <= 0) return 0;
  return Math.round((Math.min(done, total) / total) * 100);
}
