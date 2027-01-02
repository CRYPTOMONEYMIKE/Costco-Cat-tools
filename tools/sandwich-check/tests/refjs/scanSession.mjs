export class ScanSession {
    current = null;
    start() {
        this.cancel();
        this.current = new AbortController();
        return this.current;
    }
    cancel() {
        this.current?.abort();
        this.current = null;
    }
    isCurrent(controller) {
        return this.current === controller && !controller.signal.aborted;
    }
}
