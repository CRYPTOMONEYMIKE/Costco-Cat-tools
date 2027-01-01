import { describe, expect, it } from 'vitest'
import {
  BPF_LOADER_1,
  BPF_LOADER_2,
  BPF_LOADER_UPGRADEABLE,
  NATIVE_LOADER,
  SPL_GOVERNANCE,
  SQUADS_V3,
  SQUADS_V4,
  SYSTEM_PROGRAM,
} from './constants.ts'
import {
  classifyAuthorityAccount,
  classifyLoader,
  describeNonProgram,
  extractProgramDataAddress,
  extractProgramDataHeader,
  isNonUpgradeableLoader,
} from './classify.ts'
import { decodeBase58 } from './base58.ts'
import type { AccountSnapshot } from './types.ts'

function account(partial: Partial<AccountSnapshot> & Pick<AccountSnapshot, 'owner'>): AccountSnapshot {
  return {
    executable: partial.executable ?? false,
    owner: partial.owner,
    lamports: partial.lamports ?? 1,
    data: partial.data ?? null,
  }
}

describe('loader classification', () => {
  it('detects the upgradeable BPF loader', () => {
    expect(classifyLoader(BPF_LOADER_UPGRADEABLE)).toBe('upgradeable')
    expect(isNonUpgradeableLoader('upgradeable')).toBe(false)
  })

  it('detects non-upgradeable BPF loaders and the native loader', () => {
    expect(classifyLoader(BPF_LOADER_2)).toBe('bpf-loader-2')
    expect(classifyLoader(BPF_LOADER_1)).toBe('bpf-loader-1')
    expect(classifyLoader(NATIVE_LOADER)).toBe('native')
    expect(isNonUpgradeableLoader('bpf-loader-2')).toBe(true)
    expect(isNonUpgradeableLoader('bpf-loader-1')).toBe(true)
    expect(isNonUpgradeableLoader('native')).toBe(true)
  })

  it('reads programData and authority from jsonParsed accounts', () => {
    const program = account({
      executable: true,
      owner: BPF_LOADER_UPGRADEABLE,
      data: {
        parsed: { type: 'program', info: { programData: 'EmiU8AQkB2sswTxVB6aCmsAJftoowZGGDXuytm6X65R3' } },
      },
    })
    expect(extractProgramDataAddress(program)).toBe('EmiU8AQkB2sswTxVB6aCmsAJftoowZGGDXuytm6X65R3')

    const frozen = account({
      owner: BPF_LOADER_UPGRADEABLE,
      data: { parsed: { type: 'programData', info: { slot: 12, authority: null } } },
    })
    expect(extractProgramDataHeader(frozen)).toEqual({ slot: 12, authority: null })

    const upgradeable = account({
      owner: BPF_LOADER_UPGRADEABLE,
      data: {
        parsed: {
          type: 'programData',
          info: { slot: 99, authority: '5u7o2WGgHckh18opTfPsqKb8E3nhDKcReBrbzUeXg2n7' },
        },
      },
    })
    expect(extractProgramDataHeader(upgradeable)).toEqual({
      slot: 99,
      authority: '5u7o2WGgHckh18opTfPsqKb8E3nhDKcReBrbzUeXg2n7',
    })
  })

  it('reads a sliced base64 programData header', () => {
    const header = new Uint8Array(45)
    header[0] = 3
    header[4] = 12
    header[12] = 1
    const authority = decodeBase58('JADaUV8kvDpDbJr55wxXJHVaBS3VCj8thZZHjfeuCVLd')
    expect(authority).not.toBeNull()
    if (!authority) return
    header.set(authority, 13)
    const encoded = btoa(String.fromCharCode(...header))
    const parsed = extractProgramDataHeader(
      account({
        owner: BPF_LOADER_UPGRADEABLE,
        data: [encoded, 'base64'],
      }),
    )
    expect(parsed).toEqual({
      slot: 12,
      authority: 'JADaUV8kvDpDbJr55wxXJHVaBS3VCj8thZZHjfeuCVLd',
    })
  })
})

describe('authority classification', () => {
  it('classifies an on-curve System Program owner as a single wallet', () => {
    const report = classifyAuthorityAccount(
      '9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM',
      account({ owner: SYSTEM_PROGRAM }),
    )
    expect(report.kind).toBe('single-wallet')
    expect(report.summary).toContain('One wallet can rewrite')
  })

  it('classifies a missing on-curve authority account as single-wallet caution', () => {
    const report = classifyAuthorityAccount('9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM', null)
    expect(report.kind).toBe('single-wallet')
    expect(report.accountExists).toBe(false)
  })

  it('classifies an off-curve System-owned PDA as program-controlled', () => {
    const report = classifyAuthorityAccount(
      'JADaUV8kvDpDbJr55wxXJHVaBS3VCj8thZZHjfeuCVLd',
      account({ owner: SYSTEM_PROGRAM }),
    )
    expect(report.kind).toBe('off-curve-pda')
    expect(report.summary).toMatch(/PDA/)
    expect(report.summary).toMatch(/no private key/)
    expect(report.summary).not.toMatch(/One wallet can rewrite/)
  })

  it('classifies an off-curve null/unfunded PDA as program-controlled', () => {
    const report = classifyAuthorityAccount('551FBXSXdhcRDDkdcb3ThDRg84Mwe5Zs6YjJ1EEoyzBp', null)
    expect(report.kind).toBe('off-curve-pda')
    expect(report.accountExists).toBe(false)
    expect(report.summary).toMatch(/verify which program or multisig controls it/)
  })

  it('recognizes Squads v3, Squads v4, and SPL Governance owners', () => {
    expect(
      classifyAuthorityAccount('Auth1111111111111111111111111111111111111', account({ owner: SQUADS_V4 }))
        .kind,
    ).toBe('recognized-squads-v4')
    expect(
      classifyAuthorityAccount('Auth1111111111111111111111111111111111111', account({ owner: SQUADS_V3 }))
        .recognizedName,
    ).toBe('Squads v3')
    expect(
      classifyAuthorityAccount(
        'Auth1111111111111111111111111111111111111',
        account({ owner: SPL_GOVERNANCE }),
      ).kind,
    ).toBe('recognized-spl-governance')
  })

  it('uses honest generic wording for other program-controlled admins', () => {
    const report = classifyAuthorityAccount(
      '5u7o2WGgHckh18opTfPsqKb8E3nhDKcReBrbzUeXg2n7',
      account({ owner: 'MarBmsSgKXdrN1egZf5sqe1TMai9K1rChYNDJgjq7aD' }),
    )
    expect(report.kind).toBe('program-controlled')
    expect(report.summary).toContain('often a multisig or governance')
    expect(report.summary).not.toMatch(/proven multisig/i)
  })
})

describe('non-program accounts', () => {
  it('explains wallets, mints, and token accounts in plain English', () => {
    expect(describeNonProgram(account({ owner: SYSTEM_PROGRAM }))).toMatch(/wallet/i)
    expect(
      describeNonProgram(
        account({
          owner: 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA',
          data: { parsed: { type: 'mint', info: {} } },
        }),
      ),
    ).toMatch(/token mint/i)
    expect(
      describeNonProgram(
        account({
          owner: 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA',
          data: { parsed: { type: 'account', info: {} } },
        }),
      ),
    ).toMatch(/token account/i)
  })
})

