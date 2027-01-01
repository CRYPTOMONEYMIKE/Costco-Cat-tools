import { describe, expect, it, vi } from "vitest";
import { analyzeMint } from "./analyze";
import { NO_VAULTS_HEADLINE, UNAVAILABLE_HEADLINE } from "./constants";
import { noLocksReplay } from "./examples";
import { buildVerdict } from "./verdict";

describe("honest lock-check wording", () => {
  it("says no vaults were found among the top 100 holders, never that no locks exist", () => {
    const verdict = buildVerdict(noLocksReplay());
    expect(verdict.headline).toBe(NO_VAULTS_HEADLINE);
    expect(verdict.headline).toBe(
      "No on-chain lock vaults found among the top 100 holders",
    );
    const text = `${verdict.headline} ${verdict.paragraphs.join(" ")}`;
    expect(text).not.toMatch(/no locks exist/i);
    expect(text).toMatch(/top 100/i);
  });

  it("says the check failed when RPC or the holder API is unavailable", () => {
    const verdict = buildVerdict({
      status: "unavailable",
      mint: "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
      replay: false,
      reason: "RPC HTTP 429",
    });
    expect(verdict.headline).toBe(UNAVAILABLE_HEADLINE);
    expect(verdict.headline).toBe("Couldn't check (RPC / API unavailable)");
    const text = `${verdict.headline} ${verdict.paragraphs.join(" ")}`;
    expect(text).not.toMatch(/no locks/i);
    expect(text).not.toContain(NO_VAULTS_HEADLINE);
  });

  it("returns unavailable, not a no-locks result, when the holder API fails", async () => {
    const fetchImpl = vi.fn(async () => new Response("nope", { status: 503 }));
    const result = await analyzeMint(
      "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
      {
        signal: new AbortController().signal,
        fetchImpl: fetchImpl as unknown as typeof fetch,
      },
    );
    expect(result.status).toBe("unavailable");
    if (result.status !== "unavailable") return;
    const verdict = buildVerdict(result);
    expect(verdict.headline).toBe(UNAVAILABLE_HEADLINE);
    expect(verdict.headline).not.toBe(NO_VAULTS_HEADLINE);
  });
});

