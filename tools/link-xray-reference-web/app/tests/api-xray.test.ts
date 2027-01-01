import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { POST } from "../src/app/api/xray/route";

function jsonRequest(body: unknown): Request {
  return new Request("http://127.0.0.1/api/xray", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
}

describe("POST /api/xray", () => {
  it("refuses seed phrases without echoing them", async () => {
    const seed =
      "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
    const res = await POST(jsonRequest({ url: seed }));
    assert.equal(res.status, 400);
    const data = (await res.json()) as { secret?: boolean; error?: string };
    assert.equal(data.secret, true);
    assert.equal(JSON.stringify(data).includes("abandon"), false);
  });

  it("does not fetch loopback targets", async () => {
    const res = await POST(jsonRequest({ url: "http://127.0.0.1/" }));
    assert.equal(res.status, 200);
    const data = (await res.json()) as {
      report: { backend?: { skippedReason?: string }; redFlags: Array<{ id: string }> };
    };
    assert.match(data.report.backend?.skippedReason ?? "", /Private|loopback|blocked|Only/i);
    assert.ok(data.report.redFlags.some((f) => f.id === "ip" || f.id === "backend-skip"));
  });
});
