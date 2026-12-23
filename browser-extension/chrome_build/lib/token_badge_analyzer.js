// Costco Cat Inline Safety Badge Analyzer v2.0.9
// Pure, read-only URL/DOM contract extractor + risk summary scorer for DexScreener & Pump.fun.
// Zero tracking, zero wallet access.

export const OFFICIAL_CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH";

const SOLANA_B58_RE = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;
const EVM_ADDR_RE = /^0x[0-9a-fA-F]{40}$/;

/**
 * Extract { site, chain, address, isPairAddress } from a DexScreener or Pump.fun URL + optional DOM hints.
 */
export function extractTokenTarget(urlStr, domHints = null) {
  let u;
  try { u = new URL(urlStr); } catch { return null; }
  const host = u.hostname.toLowerCase().replace(/^www\./, "");
  const parts = u.pathname.split("/").filter(Boolean);

  // Pump.fun: https://pump.fun/coin/<MINT> or https://pump.fun/<MINT>
  if (host === "pump.fun" || host.endsWith(".pump.fun")) {
    let candidate = "";
    if (parts[0] === "coin" && parts[1]) candidate = parts[1];
    else if (parts[0] && SOLANA_B58_RE.test(parts[0])) candidate = parts[0];
    if (!candidate && domHints && domHints.mint && SOLANA_B58_RE.test(domHints.mint)) {
      candidate = domHints.mint;
    }
    if (candidate && SOLANA_B58_RE.test(candidate)) {
      return { site: "pump.fun", chain: "solana", address: candidate, isPairAddress: false };
    }
    return null;
  }

  // DexScreener: https://dexscreener.com/<chain>/<pairOrTokenAddress>
  if (host === "dexscreener.com" || host.endsWith(".dexscreener.com")) {
    if (parts.length >= 2) {
      const chain = parts[0].toLowerCase();
      const rawAddr = parts[1];
      // Prefer explicit token mint from DOM hint if available (since DexScreener URL often holds pair address)
      const domAddr = domHints && domHints.tokenAddress ? String(domHints.tokenAddress).trim() : "";
      if (domAddr && (SOLANA_B58_RE.test(domAddr) || EVM_ADDR_RE.test(domAddr))) {
        return { site: "dexscreener.com", chain, address: domAddr, pairAddress: rawAddr, isPairAddress: false };
      }
      if (SOLANA_B58_RE.test(rawAddr) || EVM_ADDR_RE.test(rawAddr)) {
        return { site: "dexscreener.com", chain, address: rawAddr, isPairAddress: true };
      }
    }
    return null;
  }

  return null;
}

/**
 * Combine public read-only API data (DexScreener + RugCheck) + local threat list into a concise badge verdict.
 * Gracefully degrades to offline/local mode when APIs are unavailable.
 */
export function evaluateTokenSafety({ address, chain, dexData = null, rugData = null, threatContext = null, offline = false }) {
  const cleanAddr = String(address || "").trim();
  const normChain = String(chain || "solana").toLowerCase();
  const indicators = [];
  let riskScore = 0;

  // 1. Official $CCAT verification
  if (cleanAddr === OFFICIAL_CCAT_MINT) {
    return {
      address: cleanAddr,
      chain: "solana",
      level: "VERIFIED",
      label: "VERIFIED $CCAT",
      color: "#1E8E3E",
      plainSummary: "Official Costco Cat ($CCAT) contract address verified locally! 🐱🛡️",
      indicators: [
        { name: "Official Mint", status: "OK", text: "Matches official $CCAT CA" },
        { name: "Source", status: "OK", text: "Verified offline + local rules" },
      ],
      deepScanUrl: `https://costcocat.com/?ca=${encodeURIComponent(cleanAddr)}`,
      offline: Boolean(offline),
    };
  }

  // 2. Local threat list check (known drainer / rug mint)
  const flaggedSet = threatContext && threatContext.drainerAddressesSolana;
  const flaggedEvm = threatContext && threatContext.drainerAddressesEvm;
  const isFlagged = (flaggedSet && (flaggedSet instanceof Set ? flaggedSet.has(cleanAddr) : Array.isArray(flaggedSet) && flaggedSet.includes(cleanAddr)))
    || (flaggedEvm && (flaggedEvm instanceof Set ? flaggedEvm.has(cleanAddr.toLowerCase()) : Array.isArray(flaggedEvm) && flaggedEvm.some(a => String(a).toLowerCase() === cleanAddr.toLowerCase())));

  if (isFlagged) {
    return {
      address: cleanAddr,
      chain: normChain,
      level: "HIGH_RISK",
      label: "HIGH RISK",
      color: "#D93025",
      plainSummary: "🚨 Flagged on the Costco Cat verified scam/drainer list. Do NOT buy or interact!",
      indicators: [{ name: "Threat List", status: "DANGER", text: "Flagged in local verified threat list" }],
      deepScanUrl: `https://costcocat.com/?ca=${encodeURIComponent(cleanAddr)}`,
      offline: Boolean(offline),
    };
  }

  // 3. RugCheck Solana indicators — supports both /report (full) and /report/summary schemas.
  // C2 fix: NEVER display green "Revoked" unless the authority field is explicitly present and null.
  if (rugData && typeof rugData === "object") {
    const tokenObj = (rugData.token && typeof rugData.token === "object") ? rugData.token : null;
    const hasMintField = Boolean((tokenObj && Object.prototype.hasOwnProperty.call(tokenObj, "mintAuthority"))
      || Object.prototype.hasOwnProperty.call(rugData, "mintAuthority"));
    const mintAuth = (tokenObj && Object.prototype.hasOwnProperty.call(tokenObj, "mintAuthority"))
      ? tokenObj.mintAuthority
      : rugData.mintAuthority;

    if (hasMintField) {
      if (mintAuth !== null && mintAuth !== "" && mintAuth !== undefined) {
        riskScore += 35;
        indicators.push({ name: "Mint Auth", status: "DANGER", text: "ACTIVE (dev can print more tokens)" });
      } else {
        indicators.push({ name: "Mint Auth", status: "OK", text: "Revoked" });
      }
    }

    const hasFreezeField = Boolean((tokenObj && Object.prototype.hasOwnProperty.call(tokenObj, "freezeAuthority"))
      || Object.prototype.hasOwnProperty.call(rugData, "freezeAuthority"));
    const freezeAuth = (tokenObj && Object.prototype.hasOwnProperty.call(tokenObj, "freezeAuthority"))
      ? tokenObj.freezeAuthority
      : rugData.freezeAuthority;

    if (hasFreezeField) {
      if (freezeAuth !== null && freezeAuth !== "" && freezeAuth !== undefined) {
        riskScore += 35;
        indicators.push({ name: "Freeze Auth", status: "DANGER", text: "ACTIVE (dev can freeze wallets)" });
      } else {
        indicators.push({ name: "Freeze Auth", status: "OK", text: "Revoked" });
      }
    }

    // Parse RugCheck risks[] array (present in BOTH /report and /report/summary)
    if (Array.isArray(rugData.risks) && rugData.risks.length > 0) {
      let dangerCount = 0;
      let warnCount = 0;
      for (const r of rugData.risks) {
        if (!r || typeof r !== "object") continue;
        const lvl = String(r.level || "").toLowerCase();
        const rName = String(r.name || r.description || "Risk");
        if (lvl === "danger" || lvl === "error" || lvl === "critical") {
          dangerCount += 1;
          riskScore += 30;
          if (dangerCount <= 2) indicators.push({ name: "RugCheck Risk", status: "DANGER", text: rName.slice(0, 60) });
        } else if (lvl === "warn" || lvl === "warning") {
          warnCount += 1;
          riskScore += 15;
          if (warnCount <= 2) indicators.push({ name: "RugCheck Warn", status: "WARN", text: rName.slice(0, 60) });
        }
      }
    }

    // Parse RugCheck score_normalised (0..100, higher = riskier)
    if (typeof rugData.score_normalised === "number") {
      if (rugData.score_normalised >= 60) {
        riskScore += 35;
        indicators.push({ name: "RugCheck Score", status: "DANGER", text: `High risk (${Math.round(rugData.score_normalised)}/100)` });
      } else if (rugData.score_normalised >= 30) {
        riskScore += 15;
        indicators.push({ name: "RugCheck Score", status: "WARN", text: `Elevated (${Math.round(rugData.score_normalised)}/100)` });
      }
    }

    // LP locked / burned percentage if available
    const lpLocked = typeof rugData.lpLockedPct === "number"
      ? rugData.lpLockedPct
      : (Array.isArray(rugData.markets) && rugData.markets[0] && rugData.markets[0].lp && typeof rugData.markets[0].lp.lpLockedPct === "number"
        ? rugData.markets[0].lp.lpLockedPct : null);
    if (lpLocked !== null) {
      if (lpLocked >= 80) indicators.push({ name: "LP Lock", status: "OK", text: `${Math.round(lpLocked)}% locked/burned` });
      else if (lpLocked >= 40) { riskScore += 15; indicators.push({ name: "LP Lock", status: "WARN", text: `${Math.round(lpLocked)}% locked` }); }
      else { riskScore += 30; indicators.push({ name: "LP Lock", status: "DANGER", text: `Only ${Math.round(lpLocked)}% locked` }); }
    }

    // Top holder / bundle concentration (supports top10Pct directly OR topHolders[] from /report)
    let top10Pct = typeof rugData.top10Pct === "number" ? rugData.top10Pct : null;
    if (top10Pct === null && Array.isArray(rugData.topHolders) && rugData.topHolders.length > 0) {
      top10Pct = rugData.topHolders.slice(0, 10).reduce((acc, h) => acc + (typeof h?.pct === "number" ? h.pct : 0), 0);
    }
    if (top10Pct !== null) {
      if (top10Pct >= 50) { riskScore += 30; indicators.push({ name: "Top Holders", status: "DANGER", text: `Top 10 hold ${Math.round(top10Pct)}%` }); }
      else if (top10Pct >= 30) { riskScore += 15; indicators.push({ name: "Top Holders", status: "WARN", text: `Top 10 hold ${Math.round(top10Pct)}%` }); }
      else { indicators.push({ name: "Top Holders", status: "OK", text: `Top 10 hold ${Math.round(top10Pct)}%` }); }
    }

    if (rugData.rugged === true) {
      riskScore += 60;
      indicators.push({ name: "RugCheck", status: "DANGER", text: "Marked RUGGED" });
    }
  }

  // 4. DexScreener liquidity & age indicators
  if (dexData && typeof dexData === "object") {
    const liqUsd = dexData.liquidity && typeof dexData.liquidity.usd === "number" ? dexData.liquidity.usd : null;
    if (liqUsd !== null) {
      if (liqUsd < 5000) {
        riskScore += 25;
        indicators.push({ name: "Liquidity", status: "DANGER", text: `Very low ($${Math.round(liqUsd).toLocaleString()})` });
      } else if (liqUsd < 25000) {
        riskScore += 10;
        indicators.push({ name: "Liquidity", status: "WARN", text: `Thin ($${Math.round(liqUsd).toLocaleString()})` });
      } else {
        indicators.push({ name: "Liquidity", status: "OK", text: `$${Math.round(liqUsd).toLocaleString()}` });
      }
    }
  }

  // 5. Offline / no API data fallback
  if (offline || (!dexData && !rugData)) {
    return {
      address: cleanAddr,
      chain: normChain,
      level: "OFFLINE",
      label: "LOCAL CHECK",
      color: "#64748B",
      plainSummary: "Not on local scam list. Live APIs unreachable (offline fallback) — run a deep scan before buying.",
      indicators: indicators.length ? indicators : [{ name: "Status", status: "INFO", text: "Offline / read-only local check" }],
      deepScanUrl: `https://costcocat.com/?ca=${encodeURIComponent(cleanAddr)}`,
      offline: true,
    };
  }

  let level = "LOW_RISK";
  let label = "LOOKS CLEANER";
  let color = "#1E8E3E";
  let plainSummary = "No major red flags found on quick check. Always DYOR — crypto is risky! 🐱🛡️";

  if (riskScore >= 50) {
    level = "HIGH_RISK";
    label = "HIGH RISK";
    color = "#D93025";
    plainSummary = "🚨 Multiple danger signals detected (authority, liquidity, or holder concentration). Be very careful!";
  } else if (riskScore >= 20) {
    level = "CAUTION";
    label = "CAUTION";
    color = "#E8A317";
    plainSummary = "⚠️ Some warning signs found. Check Mint/Freeze, LP lock, and top holders before buying.";
  }

  return {
    address: cleanAddr,
    chain: normChain,
    level,
    label,
    color,
    riskScore,
    plainSummary,
    indicators,
    deepScanUrl: `https://costcocat.com/?ca=${encodeURIComponent(cleanAddr)}`,
    offline: false,
  };
}
