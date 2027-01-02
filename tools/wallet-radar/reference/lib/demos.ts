import { applyScore } from "./score";
import type { ScanResult } from "./types";

export type DemoId = "clean-solana" | "risky-solana" | "unlimited-evm";

export interface DemoPreset {
  id: DemoId;
  label: string;
  address: string;
  result: ScanResult;
}

const CLEAN_SOLANA = "BF89zRH4MsVxuiagUFMHwxPiMzUn2qqwAqMGaS3a1iHE";
const RISKY_SOLANA = "7PREhUk7AUXP2FKKkr4hkiBJYZHKNQfQu8bCAyGnyBML";
const EVM_DEMO = "0xf1c71000000000000000000000000000000000a1";

export const DEMO_PRESETS: DemoPreset[] = [
  {
    id: "clean-solana",
    label: "Clean Solana Wallet (Demo — Grade A)",
    address: CLEAN_SOLANA,
    result: applyScore({
      address: CLEAN_SOLANA,
      chainKind: "solana",
      chainLabel: "Solana",
      emptyReclaimableCount: 0,
      findings: [],
      notes: [
        "Demo data only. This fictional wallet has no token delegates, no foreign close authority, and no Token-2022 traps.",
      ],
      source: "demo",
      provider: "Built-in fictional demo",
      status: "demo",
      statusMessage: "Showing the clean Solana demo. No live lookup was sent.",
    }),
  },
  {
    id: "risky-solana",
    label: "Risky Solana Delegate & Token-2022 Trap (Fictional Demo)",
    address: RISKY_SOLANA,
    result: applyScore({
      address: RISKY_SOLANA,
      chainKind: "solana",
      chainLabel: "Solana",
      emptyReclaimableCount: 1,
      findings: [
        {
          id: "sol-delegate-9t7pwyZcxysyehNah9MjH8rEoGhtpnubvnf78sBP8NYY",
          severity: "danger",
          title: "Someone else can move tokens from this account",
          plainEnglish:
            "A delegate is allowed to spend 250 of your DEMO tokens without asking you again. If you do not recognize that delegate, revoke it in your wallet.",
          receipts: [
            { label: "Token account", value: "9t7pwyZcxysyehNah9MjH8rEoGhtpnubvnf78sBP8NYY" },
            { label: "Mint", value: "6ptxQ2RtYx3PqdkVsZa6nUgBd1rXx8wrnAY8g8Q8LBGU" },
            { label: "Delegate", value: "H8UUeLE3Ycpdbb421Zo19nmC4oZ4vi1EkouQ22H6XDnz" },
            { label: "Delegated amount", value: "250" },
            { label: "Program", value: "spl-token" },
          ],
        },
        {
          id: "sol-close-9t7pwyZcxysyehNah9MjH8rEoGhtpnubvnf78sBP8NYY",
          severity: "danger",
          title: "Someone else can close this token account",
          plainEnglish:
            "A close authority other than you is set on a DEMO account. That address may be able to close the account and take leftover rent. This is a common trap.",
          receipts: [
            { label: "Token account", value: "9t7pwyZcxysyehNah9MjH8rEoGhtpnubvnf78sBP8NYY" },
            { label: "Close authority", value: "H2yhTkeRTeeeijdmTrBcrTGJjpBCrfAaw31cD88cwdP5" },
            { label: "Owner", value: RISKY_SOLANA },
          ],
        },
        {
          id: "sol-perm-4ViRHbA2wrcP2KWopYVjPCkN7p1SeSs2SRUR4E9TP6Kf",
          severity: "danger",
          title: "This Token-2022 mint has a permanent delegate",
          plainEnglish:
            "The TRAP token has a permanent delegate. That address can move or burn these tokens from any holder, including you. A random new token with this setting is a trap.",
          receipts: [
            { label: "Mint", value: "4ViRHbA2wrcP2KWopYVjPCkN7p1SeSs2SRUR4E9TP6Kf" },
            { label: "Permanent delegate", value: "AyUndkPzxD3fAJHp9tjva7xDcNb5CRLRUP4xzLz6hNU5" },
            { label: "Token name", value: "Fictional Trap Token" },
            { label: "Symbol", value: "TRAP" },
          ],
        },
        {
          id: "sol-mint-close-4ViRHbA2wrcP2KWopYVjPCkN7p1SeSs2SRUR4E9TP6Kf",
          severity: "caution",
          title: "This Token-2022 mint can be closed by an authority",
          plainEnglish:
            "The TRAP mint has a close authority. After supply is gone, that authority can close the mint. Treat unknown tokens with this setting carefully.",
          receipts: [
            { label: "Mint", value: "4ViRHbA2wrcP2KWopYVjPCkN7p1SeSs2SRUR4E9TP6Kf" },
            { label: "Mint close authority", value: "AyUndkPzxD3fAJHp9tjva7xDcNb5CRLRUP4xzLz6hNU5" },
          ],
        },
      ],
      notes: [
        "Fictional demo only. These addresses are made up for practice and are not real drainers.",
        "1 empty token account can usually be closed in your wallet to reclaim a little SOL rent. This is housekeeping, not a drain by itself.",
      ],
      source: "demo",
      provider: "Built-in fictional demo",
      status: "demo",
      statusMessage: "Showing the fictional risky Solana demo. No live lookup was sent.",
    }),
  },
  {
    id: "unlimited-evm",
    label: "Unlimited EVM Approval Exposure (Fictional Demo)",
    address: EVM_DEMO,
    result: applyScore({
      address: EVM_DEMO,
      chainKind: "evm",
      chainLabel: "Ethereum",
      chainId: "1",
      emptyReclaimableCount: 0,
      findings: [
        {
          id: "evm-0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48-0xf1c7100000000000000000000000000000000bad",
          severity: "danger",
          title: "Unlimited USDC approval",
          plainEnglish:
            "This contract is allowed to spend unlimited USDC from your wallet. Unlimited approvals are a favorite trick of drainers.",
          receipts: [
            { label: "Token", value: "USD Coin (USDC)" },
            { label: "Token address", value: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48" },
            { label: "Spender", value: "0xf1c7100000000000000000000000000000000bad" },
            { label: "Spender name", value: "Fictional NightMarket Spender" },
            { label: "Allowance", value: "Unlimited" },
            { label: "Risk flags", value: "fictional demo spender" },
          ],
        },
        {
          id: "evm-0xdac17f958d2ee523a2206206994597c13d831ec7-0xf1c7100000000000000000000000000000000bad",
          severity: "danger",
          title: "Unlimited USDT approval",
          plainEnglish:
            "This contract is allowed to spend unlimited USDT from your wallet, and the demo marks the spender as dangerous. Revoke it if you did not mean to give that permission.",
          receipts: [
            { label: "Token", value: "Tether USD (USDT)" },
            { label: "Token address", value: "0xdac17f958d2ee523a2206206994597c13d831ec7" },
            { label: "Spender", value: "0xf1c7100000000000000000000000000000000bad" },
            { label: "Spender name", value: "Fictional NightMarket Spender" },
            { label: "Allowance", value: "Unlimited" },
            { label: "Risk flags", value: "fictional demo spender" },
          ],
        },
      ],
      notes: [
        "Fictional demo only. The spender is made up so you can practice reading an unlimited-approval warning.",
      ],
      source: "demo",
      provider: "Built-in fictional demo",
      status: "demo",
      statusMessage: "Showing the fictional unlimited EVM approval demo. No live lookup was sent.",
    }),
  },
];

export function getDemo(id: DemoId): DemoPreset {
  const found = DEMO_PRESETS.find((demo) => demo.id === id);
  if (!found) throw new Error("Unknown demo");
  return found;
}
