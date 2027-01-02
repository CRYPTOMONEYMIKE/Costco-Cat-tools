import { describe, expect, it, vi } from 'vitest'
import { analyzeProgram } from './analyze.ts'
import {
  BPF_LOADER_2,
  BPF_LOADER_UPGRADEABLE,
  SQUADS_V4,
  SYSTEM_PROGRAM,
} from './constants.ts'
import { SolanaRpcClient } from './rpc.ts'
import type { AccountSnapshot } from './types.ts'

const PROGRAM_ID = 'SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf'
const PROGRAM_DATA = 'Fy3YMJCvwbAXUgUM5b91ucUVA3jYzwWLHL3MwBqKsh8n'
const ON_CURVE_WALLET = '9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM'
const JUPITER_LOCK_PDA = 'JADaUV8kvDpDbJr55wxXJHVaBS3VCj8thZZHjfeuCVLd'
const MARINADE_NULL_PDA = '551FBXSXdhcRDDkdcb3ThDRg84Mwe5Zs6YjJ1EEoyzBp'

function jsonResponse(result: unknown): Response {
  return new Response(JSON.stringify({ jsonrpc: '2.0', id: 1, result }), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

function accountValue(account: AccountSnapshot | null) {
  return { context: { slot: 1 }, value: account }
}

describe('analyzeProgram live classification', () => {
  it('reports Immutable when programData authority is null', async () => {
    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as { method: string; params: unknown[] }
      if (body.method === 'getBlockTime') return jsonResponse(1710000000)
      const pubkey = body.params[0]
      if (pubkey === PROGRAM_ID) {
        return jsonResponse(
          accountValue({
            executable: true,
            owner: BPF_LOADER_UPGRADEABLE,
            lamports: 1,
            data: { parsed: { type: 'program', info: { programData: PROGRAM_DATA } } },
          }),
        )
      }
      return jsonResponse(
        accountValue({
          executable: false,
          owner: BPF_LOADER_UPGRADEABLE,
          lamports: 1,
          data: { parsed: { type: 'programData', info: { slot: 302582236, authority: null } } },
        }),
      )
    })

    const result = await analyzeProgram(PROGRAM_ID, {
      rpc: new SolanaRpcClient({ fetchImpl }),
      signal: new AbortController().signal,
    })
    expect(result.ok).toBe(true)
    if (result.ok) {
      expect(result.verdict).toBe('immutable')
      expect(result.title).toBe('Immutable (Frozen Forever)')
    }
  })

  it('reports a non-upgradeable BPF loader as Immutable', async () => {
    const fetchImpl = vi.fn(async () =>
      jsonResponse(
        accountValue({
          executable: true,
          owner: BPF_LOADER_2,
          lamports: 1,
          data: ['', 'base64'],
        }),
      ),
    )
    const result = await analyzeProgram(PROGRAM_ID, {
      rpc: new SolanaRpcClient({ fetchImpl }),
      signal: new AbortController().signal,
    })
    expect(result.ok && result.verdict).toBe('immutable')
  })

  it('classifies a Squads-owned authority as program-controlled', async () => {
    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as { method: string; params: unknown[] }
      if (body.method === 'getBlockTime') return jsonResponse(1710000000)
      const pubkey = body.params[0]
      if (pubkey === PROGRAM_ID) {
        return jsonResponse(
          accountValue({
            executable: true,
            owner: BPF_LOADER_UPGRADEABLE,
            lamports: 1,
            data: { parsed: { type: 'program', info: { programData: PROGRAM_DATA } } },
          }),
        )
      }
      if (pubkey === PROGRAM_DATA) {
        return jsonResponse(
          accountValue({
            executable: false,
            owner: BPF_LOADER_UPGRADEABLE,
            lamports: 1,
            data: { parsed: { type: 'programData', info: { slot: 10, authority: ON_CURVE_WALLET } } },
          }),
        )
      }
      return jsonResponse(
        accountValue({
          executable: false,
          owner: SQUADS_V4,
          lamports: 1,
          data: { parsed: { type: 'whatever', info: {} } },
        }),
      )
    })

    const result = await analyzeProgram(PROGRAM_ID, {
      rpc: new SolanaRpcClient({ fetchImpl }),
      signal: new AbortController().signal,
    })
    expect(result.ok).toBe(true)
    if (result.ok) {
      expect(result.verdict).toBe('upgradeable-program')
      expect(result.authority?.kind).toBe('recognized-squads-v4')
    }
  })

  it('classifies an on-curve System Program authority as a single wallet', async () => {
    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as { method: string; params: unknown[] }
      if (body.method === 'getBlockTime') return jsonResponse(1710000000)
      const pubkey = body.params[0]
      if (pubkey === PROGRAM_ID) {
        return jsonResponse(
          accountValue({
            executable: true,
            owner: BPF_LOADER_UPGRADEABLE,
            lamports: 1,
            data: { parsed: { type: 'program', info: { programData: PROGRAM_DATA } } },
          }),
        )
      }
      if (pubkey === PROGRAM_DATA) {
        return jsonResponse(
          accountValue({
            executable: false,
            owner: BPF_LOADER_UPGRADEABLE,
            lamports: 1,
            data: { parsed: { type: 'programData', info: { slot: 10, authority: ON_CURVE_WALLET } } },
          }),
        )
      }
      return jsonResponse(
        accountValue({
          executable: false,
          owner: SYSTEM_PROGRAM,
          lamports: 1,
          data: ['', 'base64'],
        }),
      )
    })

    const result = await analyzeProgram(PROGRAM_ID, {
      rpc: new SolanaRpcClient({ fetchImpl }),
      signal: new AbortController().signal,
    })
    expect(result.ok && result.verdict).toBe('upgradeable-wallet')
  })

  it('classifies an off-curve System-owned PDA as program-controlled', async () => {
    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as { method: string; params: unknown[] }
      if (body.method === 'getBlockTime') return jsonResponse(1710000000)
      const pubkey = body.params[0]
      if (pubkey === PROGRAM_ID) {
        return jsonResponse(
          accountValue({
            executable: true,
            owner: BPF_LOADER_UPGRADEABLE,
            lamports: 1,
            data: { parsed: { type: 'program', info: { programData: PROGRAM_DATA } } },
          }),
        )
      }
      if (pubkey === PROGRAM_DATA) {
        return jsonResponse(
          accountValue({
            executable: false,
            owner: BPF_LOADER_UPGRADEABLE,
            lamports: 1,
            data: { parsed: { type: 'programData', info: { slot: 10, authority: JUPITER_LOCK_PDA } } },
          }),
        )
      }
      return jsonResponse(
        accountValue({
          executable: false,
          owner: SYSTEM_PROGRAM,
          lamports: 1,
          data: ['', 'base64'],
        }),
      )
    })

    const result = await analyzeProgram(PROGRAM_ID, {
      rpc: new SolanaRpcClient({ fetchImpl }),
      signal: new AbortController().signal,
    })
    expect(result.ok).toBe(true)
    if (result.ok) {
      expect(result.verdict).toBe('upgradeable-program')
      expect(result.title).toBe('Upgradeable (Program-Controlled Admin)')
      expect(result.authority?.kind).toBe('off-curve-pda')
    }
  })

  it('classifies an off-curve null PDA authority as program-controlled', async () => {
    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as { method: string; params: unknown[] }
      if (body.method === 'getBlockTime') return jsonResponse(1710000000)
      const pubkey = body.params[0]
      if (pubkey === PROGRAM_ID) {
        return jsonResponse(
          accountValue({
            executable: true,
            owner: BPF_LOADER_UPGRADEABLE,
            lamports: 1,
            data: { parsed: { type: 'program', info: { programData: PROGRAM_DATA } } },
          }),
        )
      }
      if (pubkey === PROGRAM_DATA) {
        return jsonResponse(
          accountValue({
            executable: false,
            owner: BPF_LOADER_UPGRADEABLE,
            lamports: 1,
            data: { parsed: { type: 'programData', info: { slot: 10, authority: MARINADE_NULL_PDA } } },
          }),
        )
      }
      return jsonResponse(accountValue(null))
    })

    const result = await analyzeProgram(PROGRAM_ID, {
      rpc: new SolanaRpcClient({ fetchImpl }),
      signal: new AbortController().signal,
    })
    expect(result.ok && result.verdict).toBe('upgradeable-program')
    if (result.ok) expect(result.authority?.kind).toBe('off-curve-pda')
  })

  it('explains a token mint as not a program', async () => {
    const fetchImpl = vi.fn(async () =>
      jsonResponse(
        accountValue({
          executable: false,
          owner: 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA',
          lamports: 1,
          data: { parsed: { type: 'mint', info: {} } },
        }),
      ),
    )
    const result = await analyzeProgram('EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v', {
      rpc: new SolanaRpcClient({ fetchImpl }),
      signal: new AbortController().signal,
    })
    expect(result.ok).toBe(true)
    if (result.ok) {
      expect(result.verdict).toBe('not-program')
      expect(result.kidSummary).toMatch(/token mint/i)
    }
  })
})

