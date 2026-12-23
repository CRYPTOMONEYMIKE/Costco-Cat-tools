import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";
import * as C from "../lib/checker.js";

export { C };
export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const read = (rel) => fs.readFileSync(path.join(ROOT, rel));

let db = null;
export async function getDb() {
  if (!db) {
    db = {
      phishing: C.makeIndex(read("data/phishing_hashes.bin")),
      paths: C.makeIndex(read("data/path_hashes.bin")),
      rules: JSON.parse(read("data/rules.json").toString("utf8")),
    };
  }
  return db;
}

/** Independent reference hash using node:crypto (not WebCrypto). */
export function refHash64(text) {
  return crypto.createHash("sha256").update(text, "utf8").digest().readBigUInt64BE(0);
}
