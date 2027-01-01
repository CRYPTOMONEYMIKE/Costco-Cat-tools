/** Ignore progress from a scan that is no longer the active request. */
export function shouldApplyScanProgress(
  active: AbortController | null,
  controller: AbortController,
): boolean {
  return active === controller && !controller.signal.aborted;
}

