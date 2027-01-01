import { useEffect, useRef, useState } from 'react'
import { copyText } from '../lib/clipboard.ts'

interface CopyableIdProps {
  value: string
  clickable?: boolean
}

export function CopyableId({ value, clickable = true }: CopyableIdProps) {
  const [status, setStatus] = useState<'idle' | 'copied' | 'failed'>('idle')
  const timeoutRef = useRef<number | null>(null)

  useEffect(() => {
    return () => {
      if (timeoutRef.current !== null) {
        window.clearTimeout(timeoutRef.current)
        timeoutRef.current = null
      }
    }
  }, [])

  if (!clickable) {
    return <span className="mono break-all text-sm text-[var(--muted)]">{value}</span>
  }

  return (
    <button
      type="button"
      className="mono break-all text-left text-sm text-[var(--gold)] underline-offset-2 hover:underline"
      onClick={() => {
        void copyText(value).then((ok) => {
          setStatus(ok ? 'copied' : 'failed')
          if (timeoutRef.current !== null) {
            window.clearTimeout(timeoutRef.current)
          }
          timeoutRef.current = window.setTimeout(() => {
            setStatus('idle')
            timeoutRef.current = null
          }, 1500)
        })
      }}
      title="Copy address"
    >
      {value}
      {status === 'copied' ? <span className="ml-2 text-xs text-[var(--good)]">Copied</span> : null}
      {status === 'failed' ? <span className="ml-2 text-xs text-[var(--bad)]">Copy failed</span> : null}
    </button>
  )
}

