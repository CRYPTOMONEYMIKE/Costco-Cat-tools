// Costco Cat Pre-Sign Firewall Overlay & Front-End Hijack Guard v2.0.9 (ISOLATED world)
// Renders warnings inside a CLOSED Shadow DOM using textContent only (XSS-proof).
// Uses a synchronous document_start per-frame secret CustomEvent channel (zero window.postMessage).
(() => {
  if (window.__CCAT_OVERLAY_INSTALLED__) return;
  window.__CCAT_OVERLAY_INSTALLED__ = true;

  const HS_ATTR = "data-ccat-hs";

  function randomHex(byteCount = 16) {
    const arr = new Uint8Array(byteCount);
    crypto.getRandomValues(arr);
    return Array.from(arr, (b) => b.toString(16).padStart(2, "0")).join("");
  }

  // Synchronous document_start handshake before any page <head> script runs.
  // Supports either ISOLATED-first (default manifest order) or MAIN-first execution.
  let channel = null;
  try {
    const root = document.documentElement;
    if (root) {
      const existing = root.getAttribute(HS_ATTR);
      if (existing) {
        root.removeAttribute(HS_ATTR);
        const parsed = JSON.parse(existing);
        if (parsed && parsed.reqEvent && parsed.resEvent && parsed.token) {
          channel = parsed;
        }
      }
      if (!channel) {
        channel = {
          reqEvent: "__ccat_req_" + randomHex(16),
          resEvent: "__ccat_res_" + randomHex(16),
          token: randomHex(24),
        };
        root.setAttribute(HS_ATTR, JSON.stringify(channel));
        // Cleanup at DOMContentLoaded only if the second document_start script never ran
        document.addEventListener("DOMContentLoaded", () => {
          try { root.removeAttribute(HS_ATTR); } catch { /* ignore */ }
        }, { once: true });
      }
    }
  } catch {
    channel = null;
  }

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

  // Track active stacked overlays so Escape dismisses only the topmost one
  const overlayStack = [];
  window.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && overlayStack.length > 0) {
      ev.preventDefault();
      const topFinish = overlayStack[overlayStack.length - 1];
      if (typeof topFinish === "function") topFinish("block");
    }
  }, true);

  // ---- Closed Shadow DOM Pre-Sign Warning Modal ----
  function showPreSignOverlay(verdict) {
    return new Promise((resolve) => {
      const host = document.createElement("div");
      host.setAttribute("data-ccat-firewall", "1");
      host.style.cssText = "all:initial;position:fixed;inset:0;z-index:2147483647;";

      const shadow = host.attachShadow({ mode: "closed" });

      const style = document.createElement("style");
      style.textContent = `
        :host { all: initial; }
        .backdrop {
          position: fixed; inset: 0; background: rgba(15, 23, 42, 0.82);
          display: flex; align-items: center; justify-content: center;
          padding: 16px; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
          color: #1e293b; z-index: 2147483647;
        }
        .modal {
          background: #fff8f0; border: 3px solid #d93025; border-radius: 16px;
          max-width: 520px; width: 100%; box-shadow: 0 24px 60px rgba(0,0,0,0.45);
          overflow: hidden;
        }
        .modal.warn { border-color: #d97706; }
        .hdr {
          background: #d93025; color: #ffffff; padding: 14px 18px;
          display: flex; align-items: center; justify-content: space-between; gap: 10px;
        }
        .modal.warn .hdr { background: #d97706; }
        .brand { font-size: 13px; font-weight: 800; letter-spacing: 0.04em; text-transform: uppercase; opacity: 0.95; }
        .sev {
          background: rgba(0,0,0,0.28); padding: 3px 10px; border-radius: 999px;
          font-size: 11px; font-weight: 800;
        }
        .body { padding: 18px; }
        .title { margin: 0 0 10px; font-size: 18px; font-weight: 800; line-height: 1.3; color: #111827; }
        .plain {
          margin: 0 0 14px; font-size: 15px; line-height: 1.5; color: #1f2937;
          background: #ffffff; padding: 12px 14px; border-radius: 10px; border: 1px solid #f1e4d4;
        }
        details {
          margin: 0 0 16px; background: #ffffff; border: 1px solid #e2e8f0;
          border-radius: 10px; padding: 8px 12px; font-size: 12px; color: #475569;
        }
        summary { cursor: pointer; font-weight: 700; color: #334155; user-select: none; }
        pre {
          margin: 8px 0 0; white-space: pre-wrap; word-break: break-all;
          font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px;
          max-height: 180px; overflow: auto; color: #0f172a;
        }
        .actions { display: flex; flex-direction: column; gap: 10px; }
        button {
          width: 100%; border: 0; border-radius: 10px; padding: 12px 16px;
          font-size: 15px; font-weight: 800; cursor: pointer;
        }
        .btn-block { background: #1e8e3e; color: #ffffff; }
        .btn-block:hover { background: #167a33; }
        .btn-proceed {
          background: transparent; color: #b91c1c; border: 1px solid #fca5a5;
          font-size: 13px; font-weight: 700; padding: 9px 14px;
        }
        .btn-proceed:hover { background: #fee2e2; }
        .foot {
          margin-top: 10px; font-size: 11px; color: #64748b; text-align: center;
        }
      `;

      const backdrop = document.createElement("div");
      backdrop.className = "backdrop";

      const modal = document.createElement("div");
      modal.className = "modal" + (verdict.severity === "MEDIUM" || verdict.severity === "LOW" ? " warn" : "");
      modal.setAttribute("role", "alertdialog");
      modal.setAttribute("aria-modal", "true");

      const hdr = document.createElement("div");
      hdr.className = "hdr";
      const brand = document.createElement("span");
      brand.className = "brand";
      brand.textContent = "🐱🛡️ Costco Cat Pre-Sign Firewall";
      const sev = document.createElement("span");
      sev.className = "sev";
      sev.textContent = String(verdict.severity || "HIGH") + " RISK";
      hdr.append(brand, sev);

      const body = document.createElement("div");
      body.className = "body";

      const title = document.createElement("h2");
      title.className = "title";
      title.textContent = String(verdict.plainTitle || "🚨 Dangerous Wallet Request Detected");

      const plain = document.createElement("p");
      plain.className = "plain";
      plain.textContent = String(verdict.plainSummary || "This wallet request looks dangerous. Press Block & Cancel to stay safe.");

      const details = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = "Technical Details (click to expand)";
      const pre = document.createElement("pre");
      pre.textContent = JSON.stringify(verdict.technicalDetails || {}, null, 2);
      details.append(summary, pre);

      const actions = document.createElement("div");
      actions.className = "actions";

      const btnBlock = document.createElement("button");
      btnBlock.type = "button";
      btnBlock.className = "btn-block";
      btnBlock.setAttribute("data-ccat-action", "block");
      btnBlock.textContent = "🛡️ Block & Cancel (Recommended Safe Choice)";

      const btnProceed = document.createElement("button");
      btnProceed.type = "button";
      btnProceed.className = "btn-proceed";
      btnProceed.setAttribute("data-ccat-action", "proceed");
      btnProceed.textContent = "Proceed Anyway (I Understand the Risk)";

      const foot = document.createElement("div");
      foot.className = "foot";
      foot.textContent = "Read-only local inspection. Costco Cat never sees your keys, seed phrase, or wallet balance.";

      actions.append(btnBlock, btnProceed);
      body.append(title, plain, details, actions, foot);
      modal.append(hdr, body);
      backdrop.append(modal);
      shadow.append(style, backdrop);

      let settled = false;
      function finish(decision) {
        if (settled) return;
        settled = true;
        const idx = overlayStack.indexOf(finish);
        if (idx >= 0) overlayStack.splice(idx, 1);
        host.remove();
        resolve(decision);
      }

      overlayStack.push(finish);

      btnBlock.addEventListener("click", () => finish("block"));
      btnProceed.addEventListener("click", (ev) => {
        // Require a real user click (prevents synthetic script clicks)
        if (ev && ev.isTrusted === false) return;
        finish("allow");
      });

      (document.documentElement || document.body).appendChild(host);
      btnBlock.focus();
    });
  }

  // v2.0.4: null-prototype CustomEventInit with explicit own bubbles/cancelable/composed (defense in depth).
  function makeEventInit(detail) {
    const init = Object.create(null);
    init.detail = detail;
    init.bubbles = false;
    init.cancelable = false;
    init.composed = false;
    return init;
  }

  function dispatchDecision(requestId, decision) {
    if (!channel) return;
    try {
      document.dispatchEvent(new CustomEvent(channel.resEvent, makeEventInit(JSON.stringify({
          token: channel.token,
          type: "CCAT_PRESIGN_DECISION",
          requestId,
          decision: decision === "allow" ? "allow" : "block",
        }))));
    } catch { /* ignore */ }
  }

  // ---- Handle Pre-Sign Requests Over Private Per-Frame Secret CustomEvent Channel ----
  // v2.0.4: read CustomEvent.detail through the native getter captured at document_start
  const nativeCustomEventDetailGet = (() => {
    try {
      const d = Object.getOwnPropertyDescriptor(CustomEvent.prototype, "detail");
      return d && typeof d.get === "function" ? d.get : null;
    } catch { return null; }
  })();
  function readEventDetail(ev) {
    if (!ev) return undefined;
    if (nativeCustomEventDetailGet) {
      try { return Reflect.apply(nativeCustomEventDetailGet, ev, []); } catch { /* fall through */ }
    }
    return ev.detail;
  }

  async function handleInspectEvent(ev) {
    const rawDetail = readEventDetail(ev);
    if (!channel || typeof rawDetail !== "string") return;
    let d = null;
    try { d = JSON.parse(rawDetail); } catch { return; }
    if (!d || typeof d !== "object" || d.token !== channel.token || d.type !== "CCAT_PRESIGN_INSPECT") return;

    const requestId = d.requestId;
    const resp = await sendToWorker({
      type: "analyzePresign",
      request: {
        chain: d.chain,
        method: d.method,
        origin: d.origin,
        params: d.params,
      },
    });

    // Fail-closed (Medium #6): if service worker fails or returns no verdict, block instead of allowing.
    if (!resp || !resp.ok || !resp.verdict) {
      dispatchDecision(requestId, "block");
      return;
    }

    if (resp.verdict.action === "ALLOW") {
      dispatchDecision(requestId, "allow");
      return;
    }

    const decision = await showPreSignOverlay(resp.verdict);
    if (decision === "block") {
      sendToWorker({ type: "recordFirewallBlock", category: resp.verdict.category || "UNKNOWN" });
    }
    dispatchDecision(requestId, decision);
  }

  if (channel) {
    document.addEventListener(channel.reqEvent, handleInspectEvent, true);
  }

  // ---- Hijacked Front-End Guard Banner ----
  let hijackBannerShown = false;
  let observer = null;
  let isUnwatchedSite = false;

  function showHijackBanner(result) {
    if (hijackBannerShown) return;
    hijackBannerShown = true;

    const host = document.createElement("div");
    host.setAttribute("data-ccat-hijack-banner", "1");
    host.style.cssText = "all:initial;position:fixed;top:0;left:0;right:0;z-index:2147483646;";
    const shadow = host.attachShadow({ mode: "closed" });

    const style = document.createElement("style");
    style.textContent = `
      .bar {
        background: #b91c1c; color: #ffffff; padding: 12px 18px;
        font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
        display: flex; align-items: center; justify-content: space-between; gap: 14px;
        box-shadow: 0 4px 16px rgba(0,0,0,0.35); border-bottom: 3px solid #fca5a5;
      }
      .txt { font-size: 14px; line-height: 1.4; font-weight: 700; }
      .sub { font-size: 12px; font-weight: 400; opacity: 0.92; margin-top: 2px; }
      .close {
        background: rgba(0,0,0,0.28); color: #fff; border: 1px solid rgba(255,255,255,0.4);
        border-radius: 8px; padding: 6px 12px; font-weight: 700; cursor: pointer; flex-shrink: 0;
      }
    `;

    const bar = document.createElement("div");
    bar.className = "bar";
    bar.setAttribute("role", "alert");

    const wrap = document.createElement("div");
    const txt = document.createElement("div");
    txt.className = "txt";
    txt.textContent = "🚨 COSTCO CAT FRONT-END HIJACK WARNING: " + (result.plainSummary || "Unexpected script detected on this DeFi site!");
    const sub = document.createElement("div");
    sub.className = "sub";
    const details = (result.findings || []).map((f) => f.detail).slice(0, 3).join(" | ");
    sub.textContent = details;
    wrap.append(txt, sub);

    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "close";
    closeBtn.textContent = "Dismiss";
    closeBtn.addEventListener("click", () => host.remove());

    bar.append(wrap, closeBtn);
    shadow.append(style, bar);
    (document.documentElement || document.body).appendChild(host);
  }

  // Prefer the browser-resolved URL (catches protocol-relative "//evil.com/…" and
  // <base href> rewrites). Keep the raw attribute for data:/blob:/javascript:,
  // because the resolved .src can be empty or stripped for those schemes.
  function scriptSrcForSnapshot(rawAttr, resolvedSrc) {
    const raw = rawAttr || "";
    if (/^(data|blob|javascript):/i.test(String(raw).trim())) return raw;
    return resolvedSrc || raw;
  }

  function collectFrontendSnapshot() {
    const scripts = [];
    for (const s of document.querySelectorAll("script")) {
      const rawAttr = s.getAttribute("src") || "";
      const src = scriptSrcForSnapshot(rawAttr, s.src);
      if (src) {
        scripts.push({ src });
      } else if (s.textContent && s.textContent.trim()) {
        // Scan up to 64 KB of inline script content (not truncated at 4 KB)
        scripts.push({ inlineSnippet: s.textContent.slice(0, 65536) });
      }
    }

    const forms = [];
    const seenInputs = new Set();
    for (const f of document.querySelectorAll("form")) {
      const inputs = Array.from(f.querySelectorAll("input,textarea"));
      inputs.forEach((el) => seenInputs.add(el));
      const inputNames = inputs.map(
        (el) => [el.name, el.id, el.placeholder, el.getAttribute("aria-label")].filter(Boolean).join(" ")
      );
      forms.push({ text: (f.textContent || "").slice(0, 2000), inputNames });
    }

    // Also scan non-<form> React/modal seed-phrase inputs
    const looseInputs = [];
    const looseTexts = [];
    for (const el of document.querySelectorAll("input,textarea")) {
      if (seenInputs.has(el)) continue;
      const meta = [el.name, el.id, el.placeholder, el.getAttribute("aria-label")].filter(Boolean).join(" ");
      if (meta) looseInputs.push(meta);
      const container = el.closest("div,section,dialog,[role='dialog']");
      if (container && container.textContent) {
        looseTexts.push(container.textContent.slice(0, 500));
      }
    }
    if (looseInputs.length > 0 || looseTexts.length > 0) {
      forms.push({ text: looseTexts.slice(0, 6).join(" ").slice(0, 2000), inputNames: looseInputs.slice(0, 20) });
    }

    // Collect injected iframes (srcdoc, data:, javascript:)
    const iframes = [];
    for (const ifr of document.querySelectorAll("iframe")) {
      const hasSrcdoc = ifr.hasAttribute("srcdoc");
      const src = ifr.getAttribute("src") || "";
      if (hasSrcdoc || /^(data|javascript):/i.test(src.trim())) {
        iframes.push({ hasSrcdoc, src: src.slice(0, 200) });
      }
    }

    return {
      hostname: window.location ? window.location.hostname : "",
      scripts,
      forms,
      iframes,
    };
  }

  async function runFrontendCheck() {
    if (isUnwatchedSite || !window.location || !window.location.hostname) return;
    const snapshot = collectFrontendSnapshot();
    const resp = await sendToWorker({ type: "checkFrontendHijack", snapshot });
    if (resp && resp.ok && resp.result) {
      if (resp.result.watched === false) {
        // Stop observing non-DeFi sites to eliminate MutationObserver overhead
        isUnwatchedSite = true;
        if (observer) {
          observer.disconnect();
          observer = null;
        }
        return;
      }
      if (resp.result.status === "HIJACK_SUSPECTED" || resp.result.status === "WARN") {
        showHijackBanner(resp.result);
      }
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => { void runFrontendCheck(); }, { once: true });
  } else {
    void runFrontendCheck();
  }

  // Watch for dynamically injected scripts/forms/iframes/modals on watched DeFi sites
  let mutTimer = null;
  observer = new MutationObserver((mutations) => {
    if (isUnwatchedSite) return;
    for (const m of mutations) {
      for (const n of m.addedNodes) {
        if (!n || n.nodeType !== 1) continue;
        const tag = n.tagName;
        const isRelevant =
          tag === "SCRIPT" || tag === "FORM" || tag === "IFRAME" || tag === "INPUT" || tag === "TEXTAREA" ||
          (typeof n.querySelector === "function" && Boolean(n.querySelector("script,form,iframe,input,textarea")));
        if (isRelevant) {
          clearTimeout(mutTimer);
          mutTimer = setTimeout(() => { void runFrontendCheck(); }, 200);
          return;
        }
      }
    }
  });
  observer.observe(document.documentElement || document, { childList: true, subtree: true });
})();
