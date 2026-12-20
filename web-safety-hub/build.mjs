// Builds the single self-contained index.html from src/ (no dependencies).
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const dir = path.dirname(fileURLToPath(import.meta.url));
const r = (p) => fs.readFileSync(path.join(dir, p), "utf8");
const js = ["src/bip39.js", "src/data.js", "src/core.js", "src/ui.js"].map(r).join("\n");
if (/<\/script/i.test(js)) throw new Error("JS contains </script");
const html = r("src/template.html").replace("/*__CSS__*/", () => r("src/styles.css").trim()).replace("/*__JS__*/", () => js.trim());
fs.writeFileSync(path.join(dir, "index.html"), html);
console.log("built index.html", Buffer.byteLength(html), "bytes");
