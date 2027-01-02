interface PnlChartProps {
  leader: number[]
  copier: number[]
}

function pathFor(values: number[], min: number, span: number, width: number, height: number, pad: number): string {
  if (values.length === 0) return ''
  return values
    .map((value, index) => {
      const x = pad + (index / Math.max(values.length - 1, 1)) * (width - pad * 2)
      const y = pad + (1 - (value - min) / span) * (height - pad * 2)
      return `${index === 0 ? 'M' : 'L'}${x.toFixed(1)} ${y.toFixed(1)}`
    })
    .join(' ')
}

export function PnlChart({ leader, copier }: PnlChartProps) {
  const width = 640
  const height = 240
  const pad = 28
  const all = [...leader, ...copier, 0]
  const min = Math.min(...all)
  const max = Math.max(...all)
  const span = max - min || 1
  const zeroY = pad + (1 - (0 - min) / span) * (height - pad * 2)

  return (
    <svg className="chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Leader versus copier cumulative PnL">
      <title>Leader cumulative PnL versus your simulated copy PnL</title>
      <line x1={pad} x2={width - pad} y1={zeroY} y2={zeroY} className="chart-zero" />
      <path d={pathFor(leader, min, span, width, height, pad)} className="chart-leader" />
      <path d={pathFor(copier, min, span, width, height, pad)} className="chart-copier" />
    </svg>
  )
}
