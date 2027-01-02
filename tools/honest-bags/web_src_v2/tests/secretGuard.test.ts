import { describe, expect, it } from 'vitest';
import { encodeBase58 } from '../src/lib/base58';
import {
  inspectMintInput,
  inspectWalletInput,
  looksLikeJsonByteArray,
  looksLikePrivateKey,
  looksLikeSeedPhrase,
} from '../src/lib/secretGuard';
import { SECRET_WARNING } from '../src/constants';

const VALID_WALLET = 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v';

function fakeSecretKey(): string {
  const bytes = new Uint8Array(64);
  for (let i = 0; i < 64; i += 1) bytes[i] = (i * 7 + 13) % 256;
  return encodeBase58(bytes);
}

describe('secret guard', () => {
  it('accepts a valid public wallet address', () => {
    const result = inspectWalletInput(VALID_WALLET);
    expect(result).toEqual({ ok: true, address: VALID_WALLET });
  });

  it('rejects a 12-word seed phrase before any network use', () => {
    const phrase =
      'abandon ability able about above absent absorb abstract absurd abuse access accident';
    expect(looksLikeSeedPhrase(phrase)).toBe(true);
    const result = inspectWalletInput(phrase);
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.kind).toBe('secret');
      expect(result.message).toBe(SECRET_WARNING);
      expect(result.message.toLowerCase()).toContain('never paste');
    }
  });

  it('rejects a 24-word seed phrase with mixed case and extra spaces', () => {
    const words = Array.from({ length: 24 }, (_, i) => (i % 2 === 0 ? 'Alpha' : 'bravo'));
    const phrase = `  ${words.join('   ')}  `;
    const result = inspectWalletInput(phrase);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.kind).toBe('secret');
  });

  it('rejects other BIP39 lengths such as 18 words', () => {
    const phrase = Array.from({ length: 18 }, () => 'ripple').join(' ');
    expect(inspectWalletInput(phrase).ok).toBe(false);
  });

  it('does not treat an 11-word sentence as a seed phrase', () => {
    const phrase = 'this is not a seed phrase just some random words here';
    expect(looksLikeSeedPhrase(phrase)).toBe(false);
    const result = inspectWalletInput(phrase);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.kind).toBe('invalid');
  });

  it('rejects a 64-byte base58 private key', () => {
    const secret = fakeSecretKey();
    expect(secret.length).toBeGreaterThanOrEqual(87);
    expect(secret.length).toBeLessThanOrEqual(88);
    expect(looksLikePrivateKey(secret)).toBe(true);
    const result = inspectWalletInput(secret);
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.kind).toBe('secret');
      expect(result.message).toContain('private key');
    }
  });

  it('rejects 87-88 character base58 strings even before decode confirmation', () => {
    const eightySeven = '1'.repeat(87);
    expect(looksLikePrivateKey(eightySeven)).toBe(true);
    expect(inspectWalletInput(eightySeven).ok).toBe(false);
  });

  it('rejects JSON byte arrays', () => {
    const json = '[12, 45, 7, 8, 9, 10, 11, 12, 13]';
    expect(looksLikeJsonByteArray(json)).toBe(true);
    const result = inspectWalletInput(json);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.kind).toBe('secret');
  });

  it('rejects a 64-number keypair JSON array', () => {
    const json = `[${Array.from({ length: 64 }, (_, i) => i).join(', ')}]`;
    expect(inspectWalletInput(json).ok).toBe(false);
    if (!inspectWalletInput(json).ok) {
      expect(inspectWalletInput(json)).toMatchObject({ kind: 'secret' });
    }
  });

  it('rejects 128-character hex secrets', () => {
    const hex = 'ab'.repeat(64);
    expect(looksLikePrivateKey(hex)).toBe(true);
    expect(inspectWalletInput(`0x${hex}`).ok).toBe(false);
  });

  it('rejects 64-character hex private keys and raw 32-byte seeds', () => {
    const hex = 'cd'.repeat(32);
    expect(hex).toHaveLength(64);
    expect(looksLikePrivateKey(hex)).toBe(true);
    expect(inspectWalletInput(hex)).toMatchObject({ ok: false, kind: 'secret' });
    expect(inspectWalletInput(`0x${hex}`)).toMatchObject({ ok: false, kind: 'secret' });
    expect(inspectMintInput(hex)).toMatchObject({ ok: false, kind: 'secret' });
  });

  it('rejects PEM, xprv, and nsec1 secret prefixes', () => {
    const pem = ['-----BEGIN', 'PRIVATE', 'KEY-----', 'dGVzdA==', '-----END', 'PRIVATE', 'KEY-----'].join(' ');
    expect(looksLikePrivateKey(pem)).toBe(true);
    expect(inspectWalletInput(pem)).toMatchObject({ ok: false, kind: 'secret' });
    expect(inspectWalletInput(['x', 'prv', '9s21ZrQH143K3testfixtureonly'].join(''))).toMatchObject({
      ok: false,
      kind: 'secret',
    });
    expect(inspectWalletInput(['n', 'sec1', 'testfixtureonlyvalue'].join(''))).toMatchObject({
      ok: false,
      kind: 'secret',
    });
  });

  it('rejects empty input as invalid, not as a secret', () => {
    const result = inspectWalletInput('   ');
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.kind).toBe('invalid');
  });

  it('applies the same secret checks to token mints', () => {
    const phrase =
      'abandon ability able about above absent absorb abstract absurd abuse access accident';
    const result = inspectMintInput(phrase);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.kind).toBe('secret');
  });
});
