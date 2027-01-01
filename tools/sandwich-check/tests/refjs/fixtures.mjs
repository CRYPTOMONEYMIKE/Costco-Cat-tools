import { USDC_MINT, WSOL_MINT } from "./constants.mjs";
export const DEMO_TOKEN = "TokenMint111111111111111111111111111111111";
export const DEMO_POOL = "PoolAccount1111111111111111111111111111111";
export const DEMO_VAULT_TOKEN = "VaultToken11111111111111111111111111111111";
export const DEMO_VAULT_QUOTE = "VaultQuote11111111111111111111111111111111";
export const DEMO_ATTACKER = "AttackerWallet11111111111111111111111111111";
export const DEMO_VICTIM = "VictimWallet111111111111111111111111111111";
export const DEMO_OTHER = "OtherTrader1111111111111111111111111111111";
export const DEMO_ARB = "ArbBotWallet111111111111111111111111111111";
export const SIG_FRONT = "FrontRunSig111111111111111111111111111111111111111111111111111111111111111111111111";
export const SIG_VICTIM = "VictimTxSig111111111111111111111111111111111111111111111111111111111111111111111111";
export const SIG_BACK = "BackRunSig1111111111111111111111111111111111111111111111111111111111111111111111111";
export const SIG_CLEAN = "CleanSwapSig11111111111111111111111111111111111111111111111111111111111111111111111";
export const SIG_ARB = "ArbTxSig111111111111111111111111111111111111111111111111111111111111111111111111111";
export const SIG_ROUTE = "RouteTxSig1111111111111111111111111111111111111111111111111111111111111111111111111";
function delta(account, owner, mint, deltaUi) {
    return { account, owner, mint, deltaUi, decimals: mint === WSOL_MINT ? 9 : 6 };
}
export function makeSwapTx(args) {
    const tokenMint = args.tokenMint ?? DEMO_TOKEN;
    const vaultToken = args.vaultToken ?? DEMO_VAULT_TOKEN;
    const vaultQuote = args.vaultQuote ?? DEMO_VAULT_QUOTE;
    const tokenSign = args.direction === "buy" ? 1 : -1;
    const quoteSign = args.direction === "buy" ? -1 : 1;
    const tokenDeltas = [
        delta(`${args.trader}-ata`, args.trader, tokenMint, tokenSign * args.tokenAmount),
        delta(vaultToken, DEMO_POOL, tokenMint, -tokenSign * args.tokenAmount),
        delta(vaultQuote, DEMO_POOL, WSOL_MINT, -quoteSign * args.quoteSol),
        ...(args.extraDeltas ?? []),
    ];
    return {
        signature: args.signature,
        index: args.index,
        success: true,
        feePayer: args.trader,
        signers: [args.trader],
        accountKeys: [args.trader, vaultToken, vaultQuote, DEMO_POOL],
        feeLamports: 5000,
        solDeltaLamports: {
            [args.trader]: Math.round(quoteSign * args.quoteSol * 1e9),
        },
        tokenDeltas,
    };
}
export function makeSandwichBlock() {
    const filler = (index) => ({
        signature: `Filler${index}111111111111111111111111111111111111111111111111111111111111111`,
        index,
        success: true,
        feePayer: DEMO_OTHER,
        signers: [DEMO_OTHER],
        accountKeys: [DEMO_OTHER],
        feeLamports: 5000,
        solDeltaLamports: { [DEMO_OTHER]: -5000 },
        tokenDeltas: [],
    });
    const transactions = [];
    for (let i = 0; i < 700; i += 1)
        transactions.push(filler(i));
    transactions[491] = makeSwapTx({
        signature: SIG_FRONT,
        index: 491,
        trader: DEMO_ATTACKER,
        direction: "buy",
        tokenAmount: 1000,
        quoteSol: 1.0,
    });
    transactions[495] = makeSwapTx({
        signature: SIG_VICTIM,
        index: 495,
        trader: DEMO_VICTIM,
        direction: "buy",
        tokenAmount: 400,
        quoteSol: 0.45,
    });
    transactions[647] = makeSwapTx({
        signature: SIG_BACK,
        index: 647,
        trader: DEMO_ATTACKER,
        direction: "sell",
        tokenAmount: 1000,
        quoteSol: 1.103,
    });
    return { slot: 284_991_337, transactions, complete: true };
}
export function makeCleanBlock() {
    return {
        slot: 284_991_100,
        complete: true,
        transactions: [
            makeSwapTx({
                signature: SIG_CLEAN,
                index: 12,
                trader: DEMO_VICTIM,
                direction: "buy",
                tokenAmount: 250,
                quoteSol: 0.2,
            }),
            makeSwapTx({
                signature: SIG_ARB,
                index: 18,
                trader: DEMO_OTHER,
                direction: "sell",
                tokenAmount: 80,
                quoteSol: 0.07,
            }),
        ],
    };
}
export function makeArbNoiseBlock() {
    const victim = makeSwapTx({
        signature: SIG_VICTIM,
        index: 5,
        trader: DEMO_VICTIM,
        direction: "buy",
        tokenAmount: 300,
        quoteSol: 0.3,
    });
    const arb = {
        signature: SIG_ARB,
        index: 3,
        success: true,
        feePayer: DEMO_ARB,
        signers: [DEMO_ARB],
        accountKeys: [DEMO_ARB, "VaultA", "VaultB"],
        feeLamports: 5000,
        solDeltaLamports: { [DEMO_ARB]: 20_000_000 },
        tokenDeltas: [
            delta("VaultA", "PoolA", DEMO_TOKEN, -500),
            delta("VaultB", "PoolB", DEMO_TOKEN, 500),
            delta("ArbAta", DEMO_ARB, DEMO_TOKEN, 0.0000001),
        ],
    };
    const route = {
        signature: SIG_ROUTE,
        index: 8,
        success: true,
        feePayer: DEMO_OTHER,
        signers: [DEMO_OTHER],
        accountKeys: [DEMO_OTHER],
        feeLamports: 5000,
        solDeltaLamports: { [DEMO_OTHER]: 10_000_000 },
        tokenDeltas: [
            delta("UsdcAta", DEMO_OTHER, USDC_MINT, -25),
            delta("WsolAta", DEMO_OTHER, WSOL_MINT, 0.16),
        ],
    };
    return {
        slot: 42,
        complete: true,
        transactions: [arb, victim, route],
    };
}
export function makeOutOfOrderBlock() {
    return {
        slot: 99,
        complete: true,
        transactions: [
            makeSwapTx({
                signature: SIG_BACK,
                index: 1,
                trader: DEMO_ATTACKER,
                direction: "sell",
                tokenAmount: 1000,
                quoteSol: 1.103,
            }),
            makeSwapTx({
                signature: SIG_VICTIM,
                index: 2,
                trader: DEMO_VICTIM,
                direction: "buy",
                tokenAmount: 400,
                quoteSol: 0.45,
            }),
            makeSwapTx({
                signature: SIG_FRONT,
                index: 3,
                trader: DEMO_ATTACKER,
                direction: "buy",
                tokenAmount: 1000,
                quoteSol: 1.0,
            }),
        ],
    };
}
export function makeSellSandwichBlock() {
    return {
        slot: 55,
        complete: true,
        transactions: [
            makeSwapTx({
                signature: SIG_FRONT,
                index: 2,
                trader: DEMO_ATTACKER,
                direction: "sell",
                tokenAmount: 1000,
                quoteSol: 1.103,
            }),
            makeSwapTx({
                signature: SIG_VICTIM,
                index: 4,
                trader: DEMO_VICTIM,
                direction: "sell",
                tokenAmount: 400,
                quoteSol: 0.4,
            }),
            makeSwapTx({
                signature: SIG_BACK,
                index: 7,
                trader: DEMO_ATTACKER,
                direction: "buy",
                tokenAmount: 1000,
                quoteSol: 1.0,
            }),
        ],
    };
}
export function makeIncompleteBlock() {
    return {
        slot: 77,
        complete: false,
        transactions: [
            makeSwapTx({
                signature: SIG_VICTIM,
                index: 4,
                trader: DEMO_VICTIM,
                direction: "buy",
                tokenAmount: 100,
                quoteSol: 0.1,
            }),
        ],
    };
}
