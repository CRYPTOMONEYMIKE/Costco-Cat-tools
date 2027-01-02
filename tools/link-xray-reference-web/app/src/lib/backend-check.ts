import dns from "node:dns/promises";
import { pinnedFetchFollow, pinnedRequest, responseHeader } from "./pinned-fetch";
import { assertPublicAddresses, assertSafeHttpUrl } from "./ssrf";
import type { BackendMetadata } from "./types";

const LOOKUP_TIMEOUT_MS = 2500;
const FETCH_TIMEOUT_MS = 3500;
const RDAP_TIMEOUT_MS = 3500;
const MAX_HOPS = 5;
const MAX_JSON_BYTES = 64_000;

function withTimeout<T>(promise: Promise<T>, ms: number, label: string): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`${label} timed out`)), ms);
    promise.then(
      (value) => {
        clearTimeout(timer);
        resolve(value);
      },
      (err) => {
        clearTimeout(timer);
        reject(err);
      },
    );
  });
}

async function resolvePublic(hostname: string): Promise<{ addresses: string[]; error?: string }> {
  try {
    const records = await withTimeout(dns.lookup(hostname, { all: true, verbatim: true }), LOOKUP_TIMEOUT_MS, "DNS");
    const addresses = records.map((r) => r.address);
    const check = assertPublicAddresses(addresses);
    if (!check.ok) return { addresses: [], error: check.reason };
    return { addresses };
  } catch (err) {
    return { addresses: [], error: err instanceof Error ? err.message : "DNS lookup failed" };
  }
}

function registrableFromHost(hostname: string): string {
  const labels = hostname.toLowerCase().split(".").filter(Boolean);
  if (labels.length <= 2) return labels.join(".");
  return labels.slice(-2).join(".");
}

let rdapBootstrap: { expires: number; map: Map<string, string> } | null = null;

async function rdapBaseForTld(tld: string): Promise<string | null> {
  const now = Date.now();
  if (!rdapBootstrap || rdapBootstrap.expires < now) {
    const res = await pinnedFetchFollow("https://data.iana.org/rdap/dns.json", resolvePublic, {
      method: "GET",
      timeoutMs: RDAP_TIMEOUT_MS,
      maxBytes: MAX_JSON_BYTES * 4,
      headers: { accept: "application/json" },
    });
    if (res.status < 200 || res.status >= 300) return null;
    const data = JSON.parse(res.body.toString("utf8")) as { services?: Array<[string[], string[]]> };
    const map = new Map<string, string>();
    for (const [tlds, urls] of data.services ?? []) {
      const base = urls.find((u) => u.startsWith("https://")) ?? urls[0];
      if (!base) continue;
      for (const entry of tlds) map.set(entry.toLowerCase(), base.endsWith("/") ? base : `${base}/`);
    }
    rdapBootstrap = { expires: now + 6 * 60 * 60 * 1000, map };
  }
  return rdapBootstrap.map.get(tld.toLowerCase()) ?? null;
}

async function fetchRdapJson(url: string): Promise<Record<string, unknown> | null> {
  try {
    const res = await pinnedFetchFollow(url, resolvePublic, {
      method: "GET",
      timeoutMs: RDAP_TIMEOUT_MS,
      maxBytes: MAX_JSON_BYTES,
      maxHops: MAX_HOPS,
      headers: { accept: "application/rdap+json, application/json" },
    });
    if (res.status < 200 || res.status >= 300) return null;
    return JSON.parse(res.body.toString("utf8")) as Record<string, unknown>;
  } catch {
    return null;
  }
}

async function lookupRdap(hostname: string): Promise<BackendMetadata["rdap"]> {
  const domain = registrableFromHost(hostname);
  if (!domain || domain.includes(":") || /^\d{1,3}(?:\.\d{1,3}){3}$/.test(domain)) {
    return { available: false, error: "RDAP skipped for this host." };
  }
  const tld = domain.split(".").pop() ?? "";
  try {
    const base = await rdapBaseForTld(tld);
    const urls = [
      base ? `${base}domain/${encodeURIComponent(domain)}` : null,
      `https://rdap.org/domain/${encodeURIComponent(domain)}`,
    ].filter((u): u is string => Boolean(u));

    let data: Record<string, unknown> | null = null;
    for (const candidate of urls) {
      data = await fetchRdapJson(candidate);
      if (data && !data.errorCode) break;
    }
    if (!data || data.errorCode) {
      return { available: false, error: "RDAP data unavailable" };
    }
    const events = Array.isArray(data.events) ? (data.events as Array<{ eventAction?: string; eventDate?: string }>) : [];
    const created = events.find((e) => /registration|registered/i.test(e.eventAction ?? ""))?.eventDate;
    let ageDays: number | undefined;
    if (created) {
      const ts = Date.parse(created);
      if (!Number.isNaN(ts)) ageDays = Math.max(0, Math.floor((Date.now() - ts) / 86400000));
    }
    return {
      available: Boolean(created),
      createdAt: created,
      ageDays,
    };
  } catch (err) {
    return { available: false, error: err instanceof Error ? err.message : "RDAP lookup failed" };
  }
}

async function followRedirects(startUrl: string): Promise<NonNullable<BackendMetadata["redirects"]>> {
  const hops: NonNullable<BackendMetadata["redirects"]>["hops"] = [];
  let current = startUrl;

  try {
    for (let i = 0; i < MAX_HOPS; i += 1) {
      const safe = assertSafeHttpUrl(current);
      if (!safe.ok) {
        return { hops, error: safe.reason, blocked: true, finalUrl: current };
      }
      const resolved = await resolvePublic(safe.url.hostname);
      if (resolved.error) {
        return {
          hops,
          error: resolved.error,
          blocked: /private|loopback|link-local|blocked|non-public|reserved/i.test(resolved.error),
          finalUrl: current,
        };
      }

      const res = await pinnedRequest(safe.url, resolved.addresses, {
        method: "HEAD",
        timeoutMs: FETCH_TIMEOUT_MS,
        headers: { "user-agent": "CostcoCat-LinkXRay/1.0 (read-only safety check)" },
      });

      const location = responseHeader(res, "location");
      hops.push({ url: safe.url.href, status: res.status, location });

      if (res.status >= 300 && res.status < 400 && location) {
        current = new URL(location, safe.url).href;
        continue;
      }

      return { hops, finalUrl: safe.url.href };
    }
    return { hops, finalUrl: current, error: "Stopped after 5 redirects." };
  } catch (err) {
    return { hops, error: err instanceof Error ? err.message : "Redirect check failed", finalUrl: current };
  }
}

export async function runBackendMetadata(rawUrl: string): Promise<BackendMetadata> {
  const safe = assertSafeHttpUrl(rawUrl);
  if (!safe.ok) {
    return {
      attempted: true,
      ok: false,
      skippedReason: safe.reason,
    };
  }

  const dnsResult = await resolvePublic(safe.url.hostname);
  if (dnsResult.error && /private|loopback|link-local|blocked|non-public|reserved/i.test(dnsResult.error)) {
    return {
      attempted: true,
      ok: false,
      skippedReason: dnsResult.error,
      dns: { resolved: false, addresses: [], error: dnsResult.error },
    };
  }

  const [rdap, redirects] = await Promise.all([
    lookupRdap(safe.url.hostname),
    dnsResult.addresses.length ? followRedirects(safe.url.href) : Promise.resolve({ hops: [], error: dnsResult.error }),
  ]);

  return {
    attempted: true,
    ok: !dnsResult.error,
    dns: {
      resolved: dnsResult.addresses.length > 0,
      addresses: dnsResult.addresses,
      error: dnsResult.error,
    },
    rdap,
    redirects,
  };
}
