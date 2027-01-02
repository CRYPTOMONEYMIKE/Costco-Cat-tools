import { solscanAccountUrl } from '../lib/format.ts'

type AddressTextProps = {
  value: string | null
  clickable: boolean
}

export function AddressText({ value, clickable }: AddressTextProps) {
  if (!value) {
    return <span className="text-[var(--muted)]">None</span>
  }

  if (!clickable) {
    return <span className="mono break-all text-sm text-[var(--gold)]">{value}</span>
  }

  return (
    <a
      className="mono break-all text-sm text-[var(--blue)] underline decoration-[var(--line)] underline-offset-2 hover:text-white"
      href={solscanAccountUrl(value)}
      target="_blank"
      rel="noopener noreferrer"
    >
      {value}
    </a>
  )
}

