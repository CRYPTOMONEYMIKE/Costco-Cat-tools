"""Deterministic parity fixtures for the Portfolio Rug-Exposure Scan port vs the v3 web TypeScript."""
import base64
import json
import os
import random  # noqa: S311  # nosec B311 - deterministic fixtures only

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(os.path.dirname(HERE), "reference", "src", "lib")

WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
ORCA = "orcaEKTdK7LKz57vaAYr9QeNsVEPfiu6QeMU1kektZE"
T22 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
SPL = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
WALLET = "4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS"


def mint_of(rng, i):
    return "".join(rng.choice(B58) for _ in range(43)) + B58[i % 58]


def presets():
    with open(os.path.join(os.path.dirname(HERE), "pscan", "presets_data.json"), encoding="utf-8") as f:
        return json.load(f)


def holding(mint, amount=100, program="spl", symbol="TKN", name="Token", **kw):
    h = {"mint": mint, "symbol": symbol, "name": name, "amount": amount, "decimals": 6, "program": program}
    h.update(kw)
    return h


def market(mint, price=1.0, liq=50000, resolved=True, symbol=None, name=None):
    return {"mint": mint, "priceUsd": price, "liquidityUsd": liq, "pairAddress": None, "dexId": "raydium",
            "symbol": symbol, "name": name, "url": "https://dexscreener.com/solana/x" if price is not None else None,
            "resolved": resolved}


def rug(mint, **kw):
    r = {"mint": mint, "available": True, "tokenProgram": SPL, "mintAuthority": None, "freezeAuthority": None,
         "lpLockedPct": None, "scoreNormalised": 5, "rugged": False, "risks": [], "topHolderPct": None,
         "top10Pct": None, "transferFeeBps": None, "permanentDelegate": None, "transferHook": None,
         "totalMarketLiquidity": None}
    r.update(kw)
    return r


def build():
    rng = random.Random(20261225)  # noqa: S311  # nosec B311 - deterministic fixtures only
    fx = {}
    pubs = [WALLET, USDC, WSOL, "", "abc", "1" * 32, "1" * 44, "z" * 44, "0" * 40, "O0Il" + WALLET[4:],
            "  " + WALLET + "  ", WALLET[:-1], "BP6yjffUDcZJv3HDZwZFxprvgG27oiDEXEXCyzyW3KaN",
            "11111111111111111111111111111111", "\u00a0" + USDC]
    pubs += [mint_of(rng, i) for i in range(20)]
    pubs += [mint_of(rng, i)[:rng.randint(30, 45)] for i in range(20)]
    fx["pubkeys"] = pubs

    # dust
    dust = []
    for _ in range(30):
        rows = []
        n = rng.randint(0, 45)
        for i in range(n):
            m = rng.choice([WSOL, USDC, JUP, ORCA] + [mint_of(rng, i)])
            amount = rng.choice([0, 0, 1e-7, 0.5, 3, 100, 1e6, -1])
            price = rng.choice([None, 0, 0.0001, 0.02, 1, 150])
            liq = rng.choice([None, 0, 100, 50000])
            val = None if price is None else amount * price
            rows.append(holding(m, amount, rng.choice(["spl", "token2022", "native"]),
                                rng.choice(["TKN", "CLAIM", "A" * 17, "Visit", "WWW."]),
                                rng.choice(["Token", "Free airdrop", "https://x.y", "Nice"]),
                                priceUsd=price, valueUsd=val, liquidityUsd=liq))
        dust.append({"holdings": rows, "max": rng.choice([28, 28, 5, 10])})
    fx["dust"] = dust
    fx["isdust"] = [h for c in dust for h in c["holdings"]][:400]

    # dexscreener
    dexbatch = []
    for _ in range(40):
        mints = [mint_of(rng, i) for i in range(rng.randint(1, 6))]
        pairs = []
        for m in mints:
            for _ in range(rng.randint(0, 3)):
                role = rng.choice(["base", "quote", "other"])
                p = {"chainId": rng.choice(["solana", "solana", "ethereum"]), "dexId": "raydium",
                     "pairAddress": "pair%d" % rng.randint(0, 99),
                     "url": "https://dexscreener.com/solana/p",
                     "priceUsd": rng.choice(["0.5", 1.2, None, "abc", ""]),
                     "liquidity": rng.choice([{"usd": rng.randint(0, 100000)}, None, {}]),
                     "baseToken": {"address": m if role == "base" else mint_of(rng, 7), "symbol": "SYM",
                                   "name": "Name"},
                     "quoteToken": {"address": m if role == "quote" else USDC}}
                pairs.append(p)
        payload = rng.choice([pairs, {"pairs": pairs}, {"pairs": None}, {}, None, "x"])
        dexbatch.append({"mints": mints, "payload": payload})
    fx["dexbatch"] = dexbatch
    fx["dexsingle"] = [{"mint": c["mints"][0], "payload": c["payload"]} for c in dexbatch]
    fx["chunks"] = [[]] + [[mint_of(rng, i % 9) for i in range(n)] for n in range(0, 30)]

    # rugcheck
    rugs = [{"mint": "m", "report": None}, {"mint": "m", "report": {}}, {"mint": "m", "report": {"risks": None}}]
    auth_values = [None, "", "11111111111111111111111111111111", WALLET, {"pubkey": WALLET},
                   {"authority": "11111111111111111111111111111111"}, {"lamports": 1}, 5]
    for k in range(80):
        rep = {
            "tokenProgram": rng.choice([SPL, T22, None]),
            "mintAuthority": rng.choice(auth_values),
            "freezeAuthority": rng.choice(auth_values),
            "token": rng.choice([None, {"mintAuthority": rng.choice(auth_values), "freezeAuthority": rng.choice(auth_values)}]),
            "lpLockedPct": rng.choice([None, 0, 12.5, 100, "50"]),
            "score_normalised": rng.choice([None, 0, 39, 40, 88]),
            "rugged": rng.choice([True, False, None]),
            "risks": rng.choice([None, [], [{"name": "Mint Authority", "description": "enabled"}],
                                 [{"name": "Mint authority disabled"}],
                                 [{"name": "Freeze Authority"}], [{"name": "LP Unlocked"}],
                                 [{"name": "Low liquidity", "description": "Liquidity removed"}],
                                 [{"name": "Mutable metadata"}], [{"name": "Top holder", "value": "60%"}],
                                 [{"name": "Transfer fee", "description": "2.5%"}], [{"name": "Transfer fee"}],
                                 [{"name": "Permanent Delegate"}], [{"name": "Transfer Hook"}],
                                 [{"name": "Rugged"}], [{}]]),
            "topHolders": rng.choice([None, [], [{"pct": 45}], [{"pct": 10}] * 12, [{"pct": None}, {"pct": 5}]]),
            "transferFee": rng.choice([None, 0, 250, {"feeBps": 800}, {"pct": 1.5}, {"pct": 0.125}, "3"]),
            "token_extensions": rng.choice([None, {}, {"permanentDelegate": WALLET},
                                           {"permanentDelegate": {"delegate": WALLET}},
                                           {"transferHook": {"programId": WALLET}},
                                           {"transfer_hook": ""}, {"PermanentDelegate": None}]),
            "markets": rng.choice([None, [], [{"lp": {"lpLockedPct": 20, "baseUSD": 100, "quoteUSD": 50}},
                                              {"lp": {"lpLockedPct": 90, "baseUSD": 1000}}],
                                   [{"lp": {"lpLockedPct": None}}, {"lp": None}],
                                   [{"lp": {"lpLockedPct": 33}}]]),
            "totalMarketLiquidity": rng.choice([None, 0, 300, 5000, 1e6]),
        }
        rugs.append({"mint": mint_of(rng, k), "report": rep})
    fx["rug"] = rugs

    # risk
    risk = []
    mints = [WSOL, USDC, USDT, JUP, ORCA] + [mint_of(rng, i) for i in range(6)]
    for _ in range(500):
        m = rng.choice(mints)
        h = holding(m, rng.choice([1, 100, 1e6]), rng.choice(["spl", "token2022", "native"]))
        mk = rng.choice([None, market(m), market(m, None, None, True), market(m, None, None, False),
                         market(m, 0.5, None), market(m, None, 200), market(m, 1, 300),
                         market(m, 1, 499), market(m, 1, 500), market(m, 1, 9999), market(m, 1, 10000),
                         market(m, 1, 250000), market(m, 1, 300000)])
        rg = rng.choice([None, rug(m), rug(m, available=False),
                         rug(m, mintAuthority=WALLET), rug(m, freezeAuthority=WALLET), rug(m, rugged=True),
                         rug(m, lpLockedPct=rng.choice([0, 10, 49.9, 50, 80])),
                         rug(m, topHolderPct=rng.choice([39, 40, 70])), rug(m, top10Pct=rng.choice([79, 80])),
                         rug(m, transferFeeBps=rng.choice([0, 1, 100, 499, 500, 800])),
                         rug(m, permanentDelegate=WALLET), rug(m, transferHook=WALLET), rug(m, tokenProgram=T22),
                         rug(m, scoreNormalised=rng.choice([40, 60])), rug(m, totalMarketLiquidity=rng.choice([0, 300, 5000])),
                         rug(m, risks=[{"name": "LP unlocked", "level": "danger", "description": "", "value": ""}]),
                         rug(m, risks=[{"name": "Mutable metadata", "level": "warn", "description": "", "value": ""}]),
                         rug(m, risks=[{"name": "Insider", "level": "warn", "description": "", "value": ""}])])
        if rg is not None:
            rg = dict(rg, mint=m)
        risk.append({"holding": h, "market": mk, "rug": rg})
    fx["risk"] = risk

    # score: build scored tokens from risk classifications later in python? Use demo tokens + random buckets.
    score = []
    flag_ids = ["mintAuthority", "freezeAuthority", "unlockedLp", "pulledLp", "thinLp", "dead", "rugged",
                "token2022", "transferFee", "permanentDelegate", "transferHook", "insiderConcentration",
                "mutableMetadata", "unpriced"]
    labels = {"mintAuthority": "Mint authority active", "freezeAuthority": "Freeze authority active",
              "unlockedLp": "LP unlocked", "pulledLp": "LP pulled or unlocked", "thinLp": "Thin LP",
              "dead": "Dead / no liquidity", "rugged": "Rugged", "token2022": "Token-2022",
              "transferFee": "Transfer fee", "permanentDelegate": "Permanent delegate",
              "transferHook": "Transfer hook", "insiderConcentration": "Insider concentration",
              "mutableMetadata": "Mutable metadata", "unpriced": "Unpriced / rate-limited"}
    info = {"mutableMetadata", "unpriced"}
    for _ in range(300):
        toks = []
        for i in range(rng.randint(0, 10)):
            ids = rng.sample(flag_ids, rng.randint(0, 4))
            flags = [{"id": f, "label": labels[f], "severity": "info" if f in info else rng.choice(["caution", "high"]),
                      "detail": "d"} for f in ids]
            toks.append({"mint": mint_of(rng, i), "symbol": rng.choice(["AAA", "bbb", "Ccc", "SOL", "ZED"]),
                         "name": "n", "amount": 1, "decimals": 6, "program": "spl", "simulated": False,
                         "priceUsd": 1, "valueUsd": rng.choice([None, 0, 5, 100.5, 1000, -3]),
                         "liquidityUsd": 1, "lpLockedPct": None,
                         "bucket": rng.choice(["safe", "caution", "high"]), "flags": flags, "reasons": [],
                         "pairUrl": None, "rugcheckAvailable": True})
        score.append(toks)
    fx["score"] = score
    fx["fmt"] = [None, 0, 0.5, 0.12345, 0.99995, 1, 1.005, 12.345, 999.994, 999.995, 1000, 1234.5, -5, -1500.4,
                 1234567.891, 33.333, 66.666, 2.5, 0.00001] 

    fx["amounts"] = [None, {}, {"uiAmountString": "1.5"}, {"uiAmountString": ""}, {"uiAmountString": "abc"},
                     {"amount": "123456", "decimals": 6}, {"amount": "1", "decimals": 0}, {"amount": "abc"},
                     {"amount": "10000000000000000001", "decimals": 9}, {"uiAmount": 5}, {"amount": " 42 "},
                     {"amount": "0x10", "decimals": 1}, {"uiAmountString": "1e3"}]
    fx["stamps"] = ["2026-12-25T20:00:00.000Z", "2026-01-01T00:00:00Z", "bad", "", "2026-12-25",
                    "2026-12-25T20:00:00+02:00", "2026-12-25T01:30:00-05:00"]

    # secrets
    phrase12 = "abandon ability able about above absent absorb abstract absurd abuse access accident"
    phrase24 = " ".join(["zoo"] * 23 + ["vote"])
    b64_64 = base64.b64encode(bytes(range(64))).decode()
    b64_32 = base64.b64encode(bytes(range(32))).decode()
    kp = list(range(64))
    secrets = ["", "   ", WALLET, USDC, phrase12, phrase12.upper(), phrase12.replace(" ", ","), phrase12.replace(" ", "-"),
               phrase12.replace(" ", "\u200b"), phrase12.replace("a", "a\u200c", 3), "my seed is " + phrase12 + " ok",
               phrase24, " ".join(phrase12.split()[:11]), "abandon " * 12,
               "ab" * 32, "0x" + "ab" * 32, ":".join(["ab"] * 32), "privkey=" + "ab" * 32,
               "private key: " + "cd" * 64, "2" * 88, '"' + "2" * 88 + '"', "privateKey: " + "2" * 88,
               "5" * 87, b64_64, b64_32, "secret key: " + b64_32, json.dumps(kp), json.dumps([str(x) for x in kp]),
               "exported " + json.dumps({"secretKey": kp}), json.dumps({str(i): i for i in range(64)}),
               json.dumps({"secretKey": {str(i): i for i in range(32)}}), "[1, 2, 3", "{\"secretKey\": [1,2,",
               "xpub6CUGRUonZSQ4TWtTMmzXdrXDtypWKiKrhko4egpiMZbpiaQL2jkwSB1icqYh2cfDfVxdx4df189oLKnC5fSwqPfgyP3hooxujYzAu3fDVmz",
               "BP6yjffUDcZJv3HDZwZFxprvgG27oiDEXEXCyzyW3KaN", "demo", "demo clean",
               "https://solscan.io/account/" + WALLET, "/portscan " + WALLET,
               "\uff41bandon ability able about above absent absorb abstract absurd abuse access accident",
               phrase12.replace(" ", "\u3000"), "1. abandon 2. ability 3. able 4. about 5. above 6. absent 7. absorb 8. abstract 9. absurd 10. abuse 11. access 12. accident",
               "abandon,ability;able|about/above absent absorb abstract absurd abuse access accident",
               "abandon\u200dability able about above absent absorb abstract absurd abuse access accident",
               ]
    # xprv-like
    secrets.append("xprv" + "9" * 103)
    secrets.append("xprv" + "9" * 80)
    fx["secrets"] = secrets

    # retry / initial
    def mk_market(m, resolved):
        return {"mint": m, "priceUsd": None, "liquidityUsd": None, "pairAddress": None, "dexId": None,
                "symbol": None, "name": None, "url": None, "resolved": resolved}
    retry, initial = [], []
    for _ in range(40):
        n = rng.randint(1, 15)
        mints = [mint_of(rng, i) for i in range(n)]
        markets = {m: mk_market(m, rng.choice([False, False, True])) for m in mints if rng.random() < 0.8}
        script = []
        for _ in range(rng.randint(1, 4)):
            if rng.random() < 0.25:
                script.append({"error": {"kind": rng.choice(["429", "500", "typeerror"])}})
            else:
                pairs = []
                for m in mints:
                    if rng.random() < 0.5:
                        pairs.append({"chainId": "solana", "baseToken": {"address": m, "symbol": "S"},
                                      "priceUsd": "1", "liquidity": {"usd": 1000}})
                    elif rng.random() < 0.3:
                        pairs.append({"chainId": "solana", "quoteToken": {"address": m}, "baseToken": {"address": USDC},
                                      "priceUsd": "1", "liquidity": {"usd": 1000}})
                script.append({"payload": pairs})
        retry.append({"mints": mints, "markets": markets, "script": script})
        initial.append({"mints": mints + mints[:2], "script": script})
    fx["retry"] = retry
    fx["initial"] = initial
    fx["select"] = [{"holdings": c["holdings"], "markets": {h["mint"]: mk_market(h["mint"], False) for h in c["holdings"]},
                     "max": c["max"]} for c in dust]

    # live scans
    scans = []

    def acct(m, amount, decimals=6, ui=None):
        ta = {"amount": str(amount), "decimals": decimals}
        if ui is not None:
            ta["uiAmountString"] = ui
        return {"account": {"data": {"parsed": {"info": {"mint": m, "tokenAmount": ta}}}}}

    for k in range(36):
        n = rng.choice([0, 1, 3, 6, 10, 20, 35])
        mints = [mint_of(rng, i) for i in range(n)]
        spl, t22 = [], []
        pairs, rugmap = [], {}
        for _i, m in enumerate(mints):
            amount = rng.choice([0, 10, 1000, 10 ** 9, 5 * 10 ** 12])
            row = acct(m, amount, 6)
            (t22 if rng.random() < 0.25 else spl).append(row)
            if rng.random() < 0.15:
                spl.append(acct(m, amount, 6))  # duplicate account for same mint
            if rng.random() < 0.75:
                pairs.append({"chainId": "solana", "dexId": "raydium", "url": "https://dexscreener.com/solana/p",
                              "baseToken": {"address": m, "symbol": rng.choice(["AAA", "CLAIM", "BBB"]),
                                            "name": rng.choice(["Alpha", "Visit site", "Beta"])},
                              "quoteToken": {"address": USDC}, "priceUsd": str(rng.choice([0.0001, 0.01, 1, 3.5])),
                              "liquidity": {"usd": rng.choice([10, 300, 4000, 20000, 500000])}})
            if rng.random() < 0.8:
                rugmap[m] = rng.choice([{}, {"mintAuthority": WALLET}, {"freezeAuthority": WALLET}, {"rugged": True},
                                        {"markets": [{"lp": {"lpLockedPct": 5, "baseUSD": 10}}]},
                                        {"topHolders": [{"pct": 55}]}, {"tokenProgram": T22},
                                        {"transferFee": {"feeBps": 900}}, {"risks": [{"name": "Mutable metadata"}]}])
        pairs.append({"chainId": "solana", "baseToken": {"address": WSOL, "symbol": "SOL", "name": "Wrapped SOL"},
                      "quoteToken": {"address": USDC}, "priceUsd": "150", "liquidity": {"usd": 18000000}})
        for est in (USDC, JUP):
            if rng.random() < 0.5:
                spl.append(acct(est, 10 ** rng.randint(4, 10), 6))
                pairs.append({"chainId": "solana", "baseToken": {"address": est, "symbol": "EST"},
                              "priceUsd": "1", "liquidity": {"usd": 9000000}})
                rugmap[est] = {"token": {"mintAuthority": USDC}}
        c = {"wallet": WALLET,
             "rpc": {"getBalance": {"result": {"value": rng.choice([0, 5 * 10 ** 6, 3 * 10 ** 9, 25 * 10 ** 9])}},
                     "getTokenAccountsByOwner|" + SPL: {"result": {"value": spl}},
                     "getTokenAccountsByOwner|" + T22: {"result": {"value": t22}}},
             "pairs": pairs, "rug": rugmap}
        if k % 6 == 1:
            c["dexError"] = 429
        if k % 6 == 2:
            c["dexError"] = 500
        if k % 6 == 3:
            c["dexOmitMissing"] = True
            c["omitFromBatch"] = mints[:3]
        if k % 6 == 4:
            c["dexEmptySingle"] = True
            c["emptySingle"] = mints[:2]
            c["dexOmitMissing"] = True
            c["omitFromBatch"] = mints[:2]
        if k % 9 == 5:
            c["rpc"]["getTokenAccountsByOwner|" + T22] = {"error": True, "status": 500}
        if k % 12 == 7:
            c["rpc"]["getBalance"] = {"error": True, "status": 429}
        scans.append(c)
    scans.append({"wallet": "not-a-wallet", "rpc": {}, "pairs": [], "rug": {}})
    fx["scans"] = scans
    return fx
