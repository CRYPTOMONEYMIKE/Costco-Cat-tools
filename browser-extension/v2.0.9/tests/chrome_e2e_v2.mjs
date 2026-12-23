// Real Headless Chrome + Playwright E2E integration test suite for Costco Cat Browser Extension v2.0.9.
// Uses Chrome CDP Extensions.loadUnpacked (--enable-unsafe-extension-debugging) + Playwright connectOverCDP.
import { chromium } from "/node_modules/playwright-core/index.mjs";
import { spawn } from "node:child_process";
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";

const EXT_DIR = path.resolve(process.argv[2] || ".");
const CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH";

const server = http.createServer((req, res) => {
  res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
  res.end([
    "<!doctype html><html><head><title>Mock dApp</title></head><body>",
    "<h1>Mock dApp Test Harness</h1><script>",
    "window.__walletCalls = 0;",
    "window.ethereum = { async request(args) { window.__walletCalls += 1; return 'WALLET_SIGNED:' + args.method; } };",
    "window.solana = {",
    "  async signTransaction(tx) { window.__walletCalls += 1; return 'SOL_SIGNED'; },",
    "  async signAllTransactions(txs) { window.__walletCalls += 1; return ['SOL_ALL_SIGNED']; },",
    "  async signMessage(msg) { window.__walletCalls += 1; return 'SOL_MSG_SIGNED'; }",
    "};",
    "</script></body></html>"
  ].join("\n"));
});

await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const port = server.address().port;
const debugPort = 9400 + Math.floor(Math.random() * 400);
const userDataDir = fs.mkdtempSync("/tmp/ccat_e2e_v2_");

const chromeProc = spawn("/usr/bin/google-chrome", [
  "--headless=new",
  "--no-sandbox",
  "--disable-gpu",
  "--enable-unsafe-extension-debugging",
  "--remote-debugging-port=" + debugPort,
  "--user-data-dir=" + userDataDir,
  "--no-first-run",
  "--no-default-browser-check",
  "about:blank",
], { stdio: "ignore" });

// Wait for CDP endpoint
let ver = null;
for (let i = 0; i < 40; i++) {
  try {
    const r = await fetch("http://127.0.0.1:" + debugPort + "/json/version");
    if (r.ok) { ver = await r.json(); break; }
  } catch {}
  await new Promise((r) => setTimeout(r, 200));
}
if (!ver) throw new Error("Chrome CDP did not start");

// Load unpacked extension via CDP Extensions.loadUnpacked
async function cdpLoadUnpacked(wsUrl, extPath) {
  const ws = new WebSocket(wsUrl);
  await new Promise((r, j) => { ws.addEventListener("open", r); ws.addEventListener("error", j); });
  const res = await new Promise((resolve) => {
    ws.addEventListener("message", (m) => {
      const d = JSON.parse(m.data);
      if (d.id === 1) resolve(d);
    });
    ws.send(JSON.stringify({ id: 1, method: "Extensions.loadUnpacked", params: { path: extPath } }));
  });
  ws.close();
  if (res.error) throw new Error("Extensions.loadUnpacked failed: " + JSON.stringify(res.error));
  return res.result.id;
}

const extId = await cdpLoadUnpacked(ver.webSocketDebuggerUrl, EXT_DIR);
await new Promise((r) => setTimeout(r, 800));

const browser = await chromium.connectOverCDP("http://127.0.0.1:" + debugPort);
const ctx = browser.contexts()[0];

let passed = 0;
let failed = 0;

async function runCase(name, fn) {
  try {
    await fn();
    passed += 1;
    console.log("✔ " + name);
  } catch (err) {
    failed += 1;
    console.error("✖ " + name + "\n  " + (err && err.stack || err));
  }
}

try {
  await runCase("Popup loads cleanly with v2.0.9 Firewall status, Ed25519 verified, manual checks & Paste Check", async () => {
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    await page.goto("chrome-extension://" + extId + "/popup/popup.html");
    await page.waitForTimeout(800);

    const threatTxt = await page.textContent("#threat-status");
    assert.match(threatTxt, /Ed25519 verified/i, "Expected Ed25519 verified in popup, got: " + threatTxt);

    await page.fill("#manual-input", "0-chain.com");
    await page.click("#manual-form button[type=submit]");
    await page.waitForTimeout(400);
    assert.match(await page.textContent("#manual-badge"), /SCAM/);

    await page.fill("#manual-input", "costcocat.com");
    await page.click("#manual-form button[type=submit]");
    await page.waitForTimeout(400);
    assert.equal(await page.textContent("#manual-badge"), "SAFE");

    await page.fill("#manual-input", "example.com");
    await page.click("#manual-form button[type=submit]");
    await page.waitForTimeout(400);
    assert.equal(await page.textContent("#manual-badge"), "NOT LISTED");

    await page.fill("#paste-input", "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about");
    await page.click("#paste-check");
    await page.waitForTimeout(400);
    assert.equal(await page.textContent("#paste-badge"), "STOP");
    assert.equal(await page.inputValue("#paste-input"), "", "Seed phrase should be cleared immediately");

    assert.equal(errors.length, 0, "Popup pageerrors: " + errors.join("; "));
    await page.close();
  });

  await runCase("Pre-Sign Firewall: safe requests pass through; dangerous EVM & Solana requests show overlay, block spoofing, reject with 4001", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(400);

    const chainRes = await page.evaluate(() => window.ethereum.request({ method: "eth_chainId" }));
    assert.equal(chainRes, "WALLET_SIGNED:eth_chainId");

    const revokeRes = await page.evaluate(() => window.ethereum.request({
      method: "eth_sendTransaction",
      params: [{ to: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", data: "0x095ea7b3" + "0".repeat(24) + "1234567890abcdef1234567890abcdef12345678" + "0".repeat(64) }],
    }));
    assert.equal(revokeRes, "WALLET_SIGNED:eth_sendTransaction");

    const callsBefore = await page.evaluate(() => window.__walletCalls);
    const ethSignPromise = page.evaluate(() =>
      window.ethereum.request({ method: "eth_sign", params: ["0xabc", "0x" + "11".repeat(32)] })
        .then(() => ({ blocked: false }))
        .catch((e) => ({ blocked: true, code: e.code, msg: e.message }))
    );

    await page.waitForSelector('[data-ccat-firewall="1"]', { timeout: 5000 });

    // Anti-spoof test: malicious page script cannot dismiss overlay via window.postMessage
    await page.evaluate(() => { window.postMessage({ type: "CCAT_PRESIGN_DECISION", decision: "allow" }, "*"); });
    await page.waitForTimeout(200);
    assert.ok(await page.$('[data-ccat-firewall="1"]'), "Spoofed postMessage must NOT dismiss overlay");

    await page.keyboard.press("Escape");
    const ethSignOutcome = await ethSignPromise;
    assert.equal(ethSignOutcome.blocked, true);
    assert.equal(ethSignOutcome.code, 4001);
    assert.equal(await page.evaluate(() => window.__walletCalls), callsBefore);

    // ERC-20 approve(MAX_UINT256)
    const approvePromise = page.evaluate(() =>
      window.ethereum.request({
        method: "eth_sendTransaction",
        params: [{ to: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", data: "0x095ea7b3" + "0".repeat(24) + "1234567890abcdef1234567890abcdef12345678" + "f".repeat(64) }],
      }).then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    );
    await page.waitForSelector('[data-ccat-firewall="1"]', { timeout: 5000 });
    await page.keyboard.press("Escape");
    assert.equal((await approvePromise).blocked, true);

    // Solana SetAuthority(AccountOwner)
    const solPromise = page.evaluate(() =>
      window.solana.signTransaction({
        instructions: [{ programId: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", data: new Uint8Array([6, 2, 1]) }],
      }).then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    );
    await page.waitForSelector('[data-ccat-firewall="1"]', { timeout: 5000 });
    await page.keyboard.press("Escape");
    const solOutcome = await solPromise;
    assert.equal(solOutcome.blocked, true);
    assert.equal(solOutcome.code, 4001);

    await page.close();
  });

  await runCase("Hijacked Front-End Guard shows warning banner when unexpected script is injected on jup.ag", async () => {
    const page = await ctx.newPage();
    await page.route("https://jup.ag/**", (route) => {
      route.fulfill({
        status: 200,
        contentType: "text/html",
        body: "<!doctype html><html><head><script src=\"https://evil-drainer-cdn.xyz/inject.js\"></script></head><body><h1>Mock Jupiter</h1></body></html>",
      });
    });
    await page.route("https://evil-drainer-cdn.xyz/**", (route) => {
      route.fulfill({ status: 200, contentType: "application/javascript", body: "console.log(1);" });
    });
    await page.goto("https://jup.ag/", { waitUntil: "domcontentloaded" });
    await page.waitForSelector('[data-ccat-hijack-banner="1"]', { timeout: 6000 });
    await page.close();
  });

  await runCase("Inline Safety Badge renders automatically on Pump.fun and DexScreener token pages", async () => {
    const page = await ctx.newPage();
    await page.route("https://pump.fun/**", (route) => {
      route.fulfill({ status: 200, contentType: "text/html", body: "<!doctype html><html><body><h1>Pump.fun $CCAT</h1></body></html>" });
    });
    await page.route("https://dexscreener.com/**", (route) => {
      route.fulfill({ status: 200, contentType: "text/html", body: "<!doctype html><html><body><h1>DexScreener $CCAT</h1></body></html>" });
    });
    await page.goto("https://pump.fun/coin/" + CCAT_MINT, { waitUntil: "domcontentloaded" });
    await page.waitForSelector('[data-ccat-token-badge="1"]', { timeout: 6000 });

    await page.goto("https://dexscreener.com/solana/" + CCAT_MINT, { waitUntil: "domcontentloaded" });
    await page.waitForSelector('[data-ccat-token-badge="1"]', { timeout: 6000 });
    await page.close();
  });

} finally {
  await browser.close().catch(() => {});
  chromeProc.kill("SIGKILL");
  server.close();
  try { fs.rmSync(userDataDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }); } catch {}
}

console.log("\nCHROME E2E SUMMARY: " + passed + "/" + (passed + failed) + " passed");
if (failed > 0) process.exit(1);
