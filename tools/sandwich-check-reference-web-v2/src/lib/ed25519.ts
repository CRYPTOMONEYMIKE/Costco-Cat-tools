import nacl from "tweetnacl";

/** True when 64 bytes are a Solana secret key: seed || matching public key. */
export function isSolanaSecretKeyBytes(bytes: Uint8Array): boolean {
  if (bytes.length !== 64) return false;
  const seed = bytes.slice(0, 32);
  const publicKey = bytes.slice(32);
  const derived = nacl.sign.keyPair.fromSeed(seed).publicKey;
  if (derived.length !== publicKey.length) return false;
  let diff = 0;
  for (let i = 0; i < derived.length; i += 1) {
    diff |= derived[i]! ^ publicKey[i]!;
  }
  return diff === 0;
}

