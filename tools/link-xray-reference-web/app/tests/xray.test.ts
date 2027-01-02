import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { DEMO_PRESETS, analyzeUrl } from "../src/lib/analyze";
import { defangUrl, refangUrl } from "../src/lib/defang";
import { detectHomoglyphs, foldHomoglyphs } from "../src/lib/homoglyph";
import { parseLink } from "../src/lib/parse-url";
import { hostnameToUnicode } from "../src/lib/punycode";
import { detectSecret } from "../src/lib/secret-guard";
import { pinnedRequest } from "../src/lib/pinned-fetch";
import {
  assertPublicAddresses,
  assertSafeHttpUrl,
  hostnameLooksPrivate,
  isBlockedIp,
} from "../src/lib/ssrf";

const SEED_12 =
  "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const SEED_24 =
  "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art";
const HEX_KEY = "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318";

describe("punycode and homoglyphs", () => {
  it("decodes punycode labels", () => {
    const parsed = parseLink("https://phäntom-claim-airdrop.xyz/connect-wallet");
    assert.equal(parsed.ok, true);
    if (!parsed.ok) return;
    assert.match(parsed.parsed.hostname, /xn--/);
    const unicode = hostnameToUnicode(parsed.parsed.hostname);
    assert.match(unicode, /phäntom|phantom/);
    assert.equal(parsed.parsed.unicodeHostname.includes("xn--"), false);
  });

  it("flags unicode homoglyphs and folds accented letters", () => {
    const glyphs = detectHomoglyphs("xn--phntom-test.xyz", "phäntom-test.xyz");
    assert.equal(glyphs.unicode, true);
    assert.equal(foldHomoglyphs("phäntom"), "phantom");
    assert.equal(foldHomoglyphs("раураl"), "paypal");
  });

  it("detects Cyrillic lookalike letters", () => {
    const folded = foldHomoglyphs("metamаsk");
    assert.equal(folded, "metamask");
  });
});

describe("typosquats and brand impersonation", () => {
  it("flags Phantom typosquats", () => {
    const report = analyzeUrl("https://phanton.app/login");
    assert.ok(report.redFlags.some((f) => f.id === "brand"));
    assert.ok(report.score < 80);
  });

  it("flags brand names stuffed into a lookalike domain", () => {
    const report = analyzeUrl("https://claim.jupiter-bonus-drop.top/verify-wallet");
    assert.ok(report.redFlags.some((f) => f.id === "brand"));
    assert.equal(report.grade, "F");
  });

  it("treats the official Jupiter host as clean", () => {
    const report = analyzeUrl("https://jup.ag");
    assert.equal(report.grade, "A");
    assert.ok(report.score >= 90);
    assert.ok(report.greenSignals.some((f) => f.id === "official"));
  });
});

describe("fake airdrop keywords and drainers", () => {
  it("flags claim, airdrop, and connect-wallet bait", () => {
    const report = analyzeUrl("https://phäntom-claim-airdrop.xyz/connect-wallet");
    assert.ok(report.redFlags.some((f) => f.id === "keywords"));
    assert.ok(report.redFlags.some((f) => f.id === "homoglyph" || f.id === "punycode"));
    assert.ok(report.redFlags.some((f) => f.id === "tld"));
    assert.equal(report.grade, "F");
  });

  it("flags verify-wallet paths and suspicious TLDs", () => {
    const report = analyzeUrl("https://claim.jupiter-bonus-drop.top/verify-wallet");
    assert.ok(report.technical.keywords && Array.isArray(report.technical.keywords));
    const keywords = report.technical.keywords as string[];
    assert.ok(keywords.includes("verify-wallet") || keywords.includes("verify") || keywords.includes("claim"));
    assert.ok(report.redFlags.some((f) => f.id === "tld"));
  });

  it("flags URL shorteners, IP hosts, and @ tricks", () => {
    const short = analyzeUrl("https://bit.ly/not-a-real-drop");
    assert.ok(short.redFlags.some((f) => f.id === "shortener"));

    const ip = analyzeUrl("http://192.0.2.10/connect-wallet");
    assert.ok(ip.redFlags.some((f) => f.id === "ip"));

    const trick = analyzeUrl("https://jup.ag@evil-claim.xyz/verify");
    assert.ok(trick.redFlags.some((f) => f.id === "at"));
  });
});

describe("SSRF guard", () => {
  it("blocks loopback, private, and link-local IPs", () => {
    assert.equal(isBlockedIp("127.0.0.1"), true);
    assert.equal(isBlockedIp("10.0.0.8"), true);
    assert.equal(isBlockedIp("192.168.1.20"), true);
    assert.equal(isBlockedIp("172.16.5.4"), true);
    assert.equal(isBlockedIp("169.254.169.254"), true);
    assert.equal(isBlockedIp("::1"), true);
    assert.equal(isBlockedIp("fe80::1"), true);
    assert.equal(isBlockedIp("8.8.8.8"), false);
  });

  it("blocks RFC 2544 benchmark space and other reserved ranges", () => {
    assert.equal(isBlockedIp("198.18.128.5"), true);
    assert.equal(isBlockedIp("198.18.0.1"), true);
    assert.equal(isBlockedIp("198.19.255.254"), true);
    assert.equal(isBlockedIp("0.0.0.0"), true);
    assert.equal(isBlockedIp("100.64.0.1"), true);
    assert.equal(isBlockedIp("192.0.0.1"), true);
    assert.equal(isBlockedIp("192.0.2.10"), true);
    assert.equal(isBlockedIp("198.51.100.20"), true);
    assert.equal(isBlockedIp("203.0.113.30"), true);
    assert.equal(isBlockedIp("224.0.0.1"), true);
    assert.equal(isBlockedIp("240.0.0.1"), true);
    assert.equal(isBlockedIp("fc00::1"), true);
    assert.equal(isBlockedIp("::ffff:127.0.0.1"), true);
    assert.equal(isBlockedIp("::ffff:198.18.128.5"), true);
    assert.equal(assertPublicAddresses(["198.18.128.5"]).ok, false);
    assert.equal(assertSafeHttpUrl("https://198.18.128.5/").ok, false);
    assert.equal(assertSafeHttpUrl("ftp://example.com/").ok, false);
    assert.equal(assertSafeHttpUrl("https://example.com:8443/").ok, false);
  });

  it("blocks localhost hostnames and credentialed URLs", () => {
    assert.equal(hostnameLooksPrivate("localhost"), true);
    assert.equal(hostnameLooksPrivate("metadata.google.internal"), true);
    const local = assertSafeHttpUrl("http://127.0.0.1/admin");
    assert.equal(local.ok, false);
    const creds = assertSafeHttpUrl("https://user:pass@example.com");
    assert.equal(creds.ok, false);
    const pub = assertSafeHttpUrl("https://jup.ag");
    assert.equal(pub.ok, true);
  });

  it("rejects resolved private addresses", () => {
    const blocked = assertPublicAddresses(["127.0.0.1"]);
    assert.equal(blocked.ok, false);
    const mixed = assertPublicAddresses(["8.8.8.8", "10.1.1.1"]);
    assert.equal(mixed.ok, false);
    const ok = assertPublicAddresses(["1.1.1.1"]);
    assert.equal(ok.ok, true);
  });

  it("refuses to open a pinned connection to a private address", async () => {
    await assert.rejects(
      () =>
        pinnedRequest(new URL("https://example.com/"), ["127.0.0.1"], {
          method: "HEAD",
          timeoutMs: 500,
        }),
      /blocked|public|private/i,
    );
    await assert.rejects(
      () =>
        pinnedRequest(new URL("http://example.com/"), ["169.254.169.254"], {
          method: "HEAD",
          timeoutMs: 500,
        }),
      /blocked|public|private/i,
    );
  });
});

describe("seed-phrase STOP guard", () => {
  it("detects 12- and 24-word seed phrases", () => {
    assert.equal(detectSecret(SEED_12)?.kind, "seed");
    assert.equal(detectSecret(SEED_24)?.kind, "seed");
  });

  it("detects private keys", () => {
    assert.equal(detectSecret(HEX_KEY)?.kind, "private-key");
    assert.equal(detectSecret(HEX_KEY.slice(2))?.kind, "private-key");
  });

  it("does not treat ordinary URLs as secrets", () => {
    assert.equal(detectSecret("https://jup.ag"), null);
    assert.equal(detectSecret("https://phäntom-claim-airdrop.xyz/connect-wallet"), null);
  });
});

describe("defanging", () => {
  it("breaks scheme and dots so the link is safer to paste", () => {
    assert.equal(defangUrl("https://jup.ag"), "hxxps://jup[.]ag");
    assert.equal(defangUrl("http://bit.ly/abc"), "hxxp://bit[.]ly/abc");
    assert.equal(refangUrl("hxxps://jup[.]ag"), "https://jup.ag");
  });
});

describe("demo presets", () => {
  it("ships the three required fictional demos and expected grades", () => {
    assert.equal(DEMO_PRESETS.length, 3);
    assert.equal(DEMO_PRESETS[0].url, "https://jup.ag");
    assert.equal(analyzeUrl(DEMO_PRESETS[0].url).grade, "A");
    assert.equal(analyzeUrl(DEMO_PRESETS[1].url).grade, "F");
    assert.equal(analyzeUrl(DEMO_PRESETS[2].url).grade, "F");
  });

  it("does not show generic HTTPS or DNS greens on Grade D/F traps", () => {
    const trap = analyzeUrl(DEMO_PRESETS[2].url, {
      attempted: true,
      ok: true,
      dns: { resolved: true, addresses: ["198.18.128.5"] },
      redirects: { hops: [{ url: DEMO_PRESETS[2].url, status: 200 }] },
    });
    assert.equal(trap.grade, "F");
    assert.equal(trap.greenSignals.some((s) => s.id === "https" || s.id === "dns"), false);
    assert.equal(trap.fictionalDemo, true);
    assert.match(trap.scannedAt, /\d/);
  });

  it("never uses Costco Cat as a scam example", () => {
    const blob = JSON.stringify(DEMO_PRESETS).toLowerCase();
    assert.equal(blob.includes("costco"), false);
    assert.equal(blob.includes("$ccat"), false);
    assert.equal(blob.includes("ccat"), false);
  });
});
