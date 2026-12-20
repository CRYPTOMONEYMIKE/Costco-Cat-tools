// Costco Cat Web Safety Hub — UI wiring. Renders with text nodes only (never innerHTML with user data).
"use strict";
(function () {
  if (typeof document === "undefined") return; // allows Node/VM testing of the core API
  const H = globalThis.CostcoCatSafetyHub;
  const $ = (id) => document.getElementById(id);
  const stopBox = $("secret-stop");
  const inputs = Array.from(document.querySelectorAll("textarea[data-guard], input[data-guard]"));

  function triggerStop(el) {
    // Clear immediately and wipe any undo history the browser may keep for this field.
    el.value = "";
    try { el.select && el.setSelectionRange && el.setSelectionRange(0, 0); } catch (e) {}
    stopBox.hidden = false;
    const panel = el.closest(".panel");
    if (panel) { const r = panel.querySelector(".result"); if (r) { r.hidden = true; while (r.firstChild) r.removeChild(r.firstChild); } }
  }
  function guard(el) {
    if (el.value && H.detectSecret(el.value, { allowTypedDataHashes: el.dataset.guard === "typed" })) { triggerStop(el); return true; }
    return false;
  }
  for (const el of inputs) {
    el.addEventListener("paste", (ev) => {
      const t = ev.clipboardData ? ev.clipboardData.getData("text") : "";
      if (t && H.detectSecret(t, { allowTypedDataHashes: el.dataset.guard === "typed" })) { ev.preventDefault(); triggerStop(el); }
    });
    el.addEventListener("input", () => { guard(el); });
    el.addEventListener("change", () => { guard(el); });
    el.addEventListener("drop", (ev) => {
      const t = ev.dataTransfer ? ev.dataTransfer.getData("text") : "";
      if (t && H.detectSecret(t, { allowTypedDataHashes: el.dataset.guard === "typed" })) { ev.preventDefault(); triggerStop(el); }
    });
  }
  $("secret-dismiss").addEventListener("click", () => { stopBox.hidden = true; });

  // Tabs
  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
  function activate(tab) {
    for (const t of tabs) {
      const on = t === tab;
      t.setAttribute("aria-selected", on ? "true" : "false");
      t.tabIndex = on ? 0 : -1;
      $(t.getAttribute("aria-controls")).hidden = !on;
    }
  }
  tabs.forEach((t, i) => {
    t.addEventListener("click", () => activate(t));
    t.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        const n = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
        activate(n); n.focus();
      }
    });
  });

  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  const LABELS = { STOP: "🛑 STOP", CAUTION: "⚠️ CAUTION", "LOOKS OFFICIAL": "✅ LOOKS OFFICIAL", SECRET_STOP: "🛑 STOP — SECRET", HELP: "ℹ️ HELP" };
  function renderAddr(container, title, segs) {
    container.appendChild(el("div", "addr-title", title));
    const line = el("div", "addr-line");
    for (const s of segs) line.appendChild(el("span", s.same ? "seg-same" : "seg-diff", s.text));
    container.appendChild(line);
  }
  function render(panelId, res) {
    const box = $(panelId).querySelector(".result");
    while (box.firstChild) box.removeChild(box.firstChild);
    if (res.verdict === "SECRET_STOP") { stopBox.hidden = false; box.hidden = true; return; }
    box.hidden = false;
    box.className = "result v-" + res.verdict.replace(/[^A-Z]/g, "");
    const head = el("div", "verdict", LABELS[res.verdict] || res.verdict);
    if (typeof res.score === "number" && res.verdict !== "HELP") head.appendChild(el("span", "score", "Risk " + res.score + "/100"));
    box.appendChild(head);
    box.appendChild(el("p", "plain", res.plain || ""));
    if (res.view) {
      const cmp = el("div", "addr-compare");
      renderAddr(cmp, res.mode === "address" ? "Official contract (saved in our list)" : "Address you trust", res.view.saved);
      renderAddr(cmp, res.mode === "address" ? "Contract you pasted" : "Address you are checking", res.view.candidate);
      cmp.appendChild(el("div", "legend", "Green = same characters. Red = different characters. Start match: " + res.view.prefix + ", end match: " + res.view.suffix + "."));
      box.appendChild(cmp);
    }
    if (res.flags && res.flags.length && res.verdict !== "HELP") {
      const ul = el("ul", "flags");
      for (const f of res.flags) ul.appendChild(el("li", null, f));
      box.appendChild(ul);
    }
    if (res.tech) {
      const d = el("details", "tech");
      d.appendChild(el("summary", null, "Show technical details"));
      d.appendChild(el("pre", null, res.tech));
      box.appendChild(d);
    }
  }
  function run(panelId, ids, fn) {
    const els = ids.map($);
    for (const e of els) if (guard(e)) return;
    stopBox.hidden = true;
    let res;
    try { res = fn(...els.map(e => e.value)); } catch (err) { res = { verdict: "CAUTION", score: 30, plain: "Something went wrong reading that input. Please try again.", flags: [], tech: "" }; }
    render(panelId, res);
  }
  const binds = [
    ["panel-link", "run-link", ["in-link"], (a) => H.checkLinkAndMeeting(a)],
    ["panel-airdrop", "run-airdrop", ["in-airdrop"], (a) => H.checkAirdropAndEip712(a)],
    ["panel-calldata", "run-calldata", ["in-calldata"], (a) => H.decodeCalldata(a)],
    ["panel-address", "run-address", ["in-addr-a", "in-addr-b"], (a, b) => H.compareAddresses(a, b)],
    ["panel-bridge", "run-bridge", ["in-bridge"], (a) => H.checkBridgeAndToken(a)]
  ];
  for (const [panel, btn, ids, fn] of binds) {
    $(btn).addEventListener("click", () => run(panel, ids, fn));
    for (const id of ids) $(id).addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey || e.target.tagName === "INPUT")) { e.preventDefault(); run(panel, ids, fn); } });
    const clr = $(panel).querySelector(".clear");
    if (clr) clr.addEventListener("click", () => { ids.forEach(i => { $(i).value = ""; }); const r = $(panel).querySelector(".result"); r.hidden = true; });
  }
  // Example buttons fill sample (safe) inputs
  document.querySelectorAll("[data-example]").forEach(b => b.addEventListener("click", () => {
    const [id, ...rest] = b.dataset.example.split("|");
    $(id).value = rest.join("|");
    if (b.dataset.example2) { const [id2, ...r2] = b.dataset.example2.split("|"); $(id2).value = r2.join("|"); }
  }));
})();
