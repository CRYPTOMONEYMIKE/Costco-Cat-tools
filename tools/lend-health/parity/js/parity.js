import { readFileSync } from "fs";
import { analyzePosition } from "./src/health";
import { filterActiveBorrowPositions } from "./src/positions";
const files = process.argv.slice(2);
for (const f of files) {
    const positions = JSON.parse(readFileSync(f, "utf8"));
    const hs = filterActiveBorrowPositions(positions).map(analyzePosition);
    for (const h of hs)
        console.log(JSON.stringify({ file: f, vault: h.vault.id, band: h.verdict.band, label: h.verdict.label, ltvPct: h.ltvPct, drop: h.dropBuffer, liqUsd: h.liquidationPriceUsd, liqOracle: h.liquidationOracle, penalty: h.liquidationPenaltyPct, correlated: h.correlated, summary: h.summary, stress: h.stress }));
}
