import test from "node:test";
import assert from "node:assert/strict";
import { getDb, read, refHash64 } from "./helpers.mjs";
import * as C from "../lib/checker.js";

test("index files are whole 8-byte records and match rules.json metadata counts", async () => {
  const db = await getDb();
  assert.equal(read("data/phishing_hashes.bin").length % 8, 0);
  assert.equal(read("data/path_hashes.bin").length % 8, 0);
  assert.equal(db.phishing.size, db.rules.metadata.totalDomainsIndexed);
  assert.equal(db.paths.size, db.rules.metadata.totalPathsIndexed);
  assert.equal(db.rules.metadata.hashAlgorithm, "SHA-256-64BE");
});

test("index files are sorted ascending (required for binary search)", async () => {
  const db = await getDb();
  for (const idx of [db.phishing, db.paths]) {
    for (let i = 1; i < idx.size; i++) {
      assert.ok(idx.view.getBigUint64((i - 1) * 8, false) <= idx.view.getBigUint64(i * 8, false), "unsorted at " + i);
    }
  }
});

test("JS SHA-256 64-bit big-endian prefix matches node:crypto reference", async () => {
  for (const s of ["", "costcocat.com", "0-chain.com", "sites.google.com/99cryptowallet.com/exoduswalletextension", "xn--exmple-cua.com", "102.220.160.214"]) {
    assert.equal(await C.sha256Prefix64(s), refHash64(s), s);
  }
});

test("binary search finds first, last, and middle entries and rejects absent values", async () => {
  const db = await getDb();
  const idx = db.phishing;
  const at = (i) => idx.view.getBigUint64(i * 8, false);
  assert.ok(C.indexHas(idx, at(0)));
  assert.ok(C.indexHas(idx, at(idx.size - 1)));
  assert.ok(C.indexHas(idx, at(Math.floor(idx.size / 2))));
  // A value smaller than everything / larger than everything
  assert.equal(C.indexHas(idx, 0n) && at(0) !== 0n, false);
  const max = (1n << 64n) - 1n;
  assert.equal(C.indexHas(idx, max) && at(idx.size - 1) !== max, false);
  // Gap between two neighbours is absent
  for (let i = 1; i < 50; i++) {
    const a = at(i - 1), b = at(i);
    if (b - a > 1n) { assert.equal(C.indexHas(idx, a + 1n), false); break; }
  }
});

test("makeIndex rejects a truncated (non multiple of 8) buffer", () => {
  assert.throws(() => C.makeIndex(new Uint8Array(10)));
});

test("known phishing domains are present in the hash index", async () => {
  const db = await getDb();
  for (const d of ["0-chain.com", "0-cz.com", "0-73-fr-66.vercel.app", "0-213008-google.ph", "007-trustwallet.com"]) {
    assert.ok(await C.indexHasText(db.phishing, d), d);
  }
});

test("clean and official domains are not in the hash index", async () => {
  const db = await getDb();
  for (const d of ["costcocat.com", "google.com", "example.com", "phantom.app", "vercel.app", "sites.google.com"]) {
    assert.equal(await C.indexHasText(db.phishing, d), false, d);
  }
});

test("known path-specific phishing entry is present in the path index", async () => {
  const db = await getDb();
  assert.ok(await C.indexHasText(db.paths, "sites.google.com/99cryptowallet.com/exoduswalletextension"));
  assert.ok(await C.indexHasText(db.paths, "sites.google.com/backpacklogi.com/backpack-extension/home"));
});

test("known malicious IP is in the domain index", async () => {
  const db = await getDb();
  assert.ok(await C.indexHasText(db.phishing, "102.220.160.214"));
});
