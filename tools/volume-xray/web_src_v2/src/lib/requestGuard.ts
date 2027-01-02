export function createRequestGuard() {
  let current = 0;
  let controller: AbortController | null = null;

  return {
    begin() {
      controller?.abort();
      controller = new AbortController();
      current += 1;
      return { id: current, signal: controller.signal };
    },
    cancel() {
      controller?.abort();
      current += 1;
    },
    isCurrent(id: number) {
      return id === current;
    },
  };
}
