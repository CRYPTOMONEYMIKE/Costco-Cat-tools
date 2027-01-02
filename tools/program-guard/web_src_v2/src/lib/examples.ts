import type { AnalysisSuccess } from './types.ts'

export type ExampleDemo = {
  id: 'immutable' | 'program-admin' | 'wallet-admin'
  label: string
  result: AnalysisSuccess
}

export const EXAMPLE_DEMOS: ExampleDemo[] = [
  {
    id: 'immutable',
    label: 'Immutable Program',
    result: {
      ok: true,
      source: 'example',
      verdict: 'immutable',
      title: 'Immutable (Frozen Forever)',
      kidSummary:
        'Example only: this pretend program had its upgrade key removed. Nobody can rewrite the code later. Real checks use live Solana data, not this replay.',
      programId: 'BsZY3W7xzFMFCnPMCVjVYRDScurhFH1hRXvEUjNxoEAr',
      programLabel: 'Example / Replay Data',
      executable: true,
      bpfLoader: 'BPFLoaderUpgradeab1e11111111111111111111111',
      loaderKind: 'upgradeable',
      programData: '6i2pBKqbDgmjkSwHnBgHQXNSovCSRv4VhdcJRkESt3SQ',
      upgradeAuthority: null,
      authority: null,
      lastUpgradedSlot: 250000000,
      lastUpgradedUnix: 1710000000,
      notes: ['Example / Replay Data. Synthetic IDs are not live programs.'],
    },
  },
  {
    id: 'program-admin',
    label: 'Upgradeable Multisig/Program Admin',
    result: {
      ok: true,
      source: 'example',
      verdict: 'upgradeable-program',
      title: 'Upgradeable (Program-Controlled Admin)',
      kidSummary:
        'Controlled by an on-chain program (often a multisig or governance) — not a single wallet, though you should still verify who controls that program.',
      programId: 'AaQH8YSeCRbZJreDoXoMuMUypeUQxUAcpLRPsGCeHFYp',
      programLabel: 'Example / Replay Data',
      executable: true,
      bpfLoader: 'BPFLoaderUpgradeab1e11111111111111111111111',
      loaderKind: 'upgradeable',
      programData: '7d4PiR7Yg1jaa4Hb68vL3Yu9xCVwF1acgfcT8m8PDo12',
      upgradeAuthority: 'AG9Ugp6Ej6EvqKFXroAwRfFNE3o8LpHKtEVXG17VHEa3',
      authority: {
        address: 'AG9Ugp6Ej6EvqKFXroAwRfFNE3o8LpHKtEVXG17VHEa3',
        kind: 'recognized-squads-v4',
        ownerProgram: 'SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf',
        accountExists: true,
        recognizedName: 'Squads v4',
        summary:
          'This upgrade authority is owned by Squads v4, a recognized on-chain admin program. That is stronger than a single wallet, but you should still verify who controls that program.',
      },
      lastUpgradedSlot: 260000000,
      lastUpgradedUnix: 1715000000,
      notes: ['Example / Replay Data. Synthetic IDs are not live programs.'],
    },
  },
  {
    id: 'wallet-admin',
    label: 'Upgradeable Single-Wallet Admin',
    result: {
      ok: true,
      source: 'example',
      verdict: 'upgradeable-wallet',
      title: 'Upgradeable (Single Wallet Admin — Caution)',
      kidSummary:
        'Example only: this pretend program can still be changed by one wallet. That is the higher-risk setup beginners should learn to spot.',
      programId: 'GY44ydbXoUcBnmoSLyMDTATToo2YVd9Bdbs4WGW1bnof',
      programLabel: 'Example / Replay Data',
      executable: true,
      bpfLoader: 'BPFLoaderUpgradeab1e11111111111111111111111',
      loaderKind: 'upgradeable',
      programData: 'ChJp8ZCoUWTYbNXwABmJTEkQUkyzAjWAgCfSxGaLVqo3',
      upgradeAuthority: 'UL5z73qScLgvFxa9dXTuetSGDa34Fio2NvaYQEC2Qn6',
      authority: {
        address: 'UL5z73qScLgvFxa9dXTuetSGDa34Fio2NvaYQEC2Qn6',
        kind: 'single-wallet',
        ownerProgram: '11111111111111111111111111111111',
        accountExists: true,
        recognizedName: null,
        summary: "One wallet can rewrite this program's code.",
      },
      lastUpgradedSlot: 270000000,
      lastUpgradedUnix: 1720000000,
      notes: ['Example / Replay Data. Synthetic IDs are not live programs.'],
    },
  },
]

