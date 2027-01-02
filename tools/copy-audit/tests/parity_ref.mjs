// Reference outputs from the Copy-Trader Wallet Audit web TypeScript (reference/src) for parity checks.
import { readFileSync } from "node:fs";
const L = "/workspace/tools/copy-audit/reference/src/lib/";
const B58 = await import(L + "base58.ts");
const SG = await import(L + "stopGuard.ts");
const PP = await import(L + "pricePath.ts");
const FMT = await import(L + "format.ts");
const PNL = await import(L + "pnl.ts");
const DET = await import(L + "detectors.ts");
const CR = await import(L + "copyReplay.ts");
const PRE = await import(L + "presets.ts");
const VER = await import(L + "verdict.ts");
const SUM = await import(L + "summary.ts");
const DX = await import(L + "dexscreener.ts");
const SS = await import(L + "solanaScan.ts");

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const plain = (x) => JSON.parse(JSON.stringify(x === undefined ? null : x, (k, v) => {
  if (typeof v === "number" && !Number.isFinite(v)) return "num:" + String(v);
  if (v === undefined) return "undef";
  return v;
}));
const out = {};

// Fixed clock for Date.now().
let NOW = 1798200000000;
Date.now = () => NOW;
// Make sleeps instant.
globalThis.setTimeout = (fn) => { Promise.resolve().then(fn); return 0; };

out.b58 = input.b58.map((s) => { const d = B58.decodeBase58(s); return [d === null ? null : Array.from(d), B58.isBase58(s), B58.isSolanaPublicKey(s)]; });
out.secret = input.secrets.map((s) => SG.detectSecretMaterial(s));
out.sanitize = input.secrets.map((s) => SG.sanitizePublicInput(s));
out.paths = input.paths.map(([kind, e, x, hs, hb]) => kind === "hold" ? PP.pathForHold(e, x, hs, hb) : kind === "snipe" ? PP.snipePricePath(e, x, hs) : PP.swingPricePath(e, x, hs));
out.interp = input.interp.map(([path, t]) => PP.interpolatePrice(path, t));
out.format = {
  usd: input.fmt.usd.map(([v, d]) => d === null ? FMT.formatUsd(v) : FMT.formatUsd(v, d)),
  signed: input.fmt.signed.map(([v, d]) => d === null ? FMT.formatUsdSigned(v) : FMT.formatUsdSigned(v, d)),
  pct: input.fmt.pct.map(([v, d]) => d === null ? FMT.formatPct(v) : FMT.formatPct(v, d)),
  win: input.fmt.win.map((v) => FMT.formatWinRate(v)),
  hold: input.fmt.hold.map((v) => FMT.formatHold(v)),
  short: input.fmt.short.map((v) => FMT.shortAddress(v)),
  stamp: input.fmt.stamp.map((v) => FMT.utcStamp(v)),
  median: input.fmt.median.map((v) => FMT.median(v)),
};
out.reconstruct = input.events.map((ev) => PNL.reconstructClosedTrades(ev));
out.window = input.window.map(([trades, w, now]) => PNL.filterTradesByWindow(trades, w, now));
out.stats = input.stats.map((trades) => ({ realized: PNL.realizedPnl(trades), win: PNL.winRate(trades), strip: PNL.stripBestTrade(trades),
  adjusted: PNL.adjustedPnlExcludingUnbought(trades), known: PNL.knownBasisTrades(trades).length,
  soldNoBuy: DET.detectSoldWithoutBuy(trades), unmatched: DET.detectUnmatchedSells(trades), snipes: DET.detectUltraShortHolds(trades),
  micro: DET.detectMicrocapExits(trades), flags: DET.collectTrapFlags(trades) }));
out.fees = input.fees.map(([r, f]) => CR.applyRoundTripFees(r, f));
out.delay = input.delayIds.map((id) => CR.delaySecondsFor(id));
out.copyTrade = input.copyTrade.map(([t, d, b, f]) => CR.simulateCopyTrade(t, d, b, f));
out.copyReplay = input.copyReplay.map(([ts, d, b, f]) => CR.simulateCopyReplay(ts, d, b, f));

function analyze(data, windowId, delayId, buySize, feePct) {
  const nowSec = Math.floor(data.meta.scannedAt / 1000);
  const windowedFlags = DET.collectTrapFlags(data.trades.filter((trade) => {
    if (windowId === "all") return true;
    const days = windowId === "7d" ? 7 : windowId === "30d" ? 30 : 90;
    return trade.sellTime >= nowSec - days * 86400;
  }));
  const audit = PNL.buildAudit(data.trades, windowId, nowSec, windowedFlags);
  const sim = CR.simulateCopyReplay(audit.trades.filter((t) => t.basisKnown), CR.delaySecondsFor(delayId), buySize, feePct);
  const verdict = VER.buildVerdict(audit, sim, data.meta);
  return { audit, sim, verdict, bestShare: VER.formatBestShare(audit), windowLabel: VER.windowLabel(audit.window),
    summary: SUM.buildPlainSummary(data.meta, audit, sim, verdict.headline) };
}
out.presets = input.presets.map(([id, now, w, d, b, f]) => { const data = PRE.loadPreset(id, now); return { data, ...analyze(data, w, d, b, f) }; });
out.lotterySum = PRE.lotterySmallPnlSum();

out.normalize = input.normalize.map(([sig, raw]) => SS.normalizeTransaction(sig, raw));
out.events = input.txEvents.map(([tx, wallet, sol]) => SS.eventsFromTransaction(tx, wallet, sol));

// Mocked network for live scans. Steps keyed by "rpc:<method>" queues and dexscreener by mint.
function resp(step) {
  if (step.error === "network") throw new TypeError("fetch failed");
  if (step.badJson) return new Response("not-json", { status: 200 });
  return new Response(JSON.stringify(step.body ?? null), { status: step.status ?? 200 });
}
out.scans = [];
for (const c of input.scans) {
  NOW = c.now;
  const calls = [];
  const queues = {};
  globalThis.fetch = async (url, init) => {
    const u = String(url);
    if (u.startsWith("https://api.dexscreener.com/")) {
      const mint = u.split("/").pop();
      calls.push("dex:" + mint);
      const st = (c.dex && (c.dex[mint] ?? c.dex["*"])) ?? { body: { pairs: [] } };
      return resp(st);
    }
    const body = JSON.parse(init.body);
    calls.push("rpc:" + new URL(u).hostname + ":" + body.method + (body.method === "getTransaction" ? ":" + body.params[0] : ""));
    const key = body.method;
    queues[key] = queues[key] ?? 0;
    const list = c.rpc[key] ?? [];
    const st = Array.isArray(list) ? list[Math.min(queues[key]++, list.length - 1)] : list;
    if (body.method === "getTransaction" && c.txById) {
      const t = c.txById[body.params[0]];
      return resp(t ?? { body: { result: null } });
    }
    return resp(st ?? { body: { result: null } });
  };
  try {
    const r = await SS.scanWallet(c.address, new AbortController().signal);
    out.scans.push({ ok: true, result: r, calls, analysis: ["all", "7d", "30d"].map((w) => analyze(r, w, "2b", 200, 1.5)) });
  } catch (e) {
    out.scans.push({ ok: false, code: e.code ?? null, message: String(e.message), calls });
  }
}
process.stdout.write(JSON.stringify(plain(out)));
