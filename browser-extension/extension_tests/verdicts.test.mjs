import test from "node:test";
import assert from "node:assert/strict";
import { getDb } from "./helpers.mjs";
import * as C from "../lib/checker.js";

const check = async (s) => C.checkTarget(s, await getDb());

test("known phishing domains are SCAM", async () => {
  for (const s of ["0-chain.com", "0-cz.com", "0-213008-google.ph", "007-trustwallet.com", "https://0-chain.com/connect"]) {
    const r = await check(s);
    assert.equal(r.verdict, "SCAM", s);
  }
});

test("subdomains of a known phishing domain are SCAM", async () => {
  const r = await check("https://secure.login.0-chain.com/wallet");
  assert.equal(r.verdict, "SCAM");
  assert.equal(r.matched, "0-chain.com");
  assert.equal((await check("sub.0-73-fr-66.vercel.app")).verdict, "SCAM");
});

test("a listed domain being a subdomain of the checked host does NOT flag the parent", async () => {
  // 0-chain.com.k1n6a.com is listed; that must not make k1n6a.com itself a hit unless k1n6a.com is listed.
  const db = await getDb();
  const parentListed = await C.indexHasText(db.phishing, "k1n6a.com");
  const r = await check("k1n6a.com");
  if (!parentListed) assert.notEqual(r.matched, "0-chain.com.k1n6a.com");
});

test("trailing dots, www. prefix and uppercase still match phishing domains", async () => {
  for (const s of ["0-chain.com.", "https://0-chain.com./", "www.0-chain.com", "WWW.0-CHAIN.COM.", "HTTPS://WWW.0-Chain.Com../x", "0-chain.com.."]) {
    assert.equal((await check(s)).verdict, "SCAM", s);
  }
});

test("phishing subdomain on shared hosting is SCAM but the bare shared root is not", async () => {
  assert.equal((await check("0-73-fr-66.vercel.app")).verdict, "SCAM");
  const root = await check("https://vercel.app/");
  assert.notEqual(root.verdict, "SCAM");
  assert.notEqual((await check("pages.dev")).verdict, "SCAM");
});

test("path-specific phishing pages are SCAM, including deeper paths; sibling paths are not", async () => {
  assert.equal((await check("https://sites.google.com/99cryptowallet.com/exoduswalletextension")).verdict, "SCAM");
  assert.equal((await check("https://sites.google.com/99cryptowallet.com/exoduswalletextension/")).verdict, "SCAM");
  assert.equal((await check("https://sites.google.com/99cryptowallet.com/exoduswalletextension/home?x=1")).verdict, "SCAM");
  assert.equal((await check("https://SITES.google.com/99CryptoWallet.com/ExodusWalletExtension")).verdict, "SCAM");
  assert.equal((await check("https://sites.google.com/backpacklogi.com/backpack-extension/home")).verdict, "SCAM");
  assert.notEqual((await check("https://sites.google.com/99cryptowallet.com/exoduswalletextensionXYZ")).verdict, "SCAM");
  assert.notEqual((await check("https://sites.google.com/view/some-normal-page")).verdict, "SCAM");
  assert.notEqual((await check("sites.google.com")).verdict, "SCAM");
});

test("known malicious IP address is SCAM", async () => {
  assert.equal((await check("http://102.220.160.214/")).verdict, "SCAM");
});

test("official costcocat.com and allowlisted domains are SAFE", async () => {
  for (const s of ["costcocat.com", "https://www.costcocat.com/", "google.com", "phantom.app", "jup.ag", "solscan.io", "wikipedia.org", "en.wikipedia.org", "x.com"]) {
    const r = await check(s);
    assert.equal(r.verdict, "SAFE", s + " -> " + r.verdict + " " + r.reason);
  }
});

test("unknown / unlisted clean domains are neutral NOT_LISTED, never SAFE", async () => {
  const db = await getDb();
  for (const s of ["example.com", "https://www.example.com/", "amazon.com", "bbc.co.uk", "https://example.org/some/page"]) {
    const host = C.parseTarget(s).host;
    assert.equal(db.rules.allowlist.some((a) => host === a || host.endsWith("." + a)), false, s + " unexpectedly allowlisted");
    const r = await check(s);
    assert.equal(r.verdict, "NOT_LISTED", s + " -> " + r.verdict + " " + r.reason);
    assert.notEqual(r.verdict, "SAFE");
  }
  const r = await check("example.com");
  assert.equal(r.reason, "Not on our phishing list or official allowlist \u2014 double-check the URL before connecting a wallet.");
});

test("bare shared-hosting roots are NOT_LISTED (not green SAFE) and listed phishing subdomains stay SCAM", async () => {
  // v1.0.2: shared hosts are checked before the allowlist, so sites.google.com is NOT_LISTED.
  for (const s of ["https://vercel.app/", "pages.dev", "github.io", "netlify.app"]) {
    assert.equal((await check(s)).verdict, "NOT_LISTED", s);
  }
  assert.equal((await check("0-73-fr-66.vercel.app")).verdict, "SCAM");
  assert.equal((await check("sites.google.com")).verdict, "NOT_LISTED");
});

test("SAFE is only ever returned for the official site or an allowlisted domain", async () => {
  const db = await getDb();
  const samples = ["example.com", "amazon.com", "bbc.co.uk", "vercel.app", "costcocat.com", "shop.costcocat.com", "google.com",
    "0-chain.com", "costcocat-airdrop.com", "chrome://extensions", "", "8.8.8.8", "some-random-site-12345.xyz",
    ...db.rules.allowlist, ...db.rules.sharedHostingRoots];
  for (const s of samples) {
    const r = await check(s);
    if (r.verdict === "SAFE") {
      assert.equal(r.allowlisted, true, s);
      assert.ok(db.rules.allowlist.includes(r.matched), s);
    }
  }
});

test("every allowlisted domain is SAFE", async () => {
  const db = await getDb();
  for (const a of db.rules.allowlist) {
    assert.equal((await check(a)).verdict, "SAFE", a);
  }
});

test("lookalike / impersonation domains are WARN", async () => {
  for (const s of ["costcocat-airdrop.com", "costcocats.com", "ccat.xyz", "pumpfun-claim.io", "metamask.io.evil.com"]) {
    const r = await check(s);
    assert.equal(r.verdict, "WARN", s + " -> " + r.verdict + " " + r.reason);
  }
  const r = await check("costcocat-airdrop.com");
  assert.equal(r.brand, "Costco Cat");
  assert.deepEqual(r.officialDomains, ["costcocat.com"]);
});

test("official brand domains and subdomains are never WARN", async () => {
  for (const s of ["costcocat.com", "shop.costcocat.com", "phantom.app", "phantom.com"]) {
    assert.equal((await check(s)).verdict, "SAFE", s);
  }
});

test("non-web pages and invalid input return NA", async () => {
  for (const s of ["chrome://extensions", "about:blank", "", "not a url"]) {
    assert.equal((await check(s)).verdict, "NA", JSON.stringify(s));
  }
});

test("badge mapping: SAFE green, WARN amber, SCAM red, NA cleared", () => {
  assert.equal(C.BADGE.SAFE.text, "SAFE");
  assert.equal(C.BADGE.WARN.text, "WARN");
  assert.equal(C.BADGE.SCAM.text, "SCAM");
  assert.equal(C.BADGE.NA.text, "");
  for (const k of ["SAFE", "WARN", "SCAM"]) assert.match(C.BADGE[k].color, /^#[0-9A-F]{6}$/i);
});

test("badge mapping: NOT_LISTED is a short neutral slate INFO badge; SAFE stays green", () => {
  assert.equal(C.BADGE.NOT_LISTED.text, "INFO");
  assert.ok(C.BADGE.NOT_LISTED.text.length <= 4, "toolbar badge text must stay short");
  assert.equal(C.BADGE.NOT_LISTED.color.toUpperCase(), "#64748B");
  assert.notEqual(C.BADGE.NOT_LISTED.color.toUpperCase(), C.BADGE.SAFE.color.toUpperCase());
  assert.equal(C.BADGE.SAFE.color.toUpperCase(), "#1E8E3E");
  assert.equal(C.BADGE.WARN.color.toUpperCase(), "#E8A317");
  assert.equal(C.BADGE.SCAM.color.toUpperCase(), "#D93025");
});

// ---- v1.0.2: Kepler #2 adversarial review fixes ----

test("v1.0.2 fix 1: lookalikes from the imported MetaMask whitelist are never SAFE (WARN or SCAM)", async () => {
  const db = await getDb();
  for (const s of ["metmask.com", "metacask.com", "metacask.io", "opensea.ru", "opensee.io", "openseo.so",
    "metatask.io", "metamark.lt"]) {
    assert.equal(db.rules.allowlist.includes(s), false, s + " must not be allowlisted");
    const r = await check(s);
    assert.ok(r.verdict === "WARN" || r.verdict === "SCAM", s + " -> " + r.verdict);
  }
  // Other former whitelist entries that are not protected brands must at least never be SAFE.
  for (const s of ["cryptofitties.com", "cryptotitties.fun", "etcerscan.com", "opengea.org", "openseal.ch"]) {
    assert.equal(db.rules.allowlist.includes(s), false, s + " must not be allowlisted");
    assert.notEqual((await check(s)).verdict, "SAFE", s);
  }
  for (const s of ["metmask.com", "metacask.com", "opensea.ru"]) {
    assert.equal((await check("https://www." + s + "/login")).verdict, "WARN", s);
  }
  // Real official domains stay SAFE.
  for (const s of ["metamask.io", "opensea.io", "ledger.com"]) assert.equal((await check(s)).verdict, "SAFE", s);
});

test("v1.0.2 fix 1: allowlist is curated (no imported MetaMask whitelist entries, no shared hosts, no local addresses)", async () => {
  const db = await getDb();
  const banned = ["metmask.com", "metacask.com", "metacask.io", "opensea.ru", "opensea.gr", "openseal.ch", "openseam.co",
    "metatask.io", "localhost", "127.0.0.1", "t.me", "discord.gg"];
  for (const b of banned) assert.equal(db.rules.allowlist.includes(b), false, b);
  assert.ok(db.rules.allowlist.includes("costcocat.com"));
  assert.ok(db.rules.allowlist.length < 80, "allowlist should be the curated list, got " + db.rules.allowlist.length);
  const shared = db.rules.sharedHostingRoots || [];
  for (const a of db.rules.allowlist) {
    assert.equal(shared.some((r) => a === r || a.endsWith("." + r)), false, a + " is a shared host but allowlisted");
  }
});

test("v1.0.2 fix 2: shared-hosting roots and their subdomains are NOT_LISTED, checked before the allowlist", async () => {
  for (const s of ["sites.google.com", "https://sites.google.com/view/anything", "docs.google.com",
    "https://docs.google.com/document/d/abc", "drive.google.com", "t.me", "https://t.me/somechannel",
    "discord.gg", "https://discord.gg/abc123", "vercel.app", "netlify.app", "github.io", "pages.dev",
    "https://someone.github.io/", "my-app.vercel.app", "demo.netlify.app", "x.pages.dev"]) {
    const r = await check(s);
    assert.equal(r.verdict, "NOT_LISTED", s + " -> " + r.verdict + " " + r.reason);
  }
  // Parent domains that are curated stay SAFE.
  for (const s of ["google.com", "www.google.com", "github.com", "discord.com"]) {
    assert.equal((await check(s)).verdict, "SAFE", s);
  }
});

test("v1.0.2 fix 2: known phishing pages/subdomains on shared hosts stay SCAM; brand lookalikes on shared hosts stay WARN", async () => {
  assert.equal((await check("https://sites.google.com/99cryptowallet.com/exoduswalletextension")).verdict, "SCAM");
  assert.equal((await check("https://sites.google.com/coinslogi.com/trustwallet-extension/home")).verdict, "SCAM");
  assert.equal((await check("0-73-fr-66.vercel.app")).verdict, "SCAM");
  assert.equal((await check("costcocat.vercel.app")).verdict, "WARN");
  assert.equal((await check("phantom-wallet.github.io")).verdict, "WARN");
});

test("v1.0.2 fix 3: localhost and loopback addresses are never SAFE", async () => {
  const db = await getDb();
  for (const a of ["localhost", "127.0.0.1"]) assert.equal(db.rules.allowlist.includes(a), false, a);
  for (const s of ["localhost", "http://localhost:3000/", "http://localhost:8080/admin", "app.localhost",
    "127.0.0.1", "http://127.0.0.1:8545/", "127.0.0.2", "http://[::1]:3000/", "0.0.0.0"]) {
    const r = await check(s);
    assert.notEqual(r.verdict, "SAFE", s);
    assert.ok(r.verdict === "NOT_LISTED" || r.verdict === "NA", s + " -> " + r.verdict);
  }
});
