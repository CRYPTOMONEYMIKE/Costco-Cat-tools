import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import { read } from "./helpers.mjs";
import { verifySignedThreatList, fetchVerifiedThreatList, canonicalJson } from "../lib/threat_list.js";

const bundled = JSON.parse(read("data/threat_list_fallback.json").toString("utf8"));

test("bundled threat_list_fallback.json passes real Ed25519 WebCrypto verification", async () => {
  const res = await verifySignedThreatList(bundled);
  assert.equal(res.valid, true, res.reason);
  assert.equal(res.payload.schema, "costco_cat.daily_threat_list.v1");
  assert.ok(res.payload.extraPhishingDomains.length >= 1);
  assert.ok(res.payload.drainerAddressesEvm.length >= 1);
});

test("tampered payload fails Ed25519 verification", async () => {
  const tampered = structuredClone(bundled);
  tampered.payload.extraPhishingDomains.push("injected-by-mitm.com");
  const res = await verifySignedThreatList(tampered);
  assert.equal(res.valid, false);
});

test("remote fetch with valid newer Ed25519-signed list succeeds; rollback & bad sig fall back to bundled", async () => {
  const { publicKey, privateKey } = crypto.generateKeyPairSync("ed25519");
  const pubB64 = publicKey.export({ type: "spki", format: "der" }).toString("base64");

  function signPayload(payload) {
    const sig = crypto.sign(null, Buffer.from(canonicalJson(payload), "utf8"), privateKey).toString("base64");
    return { algorithm: "Ed25519", keyId: "test-key", payload, signature: sig };
  }

  const v1 = signPayload({ ...bundled.payload, version: 100 });
  const v2 = signPayload({ ...bundled.payload, version: 101, extraPhishingDomains: ["fresh-scam.xyz"] });
  const vOld = signPayload({ ...bundled.payload, version: 99 });

  // Newer valid remote list accepted
  const okRes = await fetchVerifiedThreatList({
    fallbackManifest: v1,
    publicKeySpkiB64: pubB64,
    fetchImpl: async () => ({ ok: true, status: 200, json: async () => v2 }),
  });
  assert.equal(okRes.source, "remote");
  assert.equal(okRes.verified, true);
  assert.equal(okRes.payload.version, 101);
  assert.ok(okRes.context.extraPhishingDomains.has("fresh-scam.xyz"));

  // Rollback (version 99 < 100) rejected -> falls back to verified v1
  const rbRes = await fetchVerifiedThreatList({
    fallbackManifest: v1,
    publicKeySpkiB64: pubB64,
    fetchImpl: async () => ({ ok: true, status: 200, json: async () => vOld }),
  });
  assert.equal(rbRes.source, "bundled_fallback");
  assert.equal(rbRes.verified, true);
  assert.equal(rbRes.payload.version, 100);
  assert.match(rbRes.fallbackReason, /Rollback rejected/);

  // Network offline error -> falls back cleanly to verified bundled list
  const offRes = await fetchVerifiedThreatList({
    fallbackManifest: v1,
    publicKeySpkiB64: pubB64,
    fetchImpl: async () => { throw new Error("Network offline"); },
  });
  assert.equal(offRes.source, "bundled_fallback");
  assert.equal(offRes.verified, true);
  assert.equal(offRes.payload.version, 100);
});
