import { describe, expect, it } from "vitest";
import { classifyIpHost } from "../src/lib/ip";
import { inspectUrl, originalHostname, registrable } from "../src/lib/urlcheck";
import { detectInput } from "../src/lib/detect";

describe("IPv6 and CGNAT checks", () => {
  const stopHosts = [
    "https://[::1]/",
    "https://[::ffff:127.0.0.1]/",
    "https://[fe80::1]/",
    "https://[fc00::1]/",
    "https://[fd00::1]/",
    "https://100.64.0.1/",
    "https://100.127.1.2/",
  ];

  it.each(stopHosts)("flags %s as STOP", (url) => {
    const result = inspectUrl(url);
    expect(result.verdict).toBe("STOP");
    expect(result.findings.some((finding) => finding.id === "raw-ip" && finding.severity === "stop")).toBe(
      true,
    );
  });

  it("classifies mapped loopback and CGNAT as stop", () => {
    expect(classifyIpHost("::1")).toBe("stop");
    expect(classifyIpHost("::ffff:127.0.0.1")).toBe("stop");
    expect(classifyIpHost("100.64.1.2")).toBe("stop");
  });

  it("detects bracketed IPv6 as a URL", () => {
    expect(detectInput("[::1]").kind).toBe("url");
  });
});

describe("@ handles versus userinfo", () => {
  it("keeps the real host when @ is only in the path", () => {
    expect(originalHostname("https://x.com/@CostcoPussyCat")).toBe("x.com");
    expect(originalHostname("https://youtube.com/@early4lph4")).toBe("youtube.com");
    const x = inspectUrl("https://x.com/@CostcoPussyCat");
    const yt = inspectUrl("https://youtube.com/@early4lph4");
    expect(x.findings.some((finding) => finding.id === "userinfo")).toBe(false);
    expect(yt.findings.some((finding) => finding.id === "userinfo")).toBe(false);
    expect(x.verdict).not.toBe("STOP");
    expect(yt.verdict).not.toBe("STOP");
  });

  it("still flags @ in the authority as userinfo", () => {
    const result = inspectUrl("https://phantom.app@evil.example/login");
    expect(result.findings.some((finding) => finding.id === "userinfo")).toBe(true);
    expect(result.verdict).toBe("STOP");
  });

  it("still runs homoglyph checks when a path contains @", () => {
    const result = inspectUrl("https://ph\u0430ntom.example/@claim");
    expect(originalHostname("https://ph\u0430ntom.example/@claim")).toBe("ph\u0430ntom.example");
    expect(result.findings.some((finding) => finding.id === "homoglyph")).toBe(true);
  });
});

describe("public suffix registrable names", () => {
  it("keeps two-part public suffixes", () => {
    expect(registrable("shop.example.co.uk")).toBe("example.co.uk");
    expect(registrable("wallet.example.com.au")).toBe("example.com.au");
    expect(registrable("app.example.org.uk")).toBe("example.org.uk");
    expect(registrable("claim.example.com.br")).toBe("example.com.br");
    expect(registrable("dex.example.co.jp")).toBe("example.co.jp");
  });
});
