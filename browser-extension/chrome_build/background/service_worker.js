// Costco Cat Safety Check - background service worker (Manifest V3).
// READ-ONLY BY DESIGN:
//   * Only reads the active tab's URL via the "tabs" API (permissions: tabs, activeTab).
//   * Never injects scripts, has no content scripts, never reads or modifies page content.
//   * Never touches wallets, cookies, storage, or network requests.
//   * All lookups happen locally against the bundled hash index; nothing is sent anywhere.
import { BADGE, VERDICT, checkTarget, loadDatabase } from "../lib/checker.js";

let dbPromise = null;
function getDb() {
  if (!dbPromise) {
    dbPromise = loadDatabase((p) => chrome.runtime.getURL(p)).catch((err) => {
      dbPromise = null; // allow a retry on the next event
      throw err;
    });
  }
  return dbPromise;
}

export async function checkUrl(url) {
  if (!url) return { verdict: VERDICT.NA, host: "", reason: "No web address to check." };
  const db = await getDb();
  return checkTarget(url, db);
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
  } catch (err) {
    result = { verdict: VERDICT.NA, host: "", reason: "The local scam list could not be loaded." };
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
  } catch {
    /* ignore */
  }
  return null;
}

chrome.tabs.onActivated.addListener(({ tabId }) => { refreshTab(tabId); });

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.url || changeInfo.status === "complete" || changeInfo.status === "loading") {
    updateTabBadge(tabId, changeInfo.url || (tab && (tab.url || tab.pendingUrl)));
  }
});

if (chrome.windows && chrome.windows.onFocusChanged) {
  chrome.windows.onFocusChanged.addListener((windowId) => {
    if (windowId !== chrome.windows.WINDOW_ID_NONE) refreshActiveTab(windowId);
  });
}

chrome.runtime.onInstalled.addListener(() => { refreshActiveTab(); });
chrome.runtime.onStartup.addListener(() => { refreshActiveTab(); });

// Messages from the popup only (internal extension pages).
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || typeof msg !== "object") return false;
  if (msg.type === "checkActiveTab") {
    (async () => {
      try {
        const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
        if (!tab) return sendResponse({ ok: true, result: { verdict: VERDICT.NA, host: "", reason: "No active tab." } });
        const result = await updateTabBadge(tab.id, tab.url || tab.pendingUrl);
        sendResponse({ ok: true, result, tabUrl: tab.url || tab.pendingUrl || "" });
      } catch (err) {
        sendResponse({ ok: false, error: String(err && err.message || err) });
      }
    })();
    return true;
  }
  if (msg.type === "checkInput") {
    (async () => {
      try {
        const result = await checkUrl(String(msg.value ?? ""));
        sendResponse({ ok: true, result });
      } catch (err) {
        sendResponse({ ok: false, error: String(err && err.message || err) });
      }
    })();
    return true;
  }
  return false;
});
