"""Deterministic fixture generator for Wallet Radar parity checks against the web TypeScript."""
import random

OWNER = "7PREhUk7AUXP2FKKkr4hkiBJYZHKNQfQu8bCAyGnyBML"
SPL = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
T22 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
SEED = " ".join(["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract", "absurd", "abuse", "access", "accident"])  # fixture words, not a real wallet


def pk(rng):
    return "".join(rng.choice(B58) for _ in range(rng.choice([43, 44])))


def acct(rng, mint, program, **kw):
    info = {"mint": mint, "owner": kw.get("owner", OWNER),
            "tokenAmount": {"amount": kw.get("amount", "5"), "decimals": 0, "uiAmountString": kw.get("amount", "5")}}
    if kw.get("delegate"):
        info["delegate"] = kw["delegate"]
        info["delegatedAmount"] = {"amount": "5", "uiAmountString": kw.get("delegated", "5")}
    if "close" in kw:
        info["closeAuthority"] = kw["close"]
    return {"pubkey": pk(rng), "account": {"data": {"program": program, "parsed": {"info": info}}}}


def mint_acct(permanent=None, close=None, symbol=None, name=None):
    exts = []
    if permanent:
        exts.append({"extension": "permanentDelegate", "state": {"delegate": permanent}})
    if close:
        exts.append({"extension": "mintCloseAuthority", "state": {"closeAuthority": close}})
    if symbol or name:
        exts.append({"extension": "tokenMetadata", "state": {"symbol": symbol, "name": name}})
    return {"data": {"program": "spl-token-2022", "parsed": {"info": {"extensions": exts}}}}


def approval(spender, amount, trust=0, doubt=0, behaviors=None, name="Spender"):
    return {"approved_contract": spender, "approved_amount": amount,
            "address_info": {"contract_name": name, "doubt_list": doubt, "trust_list": trust,
                             "malicious_behavior": behaviors or []}}


def build():
    rng = random.Random(477)  # noqa: S311  # nosec B311 - deterministic fixtures
    inputs = {}
    inputs["detect"] = [
        "0xD8dA6BF26964aF9D7eEd9e03E53415D37aA96045", OWNER, "not-a-wallet", "", SEED,
        SEED + " account accuse achieve acid acoustic acquire across act action actor actress actual",
        "0x" + "ab" * 32, "ab" * 32, "1" * 8 + "2" * 80, str(list(range(64))), "cd" * 64,
        "abandon ability able about above absent absorb abstract absurd abuse access",
    ] + [pk(rng) for _ in range(20)] + ["".join(rng.choice(B58) for _ in range(rng.randint(30, 46))) for _ in range(20)]
    inputs["grades"] = list(range(0, 101))
    maxu = str((1 << 256) - 1)
    inputs["unlimited"] = ["Unlimited", "unlimited", "Infinite", "max", "MAX_UINT256", maxu, str((1 << 256) - 10 ** 18),
                           str((1 << 256) - 10 ** 18 - 1), "1000", "", "0", "1e30", "9.9e29", "abc", "0x" + "f" * 64,
                           "-5", "  Unlimited  ", None, 1000, 1e31, "115792089237316195423570985008687907853269984665640564039457584007913129639934"]
    sevs = ["danger", "caution", "info"]
    inputs["scores"] = [[{"severity": rng.choice(sevs)} for _ in range(rng.randint(0, 8))] for _ in range(60)]
    inputs["classify"] = [["timeout", None], ["The operation was aborted", None], ["HTTP 429", None], ["rate limited", None],
                          ["HTTP 403", None], ["forbidden", None], ["blocked", None], ["boom", None],
                          ["x", 429], ["x", 403], ["x", 401], ["x", 500], ["x", 503], ["x", 404]]

    sol = []
    for _ in range(150):
        spl_vals, t22_vals, mints = [], [], {}
        for _ in range(rng.randint(0, 5)):
            kw = {}
            if rng.random() < 0.4:
                kw["delegate"] = pk(rng)
            if rng.random() < 0.3:
                kw["close"] = rng.choice([OWNER, pk(rng), None])
            if rng.random() < 0.3:
                kw["amount"] = "0"
            if rng.random() < 0.1:
                kw["owner"] = pk(rng)
            spl_vals.append(acct(rng, pk(rng), "spl-token", **kw))
        for _ in range(rng.randint(0, 4)):
            mint = pk(rng)
            kw = {}
            if rng.random() < 0.4:
                kw["delegate"] = pk(rng)
            if rng.random() < 0.3:
                kw["close"] = rng.choice([OWNER, pk(rng)])
            if rng.random() < 0.3:
                kw["amount"] = "0"
            t22_vals.append(acct(rng, mint, "spl-token-2022", **kw))
            mints[mint] = mint_acct(permanent=rng.choice([None, pk(rng), OWNER]) if rng.random() < 0.6 else None,
                                    close=rng.choice([None, pk(rng)]) if rng.random() < 0.5 else None,
                                    symbol=rng.choice([None, "TRAP", "USDC", "@evil http://x"]),
                                    name=rng.choice([None, "Fictional Trap Token"]))
        # duplicate mint accounts to exercise the seen-once logic
        if t22_vals and rng.random() < 0.3:
            dup = dict(t22_vals[0])
            dup["pubkey"] = pk(rng)
            t22_vals.append(dup)
        if rng.random() < 0.1:
            spl_vals.append({"pubkey": "bad"})
        if rng.random() < 0.05:
            spl_vals.append(acct(rng, "So11111111111111111111111111111111111111112", "spl-token", amount="0"))
        sol.append({"owner": OWNER, "spl": {"value": spl_vals}, "t22": {"value": t22_vals}, "mints": mints})
    inputs["solana"] = sol

    evm = []
    amounts = ["Unlimited", maxu, "1000", "0.5", "Infinite", "250000", "1e31"]
    for _ in range(150):
        tokens = []
        for _ in range(rng.randint(0, 4)):
            lst = [approval("0x" + "".join(rng.choice("0123456789abcdef") for _ in range(40)), rng.choice(amounts),
                            trust=rng.choice([0, 1, "1"]), doubt=rng.choice([0, 1, "1"]),
                            behaviors=rng.choice([[], ["phishing_activities"], None]),
                            name=rng.choice(["Spender", "", "@bad"]))
                   for _ in range(rng.randint(0, 3))]
            tokens.append({"token_address": "0x" + "".join(rng.choice("0123456789abcdef") for _ in range(40)),
                           "token_symbol": rng.choice(["USDC", "USDT", "", None, "@SCAM"]),
                           "token_name": rng.choice(["USD Coin", None]),
                           "malicious_address": rng.choice([0, 1]),
                           "malicious_behavior": rng.choice([[], ["honeypot"]]),
                           "approved_list": lst})
        evm.append({"code": 1, "result": tokens if rng.random() > 0.05 else None})
    inputs["evm"] = evm

    eps = ["https://rpc-a.example", "https://rpc-b.example"]
    scan_sol = []
    for c in sol[:60]:
        routes = []
        if rng.random() < 0.15:
            routes.append({"method": "getTokenAccountsByOwner", "programId": SPL, "status": rng.choice([429, 500, 403])})
        routes.append({"method": "getTokenAccountsByOwner", "programId": SPL, "body": {"result": c["spl"]}})
        if rng.random() < 0.15:
            routes.append({"method": "getTokenAccountsByOwner", "programId": T22, "status": 500})
        routes.append({"method": "getTokenAccountsByOwner", "programId": T22, "body": {"result": c["t22"]}})
        if rng.random() < 0.1:
            routes.append({"method": "getMultipleAccounts", "status": 500})
        routes.append({"method": "getMultipleAccounts",
                       "body": {"result": {"value": [c["mints"].get(a["account"]["data"]["parsed"]["info"]["mint"])
                                                     for a in c["t22"]["value"]
                                                     if a.get("account")]}}})
        scan_sol.append({"owner": OWNER, "routes": routes, "endpoints": eps})
    scan_sol.append({"owner": OWNER, "routes": [{"throw": "timeout"}], "endpoints": eps})
    scan_sol.append({"owner": OWNER, "routes": [{"status": 429}], "endpoints": eps})
    inputs["scanSol"] = scan_sol

    scan_evm = []
    for p in evm[:50]:
        scan_evm.append({"address": "0xf1c71000000000000000000000000000000000a1", "chainId": rng.choice(["1", "8453", "56"]),
                         "routes": [{"body": p}]})
    scan_evm.append({"address": "0xf1c71000000000000000000000000000000000a1", "chainId": "1", "routes": [{"status": 429}]})
    scan_evm.append({"address": "0xf1c71000000000000000000000000000000000a1", "chainId": "1", "routes": [{"throw": "timeout"}]})
    scan_evm.append({"address": "0xf1c71000000000000000000000000000000000a1", "chainId": "1",
                     "routes": [{"body": {"code": 4029, "message": "Too Many Requests"}}]})
    scan_evm.append({"address": "0xf1c71000000000000000000000000000000000a1", "chainId": "1",
                     "routes": [{"body": {"code": 2, "message": "bad"}}]})
    inputs["scanEvm"] = scan_evm
    return inputs
