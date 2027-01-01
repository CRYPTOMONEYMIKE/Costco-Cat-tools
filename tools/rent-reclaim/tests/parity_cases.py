"""Deterministic fixtures for Rent Reclaim parity checks against the web TypeScript."""
import random  # noqa: S311  # nosec B311 - deterministic fixtures only

SPL = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
T22 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
OWNER = "4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS"
SEED = " ".join(["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract", "absurd",
                 "abuse", "access", "accident"])  # standard BIP39 test-vector words, not a real wallet


def pk(rng, n=None):
    return "".join(rng.choice(B58) for _ in range(n or rng.choice([32, 43, 44])))


def build():
    rng = random.Random(20261225)  # noqa: S311  # nosec B311 - deterministic fixtures
    mints = [pk(rng) for _ in range(6)]
    reports = []
    for _ in range(220):
        accounts = []
        for _ in range(rng.randint(0, 14)):
            amount = rng.choice(["0", "0", "0", "1", "900", "1200", "250000000", "abc", "", "12.5"])
            a = {"pubkey": pk(rng), "programId": rng.choice([SPL, T22, "other"]), "mint": rng.choice(mints),
                 "amount": amount, "decimals": rng.choice([0, 6, 9]),
                 "uiAmount": rng.choice([None, 0, 0.0009, 0.5, 1, 250, 0.99999]),
                 "state": rng.choice(["initialized", "initialized", "frozen", "uninitialized"]),
                 "lamports": rng.choice([None, 0, -5, 2039280, 2074080, 1500000.7]),
                 "isNative": rng.choice([False, False, False, True])}
            if rng.random() < 0.2:
                del a["uiAmount"]
            accounts.append(a)
        prices = {m: rng.choice([0, 0.01, 0.02, 1.5, 100, -1]) for m in mints if rng.random() < 0.6}
        reports.append({"accounts": accounts, "solUsd": rng.choice([0, -3, 100, 187.23, 59.1]), "prices": prices})

    parsed = []
    for _ in range(120):
        rows = []
        for _ in range(rng.randint(0, 8)):
            info = {"mint": rng.choice(mints), "state": rng.choice(["initialized", "frozen", None]),
                    "isNative": rng.choice([True, False, None]),
                    "tokenAmount": {"amount": rng.choice(["0", "5", "123456789", "", None]),
                                    "decimals": rng.choice([6, None]), "uiAmount": rng.choice([0, 1.5, None])}}
            if info["state"] is None:
                del info["state"]
            row = {"pubkey": pk(rng), "account": {"lamports": rng.choice([2039280, None]),
                                                 "data": {"parsed": {"info": info}}}}
            kind = rng.random()
            if kind < 0.08:
                row = {"pubkey": pk(rng)}
            elif kind < 0.14:
                row = None
            elif kind < 0.2:
                del row["pubkey"]
            elif kind < 0.26:
                row["account"]["data"] = ["base64data", "base64"]
            rows.append(row)
        parsed.append({"value": rng.choice([rows, rows, None, {}, "x"]), "programId": rng.choice([SPL, T22])})

    classified = []
    for c in reports[:80]:
        for a in c["accounts"][:3]:
            classified.append({"account": a, "prices": c["prices"]})

    secrets = [SEED, SEED + " " + SEED, " ".join((SEED + " " + SEED).split()[:15]),
               " ".join((SEED + " " + SEED).split()[:18]), " ".join((SEED + " " + SEED).split()[:21]),
               "[" + ",".join(str(i) for i in range(64)) + "]", "[" + " ".join(str(i) for i in range(32)) + "]",
               "[1,2,3]", "[" + ",".join(["300"] * 64) + "]",
               "1GMkH3brNXiNNs1tiFZHu4yZSRrzJwxi5wB9bHFtMinfCXNnR1adh8Vo8NTheK4evneedH4qmvjeqcBBNAefgS",
               "0x" + "ab" * 32, "cd" * 32, "ef" * 64, "secretKey: " + "x" * 50, "private = " + "y" * 20,
               OWNER, "please scan my public wallet for empty accounts", "", "   ",
               "hello " + SEED + " world", "1. abandon 2. ability 3. able",
               "The quick brown fox jumps over the lazy dog and runs far away from the barn today",
               "abandon ability able about above absent absorb abstract absurd abuse access zoo"]
    words = SEED.split() + "zoo zone youth you year yard write wrong worry world wood wolf wish winter winner window".split()
    for _ in range(150):
        n = rng.choice([11, 12, 12, 13, 15, 18, 24, 26])
        secrets.append(" ".join(rng.choice(words) for _ in range(n)))
    for _ in range(60):
        secrets.append(pk(rng, rng.choice([32, 43, 44, 64, 80, 86, 87, 88, 90, 91])))
    for _ in range(40):
        secrets.append("".join(rng.choice("0123456789abcdef") for _ in range(rng.choice([63, 64, 65, 128]))))

    urls = ["", "   ", "https://sol-incinerator-claim.xyz/reclaim", "https://xn--sl-incinerator-vzl.com",
            "https://s\u043el-incinerator.com", "https://claim-rent.example-wallet.xyz", "https://phantom.app",
            "https://sol-incinerator.com", "javascript:alert(1)", "http://sol-incinerator.com", "sol-incinerator.com",
            "https://bit.ly/abc", "https://192.168.0.1/", "https://user:pw@phantom.app", "https://costcocat.com",
            "https://www.costcocat.com/tools", "https://docs.sol-incinerator.com", "https://solflare.com",
            "https://unfreeze-sol.top", "https://free-sol.example.com", "https://airdrop.phantom.app",
            "https://wallet-cleaner.io", "https://reclaim.phantom.app", "data:text/html,hi", "ftp://example.com",
            "https://exa mple.com", "https://example.com/incinerator", "http://bit.ly/x", "https://phantom.app.evil.xyz",
            "https://xn--fsq.com", "https://solana.com", "https://backpack.app", "https://t.co/abc",
            "https://claimrent.site", "https://rent_claim.site", "https://thaw-account.io"]
    hosts = ["a", "b", "c", "claim", "rent", "sol", "incinerator", "wallet", "xyz", "com", "app"]
    for _ in range(200):
        h = ".".join(rng.choice(hosts) + rng.choice(["", "-", "_"]) for _ in range(rng.randint(1, 4)))
        urls.append(rng.choice(["https://", "http://", ""]) + h + rng.choice(["", "/", "/reclaim", "/claim-rent"]))

    puny = ["xn--sl-incinerator-vzl.com", "phantom.app", "xn--fsq.com", "a.xn--r8jz45g.jp", "xn--a.com"]

    solprice = [[], [{"chainId": "solana", "dexId": "orca", "priceUsd": "10", "liquidity": {"usd": 100},
                     "quoteToken": {"symbol": "USDC"}},
                    {"chainId": "solana", "dexId": "raydium", "priceUsd": "59.1", "liquidity": {"usd": 9000000},
                     "quoteToken": {"symbol": "USDC"}},
                    {"chainId": "ethereum", "dexId": "uni", "priceUsd": "80", "liquidity": {"usd": 99000000},
                     "quoteToken": {"symbol": "USDC"}}]]
    for _ in range(40):
        pairs = []
        for _ in range(rng.randint(0, 5)):
            pairs.append({"chainId": rng.choice(["solana", "solana", "base"]), "dexId": rng.choice(["orca", None]),
                          "priceUsd": rng.choice(["10", "0", "-1", "abc", None, "187.2"]),
                          "liquidity": rng.choice([{"usd": 100}, None, {}]),
                          "quoteToken": {"symbol": rng.choice(["USDC", "usdc", "SOL", None])}})
        solprice.append(pairs)

    pubkeys = [OWNER, "", "abc", "0" * 40] + [pk(rng, rng.choice([31, 32, 43, 44, 45, 80, 87, 88])) for _ in range(80)]

    DEX_SOL = "https://api.dexscreener.com/latest/dex/tokens/So11111111111111111111111111111111111111112"
    POCKET = "https://solana.api.pocket.network"
    MAINNET = "https://api.mainnet-beta.solana.com"
    ok = lambda body: {"status": 200, "body": body}
    routes_price = {DEX_SOL: ok({"pairs": solprice[1]})}
    solusd = [{"routes": routes_price}, {"routes": {}}, {"routes": {DEX_SOL: {"status": 500}}},
              {"routes": {DEX_SOL: ok({"pairs": []})}}, {"routes": {DEX_SOL: {"throw": True}}}]
    tok_url = "https://api.dexscreener.com/latest/dex/tokens/" + ",".join(mints[:2])
    mintprices = [{"mints": [], "routes": {}},
                  {"mints": mints[:2] + mints[:1], "routes": {tok_url: ok({"pairs": [
                      {"chainId": "solana", "baseToken": {"address": mints[0]}, "priceUsd": "0.5", "liquidity": {"usd": 10}},
                      {"chainId": "solana", "baseToken": {"address": mints[0]}, "priceUsd": "0.7", "liquidity": {"usd": 99}},
                      {"chainId": "base", "baseToken": {"address": mints[1]}, "priceUsd": "3", "liquidity": {"usd": 99}},
                      {"chainId": "solana", "baseToken": {"address": mints[1]}, "priceUsd": "0", "liquidity": {"usd": 99}}]})}},
                  {"mints": mints[:2], "routes": {tok_url: {"status": 429}}}]

    def row(amount, state="initialized"):
        return {"pubkey": pk(rng), "account": {"lamports": 2039280, "owner": SPL, "data": {"parsed": {"info": {
            "mint": mints[0], "owner": OWNER, "state": state, "tokenAmount": {"amount": amount, "decimals": 6,
                                                                              "uiAmount": 0 if amount == "0" else 1}}}}}}
    scans = []
    good_spl = ok({"result": {"value": [row("0"), row("0", "frozen"), row("50")]}})
    good_t22 = ok({"result": {"value": [row("0")]}})
    bal = ok({"result": {"value": 123456789}})
    scans.append({"owner": OWNER, "routes": {POCKET + "|getBalance": bal,
                                             POCKET + "|getTokenAccountsByOwner": good_spl}})
    scans.append({"owner": OWNER, "routes": {MAINNET + "|getBalance": bal, MAINNET + "|getTokenAccountsByOwner": good_t22,
                                             POCKET + "|getBalance": {"status": 503}}})
    scans.append({"owner": "not-a-key", "routes": {}})
    scans.append({"owner": OWNER, "routes": {}})
    scans.append({"owner": OWNER, "routes": {POCKET + "|getBalance": ok({"error": {"message": "rate limited"}})}})
    return {"reports": reports, "parsed": parsed, "classified": classified, "demoPrices": [0, 100, 187.23],
            "secrets": secrets, "urls": urls, "puny": puny, "solprice": solprice, "pubkeys": pubkeys,
            "backoff": [0, 1, 2, 3, 4, 10], "solusd": solusd, "mintprices": mintprices, "scans": scans}
