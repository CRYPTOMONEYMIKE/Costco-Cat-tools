/* Costco Cat X CA History & Receipt Vault - browser logic (Phase 1).
   Free: CA extraction + DexScreener/RugCheck outcome scorecard, plus archived receipts from vault_free.json when served.
   Holder: unlock goes ONLY through the same-origin holder gate API used by the other gated Costco Cat tools
   (/api/holder/nonce, /api/holder/verify-wallet, /api/holder/access-code). Holder data comes from /api/vault/holder,
   which the server only answers for an unlocked session. No access code or secret is stored in this file. */
(function () {
  "use strict";

  var B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
  var EVM_RE = /(^|[^0-9A-Za-z])(0x[0-9a-fA-F]{40})(?![0-9A-Fa-f])/g;
  var SOL_RE = /(^|[^1-9A-HJ-NP-Za-km-z])([1-9A-HJ-NP-Za-km-z]{32,44})(?![1-9A-HJ-NP-Za-km-z])/g;
  var URL_RE = /(?:https?:\/\/)?(?:www\.)?(pump\.fun|dexscreener\.com|birdeye\.so|solscan\.io)\/([^\s"'<>]+)/gi;
  var DEX_CHAINS = ["solana", "ethereum", "base", "bsc", "arbitrum", "polygon", "avalanche", "optimism", "pulsechain",
    "tron", "sui", "ton", "blast", "linea", "mantle", "sonic", "hyperevm", "abstract", "berachain", "cronos",
    "fantom", "celo", "zksync", "scroll", "unichain", "aptos", "near", "sei", "worldchain"];
  var MAX_TOKENS = 25;

  function b58len(s) {
    var bytes = [0];
    for (var i = 0; i < s.length; i++) {
      var v = B58.indexOf(s[i]);
      if (v < 0) return -1;
      var carry = v;
      for (var j = 0; j < bytes.length; j++) {
        carry += bytes[j] * 58;
        bytes[j] = carry & 0xff;
        carry >>= 8;
      }
      while (carry > 0) { bytes.push(carry & 0xff); carry >>= 8; }
    }
    var len = bytes.length;
    if (len === 1 && bytes[0] === 0) len = 0;
    for (var k = 0; k < s.length && s[k] === "1"; k++) len++;
    return len;
  }
  function isSolana(s) { return !!s && s.length >= 32 && s.length <= 44 && b58len(s) === 32; }
  function cleanPart(p) { return p.split("?")[0].split("#")[0].replace(/\/+$/, "").replace(/[.,;:!)\]]+$/, ""); }
  function isEvm(s) { return /^0x[0-9a-fA-F]{40}$/.test(s || ""); }

  function extractCas(text) {
    text = String(text || "");
    var found = [], seen = {};
    function add(ca, chain, via) {
      var key = ca.toLowerCase().indexOf("0x") === 0 ? ca.toLowerCase() : ca;
      if (seen[key]) return;
      seen[key] = true;
      found.push({ ca: key, chain: chain, via: via });
    }
    var m;
    URL_RE.lastIndex = 0;
    while ((m = URL_RE.exec(text))) {
      var host = m[1].toLowerCase();
      var parts = m[2].split("/").map(cleanPart).filter(Boolean);
      if (!parts.length) continue;
      if (host === "pump.fun") {
        var cand = parts[0].toLowerCase() === "coin" && parts.length > 1 ? parts[1] : parts[0];
        if (isSolana(cand)) add(cand, "solana", "pump.fun");
      } else if (host === "dexscreener.com") {
        if (parts.length >= 2 && DEX_CHAINS.indexOf(parts[0].toLowerCase()) >= 0) {
          if (isEvm(parts[1])) add(parts[1], parts[0].toLowerCase(), "dexscreener");
          else if (isSolana(parts[1])) add(parts[1], parts[0].toLowerCase(), "dexscreener");
        }
      } else if (parts.length >= 2 && parts[0].toLowerCase() === "token") {
        var via = host === "solscan.io" ? "solscan" : "birdeye";
        if (isEvm(parts[1])) add(parts[1], "evm", via);
        else if (isSolana(parts[1])) add(parts[1], "solana", via);
      }
    }
    EVM_RE.lastIndex = 0;
    while ((m = EVM_RE.exec(text))) add(m[2], "evm", "text");
    SOL_RE.lastIndex = 0;
    while ((m = SOL_RE.exec(text))) {
      var s = m[2];
      if (/^[A-Za-z]+$/.test(s) && (s === s.toLowerCase() || s === s[0].toUpperCase() + s.slice(1).toLowerCase())) continue;
      if (!isSolana(s)) continue;
      if (!(/\d/.test(s) && /[A-Z]/.test(s) && /[a-z]/.test(s))) continue;
      add(s, "solana", "text");
    }
    return found;
  }

  function looksLikeSecret(text) {
    var t = String(text || "").trim();
    var words = t.toLowerCase().split(/\s+/).filter(Boolean);
    if ((words.length === 12 || words.length === 24) && words.every(function (w) { return /^[a-z]{3,8}$/.test(w); })) return true;
    if (/^\[[\s\d,]{60,}\]$/.test(t)) return true;
    if (/(^|[^1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{80,90}(?![1-9A-HJ-NP-Za-km-z])/.test(t)) return true;
    if (/(^|[^0-9a-fA-F])(0x)?[0-9a-fA-F]{64}(?![0-9a-fA-F])/.test(t)) return true;
    return false;
  }

  function normalizeHandle(h) {
    h = String(h || "").trim();
    var m = /^(?:https?:\/\/)?(?:www\.)?(?:x|twitter)\.com\/([A-Za-z0-9_]{1,15})(?:[/?#].*)?$/i.exec(h);
    if (m) return m[1];
    h = h.replace(/^@/, "").replace(/[.,!?]+$/, "");
    return /^[A-Za-z0-9_]{1,15}$/.test(h) ? h : null;
  }

  function num(x) { var n = Number(x); return x === null || x === undefined || isNaN(n) ? null : n; }
  var RUG_WORDS = /\brug|liquidity (removed|drained)/i;

  function gradeToken(ca, chainHint, pairs, rug, dexError) {
    var isEvmCa = ca.toLowerCase().indexOf("0x") === 0;
    pairs = pairs || [];
    var matching = pairs.filter(function (p) {
      var b = String(((p.baseToken || {}).address) || "").toLowerCase();
      return b === ca.toLowerCase() || String(p.pairAddress || "").toLowerCase() === ca.toLowerCase();
    });
    var use = matching.length ? matching : pairs;
    var best = null;
    use.forEach(function (p) {
      if (!best || (num((p.liquidity || {}).usd) || 0) > (num((best.liquidity || {}).usd) || 0)) best = p;
    });
    var out = { ca: ca, chain: (best && best.chainId) || chainHint || (isEvmCa ? "evm" : "solana"), symbol: null,
      marketCap: null, liquidity: null, rugcheck: null, verdict: "unknown", why: "" };
    if (best) {
      out.symbol = (best.baseToken || {}).symbol || null;
      out.marketCap = num(best.marketCap) !== null ? num(best.marketCap) : num(best.fdv);
      out.liquidity = use.reduce(function (a, p) { return a + (num((p.liquidity || {}).usd) || 0); }, 0);
    }
    var risks = rug && Array.isArray(rug.risks) ? rug.risks : [];
    if (rug) out.rugcheck = num(rug.score_normalised) !== null ? num(rug.score_normalised) : num(rug.score);
    var ruggedFlag = risks.some(function (x) { return RUG_WORDS.test(String(x.name || "") + " " + String(x.value || "")); });
    if (dexError && !best) { out.verdict = "unknown"; out.why = "DexScreener lookup failed"; }
    else if (!best) {
      if (ruggedFlag) { out.verdict = "rugged"; out.why = "RugCheck flags a rug and no pool on DexScreener"; }
      else if (!isEvmCa && !rug) { out.verdict = "unknown"; out.why = "Not found on DexScreener or RugCheck"; }
      else { out.verdict = "dead"; out.why = "No trading pool found on DexScreener"; }
    } else if (ruggedFlag || ((out.liquidity || 0) < 1000 && (out.marketCap || 0) < 10000)) {
      out.verdict = "rugged"; out.why = "Liquidity is gone";
    } else if ((out.liquidity || 0) < 5000 || (out.marketCap !== null && out.marketCap < 20000)) {
      out.verdict = "dead"; out.why = "Very low liquidity or market cap";
    } else { out.verdict = "alive"; out.why = "Trading with liquidity"; }
    return out;
  }

  function fetchJson(url, opts) {
    return fetch(url, opts).then(function (r) {
      if (r.status === 404 || r.status === 400) return null;
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  function gradeLive(item) {
    var ca = item.ca;
    var dexErr = null;
    return fetchJson("https://api.dexscreener.com/latest/dex/tokens/" + encodeURIComponent(ca))
      .catch(function (e) { dexErr = String(e); return null; })
      .then(function (d) {
        var pairs = d && d.pairs ? d.pairs : [];
        if (ca.toLowerCase().indexOf("0x") === 0) return gradeToken(ca, item.chain, pairs, null, dexErr);
        return fetchJson("https://api.rugcheck.xyz/v1/tokens/" + encodeURIComponent(ca) + "/report/summary")
          .catch(function () { return null; })
          .then(function (rug) { return gradeToken(ca, item.chain, pairs, rug, dexErr); });
      });
  }

  function usd(x) {
    if (x === null || x === undefined) return "?";
    var units = [[1e9, "B"], [1e6, "M"], [1e3, "K"]];
    for (var i = 0; i < units.length; i++) if (Math.abs(x) >= units[i][0]) return "$" + (x / units[i][0]).toFixed(1) + units[i][1];
    return "$" + Math.round(x);
  }
  function shortCa(ca) { return ca.length > 14 ? ca.slice(0, 6) + "…" + ca.slice(-4) : ca; }

  var api = { extractCas: extractCas, gradeToken: gradeToken, normalizeHandle: normalizeHandle, looksLikeSecret: looksLikeSecret, isSolana: isSolana };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
  if (typeof document === "undefined") return;

  var $ = function (id) { return document.getElementById(id); };
  var state = { handle: null, unlocked: false, gateAvailable: null };
  var freeIndex = null;

  function setStatus(t) { $("status").textContent = t || ""; }
  function showError(t) { $("error").hidden = !t; $("error").textContent = t || ""; }
  function cell(row, text, cls) { var td = document.createElement("td"); td.textContent = text; if (cls) td.className = cls; row.appendChild(td); }

  function renderTokens(title, graded) {
    $("results").hidden = false;
    $("results-title").textContent = title;
    var counts = { alive: 0, dead: 0, rugged: 0, unknown: 0 };
    graded.forEach(function (g) { counts[g.verdict] = (counts[g.verdict] || 0) + 1; });
    var ul = $("counts"); ul.textContent = "";
    [["Tokens", graded.length], ["🟢 alive", counts.alive], ["⚫ dead", counts.dead], ["🔴 rugged", counts.rugged], ["⚪ unknown", counts.unknown]]
      .forEach(function (c) { var li = document.createElement("li"); li.textContent = c[0] + ": " + c[1]; ul.appendChild(li); });
    var tb = $("token-table").querySelector("tbody"); tb.textContent = "";
    graded.forEach(function (g) {
      var tr = document.createElement("tr");
      cell(tr, (g.symbol ? g.symbol + " · " : "") + shortCa(g.ca), "mono");
      cell(tr, g.chain || "?");
      cell(tr, usd(g.marketCap !== undefined ? g.marketCap : g.latest_mcap));
      cell(tr, usd(g.liquidity !== undefined ? g.liquidity : g.liquidity_usd));
      cell(tr, (g.rugcheck !== undefined ? g.rugcheck : g.rugcheck_score) === null || (g.rugcheck !== undefined ? g.rugcheck : g.rugcheck_score) === undefined ? "–" : String(g.rugcheck !== undefined ? g.rugcheck : g.rugcheck_score));
      cell(tr, g.verdict, "v-" + g.verdict);
      tb.appendChild(tr);
    });
  }

  function renderPosts(posts) {
    var panel = $("posts-panel");
    var tb = $("posts-table").querySelector("tbody"); tb.textContent = "";
    if (!posts || !posts.length) { panel.hidden = true; return; }
    panel.hidden = false;
    posts.forEach(function (p) {
      var tr = document.createElement("tr");
      var td = document.createElement("td");
      if (p.url && /^https:\/\/x\.com\//.test(p.url)) {
        var a = document.createElement("a"); a.href = p.url; a.target = "_blank"; a.rel = "noopener noreferrer";
        a.textContent = (p.text || p.tweet_id || "post").slice(0, 90); td.appendChild(a);
      } else { td.textContent = (p.text || "").slice(0, 120); }
      tr.appendChild(td);
      cell(tr, (p.tweet_created_at || p.date || "").slice(0, 10) || "–");
      cell(tr, (p.cas || []).map(function (c) { return shortCa(c.ca || c); }).join(", "), "mono");
      tb.appendChild(tr);
    });
  }

  function loadFreeIndex() {
    if (freeIndex) return Promise.resolve(freeIndex);
    return fetchJson("vault_free.json").then(function (d) { freeIndex = d || { accounts: {} }; return freeIndex; })
      .catch(function () { freeIndex = { accounts: {} }; return freeIndex; });
  }

  function gradeAll(tokens) {
    var list = tokens.slice(0, MAX_TOKENS);
    var out = [];
    return list.reduce(function (chain, t) {
      return chain.then(function () { return gradeLive(t).then(function (g) { out.push(g); setStatus("Checking tokens… " + out.length + "/" + list.length); }); });
    }, Promise.resolve()).then(function () { return out; });
  }

  function runLookup(ev) {
    if (ev) ev.preventDefault();
    showError(""); $("stop").hidden = true;
    var handleRaw = $("handle-input").value.trim();
    var postsRaw = $("posts-input").value;
    if (looksLikeSecret(postsRaw) || looksLikeSecret(handleRaw)) {
      $("stop").hidden = false; $("posts-input").value = ""; $("handle-input").value = ""; return;
    }
    $("results").hidden = true;
    var tokens = [], posts = [];
    if (postsRaw.trim()) {
      postsRaw.split(/\n\s*\n/).forEach(function (block, i) {
        var cas = extractCas(block);
        if (cas.length) posts.push({ text: block.trim(), cas: cas });
        cas.forEach(function (c) { if (!tokens.some(function (t) { return t.ca === c.ca; })) tokens.push(c); });
      });
      renderPosts(posts);
      if (!tokens.length) { showError("No contract addresses found in the pasted text."); return; }
      setStatus("Checking tokens…");
      gradeAll(tokens).then(function (g) { renderTokens("CA outcome scorecard (pasted posts)", g); setStatus(""); renderHolder(); });
      return;
    }
    var handle = normalizeHandle(handleRaw);
    if (!handle) { showError("Type an X handle like @handle, or paste posts."); return; }
    state.handle = handle;
    setStatus("Looking up archived receipts for @" + handle + "…");
    loadFreeIndex().then(function (idx) {
      var acct = (idx.accounts || {})[handle.toLowerCase()];
      if (!acct || !acct.free || !(acct.free.receipts || []).length) {
        setStatus("");
        showError("No archived CA posts for @" + handle + " yet. Paste the account's posts above to grade the CAs in them. " +
          "The Receipt Vault grows as our scans archive CA posts.");
        renderHolder();
        return;
      }
      var recs = acct.free.receipts;
      recs.forEach(function (r) { (r.cas || []).forEach(function (c) { if (!tokens.some(function (t) { return t.ca === c.ca; })) tokens.push(c); }); });
      renderPosts(recs);
      return gradeAll(tokens).then(function (g) { renderTokens("CA History for @" + handle, g); setStatus(""); renderHolder(); });
    });
  }

  function gateError(t) { $("gate-error").hidden = !t; $("gate-error").textContent = t || ""; }

  function checkSession() {
    return fetch("/api/vault/session", { credentials: "same-origin" }).then(function (r) {
      if (r.status === 404) { state.gateAvailable = false; return false; }
      state.gateAvailable = true;
      return r.json().then(function (d) { return !!(d && d.unlocked); });
    }).catch(function () { state.gateAvailable = false; return false; }).then(function (u) {
      state.unlocked = u;
      if (state.gateAvailable === false) $("gate-note").textContent = "Holder unlock is not connected on this copy yet. It switches on when this page is hosted with the Costco Cat holder gate.";
      paintHolder();
      return u;
    });
  }

  function paintHolder() {
    $("gate").hidden = state.unlocked;
    $("holder-tools").hidden = !state.unlocked;
    if (state.unlocked) renderHolder();
  }

  function holderLine(parent, text) { var p = document.createElement("p"); p.textContent = text; parent.appendChild(p); }

  function renderHolder() {
    if (!state.unlocked) return;
    var box = $("holder-results");
    if (!state.handle) { box.textContent = ""; holderLine(box, "Run a handle lookup above to see its deleted receipts, username-change history and serial-promoter summary."); return; }
    box.textContent = "Loading holder data…";
    fetch("/api/vault/holder?handle=" + encodeURIComponent(state.handle), { credentials: "same-origin" })
      .then(function (r) { if (r.status === 401 || r.status === 403) { state.unlocked = false; paintHolder(); return null; } return r.json(); })
      .then(function (d) {
        if (!d) return;
        box.textContent = "";
        var h = d.holder || {};
        var h3 = document.createElement("h3"); h3.textContent = "Holder view for @" + state.handle; box.appendChild(h3);
        holderLine(box, "🗑️ Deleted CA receipts: " + (h.deleted_count || 0));
        (h.deleted_receipts || []).slice(0, 20).forEach(function (r) {
          holderLine(box, "• tweet " + r.tweet_id + " (" + String(r.tweet_created_at || "?").slice(0, 10) + ") · deleted detected " +
            String(r.deleted_detected_at || "?").slice(0, 10) + " · CAs: " + (r.cas || []).map(function (c) { return shortCa(c.ca); }).join(", "));
          if (r.text) holderLine(box, "   “" + String(r.text).slice(0, 200) + "”");
        });
        var names = [];
        (h.username_history || []).forEach(function (x) { if (!names.length || names[names.length - 1].toLowerCase() !== x.username.toLowerCase()) names.push(x.username); });
        holderLine(box, "🔁 Username history: " + (names.length ? names.map(function (n) { return "@" + n; }).join(" → ") : "none recorded"));
        var sp = h.serial_promoter || {};
        holderLine(box, "⚠️ Serial-promoter risk: " + (sp.level || "unknown") + (sp.reasons ? " (" + sp.reasons.join("; ") + ")" : ""));
      })
      .catch(function () { box.textContent = "Could not load holder data. Try again."; });
  }

  function signIn(kind) {
    gateError("");
    var provider = kind === "solflare" ? window.solflare : (window.phantom && window.phantom.solana) || window.solana;
    if (!provider) { gateError((kind === "solflare" ? "Solflare" : "Phantom") + " was not found in this browser. Install the official wallet, or use the holder access code."); return; }
    provider.connect().then(function (res) {
      var pk = (res && res.publicKey && res.publicKey.toString()) || (provider.publicKey && provider.publicKey.toString());
      if (!pk) throw new Error("The wallet did not share a public address.");
      return fetch("/api/holder/nonce", { method: "POST", credentials: "same-origin" }).then(function (r) { return r.json().then(function (n) { return { pk: pk, n: n, ok: r.ok }; }); });
    }).then(function (x) {
      if (!x.ok || !x.n.nonce || !x.n.message) throw new Error("Could not start wallet verification. Try again.");
      return provider.signMessage(new TextEncoder().encode(x.n.message), "utf8").then(function (sig) {
        var raw = typeof sig === "string" ? sig : (sig.signature || sig);
        var b58 = typeof raw === "string" ? raw : bytesToB58(raw instanceof Uint8Array ? raw : Uint8Array.from(raw));
        return fetch("/api/holder/verify-wallet", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ publicKey: x.pk, nonce: x.n.nonce, signature: b58 }) });
      });
    }).then(function (r) { return r.json().then(function (d) { return { ok: r.ok && d.ok, d: d }; }); })
      .then(function (x) {
        if (!x.ok) { gateError(x.d.message || "This wallet is not a verified $CCAT or Costco Cat NFT holder."); return; }
        return checkSession();
      })
      .catch(function (e) { gateError(state.gateAvailable === false ? "Holder unlock is not connected on this copy yet." : (e && e.message) || "Wallet sign-in failed. Try again."); });
  }

  function bytesToB58(bytes) {
    var digits = [0];
    for (var i = 0; i < bytes.length; i++) {
      var carry = bytes[i];
      for (var j = 0; j < digits.length; j++) { carry += digits[j] << 8; digits[j] = carry % 58; carry = (carry / 58) | 0; }
      while (carry) { digits.push(carry % 58); carry = (carry / 58) | 0; }
    }
    var out = "";
    for (var k = 0; k < bytes.length && bytes[k] === 0; k++) out += "1";
    for (var q = digits.length - 1; q >= 0; q--) out += B58[digits[q]];
    return out;
  }

  function submitCode(ev) {
    ev.preventDefault();
    gateError("");
    var code = $("holder-code").value.trim();
    if (!code) { gateError("Enter the holder access code."); return; }
    fetch("/api/holder/access-code", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code: code }) })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok && d.ok, d: d }; }); })
      .then(function (x) {
        $("holder-code").value = "";
        if (!x.ok) { gateError(x.d.message || "That holder access code is not valid."); return; }
        return checkSession();
      })
      .catch(function () { gateError(state.gateAvailable === false ? "Holder unlock is not connected on this copy yet." : "Could not check the holder access code. Try again."); });
  }

  document.addEventListener("DOMContentLoaded", function () {
    $("lookup-form").addEventListener("submit", runLookup);
    $("clear-btn").addEventListener("click", function () {
      $("handle-input").value = ""; $("posts-input").value = ""; $("results").hidden = true; showError(""); setStatus(""); $("stop").hidden = true; state.handle = null; renderHolder();
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-demo]"), function (b) {
      b.addEventListener("click", function () {
        var demo = b.getAttribute("data-demo") === "clean"
          ? [{ ca: "DemoA1111111111111111111111111111111111111", chain: "solana", symbol: "DEMOA", marketCap: 4200000, liquidity: 310000, rugcheck: 1, verdict: "alive" },
             { ca: "DemoB1111111111111111111111111111111111111", chain: "solana", symbol: "DEMOB", marketCap: 850000, liquidity: 90000, rugcheck: 1, verdict: "alive" }]
          : [{ ca: "DemoA1111111111111111111111111111111111111", chain: "solana", symbol: "DEMOA", marketCap: 4200000, liquidity: 310000, rugcheck: 1, verdict: "alive" },
             { ca: "DemoC1111111111111111111111111111111111111", chain: "solana", symbol: "DEMOC", marketCap: 9000, liquidity: 2400, rugcheck: 40, verdict: "dead" },
             { ca: "DemoD1111111111111111111111111111111111111", chain: "solana", symbol: "DEMOD", marketCap: 1200, liquidity: 30, rugcheck: 90, verdict: "rugged" }];
        state.handle = null;
        renderPosts([]);
        renderTokens("FICTIONAL DEMO · CA outcome scorecard", demo);
        renderHolder();
      });
    });
    $("phantom-btn").addEventListener("click", function () { signIn("phantom"); });
    $("solflare-btn").addEventListener("click", function () { signIn("solflare"); });
    $("code-form").addEventListener("submit", submitCode);
    $("lock-btn").addEventListener("click", function () {
      fetch("/api/vault/lock", { method: "POST", credentials: "same-origin" }).catch(function () {}).then(function () { state.unlocked = false; paintHolder(); });
    });
    checkSession();
  });
})();

