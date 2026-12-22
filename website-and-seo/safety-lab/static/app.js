/* Costco Cat Safety Lab front end. Read-only: never asks to connect a wallet. */
(function () {
  "use strict";
  var CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH";
  // Optional: set window.SAFETY_LAB_API = "https://your-api-host" when the page is embedded on another site.
  var API = (window.SAFETY_LAB_API || "").replace(/\/$/, "");
  var TOOLS = {
    dev:    { title: "🕵️ Dev Detective", api: "/api/dev", param: "ca",
              help: "Paste a coin's contract address (CA). We show who made the coin, how their earlier coins did, and if the coin has hidden token traps.",
              ph: "Contract address or $TICKER", examples: [["Official $CCAT", CCAT], ["$CCAT ticker", "CCAT"]] },
    twins:  { title: "👯 Copycat Checker", api: "/api/twins", param: "q",
              help: "Type a $TICKER, a name, or a CA. We list every coin using that name, oldest first. For Costco Cat, the ONE official $CCAT is always pinned at the top 📌",
              ph: "$TICKER, name or contract address", examples: [["$CCAT", "CCAT"], ["Costco Cat", "Costco Cat"], ["Official $CCAT CA", CCAT]] },
    link:   { title: "🔗 Link Check", api: "/api/link", param: "url",
              help: "Paste a website link before you connect your wallet. We check for lookalike spelling tricks and known fake sites. We never open the link.",
              ph: "Website link, e.g. costcocat.com", examples: [["costcocat.com", "costcocat.com"], ["jup.ag", "jup.ag"]] },
    wallet: { title: "👛 Wallet Health", api: "/api/wallet", param: "addr",
              help: "Paste a PUBLIC wallet address only. We show your SOL, empty token accounts holding locked SOL, leftover token approvals, and spam tokens. NEVER type your seed phrase anywhere.",
              ph: "PUBLIC wallet address (never a seed phrase)", examples: [] },
    bundle: { title: "📦 Bundle X-Ray", api: "/api/bundle", param: "ca",
              help: "Paste a coin's CA. We check if early wallets grabbed a big chunk of the supply in the first blocks after launch, and if they still hold it.",
              ph: "Contract address or $TICKER", examples: [["Official $CCAT", CCAT], ["$CCAT ticker", "CCAT"]] }
  };
  var current = "dev";
  var $ = function (id) { return document.getElementById(id); };

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = String(text);
    return e;
  }
  function shortCa(s) { s = String(s || ""); return s.length > 14 ? s.slice(0, 6) + "…" + s.slice(-6) : s; }

  function readState() {
    var p = new URLSearchParams(location.search);
    var t = (p.get("tool") || "dev").toLowerCase();
    if (!TOOLS[t]) t = "dev";
    return { tool: t, q: p.get("q") || "" };
  }
  function shareUrl(tool, q) {
    var u = new URL(location.href);
    u.search = "";
    u.searchParams.set("tool", tool);
    if (q) u.searchParams.set("q", q);
    return u.toString();
  }
  function writeState(tool, q, push) {
    var url = shareUrl(tool, q);
    try { history[push ? "pushState" : "replaceState"]({ tool: tool, q: q }, "", url); } catch (e) {}
  }

  function setTool(tool, q) {
    current = tool;
    var t = TOOLS[tool];
    Array.prototype.forEach.call(document.querySelectorAll(".tabs button"), function (b) {
      b.setAttribute("aria-selected", b.dataset.tool === tool ? "true" : "false");
    });
    $("toolTitle").textContent = t.title;
    $("toolHelp").textContent = t.help;
    $("q").placeholder = t.ph;
    $("inputLabel").textContent = t.ph;
    if (q !== undefined) $("q").value = q;
    var chips = $("exampleChips"); chips.textContent = "";
    t.examples.forEach(function (ex) {
      var c = el("button", "chip", ex[0]); c.type = "button";
      c.addEventListener("click", function () { $("q").value = ex[1]; run(true); });
      chips.appendChild(c);
    });
    if (!t.examples.length) chips.appendChild(el("span", "", "your own public wallet address"));
  }

  function summaryBox(icon, level, text, sub) {
    var s = el("div", "summary lvl-" + (level || "unknown"));
    s.appendChild(el("span", "big", icon || "ℹ️"));
    var d = el("div", "", text);
    if (sub) d.appendChild(el("small", "", sub));
    s.appendChild(d);
    return s;
  }
  function listBlock(title, lines) {
    var frag = document.createDocumentFragment();
    frag.appendChild(el("h3", "", title));
    var box = el("div", "details"); var ul = el("ul");
    (lines || []).forEach(function (l) {
      l = String(l);
      if (!l.trim() || l.trim() === "Details:" || l.trim() === "Why:") return;
      ul.appendChild(el("li", "", l.replace(/^\s*[•\-]\s*/, "")));
    });
    box.appendChild(ul); frag.appendChild(box);
    return frag;
  }
  function linksBlock(links) {
    if (!links || !links.length) return null;
    var p = el("p", "links");
    links.forEach(function (u) {
      if (!/^https:\/\//.test(u)) return;
      var a = el("a", "", "🔎 " + u.replace(/^https:\/\//, "").split("/")[0]);
      a.href = u; a.target = "_blank"; a.rel = "noopener noreferrer"; p.appendChild(a);
    });
    return p;
  }
  function twinsTable(j) {
    var wrap = el("div", "tablewrap");
    var tb = el("table");
    var hr = el("tr");
    ["", "Name", "Contract address (CA)", "Age", "Liquidity", "Notes"].forEach(function (h) { hr.appendChild(el("th", "", h)); });
    var thead = el("thead"); thead.appendChild(hr); tb.appendChild(thead);
    var body = el("tbody");
    function row(r, i) {
      var tr = el("tr", r.official ? "official" : (r.checked ? "checked" : ""));
      tr.appendChild(el("td", "pin", r.official ? "📌 ✅" : String(i)));
      tr.appendChild(el("td", "", (r.name || "?") + " ($" + String(r.symbol || "?").replace(/^\$/, "") + ")" + (r.official ? " · OFFICIAL" : "")));
      tr.appendChild(el("td", "ca", r.mint));
      tr.appendChild(el("td", "", r.age || "?"));
      tr.appendChild(el("td", "", r.liquidity || "n/a"));
      tr.appendChild(el("td", "", (r.flags || []).join(", ")));
      body.appendChild(tr);
    }
    if (j.official) row(j.official, 0);
    (j.others || []).forEach(function (r, i) { row(r, i + 1); });
    tb.appendChild(body); wrap.appendChild(tb);
    if (j.more) wrap.appendChild(el("p", "meta", "…and " + j.more + " more coins use this name."));
    return wrap;
  }
  function buyersTable(list) {
    var wrap = el("div", "tablewrap"); var tb = el("table");
    var hr = el("tr");
    ["Early wallet", "Took at launch", "Holds now", "Slot after launch"].forEach(function (h) { hr.appendChild(el("th", "", h)); });
    var thead = el("thead"); thead.appendChild(hr); tb.appendChild(thead);
    var body = el("tbody");
    list.forEach(function (b) {
      var tr = el("tr");
      tr.appendChild(el("td", "ca", shortCa(b.owner) + (b.is_creator ? " (creator)" : "")));
      tr.appendChild(el("td", "", b.got_pct == null ? "?" : Number(b.got_pct).toFixed(2) + "%"));
      tr.appendChild(el("td", "", b.now_pct == null ? "?" : Number(b.now_pct).toFixed(2) + "%"));
      tr.appendChild(el("td", "", "+" + b.slot_offset));
      body.appendChild(tr);
    });
    tb.appendChild(body); wrap.appendChild(tb); return wrap;
  }

  function render(j) {
    var box = $("result"); box.hidden = false; box.textContent = "";
    if (!j.ok) { box.appendChild(el("div", "err", "❌ " + (j.error || "Something went wrong."))); return; }
    var sub = (j.mint ? "CA: " + j.mint : (j.host ? "Website: " + j.host : "")) + (j.symbol && j.symbol !== "?" ? "  ·  $" + String(j.symbol).replace(/^\$/, "") : "");
    box.appendChild(summaryBox(j.icon, j.level, j.summary, sub));
    if (j.tool === "dev") {
      if (j.traps_summary) {
        box.appendChild(el("h3", "", "🧪 Hidden token traps (Token-2022)"));
        box.appendChild(summaryBox(j.traps_level === "ok" ? "✅" : (j.traps_level === "danger" ? "🚩" : "⚠️"), j.traps_level, j.traps_summary.replace(/^🧪 Token traps:\s*\S+\s*/, "")));
        box.appendChild(listBlock("Trap details", (j.traps_lines || []).slice(1)));
      }
      box.appendChild(listBlock("🔧 Technical details: who made this coin", j.details));
    } else if (j.tool === "twins") {
      box.appendChild(el("h3", "", j.ccat_query ? "📌 Official Costco Cat first, then the copycats" : "Coins using this name"));
      box.appendChild(twinsTable(j));
      box.appendChild(listBlock("🔧 Technical details", j.details));
    } else if (j.tool === "link") {
      box.appendChild(listBlock("🔧 Technical details: why", j.details));
    } else if (j.tool === "wallet") {
      if (j.safety_warning) box.appendChild(el("div", "warnbox", j.safety_warning));
      box.appendChild(listBlock("🔧 Technical details", j.details));
    } else if (j.tool === "bundle") {
      if (j.early_buyers && j.early_buyers.length) { box.appendChild(el("h3", "", "Early wallets")); box.appendChild(buyersTable(j.early_buyers)); }
      box.appendChild(listBlock("🔧 Technical details", j.details));
    }
    var lb = linksBlock(j.links); if (lb) box.appendChild(lb);
    var tg = el("p", "meta");
    tg.textContent = "💬 Same check in Telegram: " + (j.telegram_command || "") + " in 🔎 Contract Scans or a private chat with @CostcopussycatCCAT_bot";
    box.appendChild(tg);
    box.appendChild(el("p", "meta", "Checked " + (j.checked_at_pt || "") + (j.cached ? " (saved result from the last few minutes)" : "") + ". " + (j.disclaimer || "")));
  }

  var busy = false;
  function run(push) {
    var q = $("q").value.trim();
    writeState(current, q, push);
    if (!q) { var b = $("result"); b.hidden = false; b.textContent = ""; b.appendChild(el("div", "err", "✏️ Type something to check first.")); return; }
    if (busy) return;
    busy = true; $("goBtn").disabled = true;
    var box = $("result"); box.hidden = false; box.textContent = "⏳ Checking… this can take a few seconds.";
    var t = TOOLS[current];
    fetch(API + t.api + "?" + t.param + "=" + encodeURIComponent(q), { method: "GET", headers: { "Accept": "application/json" } })
      .then(function (r) { return r.json().catch(function () { return { ok: false, error: "Unexpected answer from the server (HTTP " + r.status + ")." }; }); })
      .then(render)
      .catch(function () { render({ ok: false, error: "Couldn't reach the Safety Lab server. Check your internet and try again." }); })
      .then(function () { busy = false; $("goBtn").disabled = false; });
  }

  function copyShare() {
    var url = shareUrl(current, $("q").value.trim());
    var msg = $("copyMsg");
    function done() { msg.textContent = "✅ Share link copied! Send it to a friend."; setTimeout(function () { msg.textContent = ""; }, 4000); }
    function fallback() {
      var ta = document.createElement("textarea"); ta.value = url; document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); done(); } catch (e) { msg.textContent = "Copy this link: " + url; }
      document.body.removeChild(ta);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(url).then(done, fallback); else fallback();
  }

  document.addEventListener("DOMContentLoaded", function () {
    Array.prototype.forEach.call(document.querySelectorAll(".tabs button"), function (b) {
      b.addEventListener("click", function () {
        var keep = b.dataset.tool === current ? $("q").value : "";
        setTool(b.dataset.tool, keep); writeState(b.dataset.tool, keep.trim(), true);
        $("result").hidden = true;
        if (keep.trim()) run(false);
      });
    });
    $("checkForm").addEventListener("submit", function (e) { e.preventDefault(); run(true); });
    $("copyBtn").addEventListener("click", copyShare);
    window.addEventListener("popstate", function () { var s = readState(); setTool(s.tool, s.q); if (s.q) run(false); });
    var s = readState();
    setTool(s.tool, s.q);
    writeState(s.tool, s.q, false);
    if (s.q) run(false);
  });
})();
