import { MULTI_PART_TLDS } from "./brands";
import { refangUrl } from "./defang";
import { unicodeFromHostname } from "./homoglyph";
import type { ParsedLink } from "./types";

const IPV4 = /^(?:\d{1,3}\.){3}\d{1,3}$/;

export function normalizeUserInput(raw: string): string {
  let value = raw.trim();
  if (!value) return "";
  value = refangUrl(value);
  if (!/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(value)) {
    value = `https://${value}`;
  }
  return value;
}

export function splitHost(hostname: string): {
  registrableDomain: string;
  subdomain: string;
  tld: string;
  labels: string[];
} {
  const host = hostname.replace(/\.$/, "").toLowerCase().replace(/^\[|\]$/g, "");
  const labels = host.split(".").filter(Boolean);
  if (IPV4.test(host) || host.includes(":")) {
    return { registrableDomain: host, subdomain: "", tld: "", labels };
  }
  if (labels.length < 2) {
    return { registrableDomain: host, subdomain: "", tld: labels[0] ?? "", labels };
  }
  const lastTwo = labels.slice(-2).join(".");
  const lastThree = labels.slice(-3).join(".");
  if (labels.length >= 3 && MULTI_PART_TLDS.has(lastTwo)) {
    return {
      registrableDomain: lastThree,
      subdomain: labels.slice(0, -3).join("."),
      tld: lastTwo,
      labels,
    };
  }
  return {
    registrableDomain: lastTwo,
    subdomain: labels.slice(0, -2).join("."),
    tld: labels[labels.length - 1] ?? "",
    labels,
  };
}

export function parseLink(raw: string): { ok: true; parsed: ParsedLink } | { ok: false; error: string } {
  const input = raw.trim();
  if (!input) return { ok: false, error: "Paste a link first." };

  const candidate = normalizeUserInput(input);
  let url: URL;
  try {
    url = new URL(candidate);
  } catch {
    return { ok: false, error: "That does not look like a valid URL." };
  }

  if (!url.hostname) {
    return { ok: false, error: "That URL is missing a domain." };
  }

  const hostname = url.hostname.toLowerCase();
  const unicodeHostname = unicodeFromHostname(hostname);
  const parts = splitHost(hostname);

  return {
    ok: true,
    parsed: {
      input,
      href: url.href,
      protocol: url.protocol,
      hostname,
      unicodeHostname,
      port: url.port,
      pathname: url.pathname,
      search: url.search,
      hash: url.hash,
      username: url.username,
      password: url.password,
      registrableDomain: parts.registrableDomain,
      subdomain: parts.subdomain,
      tld: parts.tld,
      labels: parts.labels,
    },
  };
}

export function isIpLiteral(hostname: string): boolean {
  const host = hostname.replace(/^\[|\]$/g, "");
  if (IPV4.test(host)) return true;
  if (host.includes(":")) return true;
  if (/^\d+$/.test(host) && host.length >= 8) return true;
  if (/^0x[0-9a-f]+$/i.test(host)) return true;
  return false;
}
