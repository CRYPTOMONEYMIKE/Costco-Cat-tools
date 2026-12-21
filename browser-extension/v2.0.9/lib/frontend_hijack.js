// Costco Cat Hijacked Front-End Hash Check v2.0.9
// Integrates Phase 14b watched DeFi front-ends to detect script injections,
// pinned script hash mismatches, and fake seed-phrase DOM overlays in real time.

export const HIJACK_STATUS = Object.freeze({
  UNWATCHED: "UNWATCHED",
  CLEAN: "CLEAN",
  WARN: "WARN",
  HIJACK_SUSPECTED: "HIJACK_SUSPECTED",
});

const SUSPICIOUS_INLINE_PATTERNS = [
  /eth_sign.*0x[0-9a-f]{64}/i,
  /setApprovalForAll\s*\([^)]*true\s*\)/i,
  /seaport.*consideration\s*:\s*\[\s*\]/i,
  /(angel|pink|inferno|ms|monkey)\s*drainer/i,
  /eval\s*\(\s*atob\s*\(/i,
  /document\.write\s*\(\s*unescape\s*\(/i,
];

const SEED_FORM_PATTERN = /(seed\s*phrase|recovery\s*phrase|12\s*words|24\s*words|secret\s*recovery|private\s*key|mnemonic)/i;

function normalizeHost(h) {
  return String(h || "").trim().toLowerCase().replace(/\.+$/, "").replace(/^www\./, "");
}

function hostMatchesPattern(host, pattern) {
  const h = normalizeHost(host);
  const p = normalizeHost(pattern);
  if (!h || !p) return false;
  if (p.startsWith("*.")) {
    const root = p.slice(2);
    return h === root || h.endsWith("." + root);
  }
  return h === p;
}

export function findWatchedSite(hostname, manifest) {
  if (!manifest || !manifest.sites) return null;
  const h = normalizeHost(hostname);
  if (!h) return null;
  if (manifest.sites[h]) return { domain: h, entry: manifest.sites[h] };
  // Also match subdomain of a watched site if exact entry isn't present
  for (const [domain, entry] of Object.entries(manifest.sites)) {
    if (h === domain || h.endsWith("." + domain)) {
      return { domain, entry };
    }
  }
  return null;
}

export async function sha256Hex(text) {
  const bytes = new TextEncoder().encode(String(text || ""));
  const buf = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, "0")).join("");
}

/**
 * Evaluate a page snapshot against the known-good front-end manifest.
 * @param {object} snapshot - { hostname, scripts: [{ src?, sha256?, inlineSnippet? }], forms?: [{ text?, inputNames? }] }
 * @param {object} manifest - parsed frontend_manifest.json
 */
export function evaluateFrontendSnapshot(snapshot, manifest) {
  if (!snapshot || !manifest) {
    return { watched: false, siteName: "", status: HIJACK_STATUS.UNWATCHED, findings: [], plainSummary: "", technicalDetails: {} };
  }

  const matched = findWatchedSite(snapshot.hostname, manifest);
  if (!matched) {
    return {
      watched: false,
      siteName: "",
      status: HIJACK_STATUS.UNWATCHED,
      findings: [],
      plainSummary: "Not on the watched DeFi front-end list.",
      technicalDetails: { hostname: normalizeHost(snapshot.hostname) },
    };
  }

  const { domain, entry } = matched;
  const allowedHosts = [
    domain,
    "*." + domain,
    ...(Array.isArray(entry.allowedScriptHosts) ? entry.allowedScriptHosts : []),
    ...(Array.isArray(manifest.globalAllowedScriptHosts) ? manifest.globalAllowedScriptHosts : []),
  ];
  const pinnedScripts = entry.pinnedScripts || {};
  const findings = [];
  let hasCritical = false;

  const scripts = Array.isArray(snapshot.scripts) ? snapshot.scripts : [];
  for (const sc of scripts) {
    if (!sc || typeof sc !== "object") continue;

    // 1. Check external & dangerous-protocol script origin (data:, blob:, javascript:)
    if (sc.src) {
      const trimmedSrc = String(sc.src).trim();
      if (/^(data|blob|javascript):/i.test(trimmedSrc)) {
        hasCritical = true;
        findings.push({
          kind: "SUSPICIOUS_SCRIPT_PROTOCOL",
          severity: "CRITICAL",
          detail: `Suspicious ${trimmedSrc.split(":")[0].toLowerCase()}: script injected on ${entry.name}`,
        });
      }
      let parsed = null;
      // Resolve against the watched site so protocol-relative ("//evil.com/…") and
      // root-relative URLs are checked instead of throwing and skipping the origin test.
      try { parsed = new URL(trimmedSrc, "https://" + domain); } catch { /* ignore malformed */ }
      if (parsed && (parsed.protocol === "http:" || parsed.protocol === "https:")) {
        const scriptHost = normalizeHost(parsed.hostname);
        const allowed = allowedHosts.some(p => hostMatchesPattern(scriptHost, p));
        if (!allowed) {
          hasCritical = true;
          findings.push({
            kind: "UNEXPECTED_SCRIPT_ORIGIN",
            severity: "CRITICAL",
            detail: `Unexpected external script host "${scriptHost}" loaded on ${entry.name} (${sc.src.slice(0, 120)})`,
            host: scriptHost,
          });
        }

        // 2. Check pinned script hash if present in manifest
        const expectedHash = pinnedScripts[parsed.pathname] || pinnedScripts[sc.src];
        if (expectedHash && sc.sha256 && sc.sha256.toLowerCase() !== String(expectedHash).toLowerCase()) {
          hasCritical = true;
          findings.push({
            kind: "SCRIPT_HASH_MISMATCH",
            severity: "CRITICAL",
            detail: `Pinned script hash mismatch for ${parsed.pathname}: expected ${String(expectedHash).slice(0, 16)}..., got ${sc.sha256.slice(0, 16)}...`,
          });
        }
      }
    }

    // 3. Check inline script for drainer / obfuscated hijack patterns
    if (sc.inlineSnippet && typeof sc.inlineSnippet === "string") {
      for (const re of SUSPICIOUS_INLINE_PATTERNS) {
        if (re.test(sc.inlineSnippet)) {
          hasCritical = true;
          findings.push({
            kind: "SUSPICIOUS_INLINE_SCRIPT",
            severity: "CRITICAL",
            detail: `Suspicious drainer/obfuscated inline script pattern detected on ${entry.name}`,
          });
          break;
        }
      }
    }
  }

  // 4. Check for injected seed-phrase / private-key forms on a watched DeFi site
  const forms = Array.isArray(snapshot.forms) ? snapshot.forms : [];
  for (const f of forms) {
    const combined = [f && f.text, ...(Array.isArray(f && f.inputNames) ? f.inputNames : [])].filter(Boolean).join(" ");
    if (SEED_FORM_PATTERN.test(combined)) {
      hasCritical = true;
      findings.push({
        kind: "SEED_PHRASE_FORM_INJECTION",
        severity: "CRITICAL",
        detail: `A form on ${entry.name} is asking for a seed phrase or private key — real DeFi sites NEVER ask for this!`,
      });
    }
  }

  // 5. Check injected iframes (srcdoc, data:, javascript:)
  const iframes = Array.isArray(snapshot.iframes) ? snapshot.iframes : [];
  for (const ifr of iframes) {
    if (!ifr || typeof ifr !== "object") continue;
    if (ifr.hasSrcdoc) {
      hasCritical = true;
      findings.push({
        kind: "SUSPICIOUS_IFRAME_INJECTION",
        severity: "CRITICAL",
        detail: `Injected <iframe srcdoc> detected on ${entry.name}`,
      });
    } else if (ifr.src && /^(data|javascript):/i.test(String(ifr.src).trim())) {
      hasCritical = true;
      findings.push({
        kind: "SUSPICIOUS_IFRAME_INJECTION",
        severity: "CRITICAL",
        detail: `Suspicious ${String(ifr.src).trim().split(":")[0].toLowerCase()}: iframe injected on ${entry.name}`,
      });
    }
  }

  if (findings.length === 0) {
    return {
      watched: true,
      siteName: entry.name,
      domain,
      status: HIJACK_STATUS.CLEAN,
      findings: [],
      plainSummary: `${entry.name} front-end script check passed — no unexpected script injections detected.`,
      technicalDetails: {
        hostname: normalizeHost(snapshot.hostname),
        scriptsChecked: scripts.length,
        formsChecked: forms.length,
      },
    };
  }

  return {
    watched: true,
    siteName: entry.name,
    domain,
    status: hasCritical ? HIJACK_STATUS.HIJACK_SUSPECTED : HIJACK_STATUS.WARN,
    findings,
    plainSummary:
      `🚨 WARNING: ${entry.name} (${domain}) loaded an unexpected script or suspicious prompt that does NOT match its known-good fingerprint! ` +
      "Do NOT connect your wallet or sign anything until you verify this site is safe.",
    technicalDetails: {
      hostname: normalizeHost(snapshot.hostname),
      scriptsChecked: scripts.length,
      formsChecked: forms.length,
      findingCount: findings.length,
      findings,
    },
  };
}
