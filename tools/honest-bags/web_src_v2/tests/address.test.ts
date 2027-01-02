import { describe, expect, it } from 'vitest';
import { decodeBase58, encodeBase58, isPublicKeyBytes } from '../src/lib/base58';
import { extractAddressCandidate, isValidPublicAddress } from '../src/lib/address';
import { inspectWalletInput } from '../src/lib/secretGuard';

const USDC = 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v';
const SYSTEM = '11111111111111111111111111111111';

describe('base58 and Solscan parsing', () => {
  it('round-trips a 32-byte public key', () => {
    const decoded = decodeBase58(USDC);
    expect(decoded).not.toBeNull();
    expect(decoded?.length).toBe(32);
    expect(encodeBase58(decoded!)).toBe(USDC);
  });

  it('treats the system program id as a 32-byte key', () => {
    expect(isPublicKeyBytes(SYSTEM)).toBe(true);
    expect(decodeBase58(SYSTEM)?.length).toBe(32);
  });

  it('rejects addresses with invalid base58 characters', () => {
    expect(decodeBase58('0OIl' + USDC.slice(4))).toBeNull();
    expect(isValidPublicAddress('not-a-key')).toBe(false);
  });

  it('rejects a base58 string that is not 32 bytes', () => {
    expect(isValidPublicAddress('abc')).toBe(false);
    expect(inspectWalletInput('abc').ok).toBe(false);
  });

  it('parses a Solscan account URL', () => {
    expect(extractAddressCandidate(`https://solscan.io/account/${USDC}`)).toBe(USDC);
    const result = inspectWalletInput(`https://solscan.io/account/${USDC}`);
    expect(result).toEqual({ ok: true, address: USDC });
  });

  it('parses Solscan URLs with query strings, hashes, and missing protocol', () => {
    expect(extractAddressCandidate(`https://solscan.io/account/${USDC}?cluster=mainnet`)).toBe(USDC);
    expect(extractAddressCandidate(`solscan.io/account/${USDC}#tokentxns`)).toBe(USDC);
    expect(extractAddressCandidate(`https://www.solscan.io/account/${USDC}/`)).toBe(USDC);
  });

  it('trims whitespace around a valid address', () => {
    expect(inspectWalletInput(`  ${USDC}  `)).toEqual({ ok: true, address: USDC });
  });

  it('parses a Solscan token URL', () => {
    expect(extractAddressCandidate(`https://solscan.io/token/${USDC}`)).toBe(USDC);
    expect(extractAddressCandidate(`https://solscan.io/token/${USDC}?cluster=mainnet`)).toBe(USDC);
    expect(inspectWalletInput(`https://solscan.io/token/${USDC}`)).toEqual({ ok: true, address: USDC });
  });
});
