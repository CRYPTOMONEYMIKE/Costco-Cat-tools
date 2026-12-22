#!/usr/bin/env node
// Headless-Chrome UI test for the Web Safety Hub (Chrome DevTools Protocol over Node's built-in WebSocket; no deps).
// Usage: node tests/browser_test.mjs [path/to/index.html]
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const htmlPath = path.resolve(process.argv[2] || path.join(here, "..", "index.html"));
const port = 9300 + Math.floor(Math.random() * 500);
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "hubchrome_"));
const chrome = spawn("google-chrome", ["--headless=new", "--no-sandbox", "--disable-gpu", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  "--no-first-run", "--disable-extensions", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
let pass = 0, fail = 0;
const check = (n, c, d) => { if (c) pass++; else { fail++; console.error("FAIL:", n, d ?? ""); } };

async function getWsUrl() {
  for (let i = 0; i < 50; i++) {
    try { const tabs = await (await fetch(`http://127.0.0.1:${port}/json`)).json(); const p = tabs.find(t => t.type === "page"); if (p) return p.webSocketDebuggerUrl; } catch (e) {}
    await sleep(200);
  }
  throw new Error("chrome did not start");
}
try {
  const ws = new WebSocket(await getWsUrl());
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let id = 0; const pending = new Map(); const events = [];
  ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); } else if (d.method) events.push(d); };
  const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  const evalJs = async (expr) => { const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true }); if (r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails)); return r.result.result.value; };
  await send("Network.enable"); await send("Runtime.enable"); await send("Log.enable"); await send("Page.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await send("Page.navigate", { url: "file://" + htmlPath });
  await sleep(1500);
  const requests = () => events.filter(e => e.method === "Network.requestWillBeSent").map(e => e.params.request.url);
  const consoleErrors = () => events.filter(e => (e.method === "Runtime.consoleAPICalled" && e.params.type === "error") || e.method === "Runtime.exceptionThrown" || (e.method === "Log.entryAdded" && e.params.entry.level === "error"));

  check("page loads with 5 tabs", (await evalJs(`document.querySelectorAll('[role=tab]').length`)) === 5);
  check("only link panel visible initially", (await evalJs(`[...document.querySelectorAll('[role=tabpanel]')].filter(p=>!p.hidden).length`)) === 1);
  check("mobile layout: no horizontal overflow", await evalJs(`document.documentElement.scrollWidth <= window.innerWidth + 1`), await evalJs(`document.documentElement.scrollWidth + "/" + window.innerWidth`));
  check("dark background applied", (await evalJs(`getComputedStyle(document.body).backgroundColor`)) === "rgb(13, 17, 23)");

  const setVal = (id, v) => evalJs(`(()=>{const e=document.getElementById(${JSON.stringify(id)});e.value=${JSON.stringify(v)};e.dispatchEvent(new Event('input',{bubbles:true}));})()`);
  const click = (id) => evalJs(`document.getElementById(${JSON.stringify(id)}).click()`);
  const resultText = (panel) => evalJs(`(()=>{const r=document.querySelector('#${panel} .result');return r.hidden?'':r.textContent})()`);
  const verdictClass = (panel) => evalJs(`document.querySelector('#${panel} .result').className`);

  await setVal("in-link", "zoom-us-meeting.xyz/join"); await click("run-link");
  check("UI link: fake zoom shows STOP", /v-STOP/.test(await verdictClass("panel-link")) && /STOP/.test(await resultText("panel-link")));
  check("UI link: plain English shown before technical details", await evalJs(`(()=>{const r=document.querySelector('#panel-link .result');const p=r.querySelector('.plain'),d=r.querySelector('details.tech');return !!p&&!!d&&(p.compareDocumentPosition(d)&Node.DOCUMENT_POSITION_FOLLOWING)>0&&!d.open})()`));
  await setVal("in-link", "https://zoom.us/j/123"); await click("run-link");
  check("UI link: official zoom LOOKS OFFICIAL", /LOOKSOFFICIAL/.test(await verdictClass("panel-link")));
  await setVal("in-link", "<img src=x onerror=window.__xss=1>"); await click("run-link");
  check("UI: HTML in input is rendered as text, not executed", (await evalJs(`window.__xss === undefined`)) && (await evalJs(`document.querySelectorAll('#panel-link .result img').length`)) === 0);

  await click("tab-airdrop");
  check("UI: switching tabs shows airdrop panel only", await evalJs(`!document.getElementById('panel-airdrop').hidden && document.getElementById('panel-link').hidden`));
  await setVal("in-airdrop", JSON.stringify({ primaryType: "Permit", domain: { name: "USDC", verifyingContract: "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48" }, message: { spender: "0xdead00000000000000000000000000000000beef", value: "115792089237316195423570985008687907853269984665640564039457584007913129639935" } }));
  await click("run-airdrop");
  check("UI airdrop: unlimited Permit JSON shows STOP", /v-STOP/.test(await verdictClass("panel-airdrop")));

  await click("tab-calldata");
  await setVal("in-calldata", "0x095ea7b3" + "0".repeat(24) + "dead".repeat(10) + "f".repeat(64)); await click("run-calldata");
  check("UI calldata: unlimited approve shows STOP", /v-STOP/.test(await verdictClass("panel-calldata")));

  await click("tab-address");
  await setVal("in-addr-a", "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"); await setVal("in-addr-b", "0xA0b869000000000000000000000000000006eB48"); await click("run-address");
  check("UI address: poisoned lookalike shows STOP", /v-STOP/.test(await verdictClass("panel-address")));
  check("UI address: side-by-side highlight rendered", (await evalJs(`document.querySelectorAll('#panel-address .addr-line').length`)) === 2 && (await evalJs(`document.querySelectorAll('#panel-address .seg-diff').length`)) >= 2);

  await click("tab-bridge");
  await setVal("in-bridge", "$CCAT"); await click("run-bridge");
  check("UI bridge: $CCAT ticker LOOKS OFFICIAL + official CA", /LOOKSOFFICIAL/.test(await verdictClass("panel-bridge")) && (await resultText("panel-bridge")).includes("EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"));
  await setVal("in-bridge", "0xa0b869" + "1".repeat(28) + "06eb48"); await click("run-bridge");
  check("UI bridge: spoofed USDC shows STOP", /v-STOP/.test(await verdictClass("panel-bridge")));

  // keyboard tab navigation
  await evalJs(`document.getElementById('tab-bridge').focus(); document.getElementById('tab-bridge').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}))`);
  check("UI: arrow-key tab navigation wraps to first tab", await evalJs(`!document.getElementById('panel-link').hidden`));

  // Secret guard on every input (6 inputs), via paste event and via typing/input event
  const secrets = { seed: "abandon ability able about above absent absorb abstract absurd abuse access accident", hex: "0x" + "4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318",
    sol: "[" + Array.from({ length: 64 }, (_, i) => i).join(",") + "]", wif: "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ" };
  const inputs = [["in-link", "tab-link", "run-link", "panel-link"], ["in-airdrop", "tab-airdrop", "run-airdrop", "panel-airdrop"], ["in-calldata", "tab-calldata", "run-calldata", "panel-calldata"],
    ["in-addr-a", "tab-address", "run-address", "panel-address"], ["in-addr-b", "tab-address", "run-address", "panel-address"], ["in-bridge", "tab-bridge", "run-bridge", "panel-bridge"]];
  for (const [inp, tab, btn, panel] of inputs) {
    for (const [sl, sec] of Object.entries(secrets)) {
      await click(tab);
      await evalJs(`document.getElementById('secret-stop').hidden = true`);
      // paste path
      const prevented = await evalJs(`(()=>{const e=document.getElementById('${inp}');e.value='';const dt=new DataTransfer();dt.setData('text',${JSON.stringify(sec)});const ev=new ClipboardEvent('paste',{clipboardData:dt,bubbles:true,cancelable:true});e.dispatchEvent(ev);return ev.defaultPrevented;})()`);
      const valAfter = await evalJs(`document.getElementById('${inp}').value`);
      const banner = await evalJs(`!document.getElementById('secret-stop').hidden`);
      const bodyLeak = await evalJs(`document.body.textContent.includes(${JSON.stringify(sec.slice(0, 24))}) || document.body.innerHTML.includes(${JSON.stringify(sec.slice(0, 24))})`);
      check(`UI secret guard (paste) ${inp} / ${sl}: paste blocked, box empty, STOP banner, no echo`, prevented === true && valAfter === "" && banner && !bodyLeak, JSON.stringify({ prevented, valAfter, banner, bodyLeak }));
      // typing/autofill path (input event)
      await evalJs(`document.getElementById('secret-stop').hidden = true`);
      await setVal(inp, sec);
      const v2 = await evalJs(`document.getElementById('${inp}').value`);
      const b2 = await evalJs(`!document.getElementById('secret-stop').hidden`);
      await click(btn);
      const leak2 = await evalJs(`document.body.innerHTML.includes(${JSON.stringify(sec.slice(0, 24))})`);
      check(`UI secret guard (input) ${inp} / ${sl}: cleared, STOP banner, no echo after run`, v2 === "" && b2 && !leak2, JSON.stringify({ v2, b2, leak2 }));
    }
  }
  check("UI secret banner text is a bold STOP warning", await evalJs(`/STOP/.test(document.querySelector('#secret-stop strong').textContent) && getComputedStyle(document.querySelector('#secret-stop strong')).fontWeight >= 600`));

  // ---------- v1.0.1 regression tests for Kepler #2 review of v1.0.0 (Findings 1-7) ----------
  await evalJs("document.getElementById('secret-stop').hidden = true");
  check("v1.0.3 UI: footer badge shows v1.0.3", await evalJs("/Web Safety Hub v1\\.0\\.3/.test(document.querySelector('footer').textContent)"));
  check("v1.0.3 UI: engine version 1.0.3", (await evalJs("CostcoCatSafetyHub.version")) === "1.0.3");
  const clickSel = (sel) => evalJs("document.querySelector(" + JSON.stringify(sel) + ").click()");
  // [HIGH 2] built-in disguised-IP example button
  await click("tab-link");
  await clickSel('#panel-link button[data-example="in-link|0x7f000001/meet"]');
  check("K2-H2 UI: disguised-IP example button fills 0x7f000001/meet", (await evalJs("document.getElementById('in-link').value")) === "0x7f000001/meet");
  await click("run-link");
  check("K2-H2 UI: disguised-IP example button -> STOP 95", /v-STOP/.test(await verdictClass("panel-link")) && /Risk 95\/100/.test(await resultText("panel-link")) && /Disguised IP/.test(await resultText("panel-link")), await resultText("panel-link"));
  await setVal("in-link", "2130706433"); await click("run-link");
  check("K2-H2 UI: bare decimal IP 2130706433 -> STOP", /v-STOP/.test(await verdictClass("panel-link")));
  // [MEDIUM 6] Solscan tx URL in Tab 1
  const b58b = (bytes) => { const AL = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"; let n = 0n; for (const b of bytes) n = n * 256n + BigInt(b); let o = ""; while (n > 0n) { o = AL[Number(n % 58n)] + o; n /= 58n; } for (const b of bytes) { if (b === 0) o = "1" + o; else break; } return o; };
  const sigB = b58b(Array.from({ length: 64 }, (_, i) => (i * 37 + 11) % 256));
  await setVal("in-link", "https://solscan.io/tx/" + sigB); await click("run-link");
  check("K2-M6 UI: Solscan /tx/ signature URL is not SECRET_STOP and shows a result", (await evalJs("document.getElementById('secret-stop').hidden")) && (await resultText("panel-link")).length > 0 && (await evalJs("document.getElementById('in-link').value")).includes(sigB));
  await setVal("in-link", sigB);
  check("K2-M6 UI: bare Solana 64-byte base58 secret still cleared + STOP banner", (await evalJs("document.getElementById('in-link').value")) === "" && !(await evalJs("document.getElementById('secret-stop').hidden")));
  await evalJs("document.getElementById('secret-stop').hidden = true");

  // [MEDIUM 5] Tab 2
  await click("tab-airdrop");
  const permitHexB = JSON.stringify({ types: { Permit: [] }, primaryType: "Permit", domain: { name: "USDC", chainId: 1, verifyingContract: "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48" },
    message: { owner: "0x" + "1".repeat(40), spender: "0xdead00000000000000000000000000000000beef", value: "0x" + "f".repeat(64), nonce: 0, deadline: 1800000000 } }, null, 2);
  await setVal("in-airdrop", permitHexB);
  check("K2-M5 UI: Permit JSON with hex MAX_UINT256 stays in box (not treated as secret)", (await evalJs("document.getElementById('in-airdrop').value")).length > 50 && (await evalJs("document.getElementById('secret-stop').hidden")));
  await click("run-airdrop");
  check("K2-M5 UI: Permit JSON with hex MAX_UINT256 -> STOP unlimited", /v-STOP/.test(await verdictClass("panel-airdrop")) && /UNLIMITED/.test(await resultText("panel-airdrop")), await resultText("panel-airdrop"));
  await setVal("in-airdrop", JSON.stringify(["0x" + "1".repeat(40), permitHexB])); await click("run-airdrop");
  check("K2-M5 UI: eth_signTypedData_v4 RPC array payload -> STOP", /v-STOP/.test(await verdictClass("panel-airdrop")) && /Permit/.test(await resultText("panel-airdrop")), await resultText("panel-airdrop"));
  await setVal("in-airdrop", JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_signTypedData_v4", params: ["0x" + "1".repeat(40), permitHexB] })); await click("run-airdrop");
  check("K2-M5 UI: eth_signTypedData_v4 RPC request object -> STOP", /v-STOP/.test(await verdictClass("panel-airdrop")), await resultText("panel-airdrop"));
  await setVal("in-airdrop", "0x" + "4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318");
  check("K2-M5 UI: real 64-hex private key on Tab 2 still cleared + STOP banner", (await evalJs("document.getElementById('in-airdrop').value")) === "" && !(await evalJs("document.getElementById('secret-stop').hidden")));
  await evalJs("document.getElementById('secret-stop').hidden = true");

  // [HIGH 3] + [MEDIUM 6] Tab 3
  await click("tab-calldata");
  const wb = (n) => BigInt(n).toString(16).padStart(64, "0");
  const appr = "095ea7b3" + "0".repeat(24) + "dead".repeat(10) + "f".repeat(64);
  const mcD = "0x5ae401dc" + wb(1900000000) + wb(64) + wb(1) + wb(32) + wb(68) + appr + "0".repeat(56);
  await setVal("in-calldata", mcD); await click("run-calldata");
  check("K2-H3 UI: SwapRouter02 multicall(uint256,bytes[]) hiding unlimited approve -> STOP", /v-STOP/.test(await verdictClass("panel-calldata")) && /inside bundle/.test(await resultText("panel-calldata")), await resultText("panel-calldata"));
  const mcH = "0x1f0464d1" + "ab".repeat(32) + wb(64) + wb(1) + wb(32) + wb(68) + appr + "0".repeat(56);
  await setVal("in-calldata", mcH); await click("run-calldata");
  check("K2-H3 UI: multicall(bytes32,bytes[]) 0x1f0464d1 hiding unlimited approve -> STOP", /v-STOP/.test(await verdictClass("panel-calldata")), await resultText("panel-calldata"));
  const esB = "Function: approve(address spender, uint256 amount)\n\nMethodID: 0x095ea7b3\n[0]:  " + "0".repeat(24) + "dead".repeat(10) + "\n[1]:  " + "f".repeat(64);
  await setVal("in-calldata", esB);
  check("K2-M6 UI: Etherscan decoded calldata stays in box (not treated as secret)", (await evalJs("document.getElementById('in-calldata').value")).length > 50 && (await evalJs("document.getElementById('secret-stop').hidden")));
  await click("run-calldata");
  check("K2-M6 UI: Etherscan decoded unlimited approve -> STOP", /v-STOP/.test(await verdictClass("panel-calldata")) && /UNLIMITED/.test(await resultText("panel-calldata")), await resultText("panel-calldata"));
  await setVal("in-calldata", "[0]:  4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318");
  check("K2-M6 UI: real key on an indexed line still cleared + STOP banner", (await evalJs("document.getElementById('in-calldata').value")) === "" && !(await evalJs("document.getElementById('secret-stop').hidden")));
  await evalJs("document.getElementById('secret-stop').hidden = true");

  // [HIGH 1] + [MEDIUM 4] Tab 5
  await click("tab-bridge");
  for (const [label, input, cls] of [["javascript://portalbridge.com/%0aalert(1)", "javascript://portalbridge.com/%0aalert(1)", "v-STOP"], ["data://portalbridge.com", "data://portalbridge.com", "v-STOP"],
    ["http://portalbridge.com", "http://portalbridge.com", "v-CAUTION"], ["https://portalbridge.com", "https://portalbridge.com", "LOOKSOFFICIAL"]]) {
    await setVal("in-bridge", input); await click("run-bridge");
    check("K2-H1 UI bridge: " + label + " -> " + cls, (await verdictClass("panel-bridge")).includes(cls), await verdictClass("panel-bridge"));
  }
  await setVal("in-bridge", "x".repeat(4100) + " 0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"); await click("run-bridge");
  check("K2-M4 UI bridge: oversized input with canonical USDC -> CAUTION (not LOOKS OFFICIAL)", /v-CAUTION/.test(await verdictClass("panel-bridge")) && !/LOOKSOFFICIAL/.test(await verdictClass("panel-bridge")), await verdictClass("panel-bridge"));
  await setVal("in-bridge", "0x7f000001/bridge"); await click("run-bridge");
  check("K2-H2 UI bridge: 0x7f000001/bridge -> STOP", /v-STOP/.test(await verdictClass("panel-bridge")));

  // storage not used
  check("no localStorage/sessionStorage/cookies written", await evalJs(`(()=>{try{return localStorage.length===0 && sessionStorage.length===0 && document.cookie===''}catch(e){return true}})()`));

  const reqs = requests();
  const external = reqs.filter(u => !u.startsWith("file://") && !u.startsWith("data:"));
  check("network: zero outbound requests (only the local file itself)", external.length === 0, reqs.join(", "));
  check("network: no fetch/XHR/websocket requests at all", events.filter(e => e.method === "Network.requestWillBeSent" && ["Fetch", "XHR", "WebSocket", "Ping"].includes(e.params.type)).length === 0);
  const cspViolations = events.filter(e => e.method === "Log.entryAdded" && /Content Security Policy/i.test(e.params.entry.text));
  check("no CSP violations", cspViolations.length === 0, cspViolations.map(e => e.params.entry.text).join(" | "));
  check("no console errors / uncaught exceptions", consoleErrors().length === 0, JSON.stringify(consoleErrors().slice(0, 3)));
  if (process.env.HUB_SCREENSHOT) { const s = await send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(process.env.HUB_SCREENSHOT, Buffer.from(s.result.data, "base64")); }
  ws.close();
} catch (e) { fail++; console.error("browser test error:", e.message); }
finally { chrome.kill("SIGKILL"); try { fs.rmSync(profile, { recursive: true, force: true }); } catch (e) {} }
console.log(`browser_test.mjs: ${pass}/${pass + fail} passed — FAILS: ${fail}`);
process.exit(fail ? 1 : 0);
