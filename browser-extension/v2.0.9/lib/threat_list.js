// Costco Cat Signed Daily Threat List Loader v2.0.9 (Zero Tracking)
// Pulls daily threat-list JSON manifest from GitHub raw with Ed25519 WebCrypto verification,
// rollback protection, strict schema checks, and bundled offline fallback.

export const THREAT_LIST_URL =
  "https://raw.githubusercontent.com/CRYPTOMONEYMIKE/Costco-Cat-tools/main/threat-list/daily_threat_list.json";

export const THREAT_LIST_KEY_ID = "ccat-threat-2026-v1";

// Embedded Ed25519 public key (SPKI DER, base64). Private key is NEVER stored in the extension.
export const EMBEDDED_ED25519_PUBLIC_KEY_SPKI_B64 =
  "MCowBQYDK2VwAyEAqtC1vKNjUymnoSwDtmw7VDnPPnMYYtCvH2WNX9+a7dA=";

export function canonicalJson(obj) {
  if (obj === null || typeof obj !== "object") return JSON.stringify(obj);
  if (Array.isArray(obj)) return "[" + obj.map(canonicalJson).join(",") + "]";
  const keys = Object.keys(obj).sort();
  return "{" + keys.map(k => JSON.stringify(k) + ":" + canonicalJson(obj[k])).join(",") + "}";
}

function base64ToBytes(b64) {
  const bin = atob(String(b64 || "").trim());
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

export function validateThreatPayloadSchema(payload) {
  if (!payload || typeof payload !== "object") return { ok: false, reason: "Payload is not an object" };
  if (payload.schema !== "costco_cat.daily_threat_list.v1") return { ok: false, reason: "Unexpected schema" };
  if (typeof payload.version !== "number" || !Number.isInteger(payload.version) || payload.version < 1) {
    return { ok: false, reason: "Invalid version number" };
  }
  if (typeof payload.generatedAt !== "string" || Number.isNaN(Date.parse(payload.generatedAt))) {
    return { ok: false, reason: "Invalid generatedAt timestamp" };
  }
  for (const field of ["extraPhishingDomains", "drainerAddressesEvm", "drainerAddressesSolana"]) {
    if (!Array.isArray(payload[field])) return { ok: false, reason: `Field ${field} must be an array` };
    if (payload[field].length > 50000) return { ok: false, reason: `Field ${field} exceeds max length` };
    for (const item of payload[field]) {
      if (typeof item !== "string" || item.length > 256) return { ok: false, reason: `Invalid entry in ${field}` };
    }
  }
  return { ok: true };
}

/**
 * Verify a signed threat-list manifest using WebCrypto Ed25519.
 * Optionally enforces anti-rollback (payload.version >= minVersion).
 */
export async function verifySignedThreatList(
  manifest,
  {
    publicKeySpkiB64 = EMBEDDED_ED25519_PUBLIC_KEY_SPKI_B64,
    minVersion = 0,
    expectedKeyId = publicKeySpkiB64 === EMBEDDED_ED25519_PUBLIC_KEY_SPKI_B64 ? THREAT_LIST_KEY_ID : null,
  } = {}
) {
  if (!manifest || typeof manifest !== "object") {
    return { valid: false, reason: "Manifest must be an object" };
  }
  if (manifest.algorithm !== "Ed25519") {
    return { valid: false, reason: "Unsupported signature algorithm" };
  }
  if (expectedKeyId && manifest.keyId !== expectedKeyId) {
    return { valid: false, reason: `Unexpected keyId (${String(manifest.keyId || "missing")} !== ${expectedKeyId})` };
  }
  if (typeof manifest.signature !== "string" || !manifest.signature.trim()) {
    return { valid: false, reason: "Missing signature" };
  }

  const schemaCheck = validateThreatPayloadSchema(manifest.payload);
  if (!schemaCheck.ok) {
    return { valid: false, reason: schemaCheck.reason };
  }
  if (manifest.payload.version < minVersion) {
    return { valid: false, reason: `Rollback rejected (version ${manifest.payload.version} < ${minVersion})` };
  }

  try {
    const spkiBytes = base64ToBytes(publicKeySpkiB64);
    const sigBytes = base64ToBytes(manifest.signature);
    const msgBytes = new TextEncoder().encode(canonicalJson(manifest.payload));

    const cryptoKey = await crypto.subtle.importKey(
      "spki",
      spkiBytes,
      { name: "Ed25519" },
      false,
      ["verify"]
    );
    const ok = await crypto.subtle.verify(
      { name: "Ed25519" },
      cryptoKey,
      sigBytes,
      msgBytes
    );
    if (!ok) return { valid: false, reason: "Ed25519 signature verification failed" };
    return { valid: true, payload: manifest.payload, keyId: manifest.keyId || "" };
  } catch (err) {
    return { valid: false, reason: "Crypto verify error: " + String(err && err.message || err) };
  }
}

export function buildThreatContext(payload) {
  const extraPhishingDomains = new Set(
    (payload && Array.isArray(payload.extraPhishingDomains) ? payload.extraPhishingDomains : [])
      .map(d => String(d).trim().toLowerCase().replace(/\.+$/, "").replace(/^www\./, ""))
      .filter(Boolean)
  );
  const drainerAddressesEvm = new Set(
    (payload && Array.isArray(payload.drainerAddressesEvm) ? payload.drainerAddressesEvm : [])
      .map(a => String(a).trim().toLowerCase())
      .filter(Boolean)
  );
  const drainerAddressesSolana = new Set(
    (payload && Array.isArray(payload.drainerAddressesSolana) ? payload.drainerAddressesSolana : [])
      .map(a => String(a).trim())
      .filter(Boolean)
  );
  return {
    version: payload ? payload.version : 0,
    generatedAt: payload ? payload.generatedAt : "",
    extraPhishingDomains,
    drainerAddressesEvm,
    drainerAddressesSolana,
  };
}

/**
 * Fetch and verify the remote daily threat list with zero tracking
 * (no cookies, no referrer, strict timeout) and fall back cleanly to the bundled verified list.
 */
export async function fetchVerifiedThreatList({
  url = THREAT_LIST_URL,
  fallbackManifest = null,
  minVersion: persistedMinVersion = 0,
  publicKeySpkiB64 = EMBEDDED_ED25519_PUBLIC_KEY_SPKI_B64,
  fetchImpl = globalThis.fetch,
  timeoutMs = 5000,
} = {}) {
  let minVersion = Number.isInteger(persistedMinVersion) && persistedMinVersion > 0 ? persistedMinVersion : 0;
  let verifiedFallback = null;
  if (fallbackManifest) {
    const fbCheck = await verifySignedThreatList(fallbackManifest, { publicKeySpkiB64 });
    if (fbCheck.valid) {
      verifiedFallback = fbCheck.payload;
      if (fbCheck.payload.version > minVersion) minVersion = fbCheck.payload.version;
    }
  }

  try {
    const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null;
    try {
      const resp = await fetchImpl(url, {
        method: "GET",
        credentials: "omit",
        referrerPolicy: "no-referrer",
        cache: "no-store",
        signal: ctrl ? ctrl.signal : undefined,
      });
      if (!resp || !resp.ok) throw new Error(`HTTP ${resp ? resp.status : "ERR"}`);
      const remoteManifest = await resp.json();
      const check = await verifySignedThreatList(remoteManifest, { publicKeySpkiB64, minVersion });
      if (!check.valid) throw new Error(check.reason);
      return {
        source: "remote",
        verified: true,
        manifest: remoteManifest,
        payload: check.payload,
        context: buildThreatContext(check.payload),
      };
    } finally {
      if (timer) clearTimeout(timer);
    }
  } catch (err) {
    if (verifiedFallback) {
      return {
        source: "bundled_fallback",
        verified: true,
        fallbackReason: String(err && err.message || err),
        payload: verifiedFallback,
        context: buildThreatContext(verifiedFallback),
      };
    }
    return {
      source: "empty",
      verified: false,
      fallbackReason: String(err && err.message || err),
      payload: null,
      context: buildThreatContext(null),
    };
  }
}
