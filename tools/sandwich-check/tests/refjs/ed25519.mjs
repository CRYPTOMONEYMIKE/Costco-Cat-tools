// tweetnacl replacement for the reference copy (tweetnacl is not vendored here): Node's built-in Ed25519 derives the
// same RFC 8032 public key from a 32-byte seed, so isSolanaSecretKeyBytes behaves identically.
import { createPrivateKey, createPublicKey } from "node:crypto";
const PKCS8_PREFIX = Buffer.from("302e020100300506032b657004220420", "hex");
export function isSolanaSecretKeyBytes(bytes) {
  if (bytes.length !== 64) return false;
  const seed = Buffer.from(bytes.slice(0, 32));
  const key = createPrivateKey({ key: Buffer.concat([PKCS8_PREFIX, seed]), format: "der", type: "pkcs8" });
  const spki = createPublicKey(key).export({ format: "der", type: "spki" });
  const derived = spki.subarray(spki.length - 32);
  return Buffer.compare(derived, Buffer.from(bytes.slice(32))) === 0;
}
