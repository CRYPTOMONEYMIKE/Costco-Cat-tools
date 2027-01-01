const KEY = 'copy-audit-prefs'

export interface Prefs {
  window: '7d' | '30d' | '90d' | 'all'
  delayId: '1b' | '2b' | '5s' | '15s'
}

export function readPrefs(): Prefs | null {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return null
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object') return null
    const rec = parsed as Record<string, unknown>
    const windowId = rec.window
    const delayId = rec.delayId
    if (windowId !== '7d' && windowId !== '30d' && windowId !== '90d' && windowId !== 'all') return null
    if (delayId !== '1b' && delayId !== '2b' && delayId !== '5s' && delayId !== '15s') return null
    return { window: windowId, delayId }
  } catch {
    return null
  }
}

export function writePrefs(prefs: Prefs): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(prefs))
  } catch {
    // Private mode or blocked storage should never crash the audit.
  }
}
