export interface ScanRefs {
  seq: { current: number };
  abort: { current: AbortController | null };
}

export function startScanSession(refs: ScanRefs): { seq: number; signal: AbortSignal } {
  refs.seq.current += 1;
  refs.abort.current?.abort();
  const controller = new AbortController();
  refs.abort.current = controller;
  return { seq: refs.seq.current, signal: controller.signal };
}

export function invalidateScanSession(refs: ScanRefs): number {
  refs.seq.current += 1;
  refs.abort.current?.abort();
  refs.abort.current = null;
  return refs.seq.current;
}

export function isCurrentScan(seq: number, refs: ScanRefs): boolean {
  return seq === refs.seq.current;
}
