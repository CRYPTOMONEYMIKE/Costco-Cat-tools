// Reference outputs from the Rent Reclaim web TypeScript (reference/lib) for parity checks.
import { readFileSync } from "node:fs";
const L = "/workspace/tools/rent-reclaim/reference/lib/";
const R = await import(L + "rent.ts");
const S = await import(L + "summary.ts");
const D = await import(L + "demos.ts");
const G = await import(L + "secret-guard.ts");
const P = await import(L + "phishing.ts");
const PR = await import(L + "price.ts");
const B = await import(L + "base58.ts");
const RPC = await import(L + "rpc.ts");

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = {};
const plain = (rep) => JSON.parse(JSON.stringify(rep, (k, v) => (typeof v === "bigint" ? v.toString() : v)));

out.reports = input.reports.map((c) => {
  const rep = R.buildRentReport(c.accounts, c.solUsd, c.prices || {});
  return { report: plain(rep), summary: S.buildSummary(rep), summaryDemo: S.buildSummary(rep, { demoName: "Demo Name" }),
           sol6: R.formatSol(rep.recoverableLamports, 6), sol4: R.formatSol(rep.recoverableLamports, 4),
           usd: R.formatUsd(rep.recoverableUsd) };
});
out.parsed = input.parsed.map((c) => R.parseRpcTokenAccounts(c.value, c.programId));
out.classified = input.classified.map((c) => plain(R.classifyAccount(c.account, c.prices || {})));
out.demos = D.DEMO_ORDER.map((id) => input.demoPrices.map((usd) => {
  const rep = D.demoReport(id, usd);
  return { id, report: plain(rep), summary: S.buildSummary(rep, { demoName: D.DEMO_WALLETS[id].name }),
           accounts: D.DEMO_WALLETS[id].accounts, address: D.DEMO_WALLETS[id].address,
           balance: D.DEMO_WALLETS[id].solBalanceLamports };
}));
out.secrets = input.secrets.map((s) => G.detectSecret(s));
out.urls = input.urls.map((u) => P.checkReclaimUrl(u));
out.puny = input.puny.map((h) => P.decodeHost(h));
out.solprice = input.solprice.map((pairs) => PR.pickSolUsdcPrice(pairs));
out.pubkeys = input.pubkeys.map((s) => [B.isSolanaPubkey(s), B.isLikelySecretKeyBase58(s)]);
out.backoff = input.backoff.map((n) => RPC.backoffMs(n));

// price fetchers with a fake fetch
function fakeFetch(routes) {
  return async (url) => {
    const r = routes[String(url)];
    if (!r) throw new Error("no route");
    if (r.throw) throw new Error("network");
    return new Response(JSON.stringify(r.body ?? {}), { status: r.status ?? 200, headers: { "content-type": "application/json" } });
  };
}
out.solusd = [];
for (const c of input.solusd) out.solusd.push(await PR.fetchSolUsd(fakeFetch(c.routes)));
out.mintprices = [];
for (const c of input.mintprices) out.mintprices.push(await PR.fetchMintPrices(c.mints, fakeFetch(c.routes)));

// scanWalletAccounts with a fake fetch keyed by "url|method"
out.scans = [];
for (const c of input.scans) {
  const calls = [];
  const fetchImpl = async (url, init) => {
    const body = JSON.parse(init.body);
    calls.push([String(url), body.method, body.params]);
    const key = String(url) + "|" + body.method;
    const r = c.routes[key];
    if (!r) return new Response("nope", { status: 500 });
    if (r.throw) throw new TypeError("fetch failed");
    return new Response(JSON.stringify(r.body ?? {}), { status: r.status ?? 200, headers: { "content-type": "application/json" } });
  };
  try {
    const res = await RPC.scanWalletAccounts(c.owner, { fetchImpl, retries: 0, sleep: async () => undefined });
    out.scans.push({ ok: true, res, calls });
  } catch (e) {
    out.scans.push({ ok: false, error: String(e.message || e), calls });
  }
}
process.stdout.write(JSON.stringify(out));
