// Reference outputs from the Poison Radar web TypeScript (reference/lib) for parity checks.
import { readFileSync } from "node:fs";
const L = "/workspace/tools/poison-radar/reference/lib/";
const B58 = await import(L + "base58.ts");
const ADDR = await import(L + "addresses.ts");
const SEC = await import(L + "secretGuard.ts");
const DIFF = await import(L + "diff.ts");
const POISON = await import(L + "poison.ts");
const PARSE = await import(L + "parseTx.ts");
const DEMO = await import(L + "demos.ts");
const RPC = await import(L + "rpc.ts");
const RV = await import(L + "rpcValidate.ts");
const RL = await import(L + "rateLimit.ts");

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = {};
const plain = (x) => JSON.parse(JSON.stringify(x === undefined ? null : x, (k, v) => {
  if (typeof v === "number" && !Number.isFinite(v)) return "num:" + String(v);
  if (v === undefined) return "undef";
  return v;
}));
const attempt = (fn) => { try { return fn(); } catch (e) { return { thrown: String(e && e.name) }; } };
const attemptAsync = async (fn) => { try { return await fn(); } catch (e) { return { thrown: String(e && e.name), message: String(e && e.message), code: e && e.code }; } };
const dec = (s) => { const d = B58.decodeBase58(s); return d === null ? null : Array.from(d); };

out.b58 = input.b58.map((s) => attempt(() => [dec(s), B58.isBase58(s)]));
out.enc = input.enc.map((arr) => attempt(() => B58.encodeBase58(new Uint8Array(arr))));
out.addr = input.addr.map((s) => attempt(() => [ADDR.stripInvisible(s), ADDR.normalizeAddressInput(s), ADDR.isEvmAddress(s),
  ADDR.isSolanaAddress(s), ADDR.isPublicAddress(s), ADDR.canonicalizeAddress(s), ADDR.detectChain(s)]));
out.look = input.look.map(([a, b]) => attempt(() => [ADDR.lookalikeMatch(a, b), ADDR.isLookalikeAddress(a, b),
  ADDR.commonPrefixLength(a, b), ADDR.commonSuffixLength(a, b), ADDR.commonSuffixLength(a, b, 2)]));
out.dust = input.dust.map(([asset, amount]) => ADDR.isDustAmount(asset, amount));
out.short = input.short.map(([a, size]) => size === null ? ADDR.shortenAddress(a) : ADDR.shortenAddress(a, size));
out.guard = input.guard.map((s) => attempt(() => [SEC.inspectSecretInput(s), SEC.isSecretInput(s)]));
out.diff = input.diff.map(([a, b]) => attempt(() => DIFF.compareAddresses(a, b)));
out.supported = input.addr.map((s) => attempt(() => DIFF.isSupportedPasteAddress(s)));
out.poison = input.poison.map(([w, transfers, extras]) => attempt(() => [POISON.analyzeTransfers(w, transfers, extras),
  POISON.findSpoofPairs(transfers), POISON.findDustFloods(transfers)]));
out.parse = input.parse.map(([w, sig, tx]) => attempt(() => PARSE.parseTransactionTransfers(w, sig, tx)));
out.demos = ["poisoned", "dust", "clean"].map((id) => [DEMO.getDemoWallet(id), DEMO.scanDemoWallet(id)]);
out.demoList = DEMO.DEMO_WALLETS;
out.fixtures = [DEMO.PASTE_FIXTURES, DEMO.GUARD_FIXTURES];
out.rv = input.rv.map((b) => attempt(() => RV.validateRpcBody(b)));
out.rl = [];
{
  RL.resetRateLimitForTests();
  for (const [key, limit, windowMs, now] of input.rl) out.rl.push(RL.rateLimit(key, limit, windowMs, now));
}

function mockFetch(steps, calls) {
  let i = 0;
  return async (url, init) => {
    const body = JSON.parse(init.body);
    calls.push([String(url), body]);
    const step = steps[Math.min(i, steps.length - 1)] || {};
    i += 1;
    if (step.error === "network") throw new TypeError("fetch failed");
    if (step.hang) {
      return await new Promise((_resolve, reject) => {
        const signal = init.signal;
        if (signal?.aborted) { reject(Object.assign(new Error("aborted"), { name: "AbortError" })); return; }
        signal?.addEventListener("abort", () => reject(Object.assign(new Error("aborted"), { name: "AbortError" })));
      });
    }
    if (step.badJson) return new Response("not-json", { status: 200 });
    return new Response(step.raw !== undefined ? step.raw : JSON.stringify(step.body ?? null), { status: step.status ?? 200 });
  };
}
out.live = [];
for (const c of input.live) {
  const calls = [];
  const opts = { fetchImpl: mockFetch(c.steps, calls), retries: c.retries ?? 1, timeoutMs: c.timeoutMs ?? 2000,
    preferFallback: false };
  if (c.hang) opts.timeoutMs = 30;
  const r = await attemptAsync(() => c.mode === "transfers" ? RPC.fetchRecentTransfers(c.wallet, opts) : RPC.scanWalletLive(c.wallet, opts));
  out.live.push({ result: r, calls });
}
process.stdout.write(JSON.stringify(plain(out)));
