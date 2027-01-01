import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { getDemo } from "../lib/demos";
import { findingsFromEvmApprovals, parseGoPlusApprovals } from "../lib/evmParse";
import { applyScore, gradeForScore, isUnlimitedAmount, scoreFindings } from "../lib/score";
import { findingsFromSolanaAccounts, parseMintAccount, parseTokenAccounts } from "../lib/solanaParse";

describe("risk scoring", () => {
  it("maps scores to grades", () => {
    assert.equal(gradeForScore(100), "A");
    assert.equal(gradeForScore(90), "A");
    assert.equal(gradeForScore(80), "B");
    assert.equal(gradeForScore(70), "C");
    assert.equal(gradeForScore(55), "D");
    assert.equal(gradeForScore(54), "F");
  });

  it("gives a clean wallet Grade A", () => {
    const scored = scoreFindings([]);
    assert.equal(scored.score, 100);
    assert.equal(scored.grade, "A");
    assert.equal(getDemo("clean-solana").result.grade, "A");
  });

  it("drops the fictional risky demos below Grade A", () => {
    assert.ok(getDemo("risky-solana").result.score < 90);
    assert.ok(getDemo("unlimited-evm").result.score < 90);
    assert.equal(getDemo("unlimited-evm").result.riskyApprovalCount, 2);
  });

  it("treats unlimited allowances as unlimited", () => {
    assert.equal(isUnlimitedAmount("Unlimited"), true);
    assert.equal(isUnlimitedAmount("115792089237316195423570985008687907853269984665640564039457584007913129639935"), true);
    assert.equal(isUnlimitedAmount("1000"), false);
  });
});

describe("finding parsers", () => {
  it("flags a Solana delegate and Token-2022 permanent delegate", () => {
    const owner = "7PREhUk7AUXP2FKKkr4hkiBJYZHKNQfQu8bCAyGnyBML";
    const accounts = parseTokenAccounts(
      {
        value: [
          {
            pubkey: "9t7pwyZcxysyehNah9MjH8rEoGhtpnubvnf78sBP8NYY",
            account: {
              data: {
                program: "spl-token-2022",
                parsed: {
                  info: {
                    mint: "4ViRHbA2wrcP2KWopYVjPCkN7p1SeSs2SRUR4E9TP6Kf",
                    owner,
                    delegate: "H8UUeLE3Ycpdbb421Zo19nmC4oZ4vi1EkouQ22H6XDnz",
                    delegatedAmount: { uiAmountString: "12", amount: "12" },
                    closeAuthority: "H2yhTkeRTeeeijdmTrBcrTGJjpBCrfAaw31cD88cwdP5",
                    tokenAmount: { amount: "12", decimals: 0, uiAmountString: "12" },
                  },
                },
              },
            },
          },
        ],
      },
      owner,
    );
    const mint = parseMintAccount("4ViRHbA2wrcP2KWopYVjPCkN7p1SeSs2SRUR4E9TP6Kf", {
      data: {
        parsed: {
          info: {
            extensions: [
              { extension: "permanentDelegate", state: { delegate: "AyUndkPzxD3fAJHp9tjva7xDcNb5CRLRUP4xzLz6hNU5" } },
              { extension: "tokenMetadata", state: { name: "Fictional Trap Token", symbol: "TRAP" } },
            ],
          },
        },
      },
    });
    const parsed = findingsFromSolanaAccounts(owner, accounts, new Map(mint ? [[mint.mint, mint]] : []));
    const scored = applyScore({
      address: owner,
      chainKind: "solana",
      chainLabel: "Solana",
      emptyReclaimableCount: parsed.emptyReclaimableCount,
      findings: parsed.findings,
      notes: parsed.notes,
      source: "live",
      provider: "fixture",
      status: "ok",
      statusMessage: "fixture",
    });
    assert.ok(parsed.findings.some((finding) => finding.id.startsWith("sol-delegate")));
    assert.ok(parsed.findings.some((finding) => finding.id.startsWith("sol-perm")));
    assert.ok(scored.riskyDelegateCount >= 2);
    assert.ok(scored.grade === "F" || scored.grade === "D");
  });

  it("turns an unlimited GoPlus approval into a plain-English finding", () => {
    const approvals = parseGoPlusApprovals({
      code: 1,
      result: [
        {
          token_address: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
          token_symbol: "USDC",
          token_name: "USD Coin",
          malicious_address: 0,
          malicious_behavior: [],
          approved_list: [
            {
              approved_contract: "0xf1c7100000000000000000000000000000000bad",
              approved_amount: "Unlimited",
              address_info: {
                contract_name: "Fictional NightMarket Spender",
                doubt_list: 1,
                trust_list: 0,
                malicious_behavior: ["phishing_activities"],
              },
            },
          ],
        },
      ],
    });
    const findings = findingsFromEvmApprovals(approvals);
    assert.equal(findings.length, 1);
    assert.match(findings[0]?.plainEnglish ?? "", /unlimited USDC/i);
  });
});
