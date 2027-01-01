export class ScanSession {
  private current: AbortController | null = null;

  start(): AbortController {
    this.cancel();
    this.current = new AbortController();
    return this.current;
  }

  cancel(): void {
    this.current?.abort();
    this.current = null;
  }

  isCurrent(controller: AbortController): boolean {
    return this.current === controller && !controller.signal.aborted;
  }
}

