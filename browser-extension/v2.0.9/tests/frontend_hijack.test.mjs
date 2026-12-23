import test from "node:test";
import assert from "node:assert/strict";
import { read } from "./helpers.mjs";
import { evaluateFrontendSnapshot, HIJACK_STATUS } from "../lib/frontend_hijack.js";

const manifest = JSON.parse(read("data/frontend_manifest.json").toString("utf8"));

test("manifest includes all 20 Phase 14b watched DeFi/crypto front-ends", () => {
  assert.equal(Object.keys(manifest.sites).length, 20);
  for (const domain of ["jup.ag", "raydium.io", "phantom.app", "pump.fun", "app.uniswap.org", "costcocat.com", "dexscreener.com"]) {
    assert.ok(manifest.sites[domain], "Missing watched site: " + domain);
  }
});

test("clean watched DeFi front-end returns CLEAN", () => {
  const res = evaluateFrontendSnapshot({
    hostname: "jup.ag",
    scripts: [
      { src: "https://jup.ag/assets/main.js" },
      { src: "https://static.jup.ag/chunk.js" },
      { src: "https://challenges.cloudflare.com/turnstile/v0/api.js" },
    ],
    forms: [],
  }, manifest);
  assert.equal(res.watched, true);
  assert.equal(res.status, HIJACK_STATUS.CLEAN);
  assert.equal(res.findings.length, 0);
});

test("unexpected external script host on watched DeFi site triggers HIJACK_SUSPECTED", () => {
  const res = evaluateFrontendSnapshot({
    hostname: "app.uniswap.org",
    scripts: [
      { src: "https://app.uniswap.org/static/app.js" },
      { src: "https://evil-drainer-cdn.xyz/inject.js" },
    ],
    forms: [],
  }, manifest);
  assert.equal(res.status, HIJACK_STATUS.HIJACK_SUSPECTED);
  assert.equal(res.findings[0].kind, "UNEXPECTED_SCRIPT_ORIGIN");
});

test("pinned script hash mismatch triggers HIJACK_SUSPECTED", () => {
  const customManifest = structuredClone(manifest);
  customManifest.sites["jup.ag"].pinnedScripts["/assets/main.js"] = "a".repeat(64);
  const res = evaluateFrontendSnapshot({
    hostname: "jup.ag",
    scripts: [{ src: "https://jup.ag/assets/main.js", sha256: "b".repeat(64) }],
    forms: [],
  }, customManifest);
  assert.equal(res.status, HIJACK_STATUS.HIJACK_SUSPECTED);
  assert.equal(res.findings[0].kind, "SCRIPT_HASH_MISMATCH");
});

test("suspicious drainer inline script and fake seed-phrase form trigger HIJACK_SUSPECTED", () => {
  const r1 = evaluateFrontendSnapshot({
    hostname: "raydium.io",
    scripts: [{ inlineSnippet: "const x = eval(atob('YWxlcnQoMSk='));" }],
    forms: [],
  }, manifest);
  assert.equal(r1.status, HIJACK_STATUS.HIJACK_SUSPECTED);
  assert.equal(r1.findings[0].kind, "SUSPICIOUS_INLINE_SCRIPT");

  const r2 = evaluateFrontendSnapshot({
    hostname: "phantom.app",
    scripts: [],
    forms: [{ text: "Enter your 12 words seed phrase to restore", inputNames: ["mnemonic"] }],
  }, manifest);
  assert.equal(r2.status, HIJACK_STATUS.HIJACK_SUSPECTED);
  assert.equal(r2.findings[0].kind, "SEED_PHRASE_FORM_INJECTION");
});

test("unwatched normal domain returns UNWATCHED", () => {
  const res = evaluateFrontendSnapshot({ hostname: "example.com", scripts: [{ src: "https://cdn.other.com/x.js" }] }, manifest);
  assert.equal(res.watched, false);
  assert.equal(res.status, HIJACK_STATUS.UNWATCHED);
});
