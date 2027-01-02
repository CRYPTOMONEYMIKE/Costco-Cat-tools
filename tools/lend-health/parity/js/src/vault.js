const SOL_LIKE = new Set([
    "SOL",
    "WSOL",
    "JUPSOL",
    "JITOSOL",
    "MSOL",
    "INF",
    "FWDSOL",
    "DFDVSOL",
    "JAPANSOL",
    "RKUSOL",
    "BSOL",
    "HSOL",
    "JSOL",
    "LAINESOL",
    "EDGESOL",
]);
const STABLES = new Set(["USDC", "USDT", "USDG", "USDS", "JUPUSD", "USDGO", "PYUSD", "USDE", "UXD", "EURC"]);
const BTC_LIKE = new Set(["CBBTC", "WBTC", "XBTC", "LBTC", "ZBTC", "TBTC"]);
export function tokenSymbol(token) {
    return token.uiSymbol || token.symbol;
}
function normalize(symbol) {
    return symbol.replace(/[^a-zA-Z0-9]/g, "").toUpperCase();
}
function isSolLike(symbol) {
    const key = normalize(symbol);
    return SOL_LIKE.has(key) || key.endsWith("SOL") || key.startsWith("NS");
}
export function isCorrelatedVault(vault) {
    if (vault.metadata?.pegged)
        return true;
    const collateral = tokenSymbol(vault.supplyToken);
    const debt = tokenSymbol(vault.borrowToken);
    const left = normalize(collateral);
    const right = normalize(debt);
    if (left === right)
        return true;
    if ((left === "SOL" || left === "WSOL") && (right === "SOL" || right === "WSOL"))
        return true;
    if (isSolLike(collateral) && isSolLike(debt))
        return true;
    if (STABLES.has(left) && STABLES.has(right))
        return true;
    if (BTC_LIKE.has(left) && BTC_LIKE.has(right))
        return true;
    return false;
}
export function visibleVaults(vaults) {
    return vaults
        .filter((vault) => !vault.metadata?.hidden)
        .slice()
        .sort((a, b) => {
        const left = `${tokenSymbol(a.supplyToken)}/${tokenSymbol(a.borrowToken)}`;
        const right = `${tokenSymbol(b.supplyToken)}/${tokenSymbol(b.borrowToken)}`;
        return left.localeCompare(right) || a.id - b.id;
    });
}
export function vaultLabel(vault) {
    return `${tokenSymbol(vault.supplyToken)} / ${tokenSymbol(vault.borrowToken)} · vault ${vault.id}`;
}
