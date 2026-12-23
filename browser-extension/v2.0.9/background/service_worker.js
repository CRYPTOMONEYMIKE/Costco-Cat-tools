// Costco Cat Safety Check & Pre-Sign Firewall v2.0.9 — Manifest V3 service worker.
// ZERO TRACKING BY DESIGN:
//   * Never reads, stores, or transmits wallet addresses, balances, private keys, or browsing history.
//   * Domain checks run locally against the bundled hash index + Ed25519-verified daily threat list.
//   * Pre-Sign Firewall inspects signing requests in pure read-only mode.
//   * Inline DexScreener/Pump.fun badges use only public read-only APIs with short local TTL cache + offline fallback.
import { BADGE, VERDICT, checkTarget, loadDatabase, normalizeHost, hostChain } from "../lib/checker.js";
import { analyzeWalletRequest, ACTION } from "../lib/presign_analyzer.js";
import { evaluateFrontendSnapshot } from "../lib/frontend_hijack.js";
import { fetchVerifiedThreatList, buildThreatContext, verifySignedThreatList } from "../lib/threat_list.js";
import { extractTokenTarget, evaluateTokenSafety, OFFICIAL_CCAT_MINT } from "../lib/token_badge_analyzer.js";

const ALARM_DAILY_THREAT = "ccat_daily_threat_sync";
const TOKEN_CACHE_TTL_MS = 5 * 60 * 1000;
const OFFLINE_CACHE_TTL_MS = 15 * 1000;

let dbPromise = null;
let frontendManifestPromise = null;
let threatState = {
  source: "unloaded",
  verified: false,
  version: 0,
  generatedAt: "",
  context: buildThreatContext(null),
};
let persistedMinVersion = 0;
let firewallEnabled = true;
let blockedCount = 0;

// In-memory per-tab front-end hijack status (never persisted to disk)
const tabHijackStatus = new Map();
// In-memory token badge cache (short TTL, contract addresses only, never user wallets)
const tokenBadgeCache = new Map();

function getDb() {
  if (!dbPromise) {
    dbPromise = loadDatabase((p) => chrome.runtime.getURL(p)).catch((err) => {
      dbPromise = null;
      throw err;
    });
  }
  return dbPromise;
}

function getFrontendManifest() {
  if (!frontendManifestPromise) {
    frontendManifestPromise = fetch(chrome.runtime.getURL("data/frontend_manifest.json"))
      .then((r) => r.json())
      .catch((err) => {
        frontendManifestPromise = null;
        throw err;
      });
  }
  return frontendManifestPromise;
}

async function loadBundledThreatFallback() {
  const resp = await fetch(chrome.runtime.getURL("data/threat_list_fallback.json"));
  return resp.json();
}

async function loadLocalPrefs() {
  try {
    if (chrome.storage && chrome.storage.local) {
      const data = await chrome.storage.local.get([
        "ccat_firewall_enabled",
        "ccat_blocked_count",
        "ccat_threat_min_version",
      ]);
      if (typeof data.ccat_firewall_enabled === "boolean") firewallEnabled = data.ccat_firewall_enabled;
      if (typeof data.ccat_blocked_count === "number") blockedCount = data.ccat_blocked_count;
      if (typeof data.ccat_threat_min_version === "number" && Number.isInteger(data.ccat_threat_min_version)) {
        persistedMinVersion = Math.max(persistedMinVersion, data.ccat_threat_min_version);
      }
    }
  } catch { /* ignore */ }
}

// C5 fix: Restore persisted verified remote threat manifest across MV3 worker sleep; enforce anti-rollback floor.
async function restorePersistedOrBundledThreatList() {
  let fallbackManifest = null;
  let fallbackVerified = null;
  try {
    fallbackManifest = await loadBundledThreatFallback();
    const fbCheck = await verifySignedThreatList(fallbackManifest);
    if (fbCheck.valid) {
      fallbackVerified = fbCheck.payload;
      if (fbCheck.payload.version > persistedMinVersion) {
        persistedMinVersion = fbCheck.payload.version;
      }
    }
  } catch { /* ignore */ }

  // Try persisted remote manifest from chrome.storage.local first
  try {
    if (chrome.storage && chrome.storage.local) {
      const stored = await chrome.storage.local.get(["ccat_threat_manifest", "ccat_threat_min_version"]);
      if (typeof stored.ccat_threat_min_version === "number" && stored.ccat_threat_min_version > persistedMinVersion) {
        persistedMinVersion = stored.ccat_threat_min_version;
      }
      if (stored.ccat_threat_manifest) {
        const check = await verifySignedThreatList(stored.ccat_threat_manifest, { minVersion: persistedMinVersion });
        if (check.valid && (!fallbackVerified || check.payload.version >= fallbackVerified.version)) {
          persistedMinVersion = Math.max(persistedMinVersion, check.payload.version);
          threatState = {
            source: "remote",
            verified: true,
            version: check.payload.version,
            generatedAt: check.payload.generatedAt,
            context: buildThreatContext(check.payload),
          };
          return threatState;
        }
      }
    }
  } catch { /* fall through to bundled fallback */ }

  if (fallbackVerified) {
    threatState = {
      source: "bundled_fallback",
      verified: true,
      version: fallbackVerified.version,
      generatedAt: fallbackVerified.generatedAt,
      context: buildThreatContext(fallbackVerified),
    };
  }
  return threatState;
}

export async function syncThreatList({ allowNetwork = true } = {}) {
  let fallbackManifest = null;
  try { fallbackManifest = await loadBundledThreatFallback(); } catch { /* ignore */ }

  if (!allowNetwork) {
    return restorePersistedOrBundledThreatList();
  }

  const res = await fetchVerifiedThreatList({
    fallbackManifest,
    minVersion: persistedMinVersion,
  });

  if (res.source === "remote" && res.verified && res.payload) {
    persistedMinVersion = Math.max(persistedMinVersion, res.payload.version);
    threatState = {
      source: "remote",
      verified: true,
      version: res.payload.version,
      generatedAt: res.payload.generatedAt,
      context: res.context,
    };
    try {
      if (chrome.storage && chrome.storage.local) {
        await chrome.storage.local.set({
          ccat_threat_manifest: res.manifest,
          ccat_threat_min_version: persistedMinVersion,
          ccat_threat_meta: {
            source: threatState.source,
            verified: threatState.verified,
            version: threatState.version,
            generatedAt: threatState.generatedAt,
          },
        });
      }
    } catch { /* storage optional */ }
    return threatState;
  }

  // If remote failed or rolled back, keep any already-verified persisted remote manifest if newer than bundled
  if (threatState.verified && threatState.version >= (res.payload ? res.payload.version : 0)) {
    return threatState;
  }

  threatState = {
    source: res.source,
    verified: res.verified,
    version: res.payload ? res.payload.version : 0,
    generatedAt: res.payload ? res.payload.generatedAt : "",
    context: res.context,
  };
  return threatState;
}

// C5 fix: Single cold-start initPromise awaited by ALL message handlers before reading/writing state.
const initPromise = (async () => {
  await loadLocalPrefs();
  await restorePersistedOrBundledThreatList();
})();

export async function checkUrl(url) {
  await initPromise;
  if (!url) return { verdict: VERDICT.NA, host: "", reason: "No web address to check." };
  const db = await getDb();
  const base = await checkTarget(url, db);

  // Also check verified daily threat list extra phishing domains (including subdomains via hostChain)
  if (base.verdict !== VERDICT.SCAM && base.host && threatState.context && threatState.context.extraPhishingDomains) {
    const chain = hostChain(normalizeHost(base.host));
    if (chain.some((candidate) => threatState.context.extraPhishingDomains.has(candidate))) {
      return {
        ...base,
        verdict: VERDICT.SCAM,
        reason: "Known scam or phishing domain (verified Costco Cat daily threat list).",
      };
    }
  }
  return base;
}

async function setBadge(tabId, verdict) {
  const b = BADGE[verdict] || BADGE.NA;
  try {
    await chrome.action.setBadgeText({ tabId, text: b.text });
    await chrome.action.setBadgeBackgroundColor({ tabId, color: b.color });
    if (chrome.action.setBadgeTextColor) await chrome.action.setBadgeTextColor({ tabId, color: "#FFFFFF" });
  } catch {
    /* tab may have closed */
  }
}

export async function updateTabBadge(tabId, url) {
  if (typeof tabId !== "number" || tabId < 0) return null;
  let result;
  try {
    result = await checkUrl(url);
  } catch {
    result = { verdict: VERDICT.NA, host: "", reason: "The local scam list could not be loaded." };
  }
  // Hijack Guard owns the toolbar badge until the tab navigates away. Tab complete,
  // tab switch, window focus, and the popup all call updateTabBadge; without this
  // a later SAFE/NOT_LISTED URL check paints over the red SCAM badge.
  if (tabHijackStatus.get(tabId)?.status === "HIJACK_SUSPECTED" && result.verdict !== VERDICT.SCAM) {
    result = {
      ...result,
      verdict: VERDICT.SCAM,
      reason: "This watched site shows signs of a hijacked front-end. Do not connect a wallet or sign anything.",
    };
  }
  await setBadge(tabId, result.verdict);
  return result;
}

async function refreshTab(tabId) {
  try {
    const tab = await chrome.tabs.get(tabId);
    return updateTabBadge(tab.id, tab.url || tab.pendingUrl);
  } catch {
    return null;
  }
}

async function refreshActiveTab(windowId) {
  try {
    const query = { active: true };
    if (typeof windowId === "number" && windowId >= 0) query.windowId = windowId;
    else query.lastFocusedWindow = true;
    const [tab] = await chrome.tabs.query(query);
    if (tab) return updateTabBadge(tab.id, tab.url || tab.pendingUrl);
  } catch { /* ignore */ }
  return null;
}

async function fetchJsonWithTimeout(url, timeoutMs = 4000) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const resp = await fetch(url, {
      method: "GET",
      credentials: "omit",
      referrerPolicy: "no-referrer",
      signal: ctrl.signal,
    });
    if (!resp.ok) return null;
    return await resp.json();
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

async function handleTokenBadgeLookup(url, domHints) {
  await initPromise;
  const target = extractTokenTarget(url, domHints);
  if (!target) return null;

  const cacheKey = `${target.chain}:${target.address}`;
  const cached = tokenBadgeCache.get(cacheKey);
  if (cached) {
    const ttl = cached.safety && cached.safety.offline ? OFFLINE_CACHE_TTL_MS : TOKEN_CACHE_TTL_MS;
    if ((Date.now() - cached.ts) < ttl) return cached.safety;
  }

  // Official $CCAT resolves immediately offline
  if (target.address === OFFICIAL_CCAT_MINT) {
    const safety = evaluateTokenSafety({
      address: target.address,
      chain: "solana",
      threatContext: threatState.context,
      offline: false,
    });
    tokenBadgeCache.set(cacheKey, { ts: Date.now(), safety });
    return safety;
  }

  // Public read-only API calls (DexScreener + RugCheck full /report for Solana) with graceful offline fallback
  let dexPair = null;
  let tokenAddress = target.address;
  const dexUrl = target.isPairAddress
    ? `https://api.dexscreener.com/latest/dex/pairs/${encodeURIComponent(target.chain)}/${encodeURIComponent(target.address)}`
    : `https://api.dexscreener.com/latest/dex/tokens/${encodeURIComponent(target.address)}`;
  const dexResp = await fetchJsonWithTimeout(dexUrl, 4000);
  if (dexResp) {
    dexPair = dexResp.pair || (Array.isArray(dexResp.pairs) && dexResp.pairs[0]) || null;
    if (dexPair && dexPair.baseToken && dexPair.baseToken.address) {
      tokenAddress = dexPair.baseToken.address;
    }
  }

  // C2 fix: Fetch full /report (which includes token.mintAuthority, token.freezeAuthority, topHolders, rugged, markets, risks);
  // fall back to /report/summary only if /report fails.
  let rugData = null;
  if (target.chain === "solana") {
    const fullResp = await fetchJsonWithTimeout(`https://api.rugcheck.xyz/v1/tokens/${encodeURIComponent(tokenAddress)}/report`, 4500);
    if (fullResp && typeof fullResp === "object") {
      rugData = fullResp;
    } else {
      const sumResp = await fetchJsonWithTimeout(`https://api.rugcheck.xyz/v1/tokens/${encodeURIComponent(tokenAddress)}/report/summary`, 3500);
      if (sumResp && typeof sumResp === "object") rugData = sumResp;
    }
  }

  const offline = !dexPair && !rugData;
  const safety = evaluateTokenSafety({
    address: tokenAddress,
    chain: target.chain,
    dexData: dexPair,
    rugData,
    threatContext: threatState.context,
    offline,
  });

  tokenBadgeCache.set(cacheKey, { ts: Date.now(), safety });
  return safety;
}

// ---- Chrome Event Listeners ----
chrome.tabs.onActivated.addListener(({ tabId }) => { refreshTab(tabId); });

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.url) tabHijackStatus.delete(tabId);
  if (changeInfo.url || changeInfo.status === "complete" || changeInfo.status === "loading") {
    updateTabBadge(tabId, changeInfo.url || (tab && (tab.url || tab.pendingUrl)));
  }
});

chrome.tabs.onRemoved.addListener((tabId) => {
  tabHijackStatus.delete(tabId);
});

if (chrome.windows && chrome.windows.onFocusChanged) {
  chrome.windows.onFocusChanged.addListener((windowId) => {
    if (windowId !== chrome.windows.WINDOW_ID_NONE) refreshActiveTab(windowId);
  });
}

if (chrome.alarms) {
  chrome.alarms.onAlarm.addListener((alarm) => {
    if (alarm && alarm.name === ALARM_DAILY_THREAT) {
      void initPromise.then(() => syncThreatList({ allowNetwork: true }));
    }
  });
}

chrome.runtime.onInstalled.addListener(() => {
  void initPromise.then(() => syncThreatList({ allowNetwork: true }));
  if (chrome.alarms) chrome.alarms.create(ALARM_DAILY_THREAT, { periodInMinutes: 1440 });
  refreshActiveTab();
});

chrome.runtime.onStartup.addListener(() => {
  void initPromise.then(() => syncThreatList({ allowNetwork: true }));
  refreshActiveTab();
});

// ---- Message Router (all handlers await initPromise to prevent MV3 cold-start races) ----
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || typeof msg !== "object") return false;
  if (sender && sender.id && sender.id !== chrome.runtime.id) return false;

  const extOrigin = chrome.runtime.getURL("");
  const isPopup = !sender || !sender.tab || (typeof sender.url === "string" && sender.url.startsWith(extOrigin));

  // Popup-only messages
  if (msg.type === "checkActiveTab" && isPopup) {
    (async () => {
      try {
        await initPromise;
        const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
        if (!tab) return sendResponse({ ok: true, result: { verdict: VERDICT.NA, host: "", reason: "No active tab." } });
        const result = await updateTabBadge(tab.id, tab.url || tab.pendingUrl);
        const hijack = tabHijackStatus.get(tab.id) || null;
        sendResponse({ ok: true, result, hijack, tabUrl: tab.url || tab.pendingUrl || "" });
      } catch (err) {
        sendResponse({ ok: false, error: String(err && err.message || err) });
      }
    })();
    return true;
  }

  if (msg.type === "checkInput" && isPopup) {
    (async () => {
      try {
        await initPromise;
        const result = await checkUrl(String(msg.value ?? ""));
        sendResponse({ ok: true, result });
      } catch (err) {
        sendResponse({ ok: false, error: String(err && err.message || err) });
      }
    })();
    return true;
  }

  if (msg.type === "getFirewallStatus" && isPopup) {
    (async () => {
      await initPromise;
      sendResponse({
        ok: true,
        firewallEnabled,
        blockedCount,
        threat: {
          source: threatState.source,
          verified: threatState.verified,
          version: threatState.version,
          generatedAt: threatState.generatedAt,
        },
      });
    })();
    return true;
  }

  if (msg.type === "toggleFirewall" && isPopup) {
    (async () => {
      await initPromise;
      firewallEnabled = Boolean(msg.enabled);
      if (chrome.storage && chrome.storage.local) {
        await chrome.storage.local.set({ ccat_firewall_enabled: firewallEnabled });
      }
      sendResponse({ ok: true, firewallEnabled });
    })();
    return true;
  }

  if (msg.type === "refreshThreatList" && isPopup) {
    (async () => {
      await initPromise;
      const st = await syncThreatList({ allowNetwork: true });
      sendResponse({
        ok: true,
        threat: {
          source: st.source,
          verified: st.verified,
          version: st.version,
          generatedAt: st.generatedAt,
        },
      });
    })();
    return true;
  }

  // Content script: Pre-Sign Firewall analysis
  if (msg.type === "analyzePresign") {
    (async () => {
      try {
        await initPromise;
        if (!firewallEnabled) {
          sendResponse({ ok: true, verdict: { action: ACTION.ALLOW, severity: "NONE" } });
          return;
        }
        const verdict = analyzeWalletRequest(msg.request, threatState.context);
        sendResponse({ ok: true, verdict });
      } catch (err) {
        sendResponse({ ok: false, error: String(err && err.message || err) });
      }
    })();
    return true;
  }

  if (msg.type === "recordFirewallBlock") {
    (async () => {
      await initPromise;
      blockedCount += 1;
      if (chrome.storage && chrome.storage.local) {
        await chrome.storage.local.set({ ccat_blocked_count: blockedCount });
      }
      sendResponse({ ok: true, blockedCount });
    })();
    return true;
  }

  // Content script: Hijacked Front-End Guard
  if (msg.type === "checkFrontendHijack") {
    (async () => {
      try {
        await initPromise;
        const manifest = await getFrontendManifest();
        const result = evaluateFrontendSnapshot(msg.snapshot, manifest);
        if (sender && sender.tab && typeof sender.tab.id === "number") {
          // v2.0.4: only the top frame (frameId 0) owns tabHijackStatus; a subframe (all_frames) may only
          // escalate it to HIJACK_SUSPECTED and can never overwrite/downgrade the top-frame status.
          const isTopFrame = typeof sender.frameId !== "number" || sender.frameId === 0;
          if (isTopFrame) {
            tabHijackStatus.set(sender.tab.id, result);
          } else if (result && result.status === "HIJACK_SUSPECTED") {
            tabHijackStatus.set(sender.tab.id, result);
          }
          if (result.status === "HIJACK_SUSPECTED") {
            await setBadge(sender.tab.id, VERDICT.SCAM);
          }
        }
        sendResponse({ ok: true, result });
      } catch (err) {
        sendResponse({ ok: false, error: String(err && err.message || err) });
      }
    })();
    return true;
  }

  // Content script: Inline DexScreener / Pump.fun Safety Badge
  if (msg.type === "checkTokenBadge") {
    (async () => {
      try {
        await initPromise;
        const safety = await handleTokenBadgeLookup(String(msg.url || ""), msg.domHints || null);
        sendResponse({ ok: true, safety });
      } catch (err) {
        sendResponse({ ok: false, error: String(err && err.message || err) });
      }
    })();
    return true;
  }

  return false;
});
