import { isIP } from "node:net";

const BLOCKED_HOSTS = new Set([
  "localhost",
  "localhost.localdomain",
  "metadata.google.internal",
  "metadata.google.com",
  "metadata",
]);

export function ipv4ToInt(ip: string): number | null {
  const parts = ip.split(".");
  if (parts.length !== 4) return null;
  let n = 0;
  for (const part of parts) {
    if (!/^\d{1,3}$/.test(part)) return null;
    const v = Number(part);
    if (v > 255) return null;
    n = (n << 8) + v;
  }
  return n >>> 0;
}

function inCidr(ipInt: number, base: string, bits: number): boolean {
  const baseInt = ipv4ToInt(base);
  if (baseInt === null) return false;
  const mask = bits === 0 ? 0 : (~0 << (32 - bits)) >>> 0;
  return (ipInt & mask) === (baseInt & mask);
}

export function isBlockedIpv4(ip: string): boolean {
  const n = ipv4ToInt(ip);
  if (n === null) return true;
  return (
    inCidr(n, "0.0.0.0", 8) ||
    inCidr(n, "10.0.0.0", 8) ||
    inCidr(n, "100.64.0.0", 10) ||
    inCidr(n, "127.0.0.0", 8) ||
    inCidr(n, "169.254.0.0", 16) ||
    inCidr(n, "172.16.0.0", 12) ||
    inCidr(n, "192.0.0.0", 24) ||
    inCidr(n, "192.0.2.0", 24) ||
    inCidr(n, "192.88.99.0", 24) ||
    inCidr(n, "192.168.0.0", 16) ||
    inCidr(n, "198.18.0.0", 15) ||
    inCidr(n, "198.51.100.0", 24) ||
    inCidr(n, "203.0.113.0", 24) ||
    inCidr(n, "224.0.0.0", 4) ||
    inCidr(n, "240.0.0.0", 4)
  );
}

function expandIpv6(ip: string): string | null {
  let raw = ip.toLowerCase().split("%")[0];
  const dotted = raw.match(/^(.*:)(\d{1,3}(?:\.\d{1,3}){3})$/);
  if (dotted) {
    const v4 = ipv4ToInt(dotted[2]);
    if (v4 === null) return null;
    const hi = ((v4 >>> 16) & 0xffff).toString(16);
    const lo = (v4 & 0xffff).toString(16);
    raw = `${dotted[1]}${hi}:${lo}`;
  }
  if (!raw.includes(":")) return null;
  const halves = raw.split("::");
  if (halves.length > 2) return null;
  const head = halves[0] ? halves[0].split(":") : [];
  const tail = halves.length === 2 && halves[1] ? halves[1].split(":") : [];
  if (head.some((p) => p.length > 4) || tail.some((p) => p.length > 4)) return null;
  const missing = 8 - (head.length + tail.length);
  if (halves.length === 1 && head.length !== 8) return null;
  if (halves.length === 2 && missing < 0) return null;
  const filled = [
    ...head,
    ...Array(halves.length === 2 ? missing : 0).fill("0"),
    ...tail,
  ];
  if (filled.length !== 8) return null;
  return filled.map((p) => p.padStart(4, "0")).join(":");
}

export function isBlockedIpv6(ip: string): boolean {
  const full = expandIpv6(ip);
  if (!full) return true;
  if (full === "0000:0000:0000:0000:0000:0000:0000:0001" || full === "0000:0000:0000:0000:0000:0000:0000:0000") {
    return true;
  }
  // IPv4-mapped ::ffff:0:0/96 — judge the embedded IPv4, and treat the mapped form as non-public when that IPv4 is reserved.
  if (full.startsWith("0000:0000:0000:0000:0000:ffff:")) {
    const last = full.split(":").slice(6).join("");
    const a = parseInt(last.slice(0, 2), 16);
    const b = parseInt(last.slice(2, 4), 16);
    const c = parseInt(last.slice(4, 6), 16);
    const d = parseInt(last.slice(6, 8), 16);
    return isBlockedIpv4(`${a}.${b}.${c}.${d}`);
  }
  const first = parseInt(full.slice(0, 4), 16);
  const second = parseInt(full.slice(5, 9), 16);
  // fc00::/7 unique local, fe80::/10 link-local, ff00::/8 multicast
  if ((first & 0xfe00) === 0xfc00) return true;
  if ((first & 0xffc0) === 0xfe80) return true;
  if ((first & 0xff00) === 0xff00) return true;
  // 2001:db8::/32 documentation, 100::/64 discard, 2001:10::/28 ORCHID
  if (first === 0x2001 && second === 0x0db8) return true;
  if (first === 0x0100 && second === 0) return true;
  if (first === 0x2001 && (second & 0xfff0) === 0x0010) return true;
  return false;
}

export function isBlockedIp(ip: string): boolean {
  const version = isIP(ip);
  if (version === 4) return isBlockedIpv4(ip);
  if (version === 6) return isBlockedIpv6(ip);
  return true;
}

export function hostnameLooksPrivate(hostname: string): boolean {
  const host = hostname.replace(/\.$/, "").toLowerCase().replace(/^\[|\]$/g, "");
  if (!host) return true;
  if (BLOCKED_HOSTS.has(host)) return true;
  if (host.endsWith(".localhost") || host.endsWith(".local") || host.endsWith(".internal") || host.endsWith(".lan")) {
    return true;
  }
  if (isIP(host)) return isBlockedIp(host);
  return false;
}

export interface SafeUrlOk {
  ok: true;
  url: URL;
}

export interface SafeUrlErr {
  ok: false;
  reason: string;
}

export function assertSafeHttpUrl(raw: string): SafeUrlOk | SafeUrlErr {
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    return { ok: false, reason: "URL could not be parsed." };
  }

  if (url.protocol !== "http:" && url.protocol !== "https:") {
    return { ok: false, reason: "Only http and https URLs can be checked." };
  }

  if (url.username || url.password) {
    return { ok: false, reason: "URLs with embedded credentials are not fetched." };
  }

  const port = url.port ? Number(url.port) : url.protocol === "https:" ? 443 : 80;
  if (port !== 80 && port !== 443) {
    return { ok: false, reason: "Only ports 80 and 443 can be checked." };
  }

  if (hostnameLooksPrivate(url.hostname)) {
    return { ok: false, reason: "Non-public, private, loopback, link-local, and reserved hosts are blocked." };
  }

  return { ok: true, url };
}

export function assertPublicAddresses(addresses: string[]): SafeUrlErr | { ok: true } {
  if (!addresses.length) {
    return { ok: false, reason: "Hostname did not resolve to a public address." };
  }
  for (const address of addresses) {
    if (isBlockedIp(address)) {
      return { ok: false, reason: "Hostname resolved to a non-public or reserved address." };
    }
  }
  return { ok: true };
}
