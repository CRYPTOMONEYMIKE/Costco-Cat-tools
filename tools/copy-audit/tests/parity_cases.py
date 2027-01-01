#!/usr/bin/env python3
"""Parity: run the Copy-Trader Wallet Audit web TypeScript and the Python port on the same cases and compare."""
import json
import re
import math
import os
import random  # nosec B311 - deterministic fixtures only, not security
import subprocess  # nosec B404 - runs the local node reference only
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from caudit import base58 as B58, copy_replay as CR, detectors as DET, dexscreener as DX, format as FMT  # noqa: E402
from caudit import net, pnl as PNL, presets as PRE, price_path as PP, render as R, solana_scan as SS  # noqa: E402
from caudit import stop_guard as SG, summary as SUM, verdict as VER  # noqa: E402

REF = os.path.join(ROOT, "reference")
NOW = 1798200000000
NOW_SEC = NOW // 1000
WALLET = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
WSOL = "So11111111111111111111111111111111111111112"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"


def rnd_addr(rng):
    alpha = B58.ALPHABET
    while True:
        s = "".join(rng.choice(alpha) for _ in range(rng.choice([32, 43, 44])))
        if B58.is_solana_public_key(s):
            return s


def build_input():
    rng = random.Random(486)  # noqa: S311  # nosec B311
    inp = {}
    inp["b58"] = ["", "0", "O", "I", "l", "1", "11111111111111111111111111111111", WALLET, USDC, WSOL, BONK,
                  "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ", "  " + WALLET + " ", "abc", "z" * 44] + \
        [rnd_addr(rng) for _ in range(40)] + ["".join(rng.choice(B58.ALPHABET) for _ in range(rng.randint(1, 50))) for _ in range(40)]
    words24 = " ".join(["abandon"] * 23 + ["art"])
    inp["secrets"] = ["", "   ", WALLET, USDC, PHRASE, PHRASE.upper(), words24, "my seed is " + PHRASE,
                      "xprv" + "9" * 10, "XPRVabc", "0x" + "a" * 64, "b" * 128, "a" * 63, "a" * 65, "key " + "c" * 64,
                      "5" + "K" * 87, "4" + "M" * 86, "5" + "K" * 86, json.dumps(list(range(64))),
                      "[" + ",".join(["1"] * 64) + "]", "[" + ",".join(["1"] * 32) + "]", "[" + ",".join(["256"] * 64) + "]",
                      "[1, 2, x]", "hello world", "https://solscan.io/account/" + WALLET,
                      "https://explorer.solana.com/address/" + USDC, ",".join(PHRASE.split()),
                      "one two three four five six seven eight nine ten eleven twelve",
                      "check " + PHRASE + " please now", "abandon " * 12] + \
        [" ".join(rng.choice(["abandon", "zoo", "wallet", "hello", "legal", "world"]) for _ in range(rng.randint(1, 30)))
         for _ in range(60)]
    paths = []
    for _ in range(60):
        e = rng.uniform(0.0001, 10)
        x = e * rng.uniform(0.3, 3)
        hs = rng.choice([0, 0.4, 0.8, 2, 8, 9, 60, 3600, 86400])
        hb = rng.choice([0, 1, 2, 3, 100])
        paths.append([rng.choice(["hold", "snipe", "swing"]), e, x, hs, hb])
    inp["paths"] = paths
    interp = []
    for p in paths[:40]:
        path = PP.path_for_hold(p[1], p[2], p[3], p[4])
        for t in (-1, 0, 0.2, 0.4, 1, p[3] / 2, p[3], p[3] + 0.8, p[3] + 15, 1e9):
            interp.append([path, t])
    interp.append([[], 1])
    inp["interp"] = interp
    vals = [0, -0, 1, -1, 0.5, -0.5, 1234.5, -98765.4321, 1e6, 2.5, -2.5, 0.125, 180000.49, 1e21, 123456789.987]
    inp["fmt"] = {
        "usd": [[v, d] for v in vals for d in (None, 0, 2)],
        "signed": [[v, d] for v in vals for d in (None, 0, 2)],
        "pct": [[v, d] for v in (0, 0.1234, -0.1234, 0.0005, -0.0005, 1, -1, 0.33335) for d in (None, 0, 1, 2)],
        "win": [0, 0.5, 0.97, 0.969, 1, 0.333],
        "hold": [0, 0.0004, 0.4, 0.8, 0.9995, 1, 8, 59.9, 60, 3599, 3600, 86399, 86400, 950400],
        "short": ["", "abc", "123456789012", "1234567890123", WALLET],
        "stamp": [0, NOW, 1798200000123, 1700000000000],
        "median": [[], [1], [2, 1], [3, 1, 2], [4, 1, 3, 2], [-1, -5, 2]],
    }
    # Ledger events
    events_cases = []
    for _ in range(80):
        evs = []
        mints = [rng.choice(["MintA", "MintB", "MintC"]) for _ in range(1)] + ["MintA", "MintB"]
        t = NOW_SEC - 60 * 86400
        slot = 250_000_000
        for i in range(rng.randint(1, 14)):
            t += rng.choice([0, 1, 5, 60, 3600, 86400])
            slot += rng.choice([0, 1, 2, 10, 5000])
            side = rng.choice(["buy", "sell", "sell", "transfer_in", "transfer_out"])
            qty = rng.choice([0, 100, 250.5, 1000, 33.3])
            quote = 0 if side.startswith("transfer") else qty * rng.uniform(0.01, 5)
            e = {"id": "e%d" % i, "slot": slot, "blockTime": t, "mint": rng.choice(mints), "symbol": "S",
                 "side": side, "tokenAmount": qty, "quoteUsd": quote, "priceUsd": quote / qty if qty else 0}
            if rng.random() < 0.5:
                e["marketCapUsd"] = rng.choice([100_000, 2_000_000, 900_000])
            if rng.random() < 0.5:
                e["liquidityUsd"] = rng.choice([10_000, 90_000, 500_000])
            evs.append(e)
        rng.shuffle(evs)
        events_cases.append(evs)
    inp["events"] = events_cases
    trade_sets = [PNL.reconstruct_closed_trades(e) for e in events_cases]
    for pid in ("exit-trap", "lottery", "transfer-dump", "swing", "unknown"):
        trade_sets.append(PRE.load_preset(pid, NOW_SEC)["trades"])
    inp["window"] = [[ts, w, NOW_SEC] for ts in trade_sets for w in ("7d", "30d", "90d", "all")]
    inp["stats"] = trade_sets + [[]]
    inp["fees"] = [[r, f] for r in (-0.5, -0.1, 0, 0.1, 0.5, 2) for f in (-1, 0, 0.5, 1, 1.5, 5)]
    inp["delayIds"] = ["1b", "2b", "5s", "15s", "xx"]
    all_trades = [t for ts in trade_sets for t in ts]
    inp["copyTrade"] = [[t, d, b, f] for t in rng.sample(all_trades, min(120, len(all_trades)))
                        for d, b, f in ((0.4, 200, 1.5), (0.8, 200, 1.5), (5, 100, 0), (15, 1000, 3))]
    inp["copyReplay"] = [[ts, d, 200, 1.5] for ts in trade_sets for d in (0.4, 0.8, 5, 15)]
    inp["presets"] = [[pid, NOW_SEC - k * 3600, w, d, b, f] for pid in ("exit-trap", "lottery", "transfer-dump", "swing", "nope")
                      for k in (0, 5) for w in ("7d", "30d", "90d", "all") for d in ("1b", "2b", "5s", "15s")
                      for b, f in ((200, 1.5),)]

    # Transactions
    def tb(mint, owner, amt):
        return {"mint": mint, "owner": owner, "uiTokenAmount": {"uiAmount": amt, "decimals": 6}}

    def tx(keys, pre, post, pretb, posttb, fee=5000, err=None, slot=100, bt=NOW_SEC - 100):
        return {"slot": slot, "blockTime": bt, "meta": {"err": err, "fee": fee, "preBalances": pre, "postBalances": post,
                                                        "preTokenBalances": pretb, "postTokenBalances": posttb},
                "transaction": {"message": {"accountKeys": keys}}}

    W = WALLET
    txs = [
        tx([W, "X"], [10_000_000_000, 0], [8_000_000_000, 0], [], [tb(BONK, W, 1000)]),                      # buy with SOL
        tx([W], [8_000_000_000], [9_500_000_000], [tb(BONK, W, 1000)], []),                                  # sell for SOL
        tx([W], [5_000_000_000], [5_000_000_000 - 5000], [], [tb(BONK, W, 50)]),                              # transfer in
        tx([W], [5_000_000_000], [5_000_000_000 - 5000], [tb(BONK, W, 50)], []),                              # transfer out
        tx(["Y", W], [0, 5_000_000_000], [0, 4_000_000_000], [tb(USDC, W, 100)], [tb(USDC, W, 20), tb(BONK, W, 9)]),  # buy with USDC
        tx([W], [1, 2], [1, 2], [], [tb(BONK, W, 1)], err={"InstructionError": [0, "x"]}),                   # failed
        tx([W], [10**9], [10**9], [tb(WSOL, W, 1)], [tb(WSOL, W, 2)]),                                       # only quote
        tx([{"pubkey": W}], [2 * 10**9], [10**9], [], [tb(BONK, W, 5), tb(USDC, W, 3)]),
        tx([W], [2 * 10**9], [10**9], [], [tb(BONK, W, 5), tb(USDC, "other", 3)]),
        None, {}, {"meta": {}}, "str",
    ]
    for _ in range(60):
        mints = rng.sample([BONK, USDC, WSOL, "MintZ1111111111111111111111111111111111111"], rng.randint(0, 3))
        pre_tb = [tb(m, rng.choice([W, "other"]), rng.uniform(0, 1000)) for m in mints if rng.random() < 0.7]
        post_tb = [tb(m, rng.choice([W, "other"]), rng.uniform(0, 1000)) for m in mints if rng.random() < 0.7]
        keys = rng.choice([[W, "a"], ["a", W], [{"pubkey": "a"}, {"pubkey": W}]])
        txs.append(tx(keys, [rng.randint(0, 10**10), rng.randint(0, 10**10)], [rng.randint(0, 10**10), rng.randint(0, 10**10)],
                      pre_tb, post_tb, fee=rng.choice([5000, 0]), bt=rng.choice([None, NOW_SEC - 50])))
    inp["normalize"] = [["sig%d" % i, t] for i, t in enumerate(txs)]
    inp["txEvents"] = []
    for i, t in enumerate(txs):
        n = SS.normalize_transaction("sig%d" % i, t)
        if n:
            inp["txEvents"].append([n, W, rng.choice([150, 200.5])])

    # Live scans with mocked network
    def sig(i, err=None, bt=NOW_SEC - 1000 * i):
        return {"signature": "sig%d" % i, "slot": 1000 + i, "blockTime": bt, "err": err}

    def buy_tx(i, mint=BONK, sol=1.0):
        return tx([W], [10_000_000_000, 0], [int(10_000_000_000 - sol * 1e9), 0], [], [tb(mint, W, 1000 * (i + 1))],
                  slot=2000 + i * 10, bt=NOW_SEC - 86400 * (i + 2))

    def sell_tx(i, mint=BONK, sol=1.5, qty=None):
        return tx([W], [8_000_000_000, 0], [int(8_000_000_000 + sol * 1e9), 0], [tb(mint, W, qty or 1000 * (i + 1))], [],
                  slot=2000 + i * 10 + 3, bt=NOW_SEC - 86400 * (i + 1))

    dex_ok = {"body": {"pairs": [{"chainId": "solana", "baseToken": {"address": BONK, "symbol": "BONK", "name": "Bonk"},
                                  "quoteToken": {"address": WSOL, "symbol": "SOL"}, "priceUsd": "0.00002",
                                  "marketCap": 900_000, "liquidity": {"usd": 50_000}},
                                 {"chainId": "solana", "baseToken": {"address": WSOL, "symbol": "SOL"},
                                  "quoteToken": {"address": USDC}, "priceUsd": "201.5", "liquidity": {"usd": 9e6}}]}}
    scans = []
    scans.append({"address": "not-a-wallet", "now": NOW, "rpc": {}, "dex": {}})
    scans.append({"address": W, "now": NOW, "rpc": {"getSignaturesForAddress": {"body": {"result": []}}}, "dex": {}})
    scans.append({"address": W, "now": NOW, "rpc": {"getSignaturesForAddress": {"body": {"result": [sig(0, err={"x": 1})]}}}, "dex": {}})
    txmap = {"sig0": {"body": {"result": buy_tx(0)}}, "sig1": {"body": {"result": sell_tx(0)}},
             "sig2": {"body": {"result": buy_tx(1, USDC)}}, "sig3": {"body": {"result": None}}}
    scans.append({"address": W, "now": NOW, "txById": txmap, "dex": {"*": dex_ok, WSOL: dex_ok},
                  "rpc": {"getSignaturesForAddress": {"body": {"result": [sig(0), sig(1), sig(2, err={"e": 1}), sig(3)]}}}})
    scans.append({"address": " " + W + " ", "now": NOW, "txById": txmap, "dex": {"*": {"status": 500}},
                  "rpc": {"getSignaturesForAddress": {"body": {"result": [sig(0), sig(1)]}}}})
    scans.append({"address": W, "now": NOW, "rpc": {"getSignaturesForAddress": {"status": 429}}, "dex": {}})
    scans.append({"address": W, "now": NOW, "rpc": {"getSignaturesForAddress": {"status": 403}}, "dex": {}})
    scans.append({"address": W, "now": NOW, "rpc": {"getSignaturesForAddress": {"status": 500}}, "dex": {}})
    scans.append({"address": W, "now": NOW, "rpc": {"getSignaturesForAddress": {"error": "network"}}, "dex": {}})
    scans.append({"address": W, "now": NOW, "rpc": {"getSignaturesForAddress": {"badJson": True}}, "dex": {}})
    scans.append({"address": W, "now": NOW, "rpc": {"getSignaturesForAddress": {"body": {"error": {"message": "Too many requests", "code": -1}}}}, "dex": {}})
    scans.append({"address": W, "now": NOW, "rpc": {"getSignaturesForAddress": {"body": {"error": {"message": "boom", "code": -32000}}}}, "dex": {}})
    scans.append({"address": W, "now": NOW, "txById": {"sig0": {"body": {"result": tx([W], [1], [1], [], [tb(BONK, W, 3)])}}},
                  "dex": {"*": dex_ok}, "rpc": {"getSignaturesForAddress": {"body": {"result": [sig(0)]}}}})
    # many events: cap at 50
    big = {"sig%d" % i: {"body": {"result": buy_tx(i, "Mint%040d" % i)}} for i in range(60)}
    scans.append({"address": W, "now": NOW, "txById": big, "dex": {"*": {"body": {"pairs": None}}},
                  "rpc": {"getSignaturesForAddress": {"body": {"result": [sig(i) for i in range(60)]}}}})
    # random wallets
    for k in range(25):
        n = rng.randint(1, 12)
        tm = {}
        for i in range(n):
            kind = rng.random()
            mint = rng.choice([BONK, "MintZ1111111111111111111111111111111111111"])
            if kind < 0.4:
                tm["sig%d" % i] = {"body": {"result": buy_tx(i, mint, rng.uniform(0.1, 3))}}
            elif kind < 0.75:
                tm["sig%d" % i] = {"body": {"result": sell_tx(i, mint, rng.uniform(0.1, 4), qty=rng.choice([None, 500, 5000]))}}
            elif kind < 0.85:
                tm["sig%d" % i] = {"body": {"result": tx([W], [5_000_000_000], [4_999_995_000], [], [tb(mint, W, 700)],
                                                         slot=3000 + i, bt=NOW_SEC - 3600 * i)}}
            else:
                tm["sig%d" % i] = {"status": rng.choice([200, 500])}
        scans.append({"address": W, "now": NOW - k * 1000, "txById": tm, "dex": {"*": rng.choice([dex_ok, {"body": {"pairs": []}}, {"status": 503}])},
                      "rpc": {"getSignaturesForAddress": {"body": {"result": [sig(i, err=({"e": 1} if rng.random() < 0.1 else None)) for i in range(n)]}}}})
    inp["scans"] = scans
    return inp


def plain(x):
    return json.loads(json.dumps(x, default=str), parse_constant=lambda c: "num:" + c)


def norm(x):
    """Drop None-valued optional keys and normalize floats for comparison."""
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items() if v != "undef"}
    if isinstance(x, list):
        return [norm(v) for v in x]
    if isinstance(x, float):
        if math.isnan(x):
            return "num:NaN"
        return round(x, 9)
    if isinstance(x, int) and not isinstance(x, bool):
        return x
    return x


def close(a, b):
    a, b = norm(plain(a)), norm(plain(b))
    if isinstance(a, float) or isinstance(b, float):
        try:
            return math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-9)
        except (TypeError, ValueError):
            return a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(close(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b, strict=False))
    return a == b


class MockNet:
    def __init__(self, c):
        self.c = c
        self.calls = []
        self.q = {}

    def get(self, url):
        mint = url.rsplit("/", 1)[1]
        self.calls.append("dex:" + mint)
        st = (self.c.get("dex") or {}).get(mint) or (self.c.get("dex") or {}).get("*") or {"body": {"pairs": []}}
        return self._res(st)

    def post(self, url, payload):
        host = url.split("/")[2]
        m = payload["method"]
        tag = "rpc:%s:%s" % (host, m)
        if m == "getTransaction":
            tag += ":" + str(payload["params"][0])
        self.calls.append(tag)
        if m == "getTransaction" and self.c.get("txById") is not None:
            return self._res(self.c["txById"].get(payload["params"][0], {"body": {"result": None}}))
        lst = (self.c.get("rpc") or {}).get(m, [])
        i = self.q.get(m, 0)
        self.q[m] = i + 1
        if isinstance(lst, list):
            st = lst[min(i, len(lst) - 1)] if lst else {"body": {"result": None}}
        else:
            st = lst
        return self._res(st)

    @staticmethod
    def _res(st):
        if st.get("error") == "network":
            return net.HttpResult(0, error="network")
        if st.get("badJson"):
            return net.HttpResult(st.get("status", 200), None, True)
        return net.HttpResult(st.get("status", 200), st.get("body"))


def py_analyze(data, window, delay, buy, fee):
    audit, sim, verdict = R.analyze(data, window, delay) if (buy, fee) == (200, 1.5) else (None, None, None)
    return {"audit": audit, "sim": sim, "verdict": verdict, "bestShare": VER.format_best_share(audit),
            "windowLabel": VER.window_label(audit["window"]),
            "summary": SUM.build_plain_summary(data["meta"], audit, sim, verdict["headline"])}


def run_python(inp):
    out = {}
    out["b58"] = [[None if B58.decode_base58(s) is None else list(B58.decode_base58(s)), B58.is_base58(s),
                   B58.is_solana_public_key(s)] for s in inp["b58"]]
    out["secret"] = [SG.detect_secret_material(s) for s in inp["secrets"]]
    out["sanitize"] = [SG.sanitize_public_input(s) for s in inp["secrets"]]
    out["paths"] = [PP.path_for_hold(e, x, hs, hb) if k == "hold" else PP.snipe_price_path(e, x, hs) if k == "snipe"
                    else PP.swing_price_path(e, x, hs) for k, e, x, hs, hb in inp["paths"]]
    out["interp"] = [PP.interpolate_price(p, t) for p, t in inp["interp"]]
    f = inp["fmt"]
    out["format"] = {
        "usd": [FMT.format_usd(v) if d is None else FMT.format_usd(v, d) for v, d in f["usd"]],
        "signed": [FMT.format_usd_signed(v) if d is None else FMT.format_usd_signed(v, d) for v, d in f["signed"]],
        "pct": [FMT.format_pct(v) if d is None else FMT.format_pct(v, d) for v, d in f["pct"]],
        "win": [FMT.format_win_rate(v) for v in f["win"]],
        "hold": [FMT.format_hold(v) for v in f["hold"]],
        "short": [FMT.short_address(v) for v in f["short"]],
        "stamp": [FMT.utc_stamp(v) for v in f["stamp"]],
        "median": [FMT.median(v) for v in f["median"]],
    }
    out["reconstruct"] = [PNL.reconstruct_closed_trades(e) for e in inp["events"]]
    out["window"] = [PNL.filter_trades_by_window(ts, w, now) for ts, w, now in inp["window"]]
    out["stats"] = [{"realized": PNL.realized_pnl(ts), "win": PNL.win_rate(ts), "strip": PNL.strip_best_trade(ts),
                     "adjusted": PNL.adjusted_pnl_excluding_unbought(ts), "known": len(PNL.known_basis_trades(ts)),
                     "soldNoBuy": DET.detect_sold_without_buy(ts), "unmatched": DET.detect_unmatched_sells(ts),
                     "snipes": DET.detect_ultra_short_holds(ts), "micro": DET.detect_microcap_exits(ts),
                     "flags": DET.collect_trap_flags(ts)} for ts in inp["stats"]]
    out["fees"] = [CR.apply_round_trip_fees(r, fe) for r, fe in inp["fees"]]
    out["delay"] = [CR.delay_seconds_for(i) for i in inp["delayIds"]]
    out["copyTrade"] = [CR.simulate_copy_trade(t, d, b, fe) for t, d, b, fe in inp["copyTrade"]]
    out["copyReplay"] = [CR.simulate_copy_replay(ts, d, b, fe) for ts, d, b, fe in inp["copyReplay"]]
    out["presets"] = []
    for pid, now, w, d, b, fe in inp["presets"]:
        data = PRE.load_preset(pid, now)
        row = {"data": data}
        row.update(py_analyze(data, w, d, b, fe))
        out["presets"].append(row)
    out["lotterySum"] = PRE.lottery_small_pnl_sum()
    out["normalize"] = [SS.normalize_transaction(sig, raw) for sig, raw in inp["normalize"]]
    SS.NOW_MS = lambda: NOW
    out["events"] = [SS.events_from_transaction(tx, w, sol) for tx, w, sol in inp["txEvents"]]
    SS.NOW_MS = None
    out["scans"] = []
    for c in inp["scans"]:
        m = MockNet(c)
        DX.GET_IMPL = m.get
        SS.RPC_IMPL = m.post
        SS.SLEEP_IMPL = lambda ms: None
        SS.NOW_MS = lambda c=c: c["now"]
        try:
            r = SS.scan_wallet(c["address"])
            out["scans"].append({"ok": True, "result": r, "calls": m.calls,
                                 "analysis": [py_analyze(r, w, "2b", 200, 1.5) for w in ("all", "7d", "30d")]})
        except SS.ScanError as e:
            out["scans"].append({"ok": False, "code": e.code, "message": str(e), "calls": m.calls})
        except Exception as e:  # noqa: BLE001 - non-ScanError failures carry no code, like the web app
            out["scans"].append({"ok": False, "code": None, "message": str(e), "calls": m.calls})
    DX.GET_IMPL = None
    SS.RPC_IMPL = None
    SS.SLEEP_IMPL = None
    SS.NOW_MS = None
    return out


def count_leaves(x):
    if isinstance(x, dict):
        return sum(count_leaves(v) for v in x.values()) or 1
    if isinstance(x, list):
        return sum(count_leaves(v) for v in x) or 1
    return 1


def main():
    inp = build_input()
    path = os.path.join(HERE, ".parity_cases.json")
    with open(path, "w") as fh:
        json.dump(inp, fh)
    ref = subprocess.run(["node", "--experimental-strip-types", "--import", "./hooks/register.mjs",  # noqa: S603,S607  # nosec B603 B607 - fixed local node command
                          os.path.join(HERE, "parity_ref.mjs"), path], cwd=REF, capture_output=True, text=True, timeout=600)
    if ref.returncode != 0:
        print("reference failed:", ref.stderr[-2000:])
        return 1
    refout = json.loads(ref.stdout)
    py = run_python(inp)
    total, mism = 0, 0
    by_key = {}
    for key in refout:
        a, b = refout[key], py[key]
        if key == "scans":
            # Non-ScanError failures (network / bad JSON) carry engine-specific messages in JS vs Python;
            # compare everything except that message text.
            def strip(v):
                if isinstance(v, dict) and v.get("ok") is False and v.get("code") is None:
                    v = dict(v)
                    v.pop("message", None)
                return v
            a = [strip(v) for v in a]
            b = [strip(v) for v in b]
            # Health fix Dec 29 2026: mainnet-beta is now tried before PublicNode, so the recorded RPC host in
            # each call may differ from the web reference. Compare the calls without the host name; every
            # result field is still compared exactly.
            def unhost(v):
                if isinstance(v, dict) and isinstance(v.get("calls"), list):
                    v = dict(v)
                    v["calls"] = [re.sub(r"^rpc:[^:]+:", "rpc:<host>:", c) if isinstance(c, str) else c
                                  for c in v["calls"]]
                return v
            a = [unhost(v) for v in a]
            b = [unhost(v) for v in b]
        if isinstance(a, list):
            for i, (x, y) in enumerate(zip(a, b, strict=False)):
                total += 1
                if not close(x, y):
                    mism += 1
                    by_key[key] = by_key.get(key, 0) + 1
                    if mism <= 8:
                        print("MISMATCH", key, i, json.dumps(x)[:600], "\n   PY:", json.dumps(plain(y))[:600])
            if len(a) != len(b):
                mism += 1
                print("LENGTH", key, len(a), len(b))
        elif isinstance(a, dict):
            for k in a:
                total += 1
                if not close(a[k], b[k]):
                    mism += 1
                    by_key[key + "." + k] = by_key.get(key + "." + k, 0) + 1
                    print("MISMATCH", key, k, json.dumps(a[k])[:600], "\n   PY:", json.dumps(plain(b[k]))[:600])
        else:
            total += 1
            if not close(a, b):
                mism += 1
                print("MISMATCH", key, a, b)
    leaves = count_leaves(refout)
    print("PARITY: %d case groups compared, %d mismatches, %d leaf values" % (total, mism, leaves))
    print("MISMATCH BY KEY:", by_key)
    try:
        os.remove(path)
    except OSError:
        pass
    return 1 if mism else 0


if __name__ == "__main__":
    sys.exit(main())
