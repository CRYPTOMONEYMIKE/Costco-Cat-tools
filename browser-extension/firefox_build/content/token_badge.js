// Costco Cat Inline Safety Badge v2.0.9 — DexScreener & Pump.fun (read-only)
// Extracts token CA from URL/DOM, requests read-only risk summary from service worker,
// and renders a non-intrusive closed Shadow DOM badge. Zero tracking, zero wallet access.
(() => {
  if (window.__CCAT_TOKEN_BADGE_INSTALLED__) return;
  window.__CCAT_TOKEN_BADGE_INSTALLED__ = true;

  const SOLANA_B58_RE = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;
  const EVM_ADDR_RE = /^0x[0-9a-fA-F]{40}$/;

  let currentBadgeHost = null;
  let lastUrl = "";

  function sendToWorker(msg) {
    return new Promise((resolve) => {
      try {
        chrome.runtime.sendMessage(msg, (resp) => {
          if (chrome.runtime.lastError) resolve({ ok: false, error: chrome.runtime.lastError.message });
          else resolve(resp || { ok: false, error: "No response" });
        });
      } catch (err) {
        resolve({ ok: false, error: String(err) });
      }
    });
  }

  function extractDomHints() {
    // Look for explorer links on DexScreener/Pump.fun that contain the canonical token mint.
    // Prefer links inside main/header token detail containers to avoid unrelated sidebar links.
    const hints = {};
    const sel = [
      'a[href*="solscan.io/token/"]',
      'a[href*="etherscan.io/token/"]',
      'a[href*="basescan.org/token/"]',
      'a[href*="bscscan.com/token/"]',
      'a[href*="arbiscan.io/token/"]',
      'a[href*="polygonscan.com/token/"]',
      'a[href*="optimistic.etherscan.io/token/"]',
      'a[href*="snowtrace.io/token/"]',
    ].join(", ");
    const scope = document.querySelector("main") || document;
    const anchors = scope.querySelectorAll(sel);
    for (const a of anchors) {
      const m = a.href.match(/\/token\/([1-9A-HJ-NP-Za-km-z]{32,44}|0x[0-9a-fA-F]{40})/);
      if (m && (SOLANA_B58_RE.test(m[1]) || EVM_ADDR_RE.test(m[1]))) {
        hints.tokenAddress = m[1];
        hints.mint = m[1];
        break;
      }
    }
    return hints;
  }

  function removeBadge() {
    if (currentBadgeHost) {
      currentBadgeHost.remove();
      currentBadgeHost = null;
    }
  }

  function renderBadge(safety) {
    removeBadge();
    if (!safety) return;

    const host = document.createElement("div");
    host.setAttribute("data-ccat-token-badge", "1");
    host.style.cssText = "all:initial;position:fixed;bottom:18px;right:18px;z-index:2147483640;";
    const shadow = host.attachShadow({ mode: "closed" });

    const style = document.createElement("style");
    style.textContent = `
      .card {
        width: 300px; background: #fff8f0; color: #1f2937; border-radius: 14px;
        border: 2px solid ${safety.color || "#64748b"};
        box-shadow: 0 10px 30px rgba(0,0,0,0.28);
        font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
        overflow: hidden;
      }
      .top {
        background: ${safety.color || "#64748b"}; color: #ffffff;
        padding: 8px 12px; display: flex; align-items: center; justify-content: space-between;
        font-size: 12px; font-weight: 800;
      }
      .close {
        background: rgba(0,0,0,0.22); color: #fff; border: 0; border-radius: 6px;
        padding: 2px 7px; font-weight: 800; cursor: pointer; font-size: 12px;
      }
      .body { padding: 10px 12px; }
      .sum { font-size: 12.5px; line-height: 1.4; margin: 0 0 8px; color: #111827; font-weight: 600; }
      .list { list-style: none; margin: 0 0 10px; padding: 0; display: flex; flex-direction: column; gap: 4px; }
      .item {
        display: flex; justify-content: space-between; gap: 8px; font-size: 11.5px;
        background: #ffffff; border: 1px solid #f1e4d4; border-radius: 6px; padding: 4px 7px;
      }
      .k { font-weight: 700; color: #475569; }
      .v-OK { color: #15803d; font-weight: 700; }
      .v-WARN { color: #b45309; font-weight: 700; }
      .v-DANGER { color: #b91c1c; font-weight: 800; }
      .v-INFO { color: #475569; font-weight: 600; }
      .foot { display: flex; justify-content: space-between; align-items: center; font-size: 11px; }
      .link {
        color: #c2410c; font-weight: 800; text-decoration: none;
      }
      .link:hover { text-decoration: underline; }
      .ca { color: #64748b; font-family: ui-monospace, monospace; font-size: 10px; }
    `;

    const card = document.createElement("div");
    card.className = "card";
    card.setAttribute("role", "status");

    const top = document.createElement("div");
    top.className = "top";
    const lbl = document.createElement("span");
    lbl.textContent = "🐱🛡️ Costco Cat: " + String(safety.label || "LOCAL CHECK");
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "close";
    closeBtn.textContent = "×";
    closeBtn.setAttribute("aria-label", "Dismiss Costco Cat Safety Badge");
    closeBtn.addEventListener("click", removeBadge);
    top.append(lbl, closeBtn);

    const body = document.createElement("div");
    body.className = "body";

    const sum = document.createElement("p");
    sum.className = "sum";
    sum.textContent = String(safety.plainSummary || "");

    const list = document.createElement("ul");
    list.className = "list";
    for (const ind of (safety.indicators || []).slice(0, 5)) {
      const li = document.createElement("li");
      li.className = "item";
      const k = document.createElement("span");
      k.className = "k";
      k.textContent = String(ind.name || "");
      const v = document.createElement("span");
      v.className = "v-" + String(ind.status || "INFO");
      v.textContent = String(ind.text || "");
      li.append(k, v);
      list.append(li);
    }

    const foot = document.createElement("div");
    foot.className = "foot";
    const ca = document.createElement("span");
    ca.className = "ca";
    const addr = String(safety.address || "");
    ca.textContent = addr.length > 12 ? addr.slice(0, 6) + "..." + addr.slice(-4) : addr;

    const link = document.createElement("a");
    link.className = "link";
    link.href = String(safety.deepScanUrl || "https://costcocat.com");
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = "Deep Scan →";
    foot.append(ca, link);

    body.append(sum, list, foot);
    card.append(top, body);
    shadow.append(style, card);

    (document.body || document.documentElement).appendChild(host);
    currentBadgeHost = host;
  }

  // v2.0.4: monotonic reqSeq guard + 150ms settle debounce so a stale lookup from a previous
  // SPA token page can never overwrite the badge of the token the user is now viewing.
  let reqSeq = 0;
  let settleTimer = null;

  async function refreshBadge() {
    const url = window.location ? window.location.href : "";
    if (!url || url === lastUrl) return;
    lastUrl = url;

    const mySeq = ++reqSeq;
    const domHints = extractDomHints();
    const resp = await sendToWorker({ type: "checkTokenBadge", url, domHints });
    if (mySeq !== reqSeq || (window.location && window.location.href !== url)) return; // stale response
    if (resp && resp.ok && resp.safety) {
      renderBadge(resp.safety);
    } else {
      removeBadge();
    }
  }

  function scheduleRefresh(delayMs = 150) {
    clearTimeout(settleTimer);
    settleTimer = setTimeout(() => { void refreshBadge(); }, delayMs);
  }

  // Initial check + SPA navigation detection
  scheduleRefresh(150);
  window.addEventListener("popstate", () => scheduleRefresh(150));
  window.addEventListener("hashchange", () => scheduleRefresh(150));
  setInterval(() => {
    if (window.location && window.location.href !== lastUrl) scheduleRefresh(150);
  }, 2000);
})();
