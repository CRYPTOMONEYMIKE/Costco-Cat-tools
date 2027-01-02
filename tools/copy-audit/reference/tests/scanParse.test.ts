import { describe, expect, it } from 'vitest'
import { eventsFromTransaction, normalizeTransaction } from '../src/lib/solanaScan'

const WALLET = 'Wallet1111111111111111111111111111111111111'

describe('live scan parsing', () => {
  it('classifies a SOL-for-token buy from balance deltas', () => {
    const raw = {
      slot: 99,
      blockTime: 1_700_000_000,
      meta: {
        err: null,
        fee: 5000,
        preBalances: [2_000_000_000, 1],
        postBalances: [999_995_000, 1],
        preTokenBalances: [],
        postTokenBalances: [
          {
            mint: 'TokenMint111111111111111111111111111111111',
            owner: WALLET,
            uiTokenAmount: { uiAmount: 25, decimals: 6 },
          },
        ],
      },
      transaction: {
        message: {
          accountKeys: [{ pubkey: WALLET }, { pubkey: 'Other11111111111111111111111111111111111111' }],
        },
      },
    }
    const parsed = normalizeTransaction('sig', raw)
    expect(parsed).not.toBeNull()
    const events = eventsFromTransaction(parsed!, WALLET, 150)
    expect(events).toHaveLength(1)
    expect(events[0]?.side).toBe('buy')
    expect(events[0]?.tokenAmount).toBe(25)
    expect(events[0]?.quoteUsd).toBeGreaterThan(100)
  })

  it('classifies a USDC-quoted token sell', () => {
    const raw = {
      slot: 101,
      blockTime: 1_700_000_200,
      meta: {
        err: null,
        fee: 5000,
        preBalances: [1_000_000_000],
        postBalances: [999_995_000],
        preTokenBalances: [
          { mint: 'TokenMint111111111111111111111111111111111', owner: WALLET, uiTokenAmount: { uiAmount: 10, decimals: 6 } },
          { mint: 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v', owner: WALLET, uiTokenAmount: { uiAmount: 100, decimals: 6 } },
        ],
        postTokenBalances: [
          { mint: 'TokenMint111111111111111111111111111111111', owner: WALLET, uiTokenAmount: { uiAmount: 4, decimals: 6 } },
          { mint: 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v', owner: WALLET, uiTokenAmount: { uiAmount: 130, decimals: 6 } },
        ],
      },
      transaction: { message: { accountKeys: [{ pubkey: WALLET }] } },
    }
    const parsed = normalizeTransaction('sig3', raw)
    const events = eventsFromTransaction(parsed!, WALLET, 150)
    expect(events[0]?.side).toBe('sell')
    expect(events[0]?.quoteUsd).toBeCloseTo(30, 5)
  })

  it('classifies a token receipt with no quote spend as a transfer in', () => {
    const raw = {
      slot: 100,
      blockTime: 1_700_000_100,
      meta: {
        err: null,
        fee: 5000,
        preBalances: [1_000_000_000],
        postBalances: [999_995_000],
        preTokenBalances: [],
        postTokenBalances: [
          {
            mint: 'GiftMint1111111111111111111111111111111111',
            owner: WALLET,
            uiTokenAmount: { uiAmount: 9, decimals: 0 },
          },
        ],
      },
      transaction: {
        message: { accountKeys: [{ pubkey: WALLET }] },
      },
    }
    const parsed = normalizeTransaction('sig2', raw)
    const events = eventsFromTransaction(parsed!, WALLET, 150)
    expect(events[0]?.side).toBe('transfer_in')
  })
})
