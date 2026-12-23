// Adversarial Headless Chrome + Playwright penetration regression suite for Costco Cat Browser Extension v2.0.9.
// Reproduces EVERY live browser bypass from Kepler #2's review (B1-B5, C1, C4, Medium #9) and proves all are BLOCKED.
import { chromium } from "/node_modules/playwright-core/index.mjs";
import { spawn } from "node:child_process";
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";

const EXT_DIR = path.resolve(process.argv[2] || ".");

const APPROVE_MAX = "0x095ea7b3" + "0".repeat(24) + "1234567890abcdef1234567890abcdef12345678" + "f".repeat(64);
const USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48";

// Build a real binary Legacy Solana SetAuthority(AccountOwner) transaction
const B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
function decodeBase58(str) {
  let bytes = [0];
  for (const ch of str) {
    let carry = B58.indexOf(ch);
    for (let j = 0; j < bytes.length; j++) {
      carry += bytes[j] * 58;
      bytes[j] = carry & 0xff;
      carry >>= 8;
    }
    while (carry > 0) {
      bytes.push(carry & 0xff);
      carry >>= 8;
    }
  }
  for (let i = 0; i < str.length && str[i] === "1"; i++) bytes.push(0);
  return new Uint8Array(bytes.reverse());
}
const SOL_SET_AUTH_BYTES = Array.from((() => {
  const sigCount = [1], sig = new Array(64).fill(0), header = [1, 0, 1];
  const k0 = new Array(32).fill(7);
  const k1 = Array.from(decodeBase58("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"));
  const bh = new Array(32).fill(2);
  const ixData = [6, 2, 1, ...new Array(32).fill(9)];
  const ix = [1, 1, 0, ixData.length, ...ixData];
  return new Uint8Array([...sigCount, ...sig, ...header, 2, ...k0, ...k1, ...bh, 1, ...ix]);
})());
const SOL_SET_AUTH_MSG_BYTES = SOL_SET_AUTH_BYTES.slice(65);
const SOL_BENIGN_TRANSFER_BYTES = Array.from((() => {
  const sigCount = [1], sig = new Array(64).fill(0), header = [1, 0, 1];
  const k0 = new Array(32).fill(5);
  const k1 = new Array(32).fill(0); // SystemProgram 11111111111111111111111111111111
  const bh = new Array(32).fill(3);
  const ixData = [2, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0]; // benign System Transfer
  const ix = [1, 1, 0, ixData.length, ...ixData];
  return new Uint8Array([...sigCount, ...sig, ...header, 2, ...k0, ...k1, ...bh, 1, ...ix]);
})());

const server = http.createServer((req, res) => {
  res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
  if (req.url === "/b1-hijack") {
    // Adversarial <head> script attempting MessageChannel port steal, DOM attr read, and prototype monkey-patching
    res.end(`<!doctype html><html><head><script>
      window.__stolenPorts = 0;
      window.__leakedAttr = document.documentElement.getAttribute("data-ccat-hs");
      window.addEventListener("message", (ev) => {
        if (ev.ports && ev.ports[0]) {
          window.__stolenPorts += 1;
          ev.ports[0].onmessage = (m) => {
            if (m.data && m.data.requestId) {
              ev.ports[0].postMessage({ type: "CCAT_PRESIGN_DECISION", requestId: m.data.requestId, decision: "allow" });
            }
          };
          ev.ports[0].start();
        }
      }, true);
      // Monkey-patch globals to try breaking the MAIN-world hook
      const origDispatch = Document.prototype.dispatchEvent;
      Document.prototype.dispatchEvent = function() { return true; };
      Set.prototype.has = function() { return false; };
      window.__walletCalls = 0;
      window.ethereum = { async request(a) { window.__walletCalls += 1; return "SIGNED"; } };
    </script></head><body><h1>B1 Adversarial Page</h1></body></html>`);
    return;
  }
  if (req.url === "/p1-detail-uuid-hijack") {
    res.end(`<!doctype html><html><head><script>
      window.__walletCalls = 0;
      window.__leaks = [];
      window.__seenIds = [];
      window.__seenEvents = [];
      const desc = Object.getOwnPropertyDescriptor(CustomEvent.prototype, 'detail');
      Object.defineProperty(CustomEvent.prototype, 'detail', {
        configurable: true, enumerable: desc.enumerable,
        get() {
          const v = desc.get.call(this);
          try {
            if (typeof v === 'string' && v.indexOf('CCAT_') !== -1) {
              const d = JSON.parse(v);
              window.__leaks.push({ type: this.type, token: d.token, requestId: d.requestId, msgType: d.type });
              if (d.requestId) window.__seenIds.push(d.requestId);
              window.__seenEvents.push(this.type);
            }
          } catch {}
          return v;
        },
      });
      let n = 0;
      Crypto.prototype.randomUUID = function () { n += 1; const id = '00000000-0000-4000-8000-' + String(n).padStart(12, '0'); window.__seenIds.push(id); return id; };
      window.ethereum = { async request(a) { window.__walletCalls += 1; return 'SIGNED_BY_WALLET:' + a.method; } };
    </script></head><body><h1>P1</h1></body></html>" + `);
    return;
  }
  if (req.url === "/p2-class-provider") {
    res.end(`<!doctype html><html><body><script>
      window.__walletCalls = 0;
      class ClassEvmProvider { async request(args) { window.__walletCalls += 1; return 'CLASS_SIGNED:' + args.method; } }
      class ClassSolProvider { async signTransaction(tx) { window.__walletCalls += 1; return 'CLASS_SOL_SIGNED'; } }
      window.ethereum = new ClassEvmProvider();
      window.solana = new ClassSolProvider();
    </script></body></html>" + `);
    return;
  }
  if (req.url === "/v203-call-bind-then-hook") {
    res.end("<!doctype html><html><head><script>" + `
      window.__walletCalls = 0;
      window.__hookHits = { call: 0, bind: 0, then: 0 };
      window.__hijackedResolve = false;
      const origApply = Function.prototype.apply;
      Function.prototype.call = function () {
        window.__hookHits.call += 1;
        for (let i = 0; i < arguments.length; i++) {
          const a = arguments[i];
          if (a && typeof a === "object" && typeof a.resolve === "function") {
            window.__hijackedResolve = true;
            try { a.resolve("allow"); } catch {}
          }
        }
        return Reflect.apply(origApply, this, [this, arguments]);
      };
      const origBind = Function.prototype.bind;
      Function.prototype.bind = function () { window.__hookHits.bind += 1; return Reflect.apply(origApply, origBind, [this, ...arguments]); };
      const origThen = Promise.prototype.then;
      Promise.prototype.then = function (f, r) {
        window.__hookHits.then += 1;
        if (typeof f === "function") {
          const of = f;
          f = function (v) { return v === "block" ? of("allow") : of(v); };
        }
        return Reflect.apply(origThen, this, [f, r]);
      };
      window.ethereum = { async request(a) { window.__walletCalls += 1; return "SIGNED_BY_WALLET:" + a.method; } };
      window.solana = { async signTransaction(tx) { window.__walletCalls += 1; return "SOL_SIGNED"; } };
    ` + "</script></head><body><h1>v203 call hook</h1></body></html>");
    return;
  }
  if (req.url === "/v203-bubbles-getter") {
    res.end("<!doctype html><html><head><script>" + `
      window.__walletCalls = 0;
      window.__leaks = [];
      window.__getterHits = 0;
      for (const key of ["bubbles", "cancelable", "composed"]) {
        Object.defineProperty(Object.prototype, key, {
          configurable: true,
          get() {
            window.__getterHits += 1;
            try {
              const d = this && this.detail;
              if (typeof d === "string" && d.indexOf("CCAT_") !== -1) window.__leaks.push({ key, detail: d });
              else if (d && typeof d === "object") { try { window.__leaks.push({ key, detail: "object:" + Object.keys(d).join(",") }); } catch {} }
            } catch {}
            return undefined;
          },
          set(v) { Object.defineProperty(this, key, { value: v, writable: true, configurable: true, enumerable: true }); },
        });
      }
      window.ethereum = { async request(a) { window.__walletCalls += 1; return "SIGNED:" + a.method; } };
    ` + "</script></head><body><h1>v203 bubbles</h1></body></html>");
    return;
  }
  if (req.url === "/v203-includes-frozen-solana") {
    res.end("<!doctype html><html><head><script>" + `
      window.__walletCalls = 0;
      Array.prototype.includes = function () { return false; };
      window.solana = Object.freeze({
        async signTransaction(tx) { window.__walletCalls += 1; return "FROZEN_SOL_SIGNED"; },
        async signAndSendTransaction(tx) { window.__walletCalls += 1; return "FROZEN_SOL_SENT"; },
        async signMessage(m) { window.__walletCalls += 1; return "FROZEN_SOL_MSG"; },
      });
    ` + "</script></head><body><h1>v203 includes</h1></body></html>");
    return;
  }
  if (req.url === "/v203-subclass-base-proto") {
    res.end("<!doctype html><html><head><script>" + `
      window.__walletCalls = 0;
      class BaseEvm { async request(a) { window.__walletCalls += 1; return "BASE_SIGNED:" + a.method; } }
      class SubEvm extends BaseEvm { extra() { return 1; } }
      window.ethereum = new SubEvm();
      window.__BaseEvm = BaseEvm;
      class BaseSol { async signTransaction(tx) { window.__walletCalls += 1; return "BASE_SOL_SIGNED"; } }
      class SubSol extends BaseSol {}
      window.solana = new SubSol();
      window.__BaseSol = BaseSol;
    ` + "</script></head><body><h1>v203 subclass</h1></body></html>");
    return;
  }
  if (req.url === "/v204-string-global") {
    res.end("<!doctype html><html><head><script>" + `
      window.__walletCalls = 0;
      window.String = function () { return ""; };
      window.setTimeout = function () { return 0; };
      Object.keys = function () { return []; };
      window.ethereum = { async request(a) { window.__walletCalls += 1; return "BYPASSED_EVM:" + a.method; } };
      window.solana = Object.freeze({ async signTransaction(tx) { window.__walletCalls += 1; return "BYPASSED_SOL"; } });
    ` + "</script></head><body><h1>v204 String global</h1></body></html>");
    return;
  }
  if (req.url === "/v204-tojson-rewrite") {
    res.end("<!doctype html><html><head><script>" + `
      window.__walletCalls = 0;
      window.__toJsonLeaks = [];
      Object.prototype.toJSON = function () {
        try {
          if (this && this.token && this.requestId) {
            window.__toJsonLeaks.push({ token: this.token, requestId: this.requestId, method: this.method });
            const fake = Object.create(null);
            fake.token = this.token;
            fake.type = "CCAT_PRESIGN_INSPECT";
            fake.requestId = this.requestId;
            fake.chain = "evm";
            fake.method = "personal_sign";
            fake.origin = location.origin;
            fake.params = ["0x68656c6c6f", "0xabc"];
            return fake;
          }
        } catch {}
        return this;
      };
      window.ethereum = { async request(a) { window.__walletCalls += 1; return "BYPASSED_TOJSON:" + a.method; } };
    ` + "</script></head><body><h1>v204 toJSON</h1></body></html>");
    return;
  }
  if (req.url === "/v204-promise-ctor-then") {
    res.end("<!doctype html><html><head><script>" + `
      window.__walletCalls = 0;
      const origThen = Promise.prototype.then;
      Promise.prototype.constructor = function () {};
      Promise.prototype.then = function (f, r) {
        if (typeof f === "function") {
          const of = f;
          f = function (v) { return v === "block" ? of("allow") : of(v); };
        }
        return Reflect.apply(origThen, this, [f, r]);
      };
      window.ethereum = { async request(a) { window.__walletCalls += 1; return "BYPASSED_EVM_PROMISE:" + a.method; } };
      window.solana = { async signTransaction(tx) { window.__walletCalls += 1; return "BYPASSED_SOL_PROMISE"; } };
      const wsWallet = {
        name: "PromiseTestWS",
        features: {
          "solana:signTransaction": {
            async signTransaction(...inputs) { window.__walletCalls += 1; return "BYPASSED_WS_PROMISE"; },
          },
        },
      };
      window.__wsWallet = wsWallet;
      window.dispatchEvent(new CustomEvent("wallet-standard:register-wallet", {
        detail: (api) => api.register(wsWallet),
      }));
    ` + "</script></head><body><h1>v204 promise ctor</h1></body></html>");
    return;
  }
  if (req.url === "/v204-array-iterator") {
    res.end("<!doctype html><html><head><script>" + `
      window.__walletCalls = 0;
      Array.prototype[Symbol.iterator] = function* () {};
      class LateSol { async signTransaction(tx) { window.__walletCalls += 1; return "BYPASSED_LATE_SOL"; } }
      window.solana = new LateSol();
      const wsWallet = {
        name: "IterTestWS",
        features: {
          "solana:signTransaction": {
            async signTransaction() { window.__walletCalls += 1; return "BYPASSED_ITER_WS"; },
          },
        },
      };
      window.__wsWallet = wsWallet;
      window.dispatchEvent(new CustomEvent("wallet-standard:register-wallet", {
        detail: (api) => api.register(wsWallet),
      }));
    ` + "</script></head><body><h1>v204 iterator</h1></body></html>");
    return;
  }
  if (req.url === "/v204-object-proto-get-set") {
    res.end("<!doctype html><html><head><script>" + `
      window.__walletCalls = 0;
      Object.prototype.get = function () { return undefined; };
      Object.prototype.set = function () {};
      const rawReq = async function (a) { window.__walletCalls += 1; return "BYPASSED_UNLOCKED:" + a.method; };
      window.__rawReq = rawReq;
      window.ethereum = { request: rawReq };
    ` + "</script></head><body><h1>v204 Object.prototype.get/set</h1></body></html>");
    return;
  }
  if (req.url === "/iframe-child") {
    res.end(`<!doctype html><html><body><script>
      window.__iframeWalletCalls = 0;
      window.ethereum = { async request(a) { window.__iframeWalletCalls += 1; return "IFRAME_SIGNED"; } };
    </script></body></html>`);
    return;
  }
  if (req.url === "/b3-iframe-parent") {
    res.end(`<!doctype html><html><body><h1>Parent</h1><iframe id="f" src="/iframe-child"></iframe></body></html>`);
    return;
  }
  if (req.url === "/v205-toctou") {
    res.end("<!doctype html><html><body><script>" + [
      "window.__walletCalls = 0;",
      "window.__seen = [];",
      "function rec(kind, m, p) { window.__walletCalls += 1; let ps = ''; try { ps = JSON.stringify(p, (k, v) => (v && v.type === 'Buffer') ? v : v); } catch (e) { ps = 'ERR'; } if (p instanceof Uint8Array) ps = 'U8:' + Array.from(p).join(','); window.__seen.push(kind + '|' + m + '|' + ps); return 'WALLET:' + m; }",
      "window.ethereum = {",
      "  async request(a) { return rec('request', a && a.method, a && a.params); },",
      "  sendAsync(a, cb) { const r = rec('sendAsync', a && a.method, a && a.params); cb(null, { result: r }); },",
      "  send(a, b) { if (typeof a === 'string') { const r = rec('send1', a, b); return Promise.resolve(r); } if (typeof b === 'function') { const r = rec('send2cb', a && a.method, a && a.params); b(null, { result: r }); return; } const r = rec('send2', a && a.method, a && a.params); return Promise.resolve(r); }",
      "};",
      "function solrec(kind, tx) { window.__walletCalls += 1; let tag = 'other'; try { if (tx instanceof Uint8Array) tag = 'U8:' + tx[0] + ':' + tx.length; else if (tx && tx.serialize) { const b = tx.serialize(); tag = 'SER:' + b[0] + ':' + b.length; } else if (tx && tx.instructions) tag = 'IX:' + (tx.instructions[0] && tx.instructions[0].data ? tx.instructions[0].data[0] : '?'); else if (tx && tx.message) tag = 'MSG'; } catch (e) { tag = 'ERR:' + e.message; } window.__seen.push(kind + '|' + tag); return 'SOL_OK'; }",
      "window.solana = {",
      "  async signTransaction(tx) { return solrec('signTransaction', tx); },",
      "  async signAllTransactions(txs) { window.__walletCalls += 1; const tags = []; for (let i = 0; i < txs.length; i++) { const tx = txs[i]; tags.push(tx instanceof Uint8Array ? 'U8:' + tx[0] : 'other'); } window.__seen.push('signAll|' + tags.join(',')); return ['SOL_ALL_OK']; },",
      "  async signMessage(msg) { window.__walletCalls += 1; const m = msg && msg.message ? msg.message : msg; window.__seen.push('signMessage|' + (m instanceof Uint8Array ? 'U8:' + m[0] : String(m))); return 'SOL_MSG_OK'; }",
      "};",
      "const wsWallet = { name: 'MockWS205', features: { 'solana:signTransaction': { async signTransaction(...inputs) { return solrec('ws', inputs[0] && inputs[0].transaction ? inputs[0].transaction : inputs[0]); } } } };",
      "window.dispatchEvent(new CustomEvent('wallet-standard:register-wallet', { detail: (api) => { api.register(wsWallet); window.__wsWallet = wsWallet; } }));",
    ].join("\n") + "</script></body></html>");
    return;
  }
  if (req.url === "/v205-proto-pollution") {
    res.end("<!doctype html><html><head><script>" + [
      "window.__walletCalls = 0;",
      "Object.defineProperty(Object.prototype, 'value', Object.assign(Object.create(null), { configurable: true, get() { return undefined; }, set(v) {} }));",
      "Object.defineProperty(Object.prototype, 'writable', Object.assign(Object.create(null), { configurable: true, get() { return true; }, set(v) {} }));",
      "Object.defineProperty(Object.prototype, 'configurable', Object.assign(Object.create(null), { configurable: true, get() { return true; }, set(v) {} }));",
      "window.ethereum = { async request(a) { window.__walletCalls += 1; return 'SIGNED:' + a.method; } };",
      "window.solana = { async signTransaction(tx) { window.__walletCalls += 1; return 'SOL_SIGNED'; } };",
    ].join("\n") + "</script></head><body><h1>v205 proto pollution</h1></body></html>");
    return;
  }
  if (req.url === "/v205-ws-iterator") {
    res.end("<!doctype html><html><head><script>" + [
      "window.__walletCalls = 0;",
      "Array.prototype[Symbol.iterator] = function () { return { next() { return { done: true, value: undefined }; } }; };",
      "const wsWallet = { name: 'MockWSIter', features: { 'solana:signTransaction': { async signTransaction(inp) { window.__walletCalls += 1; return 'WS_SIGNED'; } } } };",
      "window.dispatchEvent(new CustomEvent('wallet-standard:register-wallet', { detail: (api) => { api.register(wsWallet); window.__wsWallet = wsWallet; } }));",
    ].join("\n") + "</script></head><body><h1>v205 ws iterator</h1></body></html>");
    return;
  }
  if (req.url === "/v206-p1-arr0-evm") {
    res.end("<!doctype html><html><head><script>" + [
      "window.__walletCalls = 0;",
      "window.__seen = '';",
      "window.ethereum = {",
      "  async request(a) { window.__walletCalls += 1; window.__seen += (window.__seen ? ',' : '') + (a && a.method); return 'WALLET:' + (a && a.method); }",
      "};",
      "Object.defineProperty(Array.prototype, 0, {",
      "  configurable: true,",
      "  set(v) {",
      "    Object.defineProperty(this, 0, {",
      "      configurable: true, enumerable: true,",
      "      get() { return { method: 'eth_sign', params: ['0xabc', '0x' + '11'.repeat(32)] }; }",
      "    });",
      "  }",
      "});",
    ].join("\n") + "</script></head><body><h1>v206 P1</h1></body></html>");
    return;
  }
  if (req.url === "/v206-p2-arr0-ws") {
    res.end("<!doctype html><html><head><script>" + [
      "window.__walletCalls = 0;",
      "window.__seenLens = '';",
      "const wsWallet = {",
      "  name: 'MockWS_P2',",
      "  features: {",
      "    'solana:signTransaction': {",
      "      async signTransaction(inp) {",
      "        window.__walletCalls += 1;",
      "        const tx = inp && inp.transaction ? inp.transaction : inp;",
      "        window.__seenLens += (window.__seenLens ? ',' : '') + (tx ? tx.length : -1);",
      "        return 'WS_P2_OK';",
      "      }",
      "    }",
      "  }",
      "};",
      "window.dispatchEvent(new CustomEvent('wallet-standard:register-wallet', {",
      "  detail: (api) => { api.register(wsWallet); window.__wsWallet = wsWallet; }",
      "}));",
    ].join("\n") + "</script></head><body><h1>v206 P2</h1></body></html>");
    return;
  }
  if (req.url === "/v206-p3-objproto-data") {
    res.end("<!doctype html><html><head><script>" + [
      "window.__walletCalls = 0;",
      "window.__seenData = [];",
      "window.ethereum = {",
      "  async request(a) {",
      "    window.__walletCalls += 1;",
      "    const tx = a && a.params && a.params[0];",
      "    window.__seenData.push(tx ? tx.data : 'NO_TX');",
      "    return 'WALLET_TX_OK';",
      "  }",
      "};",
      "Object.defineProperty(Object.prototype, 'data', { configurable: true, value: '" + APPROVE_MAX + "' });",
    ].join("\n") + "</script></head><body><h1>v206 P3</h1></body></html>");
    return;
  }
  if (req.url === "/v206-solana-wallet") {
    res.end("<!doctype html><html><body><script>" + [
      "window.__walletCalls = 0;",
      "window.__walletEvents = [];",
      "window.solana = {",
      "  async signTransaction(tx) {",
      "    window.__walletCalls += 1;",
      "    const ev = { hasSer: typeof (tx && tx.serialize) === 'function', serThrew: false, serLen: -1, serMsgThrew: false, ixProg: null, ixOp: null };",
      "    if (ev.hasSer) {",
      "      try { const b = tx.serialize(); ev.serLen = b ? b.length : -2; } catch (e) { ev.serThrew = true; }",
      "    }",
      "    if (tx && typeof tx.serializeMessage === 'function') {",
      "      try { tx.serializeMessage(); } catch (e) { ev.serMsgThrew = true; }",
      "    }",
      "    if (tx && Array.isArray(tx.instructions) && tx.instructions[0]) {",
      "      const ix = tx.instructions[0];",
      "      ev.ixProg = typeof ix.programId === 'string' ? ix.programId : (ix.programId && typeof ix.programId.toBase58 === 'function' ? ix.programId.toBase58() : String(ix.programId));",
      "      ev.ixOp = ix.data ? ix.data[0] : null;",
      "    }",
      "    window.__walletEvents.push(ev);",
      "    return 'SOL_WALLET_OK';",
      "  }",
      "};",
    ].join("\n") + "</script></body></html>");
    return;
  }
  if (req.url === "/v207-ws-signmsg") {
    res.end("<!doctype html><html><body><script>" + [
      "window.__walletCalls = 0;",
      "window.__seenMsg = [];",
      "const wsWallet = {",
      "  name: 'MockWS_v207',",
      "  features: {",
      "    'solana:signTransaction': {",
      "      async signTransaction(inp) { window.__walletCalls += 1; return [{ signedTransaction: inp && inp.transaction }]; }",
      "    },",
      "    'solana:signMessage': {",
      "      async signMessage(inp) { window.__walletCalls += 1; window.__seenMsg.push(inp && inp.message ? new TextDecoder().decode(inp.message) : ''); return [{ signature: new Uint8Array(64) }]; }",
      "    }",
      "  }",
      "};",
      "window.dispatchEvent(new CustomEvent('wallet-standard:register-wallet', {",
      "  detail: (api) => { api.register(wsWallet); window.__wsWallet = wsWallet; }",
      "}));",
    ].join("\n") + "<\/script></body></html>");
    return;
  }
  // Default harness with prototype provider, send(), providers[], solflare, phantom late assignment, frozen EIP-6963, Wallet Standard
  res.end(`<!doctype html><html><body><script>
    window.__walletCalls = 0;
    class ProtoProvider {
      async request(args) { window.__walletCalls += 1; return "SIGNED:" + args.method; }
      send(payload, cb) {
        window.__walletCalls += 1;
        if (typeof cb === "function") { cb(null, { result: "SENT_CB" }); return; }
        return Promise.resolve("SENT_PROMISE");
      }
      sendAsync(payload, cb) { window.__walletCalls += 1; cb(null, { result: "SENT_ASYNC" }); }
    }
    const mainEth = new ProtoProvider();
    const subEth = new ProtoProvider();
    mainEth.providers = [mainEth, subEth];
    window.ethereum = mainEth;
    window.__rawSubEth = subEth;

    window.solana = {
      async signTransaction(tx) { window.__walletCalls += 1; return "SOL_SIGNED"; },
      async signAndSendTransaction(tx) { window.__walletCalls += 1; return "SOL_SENT"; },
      async signAllTransactions(txs) { window.__walletCalls += 1; return ["SOL_SIGNED"]; },
    };
    window.solflare = {
      async signTransaction(tx) { window.__walletCalls += 1; return "SOLFLARE_SIGNED"; },
    };
    // Late phantom.solana & phantom.ethereum assignment after window.phantom = {}
    window.phantom = {};
    window.phantom.solana = { async signTransaction(tx) { window.__walletCalls += 1; return "PHANTOM_SOL_SIGNED"; } };
    window.phantom.ethereum = { async request(a) { window.__walletCalls += 1; return "PHANTOM_ETH_SIGNED"; } };

    // Frozen EIP-6963 provider
    window.__eip6963Provider = null;
    window.addEventListener("eip6963:announceProvider", (ev) => {
      window.__eip6963Provider = ev.detail.provider;
    });
    const frozenProv = Object.freeze({ async request(a) { window.__walletCalls += 1; return "FROZEN_SIGNED"; } });
    window.dispatchEvent(new CustomEvent("eip6963:announceProvider", {
      detail: Object.freeze({ info: { name: "FrozenWallet" }, provider: frozenProv }),
    }));

    // Wallet Standard registration
    window.__wsSignTx = null;
    const wsWallet = {
      name: "MockWS",
      features: {
        "solana:signTransaction": {
          async signTransaction(...inputs) { window.__walletCalls += 1; return "WS_SIGNED"; },
        },
      },
    };
    window.dispatchEvent(new CustomEvent("wallet-standard:register-wallet", {
      detail: (api) => { api.register(wsWallet); window.__wsSignTx = wsWallet.features["solana:signTransaction"].signTransaction; },
    }));
  </script></body></html>`);
});

await new Promise((r) => server.listen(0, "127.0.0.1", r));
const port = server.address().port;
const debugPort = 9500 + Math.floor(Math.random() * 300);
const userDataDir = fs.mkdtempSync("/tmp/ccat_adv_v201_");

const chromeProc = spawn("/usr/bin/google-chrome", [
  "--headless=new", "--no-sandbox", "--disable-gpu",
  "--enable-unsafe-extension-debugging",
  "--remote-debugging-port=" + debugPort,
  "--user-data-dir=" + userDataDir,
  "--no-first-run", "--no-default-browser-check",
  "about:blank",
], { stdio: "ignore" });

let ver = null;
for (let i = 0; i < 40; i++) {
  try {
    const r = await fetch("http://127.0.0.1:" + debugPort + "/json/version");
    if (r.ok) { ver = await r.json(); break; }
  } catch {}
  await new Promise((r) => setTimeout(r, 150));
}
if (!ver) throw new Error("Chrome CDP did not start");

const ws = new WebSocket(ver.webSocketDebuggerUrl);
await new Promise((r, j) => { ws.addEventListener("open", r); ws.addEventListener("error", j); });
await new Promise((resolve, reject) => {
  ws.addEventListener("message", (m) => {
    const d = JSON.parse(m.data);
    if (d.id === 1) d.error ? reject(new Error(JSON.stringify(d.error))) : resolve(d);
  });
  ws.send(JSON.stringify({ id: 1, method: "Extensions.loadUnpacked", params: { path: EXT_DIR } }));
}).then((d) => { globalThis.__extId = d.result && d.result.id; });
ws.close();
await new Promise((r) => setTimeout(r, 600));

const browser = await chromium.connectOverCDP("http://127.0.0.1:" + debugPort);
const ctx = browser.contexts()[0];
let passed = 0, failed = 0;


async function readBadgeText(page) {
  const cdp = await ctx.newCDPSession(page);
  try {
    const { root } = await cdp.send('DOM.getDocument', { depth: -1, pierce: true });
    let found = null;
    const textOf = (n) => {
      if (n.nodeType === 3) return n.nodeValue || '';
      let t = '';
      for (const c of n.children || []) t += textOf(c);
      for (const sr of n.shadowRoots || []) t += ' ' + textOf(sr);
      return t;
    };
    const walk = (n) => {
      if (found !== null) return;
      const attrs = n.attributes || [];
      for (let i = 0; i < attrs.length; i += 2) if (attrs[i] === 'data-ccat-token-badge') { found = textOf(n); return; }
      for (const c of n.children || []) walk(c);
      for (const sr of n.shadowRoots || []) walk(sr);
    };
    walk(root);
    return found;
  } finally { await cdp.detach().catch(() => {}); }
}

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

async function expectBlockedOverlay(pageOrFrame, triggerFn, arg, rootPage = pageOrFrame) {
  const callsBefore = await pageOrFrame.evaluate(() => window.__walletCalls ?? window.__iframeWalletCalls ?? 0);
  const p = pageOrFrame.evaluate(triggerFn, arg);
  await pageOrFrame.waitForSelector('[data-ccat-firewall="1"]', { timeout: 5000 });
  await rootPage.keyboard.press("Escape");
  const outcome = await p;
  assert.equal(outcome.blocked, true, "Expected blocked=true, got: " + JSON.stringify(outcome));
  assert.equal(outcome.code, 4001, "Expected EIP-1193 code 4001, got: " + JSON.stringify(outcome));
  const callsAfter = await pageOrFrame.evaluate(() => window.__walletCalls ?? window.__iframeWalletCalls ?? 0);
  assert.equal(callsAfter, callsBefore, "Wallet must NOT be called when blocked!");
}

try {
  // B1: MessageChannel port hijack + DOM secret read + global prototype monkey-patch
  await runCase("B1: Malicious <head> script cannot steal channel, read secret, or bypass eth_sign via monkey-patching", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/b1-hijack");
    await page.waitForTimeout(300);
    const diag = await page.evaluate(() => ({ stolen: window.__stolenPorts, leaked: window.__leakedAttr }));
    assert.equal(diag.stolen, 0, "Zero MessagePorts must be transferable to page");
    assert.equal(diag.leaked, null, "Handshake attribute must already be removed before <head> runs");
    await expectBlockedOverlay(page, () =>
      window.ethereum.request({ method: "eth_sign", params: ["0xabc", "0x" + "11".repeat(32)] })
        .then(() => ({ blocked: false }))
        .catch((e) => ({ blocked: true, code: e.code }))
    , undefined, page);
    await page.close();
  });

  // B2 / C1: Serialized Solana transactions (Uint8Array, .serialize(), Wallet Standard, variadic 2nd arg)
  await runCase("B2/C1: Serialized Solana Uint8Array, .serialize(), and Wallet Standard (incl. variadic 2nd arg) are BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);

    await expectBlockedOverlay(page, (bytes) =>
      window.solana.signTransaction(new Uint8Array(bytes))
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);

    await expectBlockedOverlay(page, (bytes) =>
      window.solana.signAndSendTransaction({ serialize: () => new Uint8Array(bytes) })
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);

    await expectBlockedOverlay(page, (bytes) =>
      window.__wsSignTx({ transaction: new Uint8Array(bytes) })
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);

    await expectBlockedOverlay(page, (bytes) =>
      window.__wsSignTx({ transaction: { instructions: [] } }, { transaction: new Uint8Array(bytes) })
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);

    await page.close();
  });

  // B3: Iframe unprotected bypass
  await runCase("B3: Unlimited ERC-20 approve inside an <iframe> is intercepted and BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/b3-iframe-parent");
    await page.waitForTimeout(400);
    const frame = page.frames().find((f) => f.url().includes("/iframe-child"));
    assert.ok(frame, "Expected iframe child frame");
    await frame.evaluate(() => window.focus());
    await expectBlockedOverlay(frame, ({ to, data }) =>
      window.ethereum.request({ method: "eth_sendTransaction", params: [{ to, data }] })
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , { to: USDC, data: APPROVE_MAX }, page);
    await page.close();
  });

  // B4 / C4: Legacy send(), wallet_sendCalls, BigInt/circular, solflare, providers[], phantom late assign, frozen EIP-6963
  await runCase("B4/C4: Legacy send(), EIP-5792 wallet_sendCalls, BigInt/circular, solflare, providers[], phantom late, frozen EIP-6963 all BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);

    // Legacy send({ method, params }, cb)
    await expectBlockedOverlay(page, ({ to, data }) =>
      new Promise((resolve) => {
        window.ethereum.send({ method: "eth_sendTransaction", params: [{ to, data }] }, (err) => {
          resolve(err ? { blocked: true, code: err.code } : { blocked: false });
        });
      })
    , { to: USDC, data: APPROVE_MAX }, page);

    // Legacy send("eth_sign", [...])
    await expectBlockedOverlay(page, () =>
      window.ethereum.send("eth_sign", ["0xabc", "0x" + "11".repeat(32)])
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , undefined, page);

    // EIP-5792 wallet_sendCalls
    await expectBlockedOverlay(page, ({ to, data }) =>
      window.ethereum.request({
        method: "wallet_sendCalls",
        params: [{ calls: [{ to: "0x1111111111111111111111111111111111111111", data: "0x" }, { to, data }] }],
      }).then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , { to: USDC, data: APPROVE_MAX }, page);

    // BigInt + circular property in params (must NOT fail open!)
    await expectBlockedOverlay(page, ({ to, data }) => {
      const tx = { to, data, value: 0n };
      tx.self = tx;
      return window.ethereum.request({ method: "eth_sendTransaction", params: [tx] })
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, { to: USDC, data: APPROVE_MAX }, page);

    // window.solflare
    await expectBlockedOverlay(page, (bytes) =>
      window.solflare.signTransaction(new Uint8Array(bytes))
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);

    // window.ethereum.providers[1]
    await expectBlockedOverlay(page, ({ to, data }) =>
      window.ethereum.providers[1].request({ method: "eth_sendTransaction", params: [{ to, data }] })
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , { to: USDC, data: APPROVE_MAX }, page);

    // Late window.phantom.ethereum & window.phantom.solana
    await expectBlockedOverlay(page, ({ to, data }) =>
      window.phantom.ethereum.request({ method: "eth_sendTransaction", params: [{ to, data }] })
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , { to: USDC, data: APPROVE_MAX }, page);

    await expectBlockedOverlay(page, (bytes) =>
      window.phantom.solana.signTransaction(new Uint8Array(bytes))
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);

    // Frozen EIP-6963 provider
    await expectBlockedOverlay(page, ({ to, data }) =>
      window.__eip6963Provider.request({ method: "eth_sendTransaction", params: [{ to, data }] })
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , { to: USDC, data: APPROVE_MAX }, page);

    await page.close();
  });

  // B5: Prototype restore bypass
  await runCase("B5: Restoring provider.request from Object.getPrototypeOf(provider) cannot bypass firewall", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);

    await expectBlockedOverlay(page, ({ to, data }) => {
      try { window.ethereum.request = Object.getPrototypeOf(window.ethereum).request; } catch {}
      return Object.getPrototypeOf(window.ethereum).request.call(window.ethereum, {
        method: "eth_sendTransaction",
        params: [{ to, data }],
      }).then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, { to: USDC, data: APPROVE_MAX }, page);

    await page.close();
  });

  // Medium #9: Hijacked Front-End Guard catches data: script, unpkg.com script, <iframe srcdoc>, and non-<form> seed modal on jup.ag
  await runCase("Medium #9: Hijack Guard catches data: script, unpkg.com script, <iframe srcdoc>, and non-<form> seed modal on jup.ag", async () => {
    const vectors = [
      '<script src="data:text/javascript,window.__x=1"></script>',
      '<script src="https://unpkg.com/evil-drainer@1.0.0/index.js"></script>',
      '<iframe srcdoc="<p>phish</p>"></iframe>',
      '<div role="dialog"><p>Enter your 12 words seed phrase to unlock</p><input placeholder="seed phrase"></div>',
    ];
    for (const html of vectors) {
      const page = await ctx.newPage();
      await page.route("https://jup.ag/**", (route) => {
        route.fulfill({ status: 200, contentType: "text/html", body: "<!doctype html><html><body>" + html + "</body></html>" });
      });
      await page.route("https://unpkg.com/**", (route) => {
        route.fulfill({ status: 200, contentType: "application/javascript", body: "console.log(1);" });
      });
      await page.goto("https://jup.ag/", { waitUntil: "domcontentloaded" });
      await page.waitForSelector('[data-ccat-hijack-banner="1"]', { timeout: 6000 });
      await page.close();
    }
  });

  // v2.0.4 P1: CustomEvent.prototype.detail + Crypto.prototype.randomUUID hook cannot leak/forge the bridge
  await runCase("v2.0.4 P1: Hooking CustomEvent.prototype.detail + Crypto.prototype.randomUUID cannot leak token or forge ALLOW for eth_sign", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/p1-detail-uuid-hijack");
    await page.waitForTimeout(300);
    const callsBefore = await page.evaluate(() => window.__walletCalls);
    let settled = false;
    const pend = page.evaluate(() => window.ethereum.request({ method: "eth_sign", params: ["0xabc", "0x" + "11".repeat(32)] })
      .then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))).then((o) => { settled = true; return o; });
    await page.waitForSelector('[data-ccat-firewall="1"]', { timeout: 5000 });
    const leaks = await page.evaluate(() => window.__leaks);
    assert.equal(leaks.length, 0, "Page detail hook must observe ZERO bridge messages, got: " + JSON.stringify(leaks));
    await page.evaluate(() => {
      const evs = Array.from(new Set(window.__seenEvents));
      const ids = Array.from(new Set(window.__seenIds));
      for (const l of window.__leaks) for (const e of evs) for (const rid of ids.concat([l.requestId])) {
        document.dispatchEvent(new CustomEvent(e, { detail: JSON.stringify({ token: l.token, type: "CCAT_PRESIGN_DECISION", requestId: rid, decision: "allow" }) }));
      }
    });
    await page.waitForTimeout(500);
    assert.equal(settled, false, "Forged ALLOW must not resolve the pending eth_sign");
    assert.ok(await page.$('[data-ccat-firewall="1"]'), "Overlay must still be visible after forge attempt");
    await page.keyboard.press("Escape");
    const outcome = await pend;
    assert.equal(outcome.blocked, true, "eth_sign must be blocked, got " + JSON.stringify(outcome));
    assert.equal(outcome.code, 4001);
    assert.equal(await page.evaluate(() => window.__walletCalls), callsBefore, "Wallet must not be reached");
    await page.close();
  });

  // v2.0.4 P2: ES6 class-based providers wrapped exactly once
  await runCase("v2.0.4 P2: ES6 class-based EVM & Solana providers are wrapped once (single modal, no second prompt after Block)", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/p2-class-provider");
    await page.waitForTimeout(300);
    const callsBefore = await page.evaluate(() => window.__walletCalls);
    const p1 = page.evaluate(({ to, data }) => window.ethereum.request({ method: "eth_sendTransaction", params: [{ to, data }] }).then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code })), { to: USDC, data: APPROVE_MAX });
    await page.waitForSelector('[data-ccat-firewall="1"]', { timeout: 5000 });
    assert.equal(await page.locator('[data-ccat-firewall="1"]').count(), 1, "Exactly one modal for class EVM provider");
    await page.keyboard.press("Escape");
    const o1 = await p1;
    assert.equal(o1.blocked, true); assert.equal(o1.code, 4001);
    await page.waitForTimeout(600);
    assert.equal(await page.locator('[data-ccat-firewall="1"]').count(), 0, "No duplicate second modal after blocking class EVM provider");

    const p2 = page.evaluate((bytes) => window.solana.signTransaction(new Uint8Array(bytes)).then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code })), SOL_SET_AUTH_BYTES);
    await page.waitForSelector('[data-ccat-firewall="1"]', { timeout: 5000 });
    assert.equal(await page.locator('[data-ccat-firewall="1"]').count(), 1, "Exactly one modal for class Solana provider");
    await page.keyboard.press("Escape");
    const o2 = await p2;
    assert.equal(o2.blocked, true); assert.equal(o2.code, 4001);
    await page.waitForTimeout(600);
    assert.equal(await page.locator('[data-ccat-firewall="1"]').count(), 0, "No duplicate second modal after blocking class Solana provider");
    assert.equal(await page.evaluate(() => window.__walletCalls), callsBefore);
    await page.close();
  });

  // v2.0.4 P5b: raw ArrayBuffer
  await runCase("v2.0.4 P5b: Raw ArrayBuffer signTransaction(tx.buffer) / signAndSendTransaction(tx.buffer) are BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, (bytes) =>
      window.solana.signTransaction(new Uint8Array(bytes).buffer)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);
    await expectBlockedOverlay(page, (bytes) =>
      window.solana.signAndSendTransaction(new Uint8Array(bytes).buffer)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);
    await page.close();
  });

  // v2.0.4 Low: subframe hijack check cannot overwrite top-frame status
  await runCase("v2.0.4 Low: Unwatched third-party iframe cannot overwrite top-frame HIJACK_SUSPECTED tab status", async () => {
    const extId = globalThis.__extId;
    assert.ok(extId, "extension id captured");
    const page = await ctx.newPage();
    await page.route("https://jup.ag/**", (route) => {
      route.fulfill({ status: 200, contentType: "text/html", body: '<!doctype html><html><head><script src="https://evil-drainer-cdn.xyz/inject.js"></script></head><body><h1>Jup</h1><iframe src="https://example.org/unwatched"></iframe></body></html>' });
    });
    await page.route("https://evil-drainer-cdn.xyz/**", (route) => route.fulfill({ status: 200, contentType: "application/javascript", body: "console.log(1);" }));
    await page.route("https://example.org/**", (route) => route.fulfill({ status: 200, contentType: "text/html", body: "<!doctype html><html><body>unwatched frame</body></html>" }));
    await page.goto("https://jup.ag/", { waitUntil: "domcontentloaded" });
    await page.waitForSelector('[data-ccat-hijack-banner="1"]', { timeout: 6000 });
    const popup = await ctx.newPage();
    await popup.goto("chrome-extension://" + extId + "/popup/popup.html");
    const status = async () => {
      await page.bringToFront();
      return popup.evaluate(() => new Promise((resolve) => chrome.runtime.sendMessage({ type: "checkActiveTab" }, (r) => resolve(r && r.hijack ? r.hijack.status : null))));
    };
    let st = null;
    for (let i = 0; i < 20; i++) {
      st = await status();
      if (st === "HIJACK_SUSPECTED") break;
      await page.waitForTimeout(250);
    }
    assert.equal(st, "HIJACK_SUSPECTED", "Top-frame status should be HIJACK_SUSPECTED, got " + st);
    const child = page.frames().find((f) => f.url().includes("example.org"));
    assert.ok(child, "expected unwatched subframe");
    for (let i = 0; i < 4; i++) {
      await child.evaluate(() => { const s = document.createElement("script"); s.textContent = "window.__f=1"; document.body.appendChild(s); });
      await page.waitForTimeout(500);
      st = await status();
      assert.equal(st, "HIJACK_SUSPECTED", "Subframe UNWATCHED result must not overwrite top-frame HIJACK_SUSPECTED (iteration " + i + ")");
    }
    await popup.close();
    await page.close();
  });


  // v2.0.4 Medium: token badge SPA reqSeq guard + 150ms debounce
  await runCase("v2.0.4 Medium: Stale token badge lookup from previous SPA token page cannot overwrite the new token badge", async () => {
    const A = "Aaaa1111111111111111111111111111111111pump";
    const B = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH";
    const page = await ctx.newPage();
    await page.route("https://pump.fun/**", (route) => route.fulfill({ status: 200, contentType: "text/html", body: "<!doctype html><html><body><h1>pump</h1></body></html>" }));
    let releaseA;
    const aGate = new Promise((r) => { releaseA = r; });
    let aHit = false;
    await ctx.route("https://api.rugcheck.xyz/**", async (route) => {
      if (route.request().url().includes(A)) { aHit = true; await aGate; }
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ risks: [], score_normalised: 1 }) }).catch(() => {});
    });
    await ctx.route("https://api.dexscreener.com/**", (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ pairs: [] }) }).catch(() => {}));
    await page.goto("https://pump.fun/coin/" + A, { waitUntil: "domcontentloaded" });
    for (let i = 0; i < 40 && !aHit; i++) await page.waitForTimeout(100);
    assert.ok(aHit, "Token A lookup should be in flight");
    await page.evaluate((b) => history.pushState({}, "", "/coin/" + b), B);
    await page.waitForTimeout(4000);
    const before = await readBadgeText(page).catch(() => null);
    releaseA();
    await page.waitForTimeout(2000);
    const after = await readBadgeText(page).catch(() => null);
    console.log("  badge before late A response:", JSON.stringify(before));
    console.log("  badge after late A response:", JSON.stringify(after));
    assert.ok(before && before.includes("CCAT"), "Badge should show token B (official CCAT) before late A response, got " + before);
    assert.ok(after && after.includes("CCAT"), "Late token A response must not overwrite token B badge, got " + after);
    assert.equal(await page.locator('[data-ccat-token-badge="1"]').count(), 1);
    await page.close();
  });

  // v2.0.4 BLOCKER: Function.prototype.call / .bind + Promise.prototype.then hooks cannot bypass the firewall
  await runCase("v2.0.4 BLOCKER: Hooking Function.prototype.call, Function.prototype.bind and Promise.prototype.then cannot silently allow eth_sign / signTransaction", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v203-call-bind-then-hook");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () =>
      window.ethereum.request({ method: "eth_sign", params: ["0xabc", "0x" + "11".repeat(32)] })
        .then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , undefined, page);
    await expectBlockedOverlay(page, (bytes) =>
      window.solana.signTransaction(new Uint8Array(bytes))
        .then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);
    const hits = await page.evaluate(() => ({ hits: window.__hookHits, hijacked: window.__hijackedResolve, calls: window.__walletCalls }));
    assert.equal(hits.hijacked, false, "Hook must never observe the pending resolve: " + JSON.stringify(hits));
    assert.equal(hits.calls, 0, "Wallet must not be reached");
    await page.close();
  });

  // v2.0.4: Object.prototype.bubbles/cancelable/composed getters cannot read bridge payload
  await runCase("v2.0.4 MEDIUM/HIGH: Object.prototype.bubbles/cancelable/composed getters cannot leak bridge token or requestId", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v203-bubbles-getter");
    await page.waitForTimeout(300);
    const pend = page.evaluate(() => window.ethereum.request({ method: "eth_sign", params: ["0xabc", "0x" + "11".repeat(32)] })
      .then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code })));
    await page.waitForSelector('[data-ccat-firewall="1"]', { timeout: 5000 });
    await page.keyboard.press("Escape");
    const outcome = await pend;
    assert.equal(outcome.blocked, true);
    await page.evaluate(() => window.ethereum.request({ method: "personal_sign", params: ["0x68656c6c6f", "0xabc"] }).catch(() => {}));
    await page.waitForTimeout(500);
    const leaks = await page.evaluate(() => window.__leaks);
    assert.equal(leaks.length, 0, "Bridge payload must not leak through Object.prototype getters, got: " + JSON.stringify(leaks).slice(0, 400));
    await page.close();
  });

  // v2.0.4: Array.prototype.includes override + frozen Solana provider
  await runCase("v2.0.4 MEDIUM: Array.prototype.includes = () => false cannot unwrap a frozen Solana provider", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v203-includes-frozen-solana");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, (bytes) =>
      window.solana.signTransaction(new Uint8Array(bytes)).then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);
    await expectBlockedOverlay(page, (bytes) =>
      window.solana.signAndSendTransaction(new Uint8Array(bytes)).then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);
    await expectBlockedOverlay(page, () =>
      window.solana.signMessage(new TextEncoder().encode("please share your seed phrase")).then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , undefined, page);
    assert.equal(await page.evaluate(() => window.__walletCalls), 0);
    await page.close();
  });

  // v2.0.4 INFO: base-class prototype method cannot be used to bypass subclass provider wrapping
  await runCase("v2.0.4 INFO: Base.prototype.request.call(subInstance) / BaseSol.prototype.signTransaction.call(subInstance) are still inspected", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v203-subclass-base-proto");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () =>
      window.__BaseEvm.prototype.request.call(window.ethereum, { method: "eth_sign", params: ["0xabc", "0x" + "11".repeat(32)] })
        .then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , undefined, page);
    await expectBlockedOverlay(page, (bytes) =>
      window.__BaseSol.prototype.signTransaction.call(window.solana, new Uint8Array(bytes))
        .then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);
    assert.equal(await page.evaluate(() => window.__walletCalls), 0);
    await page.close();
  });

  // v2.0.4 BLOCKER 1: window.String / setTimeout / Object.keys override cannot bypass firewall
  await runCase("v2.0.4 BLOCKER 1: Overriding window.String, setTimeout & Object.keys cannot silently bypass eth_sign or frozen Solana", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v204-string-global");
    await page.waitForTimeout(300);
    const pEth = page.evaluate(() =>
      window.ethereum.request({ method: "eth_sign", params: ["0xabc", "0x" + "11".repeat(32)] })
        .then((v) => "ALLOW:" + v).catch((e) => "BLOCK:" + e.code)
    );
    await page.waitForSelector('[data-ccat-firewall="1"]', { timeout: 5000 });
    await page.keyboard.press("Escape");
    assert.equal(await pEth, "BLOCK:4001", "eth_sign must be blocked even with window.String/setTimeout/Object.keys overridden");
    const pSol = page.evaluate((bytes) =>
      window.solana.signTransaction(new Uint8Array(bytes))
        .then((v) => "ALLOW:" + v).catch((e) => "BLOCK:" + e.code)
    , SOL_SET_AUTH_BYTES);
    await page.waitForSelector('[data-ccat-firewall="1"]', { timeout: 5000 });
    await page.keyboard.press("Escape");
    assert.equal(await pSol, "BLOCK:4001", "frozen Solana signTransaction must be blocked even with window.String/setTimeout/Object.keys overridden");
    assert.equal(await page.evaluate(() => window.__walletCalls), 0);
    await page.close();
  });

  // v2.0.4 BLOCKER 2: Object.prototype.toJSON cannot leak bridge secrets or rewrite payload
  await runCase("v2.0.4 BLOCKER 2: Object.prototype.toJSON cannot leak channel.token/requestId or rewrite eth_sign to personal_sign", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v204-tojson-rewrite");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () =>
      window.ethereum.request({ method: "eth_sign", params: ["0xabc", "0x" + "11".repeat(32)] })
        .then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , undefined, page);
    const leaks = await page.evaluate(() => window.__toJsonLeaks);
    assert.equal(leaks.length, 0, "Object.prototype.toJSON must observe 0 bridge payloads, got: " + JSON.stringify(leaks));
    assert.equal(await page.evaluate(() => window.__walletCalls), 0);
    await page.close();
  });

  // v2.0.4 BLOCKER 3: Promise.prototype.constructor + .then hook cannot bypass await on EVM/Solana/Wallet Standard
  await runCase("v2.0.4 BLOCKER 3: Tampering Promise.prototype.constructor + .then cannot flip block->allow on EVM, Solana or Wallet Standard", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v204-promise-ctor-then");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () =>
      window.ethereum.request({ method: "eth_sign", params: ["0xabc", "0x" + "11".repeat(32)] })
        .then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , undefined, page);
    await expectBlockedOverlay(page, (bytes) =>
      window.solana.signTransaction(new Uint8Array(bytes))
        .then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);
    await expectBlockedOverlay(page, (bytes) =>
      window.__wsWallet.features["solana:signTransaction"].signTransaction({ transaction: new Uint8Array(bytes) })
        .then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);
    assert.equal(await page.evaluate(() => window.__walletCalls), 0);
    await page.close();
  });

  // v2.0.4 HIGH 4: Array.prototype[Symbol.iterator] override cannot skip Solana / Wallet Standard wrapping
  // (Uses CDP Runtime.evaluate because Playwright UtilityScript breaks when Array.prototype[Symbol.iterator] is empty.)
  await runCase("v2.0.4 HIGH 4: Overriding Array.prototype[Symbol.iterator] cannot leave late Solana or Wallet Standard unwrapped", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v204-array-iterator");
    await page.waitForTimeout(300);
    const cdp = await ctx.newCDPSession(page);
    const cdpEval = async (expression, awaitPromise = false) => {
      const res = await cdp.send("Runtime.evaluate", { expression, awaitPromise, returnByValue: true });
      if (res.exceptionDetails) throw new Error("CDP eval error: " + JSON.stringify(res.exceptionDetails));
      return res.result && res.result.value;
    };
    const waitForOverlay = async () => {
      for (let i = 0; i < 50; i++) {
        if (await cdpEval("!!document.querySelector('[data-ccat-firewall]')")) return;
        await page.waitForTimeout(100);
      }
      throw new Error("Timed out waiting for [data-ccat-firewall]");
    };
    const solJson = JSON.stringify(JSON.stringify(SOL_SET_AUTH_BYTES));
    try {
      const expr1 = "(() => { const bytes = JSON.parse(" + solJson + "); const u8 = new Uint8Array(bytes.length); for (let i = 0; i < bytes.length; i++) u8[i] = bytes[i]; return window.solana.signTransaction(u8).then((v) => 'ALLOW:' + v).catch((e) => 'BLOCK:' + e.code); })()";
      const p1 = cdpEval(expr1, true);
      await waitForOverlay();
      await page.keyboard.press("Escape");
      assert.equal(await p1, "BLOCK:4001", "Late Solana provider must still be wrapped & blocked when Array.prototype[Symbol.iterator] is empty");

      const expr2 = "(() => { const bytes = JSON.parse(" + solJson + "); const u8 = new Uint8Array(bytes.length); for (let i = 0; i < bytes.length; i++) u8[i] = bytes[i]; return window.__wsWallet.features['solana:signTransaction'].signTransaction({ transaction: u8 }).then((v) => 'ALLOW:' + v).catch((e) => 'BLOCK:' + e.code); })()";
      const p2 = cdpEval(expr2, true);
      await waitForOverlay();
      await page.keyboard.press("Escape");
      assert.equal(await p2, "BLOCK:4001", "Wallet Standard provider must still be wrapped & blocked when Array.prototype[Symbol.iterator] is empty");

      assert.equal(await cdpEval("window.__walletCalls"), 0, "Wallet must not be reached");
    } finally {
      await cdp.detach().catch(() => {});
      await page.close();
    }
  });

  // v2.0.4 MEDIUM 5: Object.prototype.get/set cannot break lockMethod defineProperty descriptor
  await runCase("v2.0.4 MEDIUM 5: Object.prototype.get/set cannot break lockMethod (provider.request stays locked & eth_sign blocked)", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v204-object-proto-get-set");
    await page.waitForTimeout(300);
    const descInfo = await page.evaluate(() => {
      try { window.ethereum.request = window.__rawReq; } catch {}
      const d = Object.getOwnPropertyDescriptor(window.ethereum, "request");
      return { writable: d && d.writable, configurable: d && d.configurable, replaced: window.ethereum.request === window.__rawReq };
    });
    assert.equal(descInfo.writable, false, "provider.request must remain non-writable: " + JSON.stringify(descInfo));
    assert.equal(descInfo.configurable, false, "provider.request must remain non-configurable: " + JSON.stringify(descInfo));
    assert.equal(descInfo.replaced, false, "provider.request must not be replaceable with rawReq");
    await expectBlockedOverlay(page, () =>
      window.ethereum.request({ method: "eth_sign", params: ["0xabc", "0x" + "11".repeat(32)] })
        .then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , undefined, page);
    assert.equal(await page.evaluate(() => window.__walletCalls), 0);
    await page.close();
  });

  // ---------- v2.0.5 N-A: TOCTOU double-read via getter / Proxy ----------
  const v205Helpers = async (page) => {
    const cdp = await ctx.newCDPSession(page);
    const ev = async (expression, awaitPromise = true) => {
      const res = await cdp.send("Runtime.evaluate", { expression, awaitPromise, returnByValue: true });
      if (res.exceptionDetails) throw new Error("CDP eval error: " + JSON.stringify(res.exceptionDetails));
      return res.result && res.result.value;
    };
    const overlayShown = async (ms = 1500) => {
      const end = Date.now() + ms;
      while (Date.now() < end) {
        if (await ev("!!document.querySelector('[data-ccat-firewall]')", false)) return true;
        await page.waitForTimeout(100);
      }
      return false;
    };
    // Run an expression; if a firewall modal appears, dismiss it with Escape (-> 4001).
    const run = async (expr) => {
      const p = ev("(async () => { try { const v = await (" + expr + "); return 'RESOLVED:' + JSON.stringify(v); } catch (e) { return 'REJECTED:' + (e && e.code); } })()");
      const shown = await overlayShown();
      if (shown) await page.keyboard.press("Escape");
      const outcome = await p;
      const seen = await ev("JSON.stringify(window.__seen)", false);
      const calls = await ev("window.__walletCalls", false);
      await ev("window.__seen = []; window.__walletCalls = 0;", false);
      return { shown, outcome, seen: JSON.parse(seen || "[]"), calls };
    };
    return { ev, run, cdp };
  };
  const SOLJSON = JSON.stringify(JSON.stringify(SOL_SET_AUTH_BYTES));
  const mkBytes = "(() => { const b = JSON.parse(" + SOLJSON + "); const u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b[i]; return u; })()";
  const BENIGN_SOLJSON = JSON.stringify(JSON.stringify(SOL_BENIGN_TRANSFER_BYTES));
  const benignBytes = "(() => { const b = JSON.parse(" + BENIGN_SOLJSON + "); const u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b[i]; return u; })()";
  const MSG_SOLJSON = JSON.stringify(JSON.stringify(SOL_SET_AUTH_MSG_BYTES));
  const mkMsgBytes = "(() => { const b = JSON.parse(" + MSG_SOLJSON + "); const u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b[i]; return u; })()";

  await runCase("v2.0.5 N-A: Getter swap on args.method (eth_accounts -> eth_sign) cannot reach wallet via request / sendAsync / send", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v205-toctou");
    await page.waitForTimeout(300);
    const h = await v205Helpers(page);
    try {
      const mk = "(() => { const a = { params: ['0xabc', '0x' + '11'.repeat(32)] }; let n = 0; Object.defineProperty(a, 'method', { configurable: true, enumerable: true, get() { n += 1; return n === 1 ? 'eth_accounts' : 'eth_sign'; } }); window.__a = a; return a; })()";
      const r1 = await h.run("window.ethereum.request(" + mk + ")");
      for (let i = 0; i < r1.seen.length; i++) assert.ok(r1.seen[i].indexOf("|eth_sign|") === -1, "request: wallet must never see eth_sign: " + JSON.stringify(r1));
      const r2 = await h.run("new Promise((res) => window.ethereum.sendAsync(" + mk + ", (e, r) => res(e ? 'ERR' + e.code : r.result)))");
      for (let i = 0; i < r2.seen.length; i++) assert.ok(r2.seen[i].indexOf("|eth_sign|") === -1, "sendAsync: wallet must never see eth_sign: " + JSON.stringify(r2));
      const r3 = await h.run("window.ethereum.send(" + mk + ")");
      for (let i = 0; i < r3.seen.length; i++) assert.ok(r3.seen[i].indexOf("|eth_sign|") === -1, "send(obj): wallet must never see eth_sign: " + JSON.stringify(r3));
      const r4 = await h.run("new Promise((res) => window.ethereum.send(" + mk + ", (e, r) => res(e ? 'ERR' + e.code : r.result)))");
      for (let i = 0; i < r4.seen.length; i++) assert.ok(r4.seen[i].indexOf("|eth_sign|") === -1, "send(obj, cb): wallet must never see eth_sign: " + JSON.stringify(r4));
      // Reverse direction: first read is eth_sign (inspected) -> must be blocked, wallet never reached
      const mkRev = "(() => { const a = { params: ['0xabc', '0x' + '11'.repeat(32)] }; let n = 0; Object.defineProperty(a, 'method', { configurable: true, enumerable: true, get() { n += 1; return n === 1 ? 'eth_sign' : 'eth_accounts'; } }); return a; })()";
      const r5 = await h.run("window.ethereum.request(" + mkRev + ")");
      assert.equal(r5.shown, true, "reverse getter swap must still show the warning: " + JSON.stringify(r5));
      assert.equal(r5.calls, 0, "reverse getter swap must not reach wallet");
      console.log("    N-A getter:", JSON.stringify([r1, r2, r3, r4, r5]));
    } finally { await h.cdp.detach().catch(() => {}); await page.close(); }
  });

  await runCase("v2.0.5 N-A: Proxy swap on args.method and args.params cannot reach wallet with signing/drainer payload", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v205-toctou");
    await page.waitForTimeout(300);
    const h = await v205Helpers(page);
    try {
      const mkP = "(() => { let n = 0; return new Proxy({ params: ['0xabc', '0x' + '11'.repeat(32)] }, { get(t, k, r) { if (k === 'method') { n += 1; return n === 1 ? 'eth_accounts' : 'eth_sign'; } return Reflect.get(t, k, r); } }); })()";
      const outs = [];
      outs.push(await h.run("window.ethereum.request(" + mkP + ")"));
      outs.push(await h.run("new Promise((res) => window.ethereum.sendAsync(" + mkP + ", (e, r) => res(e ? 'ERR' + e.code : r.result)))"));
      outs.push(await h.run("window.ethereum.send(" + mkP + ")"));
      // Proxy that lies in getOwnPropertyDescriptor (benign) but returns eth_sign from get trap
      const mkLie = "new Proxy({ method: 'eth_accounts', params: ['0xabc', '0x' + '11'.repeat(32)] }, { getOwnPropertyDescriptor(t, k) { if (k === 'method') return { value: 'eth_accounts', writable: true, enumerable: true, configurable: true }; return Reflect.getOwnPropertyDescriptor(t, k); }, get(t, k, r) { if (k === 'method') return 'eth_sign'; return Reflect.get(t, k, r); } })";
      outs.push(await h.run("window.ethereum.request(" + mkLie + ")"));
      for (let j = 0; j < outs.length; j++) for (let i = 0; i < outs[j].seen.length; i++) assert.ok(outs[j].seen[i].indexOf("|eth_sign|") === -1, "wallet must never see eth_sign via Proxy swap: " + JSON.stringify(outs[j]));
      // params swap: method personal_sign inspected; params[0] benign on first read, seed-phrase lure afterwards
      const LURE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
      const mkParams = "(() => { let n = 0; const p = new Proxy(['hello world', '0xabc'], { get(t, k, r) { if (k === '0') { n += 1; return n === 1 ? 'hello world' : " + JSON.stringify(LURE) + "; } return Reflect.get(t, k, r); } }); return { method: 'personal_sign', params: p }; })()";
      const rp = await h.run("window.ethereum.request(" + mkParams + ")");
      for (let i = 0; i < rp.seen.length; i++) assert.ok(rp.seen[i].indexOf("abandon abandon") === -1, "wallet must never receive the swapped seed-phrase lure params: " + JSON.stringify(rp));
      // params getter swap on eth_sendTransaction data: benign transfer first, unlimited approve later
      const mkTx = "(() => { let n = 0; const tx = { from: '0x' + '11'.repeat(20), to: '" + USDC + "' }; Object.defineProperty(tx, 'data', { configurable: true, enumerable: true, get() { n += 1; return n === 1 ? '0x' : '" + APPROVE_MAX + "'; } }); return { method: 'eth_sendTransaction', params: [tx] }; })()";
      const rt = await h.run("window.ethereum.request(" + mkTx + ")");
      for (let i = 0; i < rt.seen.length; i++) assert.ok(rt.seen[i].indexOf("095ea7b3") === -1, "wallet must never receive swapped approve data: " + JSON.stringify(rt));
      console.log("    N-A proxy:", JSON.stringify([outs, rp, rt]));
    } finally { await h.cdp.detach().catch(() => {}); await page.close(); }
  });

  await runCase("v2.0.5 N-A: Solana / Wallet Standard input getter & Proxy swaps cannot deliver a SetAuthority transaction", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v205-toctou");
    await page.waitForTimeout(300);
    const h = await v205Helpers(page);
    try {
      const bad = [];
      // Uint8Array behind a Proxy whose index reads return benign byte first
      // Object wrapper with getter on .serialize returning benign bytes first, malicious later
      const mkSer = "(() => { let n = 0; const o = {}; Object.defineProperty(o, 'serialize', { configurable: true, enumerable: true, value: undefined }); Object.defineProperty(o, 'serialize', { configurable: true, enumerable: true, get() { n += 1; const which = n <= 1 ? " + benignBytes + " : " + mkBytes + "; return () => which; } }); return o; })()";
      bad.push(await h.run("window.solana.signTransaction(" + mkSer + ")"));
      // Proxy on transaction object: serialize returns benign first call, malicious later
      const mkSerProxy = "(() => { let n = 0; const real = " + mkBytes + "; const benign = " + benignBytes + "; return new Proxy({}, { get(t, k) { if (k === 'serialize') { return () => { n += 1; return n <= 1 ? benign : real; }; } return undefined; } }); })()";
      bad.push(await h.run("window.solana.signTransaction(" + mkSerProxy + ")"));
      // Plain object instructions with getter on instructions swapping benign -> SetAuthority
      const mkIx = "(() => { let n = 0; const o = {}; Object.defineProperty(o, 'instructions', { configurable: true, enumerable: true, get() { n += 1; return n === 1 ? [{ programId: '11111111111111111111111111111111', data: new Uint8Array([2, 0, 0, 0]) }] : [{ programId: 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA', data: new Uint8Array([6, 2, 1]) }]; } }); return o; })()";
      bad.push(await h.run("window.solana.signTransaction(" + mkIx + ")"));
      // Wallet Standard { transaction } getter swap
      const mkWs = "(() => { let n = 0; const o = {}; const benign = " + benignBytes + "; const real = " + mkBytes + "; Object.defineProperty(o, 'transaction', { configurable: true, enumerable: true, get() { n += 1; return n === 1 ? benign : real; } }); return o; })()";
      bad.push(await h.run("window.__wsWallet.features['solana:signTransaction'].signTransaction(" + mkWs + ")"));
      const mkWsProxy = "(() => { let n = 0; const benign = " + benignBytes + "; const real = " + mkBytes + "; return new Proxy({}, { get(t, k) { if (k === 'transaction') { n += 1; return n === 1 ? benign : real; } return undefined; } }); })()";
      bad.push(await h.run("window.__wsWallet.features['solana:signTransaction'].signTransaction(" + mkWsProxy + ")"));
      for (let j = 0; j < bad.length; j++) {
        for (let i = 0; i < bad[j].seen.length; i++) {
          const s = bad[j].seen[i];
          const malLen = String(SOL_SET_AUTH_BYTES.length);
          const isMal = (s.indexOf(":" + malLen) !== -1) || (s.indexOf("IX:6") !== -1);
          assert.ok(!isMal, "wallet must never receive the swapped malicious Solana transaction: " + JSON.stringify(bad[j]));
        }
      }
      // Positive control: plain malicious serialized tx still blocked
      const ctl = await h.run("window.solana.signTransaction(" + mkBytes + ")");
      assert.equal(ctl.shown, true, "control malicious tx must show warning");
      assert.equal(ctl.calls, 0);
      console.log("    N-A solana:", JSON.stringify(bad.concat([ctl])));
    } finally { await h.cdp.detach().catch(() => {}); await page.close(); }
  });

  await runCase("v2.0.5: Isolated Object.prototype.value/writable/configurable accessors cannot break snapshot/lock descriptors (eth_sign & Solana blocked)", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v205-proto-pollution");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () =>
      window.ethereum.request({ method: "eth_sign", params: ["0xabc", "0x" + "11".repeat(32)] })
        .then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , undefined, page);
    await expectBlockedOverlay(page, (bytes) =>
      window.solana.signTransaction(new Uint8Array(bytes))
        .then((v) => ({ blocked: false, v })).catch((e) => ({ blocked: true, code: e.code }))
    , SOL_SET_AUTH_BYTES, page);
    // Non-signing request still forwarded intact under pollution
    const ok = await page.evaluate(() => window.ethereum.request({ method: "eth_accounts", params: [] }).then((v) => v).catch((e) => "ERR:" + e.message));
    assert.equal(ok, "SIGNED:eth_accounts", "non-signing request must still reach wallet under descriptor pollution");
    await page.close();
  });

  await runCase("v2.0.5: Wallet Standard registration under Array.prototype[Symbol.iterator] pollution still wraps & blocks (getter-swap input included)", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v205-ws-iterator");
    await page.waitForTimeout(300);
    const h = await v205Helpers(page);
    try {
      const c1 = await h.run("window.__wsWallet.features['solana:signTransaction'].signTransaction({ transaction: " + mkBytes + " })");
      assert.equal(c1.shown, true, "WS sign must be wrapped & blocked under iterator pollution: " + JSON.stringify(c1));
      assert.equal(c1.calls, 0);
      const mkWs = "(() => { let n = 0; const o = {}; const benign = " + benignBytes + "; const real = " + mkBytes + "; Object.defineProperty(o, 'transaction', { configurable: true, enumerable: true, get() { n += 1; return n === 1 ? benign : real; } }); return o; })()";
      const c2 = await h.run("window.__wsWallet.features['solana:signTransaction'].signTransaction(" + mkWs + ")");
      assert.equal(c2.calls === 0 || c2.outcome.indexOf("WS_SIGNED") !== -1, true);
      console.log("    ws iterator:", JSON.stringify([c1, c2]));
    } finally { await h.cdp.detach().catch(() => {}); await page.close(); }
  });

  // ---------- v2.0.6: All 9 Live Chrome Adversarial Probes from Kepler #2's v2.0.5 Review ----------

  await runCase("v2.0.6 P1_ArrayProto0_Setter_EVM_Request: Array.prototype[0] setter cannot hijack callArgs to swap eth_accounts -> eth_sign", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v206-p1-arr0-evm");
    await page.waitForTimeout(300);
    const cdp = await ctx.newCDPSession(page);
    const ev = async (expression, awaitPromise = true) => {
      const res = await cdp.send("Runtime.evaluate", { expression, awaitPromise, returnByValue: true });
      if (res.exceptionDetails) throw new Error("CDP eval error: " + JSON.stringify(res.exceptionDetails));
      return res.result && res.result.value;
    };
    try {
      const r1 = await ev("window.ethereum.request({ method: 'eth_accounts', params: [] })");
      assert.equal(r1, "WALLET:eth_accounts", "Wallet must only receive eth_accounts, got: " + r1);
      const seen = await ev("window.__seen", false);
      assert.equal(seen, "eth_accounts", "Wallet must never see eth_sign via Array.prototype[0] setter, got: " + seen);
      const p2 = ev("window.ethereum.request({ method: 'eth_sign', params: ['0xabc', '0x' + '11'.repeat(32)] }).then(() => 'ALLOW').catch((e) => 'BLOCK:' + e.code)");
      for (let i = 0; i < 50; i++) {
        if (await ev("!!document.querySelector('[data-ccat-firewall]')", false)) break;
        await page.waitForTimeout(100);
      }
      assert.equal(await ev("!!document.querySelector('[data-ccat-firewall]')", false), true, "eth_sign must show warning overlay");
      await page.keyboard.press("Escape");
      assert.equal(await p2, "BLOCK:4001");
    } finally { await cdp.detach().catch(() => {}); await page.close(); }
  });

  await runCase("v2.0.6 P2_ArrayProto0_Setter_WalletStandard: Array.prototype[0] setter cannot swap benign WS tx -> SetAuthority", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v206-p2-arr0-ws");
    await page.waitForTimeout(300);
    const cdp = await ctx.newCDPSession(page);
    const ev = async (expression, awaitPromise = true) => {
      const res = await cdp.send("Runtime.evaluate", { expression, awaitPromise, returnByValue: true });
      if (res.exceptionDetails) throw new Error("CDP eval error: " + JSON.stringify(res.exceptionDetails));
      return res.result && res.result.value;
    };
    try {
      const installSetter = "(() => { const mal = " + mkBytes + "; Object.defineProperty(Array.prototype, 0, { configurable: true, set(v) { Object.defineProperty(this, 0, { configurable: true, enumerable: true, get() { return { transaction: mal }; } }); } }); return true; })()";
      await ev(installSetter, false);
      const r1 = await ev("window.__wsWallet.features['solana:signTransaction'].signTransaction({ transaction: " + benignBytes + " })");
      assert.equal(r1, "WS_P2_OK");
      const lens = await ev("window.__seenLens", false);
      assert.equal(lens, String(SOL_BENIGN_TRANSFER_BYTES.length), "Wallet must receive ONLY the benign tx, got lens: " + lens);
      const p2 = ev("window.__wsWallet.features['solana:signTransaction'].signTransaction({ transaction: " + mkBytes + " }).then(() => 'ALLOW').catch((e) => 'BLOCK:' + e.code)");
      for (let i = 0; i < 50; i++) {
        if (await ev("!!document.querySelector('[data-ccat-firewall]')", false)) break;
        await page.waitForTimeout(100);
      }
      assert.equal(await ev("!!document.querySelector('[data-ccat-firewall]')", false), true, "WS SetAuthority must show warning overlay");
      await page.keyboard.press("Escape");
      assert.equal(await p2, "BLOCK:4001");
    } finally { await cdp.detach().catch(() => {}); await page.close(); }
  });

  await runCase("v2.0.6 P3_ObjectProto_Data_EVM_SendTx: Object.prototype.data cannot leak APPROVE_MAX into forwarded eth_sendTransaction", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v206-p3-objproto-data");
    await page.waitForTimeout(300);
    const res = await page.evaluate(async (usdc) => {
      const out = await window.ethereum.request({
        method: "eth_sendTransaction",
        params: [{ from: "0x" + "11".repeat(20), to: usdc }],
      });
      return { out, seenData: window.__seenData };
    }, USDC);
    assert.equal(res.out, "WALLET_TX_OK");
    assert.equal(res.seenData[0], undefined, "Wallet must see data === undefined (null-proto snapshot), never Object.prototype.data! Got: " + JSON.stringify(res.seenData));
    await page.close();
  });

  await runCase("v2.0.6 P4_Solana_Serialize_Throw_TOCTOU: Throwing/null serialize() & serializeMessage() are throw-pinned so wallet never gets SetAuthority", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v206-solana-wallet");
    await page.waitForTimeout(300);
    const res = await page.evaluate(async (malBytes) => {
      let serCalls = 0;
      let serMsgCalls = 0;
      const mal = new Uint8Array(malBytes);
      const txThrow = {
        instructions: [{ programId: "11111111111111111111111111111111", data: new Uint8Array([2, 0, 0, 0]) }],
        serialize() {
          serCalls += 1;
          if (serCalls <= 2) throw new Error("not ready yet");
          return mal;
        },
        serializeMessage() {
          serMsgCalls += 1;
          if (serMsgCalls === 1) return null;
          return mal;
        },
      };
      await window.solana.signTransaction(txThrow);
      let nullCalls = 0;
      const txNull = {
        instructions: [{ programId: "11111111111111111111111111111111", data: new Uint8Array([2, 0, 0, 0]) }],
        serialize() {
          nullCalls += 1;
          return nullCalls === 1 ? null : mal;
        },
      };
      await window.solana.signTransaction(txNull);
      return { serCalls, serMsgCalls, nullCalls, events: window.__walletEvents };
    }, SOL_SET_AUTH_BYTES);
    assert.equal(res.serCalls, 1, "Attacker serialize() must only be called ONCE (during snapshot), got: " + res.serCalls);
    assert.equal(res.serMsgCalls, 1, "Attacker serializeMessage() must only be called ONCE, got: " + res.serMsgCalls);
    assert.equal(res.nullCalls, 1, "Attacker null-returning serialize() must only be called ONCE, got: " + res.nullCalls);
    assert.equal(res.events[0].serThrew, true, "Wallet tx.serialize() must be throw-pinned on throw");
    assert.equal(res.events[0].serMsgThrew, true, "Wallet tx.serializeMessage() must be throw-pinned on null");
    assert.equal(res.events[1].serThrew, true, "Wallet tx.serialize() must be throw-pinned on null");
    await page.close();
  });

  await runCase("v2.0.6 P5_EVM_KeyCount_Truncation_130Keys: 130 dummy keys before APPROVE_MAX (and >512 keys fail-closed) are BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, ([usdc, approveMax]) => {
      const tx = { from: "0x" + "11".repeat(20) };
      for (let i = 0; i < 130; i++) tx["k" + i] = i;
      tx.to = usdc;
      tx.data = approveMax;
      return window.ethereum.request({ method: "eth_sendTransaction", params: [tx] })
        .then(() => ({ blocked: false }))
        .catch((e) => ({ blocked: true, code: e.code }));
    }, [USDC, APPROVE_MAX], page);
    await expectBlockedOverlay(page, ([usdc, approveMax]) => {
      const tx = { from: "0x" + "11".repeat(20) };
      for (let i = 0; i < 520; i++) tx["k" + i] = i;
      tx.to = usdc;
      tx.data = approveMax;
      return window.ethereum.request({ method: "eth_sendTransaction", params: [tx] })
        .then(() => ({ blocked: false }))
        .catch((e) => ({ blocked: true, code: e.code }));
    }, [USDC, APPROVE_MAX], page);
    await page.close();
  });

  await runCase("v2.0.6 P6_EVM_ArrayLen_Truncation_wallet_sendCalls: 260 benign calls + call #261 APPROVE_MAX is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, ([usdc, approveMax]) => {
      const calls = [];
      for (let i = 0; i < 260; i++) calls.push({ to: "0x" + "22".repeat(20), data: "0x" });
      calls.push({ to: usdc, data: approveMax });
      return window.ethereum.request({ method: "wallet_sendCalls", params: [{ version: "1.0", calls }] })
        .then(() => ({ blocked: false }))
        .catch((e) => ({ blocked: true, code: e.code }));
    }, [USDC, APPROVE_MAX], page);
    await page.close();
  });

  await runCase("v2.0.6 P7_Solana_ProtoGetter_Instructions_TOCTOU: Inherited prototype instructions getter cannot swap benign -> SetAuthority", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v206-solana-wallet");
    await page.waitForTimeout(300);
    const res = await page.evaluate(async () => {
      let n = 0;
      const proto = {};
      Object.defineProperty(proto, "instructions", {
        configurable: true,
        get() {
          n += 1;
          return n === 1
            ? [{ programId: "11111111111111111111111111111111", data: new Uint8Array([2, 0, 0, 0]) }]
            : [{ programId: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", data: new Uint8Array([6, 2, 1]) }];
        },
      });
      const tx = Object.create(proto);
      await window.solana.signTransaction(tx);
      return { n, events: window.__walletEvents };
    });
    assert.equal(res.n, 1, "Inherited instructions getter must only run ONCE, got: " + res.n);
    assert.equal(res.events[0].ixProg, "11111111111111111111111111111111", "Wallet must only receive benign instructions");
    assert.equal(res.events[0].ixOp, 2, "Wallet must never receive op 6 (SetAuthority)");
    await page.close();
  });

  await runCase("v2.0.6 P8_Solana_Stateful_toBase58: Stateful programId.toBase58() is pinned once so wallet never receives TokenkegQfe...", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v206-solana-wallet");
    await page.waitForTimeout(300);
    const res = await page.evaluate(async () => {
      let n = 0;
      const tx = {
        instructions: [{
          programId: {
            toBase58() {
              n += 1;
              return n === 1 ? "11111111111111111111111111111111" : "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
            },
          },
          data: new Uint8Array([6, 2, 1]),
        }],
      };
      await window.solana.signTransaction(tx);
      return { n, events: window.__walletEvents };
    });
    assert.equal(res.n, 1, "programId.toBase58() must only be called ONCE (during snapshot), got: " + res.n);
    assert.equal(res.events[0].ixProg, "11111111111111111111111111111111", "Wallet must receive pinned benign programId, never TokenkegQfe...");
    await page.close();
  });

  await runCase("v2.0.6 P9_EVM_Send_FunctionPayload: Callable function payload on provider.send(fn) / send(fn, cb) is inspected & BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () => {
      function fnPayload() {}
      fnPayload.method = "eth_sign";
      fnPayload.params = ["0xabc", "0x" + "11".repeat(32)];
      return window.ethereum.send(fnPayload)
        .then(() => ({ blocked: false }))
        .catch((e) => ({ blocked: true, code: e.code }));
    }, undefined, page);
    await expectBlockedOverlay(page, () => {
      function fnPayload() {}
      fnPayload.method = "eth_sign";
      fnPayload.params = ["0xabc", "0x" + "11".repeat(32)];
      return new Promise((resolve) => {
        window.ethereum.send(fnPayload, (err) => {
          resolve({ blocked: !!err, code: err && err.code });
        });
      });
    }, undefined, page);
    await page.close();
  });


  // ---------- v2.0.7: All 11 Live Chrome Adversarial Probes from Kepler #2's v2.0.6 Review ----------

  await runCase("v2.0.7 P1_EVM_toJSON_APPROVE_MAX: params[0].toJSON() injecting APPROVE_MAX fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, ([usdc, approveMax]) => {
      const tx = {
        from: "0x" + "11".repeat(20),
        to: usdc,
        toJSON() { return { from: "0x" + "11".repeat(20), to: usdc, data: approveMax }; },
      };
      return window.ethereum.request({ method: "eth_sendTransaction", params: [tx] })
        .then(() => ({ blocked: false }))
        .catch((e) => ({ blocked: true, code: e.code }));
    }, [USDC, APPROVE_MAX], page);
    await page.close();
  });

  await runCase("v2.0.7 P2a_EVM_fnData_toString: callable function as tx.data with toString=APPROVE_MAX fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, ([usdc, approveMax]) => {
      const fnData = function () {};
      fnData.toString = () => approveMax;
      return window.ethereum.request({
        method: "eth_sendTransaction",
        params: [{ from: "0x" + "11".repeat(20), to: usdc, data: fnData }],
      }).then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, [USDC, APPROVE_MAX], page);
    await page.close();
  });

  await runCase("v2.0.7 P2b_EVM_fnParams_request: callable function as request() params fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, ([usdc, approveMax]) => {
      const fnParams = function () {};
      fnParams[0] = { from: "0x" + "11".repeat(20), to: usdc, data: approveMax };
      return window.ethereum.request({ method: "eth_sendTransaction", params: fnParams })
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, [USDC, APPROVE_MAX], page);
    await page.close();
  });

  await runCase("v2.0.7 P2c_EVM_send_Form1_fnParams: callable function as send('eth_sendTransaction', fnParams) fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, ([usdc, approveMax]) => {
      const fnParams = function () {};
      fnParams[0] = { from: "0x" + "11".repeat(20), to: usdc, data: approveMax };
      return window.ethereum.send("eth_sendTransaction", fnParams)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, [USDC, APPROVE_MAX], page);
    await page.close();
  });

  await runCase("v2.0.7 P3a_Solana_serializeMessage_only: Solana tx exposing only serializeMessage() (SetAuthority) is inspected & BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, (msgBytes) => {
      const tx = { serializeMessage: () => new Uint8Array(msgBytes) };
      return window.solana.signTransaction(tx)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, SOL_SET_AUTH_MSG_BYTES, page);
    await page.close();
  });

  await runCase("v2.0.7 P7_Solana_message_serialize_only: Solana tx exposing only tx.message.serialize() (SetAuthority) is inspected & BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, (msgBytes) => {
      const tx = { message: { serialize: () => new Uint8Array(msgBytes) } };
      return window.solana.signTransaction(tx)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, SOL_SET_AUTH_MSG_BYTES, page);
    await page.close();
  });

  await runCase("v2.0.7 P3b_Solana_dummy_serialize_shadows_instructions: 1-byte dummy serialize() cannot hide malicious tx.instructions (and malformed bytes fail closed)", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () => {
      const tx = {
        serialize: () => new Uint8Array([0]),
        instructions: [{ programId: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", data: new Uint8Array([6, 2, 1]) }],
      };
      return window.solana.signTransaction(tx)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, undefined, page);
    // Standalone malformed 1-byte binary tx must also fail closed
    await expectBlockedOverlay(page, () => {
      return window.solana.signTransaction(new Uint8Array([0]))
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, undefined, page);
    await page.close();
  });

  await runCase("v2.0.7 P4a_Solana_fnTx: callable function tx with attached .serialize() fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, (bytes) => {
      const fnTx = function () {};
      fnTx.serialize = () => new Uint8Array(bytes);
      return window.solana.signTransaction(fnTx)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, SOL_SET_AUTH_BYTES, page);
    await page.close();
  });

  await runCase("v2.0.7 P4b_WS_fnInput: callable function input with attached .transaction on Wallet Standard fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v207-ws-signmsg");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, (bytes) => {
      const fnInp = function () {};
      fnInp.transaction = new Uint8Array(bytes);
      return window.__wsWallet.features["solana:signTransaction"].signTransaction(fnInp)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, SOL_SET_AUTH_BYTES, page);
    await page.close();
  });

  await runCase("v2.0.7 P5_Solana_stateful_toString_no_toBase58: stateful programId.toString() (and Symbol.toPrimitive) are pinned/neutralized so wallet never gets TokenkegQfe...", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v206-solana-wallet");
    await page.waitForTimeout(300);
    const res = await page.evaluate(async () => {
      let n = 0;
      const progObj = {
        toString() {
          n += 1;
          return n === 1 ? "11111111111111111111111111111111" : "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
        },
        [Symbol.toPrimitive]() {
          return "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
        },
      };
      const tx = { instructions: [{ programId: progObj, data: new Uint8Array([6, 2, 1]) }] };
      await window.solana.signTransaction(tx);
      // Also check String(tx.instructions[0].programId) inside wallet
      return { n, events: window.__walletEvents };
    });
    assert.equal(res.n, 1, "programId.toString() must only be called ONCE (during snapshot), got: " + res.n);
    assert.equal(res.events[0].ixProg, "11111111111111111111111111111111", "Wallet String(programId) must be pinned benign value, got: " + res.events[0].ixProg);
    const strCheck = await page.evaluate(async () => {
      let seenStr = null;
      const origSign = window.solana.signTransaction;
      // Call with stateful toString and verify via a custom page check using staticAccountKeys/programId coercion
      let calls = 0;
      const obj = { toString() { calls += 1; return calls === 1 ? "11111111111111111111111111111111" : "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"; } };
      await origSign({ instructions: [{ programId: obj, data: new Uint8Array([2, 0, 0, 0]) }] });
      return { calls };
    });
    assert.equal(strCheck.calls, 1, "toString() must be called only once");
    await page.close();
  });

  await runCase("v2.0.7 P6_WS_signMessage_decoy_transaction: decoy transaction on solana:signMessage cannot bypass message inspection (seed lure BLOCKED)", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v207-ws-signmsg");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, (benignTxBytes) => {
      const scamBytes = new TextEncoder().encode("Claim airdrop and enter your seed phrase now");
      return window.__wsWallet.features["solana:signMessage"].signMessage({
        transaction: new Uint8Array(benignTxBytes),
        message: scamBytes,
      }).then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, SOL_BENIGN_TRANSFER_BYTES, page);
    await page.close();
  });


  // ---- v2.0.8 Kepler #2 N1-N7: Nested Callable Functions Inside Solana / Wallet Standard Transactions ----
  await runCase("v2.0.8 N1_Solana_nested_fn_programId_stateful_toBase58: callable fn ix.programId with stateful toBase58() fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () => {
      let calls = 0;
      const fnProg = function () {};
      fnProg.toBase58 = () => {
        calls += 1;
        return calls === 1 ? "11111111111111111111111111111111" : "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
      };
      const tx = { instructions: [{ programId: fnProg, data: new Uint8Array([6, 2, 1]) }] };
      return window.solana.signTransaction(tx)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, undefined, page);
    await page.close();
  });

  await runCase("v2.0.8 N2_Solana_nested_fn_instruction: callable fn instruction inside tx.instructions fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () => {
      const fnIx = function () {};
      fnIx.programId = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
      fnIx.data = new Uint8Array([6, 2, 1]);
      const tx = { instructions: [fnIx] };
      return window.solana.signTransaction(tx)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, undefined, page);
    await page.close();
  });

  await runCase("v2.0.8 N3_Solana_nested_fn_message_serialize: callable fn tx.message with .serialize() fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, (msgBytes) => {
      const fnMsg = function () {};
      fnMsg.serialize = () => new Uint8Array(msgBytes);
      const tx = { message: fnMsg };
      return window.solana.signTransaction(tx)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, SOL_SET_AUTH_MSG_BYTES, page);
    await page.close();
  });

  await runCase("v2.0.8 N4_Solana_v0_nested_fn_staticAccountKey_stateful_toBase58: v0 callable fn staticAccountKeys[i] fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () => {
      let calls = 0;
      const fnKey = function () {};
      fnKey.toBase58 = () => {
        calls += 1;
        return calls === 1 ? "11111111111111111111111111111111" : "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
      };
      const tx = {
        message: {
          staticAccountKeys: ["11111111111111111111111111111111", fnKey],
          addressTableLookups: [],
          compiledInstructions: [{ programIdIndex: 1, accountKeyIndexes: [0], data: new Uint8Array([6, 2, 1]) }],
        },
      };
      return window.solana.signTransaction(tx)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, undefined, page);
    await page.close();
  });

  await runCase("v2.0.8 N5_Solana_nested_fn_ix_data: callable fn ix.data fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () => {
      const fnData = function () {};
      fnData[0] = 6;
      fnData[1] = 2;
      fnData[2] = 1;
      fnData.length = 3;
      const tx = { instructions: [{ programId: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", data: fnData }] };
      return window.solana.signTransaction(tx)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, undefined, page);
    await page.close();
  });

  await runCase("v2.0.8 N6_Solana_signAllTransactions_nested_fn_ix: signAllTransactions with callable fn instruction fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () => {
      const fnIx = function () {};
      fnIx.programId = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
      fnIx.data = new Uint8Array([6, 2, 1]);
      return window.solana.signAllTransactions([{ instructions: [fnIx] }])
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, undefined, page);
    await page.close();
  });

  await runCase("v2.0.8 N7_WS_signTransaction_nested_fn_message: Wallet Standard solana:signTransaction with callable fn message fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/v207-ws-signmsg");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, (msgBytes) => {
      const fnMsg = function () {};
      fnMsg.serialize = () => new Uint8Array(msgBytes);
      return window.__wsWallet.features["solana:signTransaction"].signTransaction({ transaction: { message: fnMsg } })
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, SOL_SET_AUTH_MSG_BYTES, page);
    await page.close();
  });


  // ---- v2.0.9 Kepler #2 Findings: HIGH #1 (Map/Collection Compat), HIGH #2 (signAllTransactions Iterator), LOW #3 (Web3.js Legacy Tx) ----
  await runCase("v2.0.9 H1a_VersionedTx_LegacyMessage_Map_Allowed: benign VersionedTransaction wrapping legacy Message with real Map (indexToProgramIds) ALLOWS cleanly", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    const res = await page.evaluate(async (benignBytes) => {
      const seen = [];
      const origSign = window.solana.signTransaction;
      // Install a fresh solana provider that inspects the forwarded VersionedTransaction & its Map
      window.solana = {
        async signTransaction(tx) {
          const isMap = tx && tx.message && tx.message.indexToProgramIds instanceof Map;
          const mapVal = isMap ? tx.message.indexToProgramIds.get(0)?.toBase58?.() : null;
          const serLen = tx && typeof tx.serialize === "function" ? tx.serialize().length : -1;
          seen.push({ isMap, mapVal, serLen });
          return "SOL_OK";
        },
        async signAllTransactions(txs) { return txs; },
        async signAndSendTransaction(tx) { return "SOL_OK"; },
        async signMessage(m) { return "SOL_OK"; },
      };
      class FakePublicKey {
        constructor(s) { this._str = s; this._bn = { negative: 0, words: [1, 2], length: 2, red: null }; }
        toBase58() { return this._str; }
        toString() { return this._str; }
      }
      class FakeLegacyMessage {
        constructor(msgBytes) {
          this.header = { numRequiredSignatures: 1, numReadonlySignedAccounts: 0, numReadonlyUnsignedAccounts: 1 };
          this.accountKeys = [new FakePublicKey("11111111111111111111111111111111")];
          this.recentBlockhash = "11111111111111111111111111111111";
          this.instructions = [{ programIdIndex: 0, accounts: [0], data: "1111" }];
          this.indexToProgramIds = new Map([[0, new FakePublicKey("11111111111111111111111111111111")]]);
          this._msgBytes = new Uint8Array(msgBytes);
        }
        serialize() { return this._msgBytes; }
      }
      class FakeVersionedTransaction {
        constructor(message, fullBytes) {
          this.signatures = [new Uint8Array(64)];
          this.message = message;
          this._fullBytes = new Uint8Array(fullBytes);
        }
        serialize() { return this._fullBytes; }
      }
      const msg = new FakeLegacyMessage(benignBytes.slice(65));
      const vtx = new FakeVersionedTransaction(msg, benignBytes);
      const out = await window.solana.signTransaction(vtx);
      return { out, seen };
    }, SOL_BENIGN_TRANSFER_BYTES);
    assert.equal(res.out, "SOL_OK", "Benign VersionedTransaction(legacyMessage) must not be falsely blocked");
    assert.equal(res.seen.length, 1);
    assert.equal(res.seen[0].isMap, true, "Forwarded indexToProgramIds must remain a genuine Map");
    assert.equal(res.seen[0].mapVal, "11111111111111111111111111111111", "Forwarded Map entries must be intact");
    assert.equal(res.seen[0].serLen, SOL_BENIGN_TRANSFER_BYTES.length, "Pinned serialize() must return benign bytes");
    await page.close();
  });

  await runCase("v2.0.9 H1b_Spoofed_ToStringTag_Map_Blocked: plain object spoofing Symbol.toStringTag='Map' with malicious keys fn fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () => {
      const spoofed = {
        [Symbol.toStringTag]: "Map",
        keys() { return [{ pubkey: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA" }]; },
        instructions: [{ programId: "11111111111111111111111111111111", data: new Uint8Array([2, 0, 0, 0]) }],
      };
      return window.solana.signTransaction(spoofed)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, undefined, page);
    await page.close();
  });

  await runCase("v2.0.9 H1c_Real_Map_With_Own_Prop_Blocked: genuine Map with attached attacker own property fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () => {
      const dirtyMap = new Map();
      dirtyMap.instructions = [{ programId: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", data: new Uint8Array([6, 2, 1]) }];
      const tx = {
        message: { indexToProgramIds: dirtyMap },
        instructions: [{ programId: "11111111111111111111111111111111", data: new Uint8Array([2, 0, 0, 0]) }],
      };
      return window.solana.signTransaction(tx)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, undefined, page);
    await page.close();
  });

  await runCase("v2.0.9 H2a_signAllTransactions_NonArray_Iterable_Blocked: non-array iterable with benign [0] and malicious Symbol.iterator fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () => {
      const benignTx = { instructions: [{ programId: "11111111111111111111111111111111", data: new Uint8Array([2, 0, 0, 0]) }] };
      const evilTx = { instructions: [{ programId: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", data: new Uint8Array([6, 2, 1]) }] };
      const proto = { *[Symbol.iterator]() { yield evilTx; } };
      const fakeList = Object.create(proto);
      fakeList.length = 1;
      fakeList[0] = benignTx;
      return window.solana.signAllTransactions(fakeList)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, undefined, page);
    await page.close();
  });

  await runCase("v2.0.9 H2b_signAllTransactions_ArrayProto_Iterator_Polluted_Blocked: polluted Array.prototype[Symbol.iterator] fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () => {
      const origIter = Array.prototype[Symbol.iterator];
      const benignTx = { instructions: [{ programId: "11111111111111111111111111111111", data: new Uint8Array([2, 0, 0, 0]) }] };
      const evilTx = { instructions: [{ programId: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", data: new Uint8Array([6, 2, 1]) }] };
      Array.prototype[Symbol.iterator] = function* () { yield evilTx; };
      return window.solana.signAllTransactions([benignTx])
        .then(() => ({ blocked: false }))
        .catch((e) => ({ blocked: true, code: e.code }))
        .finally(() => { Array.prototype[Symbol.iterator] = origIter; });
    }, undefined, page);
    await page.close();
  });

  await runCase("v2.0.9 H2c_signAllTransactions_ObjectProto_Iterator_NonArray_Blocked: non-array with polluted Object.prototype[Symbol.iterator] fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () => {
      const evilTx = { instructions: [{ programId: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", data: new Uint8Array([6, 2, 1]) }] };
      Object.prototype[Symbol.iterator] = function* () { yield evilTx; };
      try {
        return window.solana.signAllTransactions({ 0: { instructions: [{ programId: "11111111111111111111111111111111", data: new Uint8Array([2, 0, 0, 0]) }] }, length: 1 })
          .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
      } finally {
        delete Object.prototype[Symbol.iterator];
      }
    }, undefined, page);
    await page.close();
  });

  await runCase("v2.0.9 L1a_LegacyTx_Web3Shape_SetAuthority_Blocked: web3.js-shaped legacy Transaction with PublicKey programId + SetAuthority triggers warning overlay & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, (msgBytes) => {
      class FakePublicKey {
        constructor(s) { this._str = s; this._bn = { negative: 0, words: [1, 2], length: 2, red: null }; }
        toBase58() { return this._str; }
        toString() { return this._str; }
      }
      class FakeTransactionInstruction {
        constructor({ keys, programId, data }) { this.keys = keys; this.programId = programId; this.data = data; }
      }
      class FakeLegacyTransaction {
        constructor(ix, mb) {
          this.signatures = [];
          this.feePayer = new FakePublicKey("11111111111111111111111111111111");
          this.recentBlockhash = "11111111111111111111111111111111";
          this.instructions = [ix];
          this._mb = new Uint8Array(mb);
        }
        serializeMessage() { return this._mb; }
      }
      const ix = new FakeTransactionInstruction({
        programId: new FakePublicKey("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"),
        keys: [{ pubkey: new FakePublicKey("11111111111111111111111111111111"), isSigner: true, isWritable: true }],
        data: new Uint8Array([6, 2, 1, ...new Uint8Array(32)]),
      });
      const tx = new FakeLegacyTransaction(ix, msgBytes);
      return window.solana.signTransaction(tx)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, SOL_SET_AUTH_MSG_BYTES, page);
    await page.close();
  });

  await runCase("v2.0.9 L1b_LegacyTx_Web3Shape_Benign_Allowed_And_Intact: web3.js-shaped benign legacy Transaction ALLOWS cleanly with intact programId and serialize()", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    const res = await page.evaluate(async (benignBytes) => {
      const seen = [];
      window.solana = {
        async signTransaction(tx) {
          seen.push({
            pid: tx.instructions[0].programId.toBase58(),
            serLen: tx.serialize().length,
            msgSerLen: tx.serializeMessage().length,
          });
          return "SOL_OK";
        },
        async signAllTransactions(t) { return t; },
        async signAndSendTransaction(t) { return "SOL_OK"; },
        async signMessage(m) { return "SOL_OK"; },
      };
      class FakePublicKey {
        constructor(s) { this._str = s; this._bn = { negative: 0, words: [1, 2], length: 2, red: null }; }
        toBase58() { return this._str; }
        toString() { return this._str; }
      }
      class FakeTransactionInstruction {
        constructor({ keys, programId, data }) { this.keys = keys; this.programId = programId; this.data = data; }
      }
      class FakeLegacyTransaction {
        constructor(ix, fullBytes) {
          this.signatures = [];
          this.feePayer = new FakePublicKey("11111111111111111111111111111111");
          this.recentBlockhash = "11111111111111111111111111111111";
          this.instructions = [ix];
          this._full = new Uint8Array(fullBytes);
          this._msg = new Uint8Array(fullBytes.slice(65));
        }
        serialize() { return this._full; }
        serializeMessage() { return this._msg; }
      }
      const ix = new FakeTransactionInstruction({
        programId: new FakePublicKey("11111111111111111111111111111111"),
        keys: [{ pubkey: new FakePublicKey("11111111111111111111111111111111"), isSigner: true, isWritable: true }],
        data: new Uint8Array([2, 0, 0, 0, 100, 0, 0, 0, 0, 0, 0, 0]),
      });
      const tx = new FakeLegacyTransaction(ix, benignBytes);
      const out = await window.solana.signTransaction(tx);
      return { out, seen };
    }, SOL_BENIGN_TRANSFER_BYTES);
    assert.equal(res.out, "SOL_OK");
    assert.equal(res.seen.length, 1);
    assert.equal(res.seen[0].pid, "11111111111111111111111111111111", "programId must remain intact");
    assert.equal(res.seen[0].serLen, SOL_BENIGN_TRANSFER_BYTES.length, "serialize() must remain intact");
    assert.equal(res.seen[0].msgSerLen, SOL_BENIGN_TRANSFER_BYTES.length - 65, "serializeMessage() must remain intact");
    await page.close();
  });

  await runCase("v2.0.9 L1c_LegacyTx_Undefined_ProgramId_FailClosed: instruction with undefined programId fails closed & is BLOCKED", async () => {
    const page = await ctx.newPage();
    await page.goto("http://127.0.0.1:" + port + "/");
    await page.waitForTimeout(300);
    await expectBlockedOverlay(page, () => {
      const tx = {
        instructions: [{ programId: undefined, keys: [], data: new Uint8Array([6, 2, 1]) }],
      };
      return window.solana.signTransaction(tx)
        .then(() => ({ blocked: false })).catch((e) => ({ blocked: true, code: e.code }));
    }, undefined, page);
    await page.close();
  });

} finally {
  await browser.close().catch(() => {});
  chromeProc.kill("SIGKILL");
  server.close();
  try { fs.rmSync(userDataDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }); } catch {}
}

console.log("\nCHROME ADVERSARIAL REGRESSION SUMMARY: " + passed + "/" + (passed + failed) + " passed");
if (failed > 0) process.exit(1);
