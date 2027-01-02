import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import {
  invalidateScanSession,
  isCurrentScan,
  startScanSession,
} from "../src/lib/scanSession";

describe("stale scan protection", () => {
  it("increments a monotonic sequence and aborts the previous controller", () => {
    const refs = { seq: { current: 0 }, abort: { current: null as AbortController | null } };
    const first = startScanSession(refs);
    expect(first.seq).toBe(1);
    expect(first.signal.aborted).toBe(false);

    const second = startScanSession(refs);
    expect(second.seq).toBe(2);
    expect(first.signal.aborted).toBe(true);
    expect(second.signal.aborted).toBe(false);
    expect(isCurrentScan(first.seq, refs)).toBe(false);
    expect(isCurrentScan(second.seq, refs)).toBe(true);
  });

  it("invalidates in-flight scans on STOP so a late response cannot win", () => {
    const refs = { seq: { current: 0 }, abort: { current: null as AbortController | null } };
    const scan = startScanSession(refs);
    const afterStop = invalidateScanSession(refs);
    expect(afterStop).toBe(2);
    expect(scan.signal.aborted).toBe(true);
    expect(isCurrentScan(scan.seq, refs)).toBe(false);
    expect(refs.abort.current).toBeNull();
  });

  it("wires scanSeqRef into runScan and triggerStop", () => {
    const app = readFileSync(new URL("../src/App.tsx", import.meta.url), "utf8");
    expect(app).toContain("const scanSeqRef = useRef(0)");
    expect(app).toContain("startScanSession({ seq: scanSeqRef, abort: abortRef })");
    expect(app).toContain("invalidateScanSession({ seq: scanSeqRef, abort: abortRef })");
    expect(app).toContain("isCurrentScan(seq, { seq: scanSeqRef, abort: abortRef })");
    expect(app).toContain("scanContract(raw, { signal })");
  });
});
