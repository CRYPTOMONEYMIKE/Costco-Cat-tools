// Reference outputs from the Red-Flag Wall web app v2 TypeScript for parity checks.
import { readFileSync } from "node:fs";
const SRC = "/workspace/tools/red-flag-wall/reference/src/";
const SAN = await import(SRC + "lib/sanitize.ts");
const SEA = await import(SRC + "lib/search.ts");
const SHA = await import(SRC + "lib/share.ts");
const RC = await import(SRC + "lib/receiptCard.ts");
const CASES = (await import(SRC + "data/cases.ts")).CASE_STUDIES;
const TYPES = await import(SRC + "lib/types.ts");

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const dec = (v) => (v && typeof v === "object" && v.__t) ? ({ nan: NaN, inf: Infinity, ninf: -Infinity, undef: undefined,
  obj: { title: "x" }, arr: [], nul: null }[v.__t]) : v;
const plain = (x) => (x === undefined ? "undef" : x);
const attempt = (fn) => { try { return plain(fn()); } catch (e) { return { thrown: String(e && e.name) }; } };
const out = {};

out.cases = [CASES, TYPES.CATEGORIES, TYPES.SEVERITIES, TYPES.CHAINS];
out.sanitize = input.sanitize.map((v) => { const d = dec(v); return [
  attempt(() => SAN.sanitizeSearchInput(d)), attempt(() => SAN.sanitizeSearchQuery(d)),
  attempt(() => SAN.sanitizeDisplayText(d)), attempt(() => SAN.sanitizeId(d)), attempt(() => SAN.isSafeHttpUrl(d))]; });
out.displayMax = input.displayMax.map(([v, m]) => attempt(() => SAN.sanitizeDisplayText(dec(v), dec(m))));
out.matches = input.matches.map(([i, q]) => attempt(() => SEA.matchesQuery(CASES[i], dec(q))));
out.filter = input.filter.map(([q, c, s]) => attempt(() => SEA.filterCases(CASES, dec(q), dec(c), dec(s)).map((x) => x.id)));
out.find = input.find.map((id) => plain((SEA.findCaseById(CASES, id) || {}).id ?? null));
out.share = CASES.map((c) => SHA.formatShareSummary(c));
out.model = CASES.map((c) => SHA.buildReceiptCardModel(c));

// Receipt card drawing: record every canvas call made by drawReceiptCard (text widths from a fixed metric).
function fakeCtx(log) {
  const ctx = { font: "", fillStyle: "", strokeStyle: "", lineWidth: 1, textAlign: "left" };
  ctx.measureText = (t) => { const size = Number((/(\d+)px/.exec(ctx.font) || [0, 16])[1]);
    const bold = /^(700|800)/.test(ctx.font) ? 0.58 : 0.52; return { width: [...t].length * size * bold }; };
  ctx.createLinearGradient = (...a) => { log.push(["createLinearGradient", ...a]); return { gradient: true, addColorStop: (...b) => log.push(["addColorStop", ...b]) }; };
  for (const m of ["fillRect", "strokeRect", "fillText"]) ctx[m] = (...a) => log.push([m, ctx.font, ctx.fillStyle && ctx.fillStyle.gradient ? "gradient" : ctx.fillStyle, ctx.textAlign, ...a]);
  return ctx;
}
out.draw = input.draw.map((i) => { const log = []; RC.drawReceiptCard(fakeCtx(log), SHA.buildReceiptCardModel(CASES[i])); return log; });
out.wrapProbe = input.wrapProbe.map((i) => { const log = []; const m = SHA.buildReceiptCardModel(CASES[i]);
  m.title = input.wrapTitles[i % input.wrapTitles.length]; m.flags = input.wrapFlags.slice(0, 3);
  RC.drawReceiptCard(fakeCtx(log), m); return log.filter((e) => e[0] === "fillText").map((e) => e[5]); });

// App state machine (src/App.tsx): query, category, severity, openId, history stack.
function runApp(trace) {
  let query = "", category = "All", severity = "All", openId = SAN.sanitizeId(trace.initialCase ?? "");
  let stack = [{ state: null, case: openId }];
  const snap = () => ({ query, category, severity, openId,
    open: openId ? plain((SEA.findCaseById(CASES, openId) || {}).id ?? null) : null,
    results: SEA.filterCases(CASES, query, category, severity).map((x) => x.id), hrefCase: stack[stack.length - 1].case });
  const steps = [snap()];
  for (const [op, v] of trace.ops) {
    if (op === "query") query = SAN.sanitizeSearchInput(v);
    else if (op === "category") category = v;
    else if (op === "severity") severity = v;
    else if (op === "open") { const nextId = SAN.sanitizeId(v);
      if (nextId && nextId !== openId) { stack.push({ state: { redFlagCase: nextId }, case: nextId }); openId = nextId; } }
    else if (op === "close") { const st = stack[stack.length - 1].state;
      if (st && typeof st === "object" && st.redFlagCase && stack.length > 1) stack.pop();
      else stack[stack.length - 1] = { state: {}, case: "" };
      openId = SAN.sanitizeId(stack[stack.length - 1].case); }
    else if (op === "pop") { if (stack.length > 1) stack.pop(); openId = SAN.sanitizeId(stack[stack.length - 1].case); }
    steps.push(snap());
  }
  return steps;
}
out.app = input.app.map(runApp);
process.stdout.write(JSON.stringify(out));
