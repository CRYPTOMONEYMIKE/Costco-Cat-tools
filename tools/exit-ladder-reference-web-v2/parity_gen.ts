
import { planTrade, sellPctToRecoverCash, sizePosition, trimNum, formatPlainUsd } from './src/lib/math'
import { defaultInputs, scenarioById, LADDER_PRESETS, rung } from './src/lib/scenarios'
import { writeFileSync } from 'node:fs'

let seed = 12345
function rnd() { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648 }
function pick<T>(a: T[]): T { return a[Math.floor(rnd() * a.length)] }

const cases: any[] = []
for (const id of ['micro', 'swing', 'fomo'] as const) cases.push(scenarioById(id).inputs)
cases.push(defaultInputs())
for (let i = 0; i < 400; i++) {
  const inp: any = defaultInputs()
  inp.bankrollUsd = pick([0, 50, 100, 500, 2000, 12345.67, 1e6]) * (0.5 + rnd())
  inp.riskMode = pick(['percent', 'maxLoss'])
  inp.riskPct = rnd() * 60
  inp.maxLossUsd = rnd() * inp.bankrollUsd * 1.2
  inp.stopMode = pick(['percent', 'rugZero'])
  inp.stopLossPct = rnd() * 110
  inp.fees = { botFeePct: rnd() * 5, slippagePct: rnd() * 10, priorityFeeSol: pick([0, 0.0005, 0.001, 0.002, 0.01]), solPriceUsd: pick([0, 80, 150, 233.3]) }
  inp.entryPriceUsd = pick([null, 0, 0.00015, 0.025, 3.2])
  inp.entryMcapUsd = pick([null, 0, 150000, 25_000_000])
  const kind = pick(['initialOut', 'scalper', 'degen', 'custom', 'bad', 'mcap'])
  if (kind === 'custom') {
    inp.rungs = [rung('a', 'A', 1 + rnd() * 3, rnd() * 60), rung('b', 'B', 2 + rnd() * 8, rnd() * 60)]
  } else if (kind === 'bad') {
    inp.rungs = [rung('a', 'A', 2, 80), rung('b', 'B', 3, 40)]
  } else if (kind === 'mcap') {
    const em = inp.entryMcapUsd || 100000
    inp.rungs = [{ id: 'm1', label: 'M1', targetMode: 'mcap', multiplier: 2, targetMcap: em * (1 + rnd() * 4), sellPct: 50 },
                 { id: 'm2', label: 'M2', targetMode: 'mcap', multiplier: 3, targetMcap: pick([0, em * 6]), sellPct: 30 }]
  } else {
    inp.rungs = LADDER_PRESETS[kind as 'initialOut'].rungs.map((r) => ({ ...r }))
  }
  inp.ladderPreset = 'custom'
  cases.push(inp)
}
const out = cases.map((inputs) => {
  const plan = planTrade(inputs)
  const pos = sizePosition(inputs)
  return { inputs, plan, recover2: sellPctToRecoverCash(inputs, pos, 2),
           trims: [0.125, 2.345, 10.05, 33.333, 0.005, 99.995].map((v) => trimNum(v)),
           plains: [0, 5, 59.7, 100, 1234.5, 0.12345, -12.5].map((v) => formatPlainUsd(v)) }
})
writeFileSync('/workspace/tools/exit-ladder/tests/parity_cases.json', JSON.stringify(out))
console.log('cases', out.length)
