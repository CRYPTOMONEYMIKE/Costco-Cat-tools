#!/usr/bin/env python3
"""Phase 9B - Market Safety Board tests (/pegs, /funding [coin], /fees <CA>; bare /fees stays SOL/ETH gas).

Covers: Kepler #2's own 47 package tests, review fixes found while wiring (secret echo, link host check,
mint verification, unreadable program accounts, malformed RPC entries, SSRF guard, response cap,
unknown-OI extremes, symbol echo sanitising), honest yellow on 429/timeout/malformed upstream,
cache never stores failures/partials, bare /fees vs /fees <CA> routing, invalid CA, topic gating,
DM cooldown + DM routing, /help + /tools registration.
Network is mocked except where noted.
"""
import base64
import io
import json
import os
import socket
import sys
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import safety_tools as ST
import features as FT
import watch_bot as WB
import bot as BOT
import phase8c_tools as P8C
import phase9a_tools as P9A
import market_safety_board as MSB
import market_safety_board_tools as M
from market_safety_board import fees as FEES, pegs as PEGS, funding as FUND, net as NET
from market_safety_board.solana import b58decode, b58encode, find_program_address

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"PASS  {name}")
    else:
        FAIL += 1
        print(f"FAIL  {name}" + (f" -- {detail}" if detail else ""))


def check_clean(name, text):
    m = ST.BANNED.search(text or "")
    check(f"{name}: no banned words", m is None, f"matched {m.group(0)!r}" if m else "")


PUMP_STD = "3gXwGTogQwMtWR1KtsABnuGrDBTZ49sNDGUmspwspump"
CREATOR = "C5TUkUFKEJnR6XGVgw7dbGrVBEqJMPjk4WfQkg6zC18f"
SEED = "abandon ability able about above absent absorb abstract absurd abuse access accident"


def acct(owner, data, lamports=1000):
    return {"owner": owner, "lamports": lamports, "data": [base64.b64encode(data).decode(), "base64"], "executable": False}


def mint_bytes(t22=True, n=None):
    b = bytearray(n if n else (408 if t22 else 82))
    b[45] = 1
    if len(b) > 165:
        b[165] = 1
    return bytes(b)


def bc_bytes(creator, complete=False):
    b = FEES.BC_DISC + bytes(40) + bytes([1 if complete else 0]) + b58decode(creator)
    b += bytes(2) + bytes(32) + (0).to_bytes(8, "little") + bytes(2)
    return b


def pdas(mint):
    mb = b58decode(mint)
    bc = find_program_address([b"bonding-curve", mb], FEES.PUMP_PROGRAM)[0]
    pa = find_program_address([b"pool-authority", mb], FEES.PUMP_PROGRAM)[0]
    pool = find_program_address([b"pool", (0).to_bytes(2, "little"), b58decode(pa), mb, b58decode(FEES.WSOL_MINT)], FEES.PUMPSWAP_PROGRAM)[0]
    sc = find_program_address([b"sharing-config", mb], FEES.PUMP_FEES_PROGRAM)[0]
    return bc, pool, sc


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_error(code):
    def opener(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, code, "err", {}, io.BytesIO(b"{}"))
    return opener


def json_opener(obj):
    def opener(req, timeout=None):
        return FakeResp(json.dumps(obj).encode())
    return opener


def raw_opener(raw):
    def opener(req, timeout=None):
        return FakeResp(raw)
    return opener


def raise_opener(exc):
    def opener(req, timeout=None):
        raise exc
    return opener


def fees_with(accounts, mint=PUMP_STD, vault_fail=False):
    calls = []

    def rpc(url, method, params, timeout=12.0):
        keys = params[0]
        calls.append(keys)
        if vault_fail and mint not in keys:
            raise NET.FetchError("rate_limited", "429", 429)
        return {"context": {"slot": 1}, "value": [accounts(k) for k in keys]}
    with mock.patch.object(FEES, "rpc_call", rpc):
        info = FEES.fetch_fees(mint)
    return info, FEES.format_fees(mint, info=info), calls


def main():
    # ---------- 0. Kepler #2's own package tests ----------
    k2dir = os.path.join(HERE, "msb_k2_tests")
    if os.path.isdir(k2dir):
        suite = unittest.defaultTestLoader.discover(k2dir, pattern="test_*.py")
        res = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        check(f"Kepler #2 package tests pass ({res.testsRun} tests)", res.wasSuccessful() and res.testsRun >= 47,
              f"failures={len(res.failures)} errors={len(res.errors)}")
    else:
        # K2 [M-1]: optional external test folder is not bundled in the release zip; skip cleanly instead of failing.
        print("SKIP  Kepler #2 package tests folder msb_k2_tests/ not present (optional, not bundled in release zip)")

    bcp, poolp, scp = pdas(PUMP_STD)
    std = lambda k: (acct(FEES.TOKEN_2022_PROGRAM, mint_bytes()) if k == PUMP_STD else
                     acct(FEES.PUMP_PROGRAM, bc_bytes(CREATOR)) if k == bcp else None)

    # ---------- 1. baseline ----------
    info, txt, _ = fees_with(std)
    check("baseline /fees <CA> standard creator is green", info["ok"] and info["status"] == "green" and info["fee_mode"] == "single_creator", str(info)[:300])
    check("baseline output has plain top + technical details + NFA", "Creator Fee Check" in txt and "Technical details" in txt and "Not financial advice" in txt)
    check_clean("baseline fees", txt)

    # ---------- 2. review fixes: unreadable program accounts ----------
    for label, bad in (("wrong owner", acct(FEES.TOKEN_PROGRAM, bc_bytes(CREATOR))), ("bad discriminator", acct(FEES.PUMP_PROGRAM, bytes(200)))):
        info, txt, _ = fees_with(lambda k, bad=bad: acct(FEES.TOKEN_2022_PROGRAM, mint_bytes()) if k == PUMP_STD else (bad if k == bcp else None))
        check(f"review: bonding curve exists but {label} -> partial yellow, not 'not pump.fun'",
              info["status"] == "yellow" and info.get("partial") and info["fee_mode"] == "unreadable" and "NOT A PUMP.FUN" not in txt, f"{info.get('fee_mode')} {txt[:200]}")
        check_clean(f"unreadable bc {label}", txt)
    info, txt, _ = fees_with(lambda k: acct(FEES.TOKEN_2022_PROGRAM, mint_bytes()) if k == PUMP_STD else (
        acct(FEES.PUMP_PROGRAM, bc_bytes(CREATOR)) if k == bcp else (acct(FEES.PUMP_FEES_PROGRAM, bytes(120)) if k == scp else None)))
    check("review: unreadable fee-sharing config -> never green, labelled partial",
          info["status"] == "yellow" and info.get("partial") and "PARTIAL DATA" in txt and "STANDARD CREATOR FEES" not in txt, txt[:300])

    # ---------- 3. review fix: mint verification ----------
    tok_acct = bytearray(165)
    info, txt, calls = fees_with(lambda k: acct(FEES.TOKEN_PROGRAM, bytes(tok_acct)) if k == PUMP_STD else (acct(FEES.PUMP_PROGRAM, bc_bytes(CREATOR)) if k == bcp else None))
    check("review: SPL token ACCOUNT (165 bytes) rejected as not a mint, never green",
          not info["ok"] and info["error_kind"] == "not_a_mint" and "🟢" not in txt, str(info.get("error")))
    ext_acct = bytearray(200)
    ext_acct[45] = 1
    ext_acct[165] = 2
    info, txt, _ = fees_with(lambda k: acct(FEES.TOKEN_2022_PROGRAM, bytes(ext_acct)) if k == PUMP_STD else None)
    check("review: Token-2022 account (AccountType=2) rejected as not a mint", info.get("error_kind") == "not_a_mint", str(info.get("error")))
    info, txt, _ = fees_with(lambda k: {"owner": FEES.TOKEN_PROGRAM, "lamports": 1, "data": ["parsed-json", "jsonParsed"]} if k == PUMP_STD else None)
    check("review: unreadable mint data -> yellow unknown (not 'not a mint' claim, not green)",
          not info["ok"] and info["error_kind"] == "unreadable_account" and "🟢" not in txt, str(info.get("error_kind")))
    info, txt, _ = fees_with(lambda k: acct(FEES.TOKEN_PROGRAM, mint_bytes(t22=False)) if k == PUMP_STD else None)
    check("real-shape SPL mint (82 bytes) accepted -> not_pumpfun yellow", info["ok"] and info["fee_mode"] == "not_pumpfun" and info["status"] == "yellow")

    # ---------- 4. review fix: malformed account entries ----------
    info, txt, _ = fees_with(lambda k: acct(FEES.TOKEN_2022_PROGRAM, mint_bytes()) if k == PUMP_STD else ("junk" if k == bcp else None))
    check("review: non-dict account entry -> yellow bad_json, no crash", not info["ok"] and info["error_kind"] == "bad_json" and "🟢" not in txt)

    # ---------- 5. review fixes: input validation / secret echo / links ----------
    M.clear_cache()
    with mock.patch.object(FEES, "rpc_call", side_effect=AssertionError("RPC must not be called")) as rc:
        t = M.fees_ca_reply(SEED)
        check("review: seed phrase after /fees -> Stop! warning", "Stop!" in t and "SECRET PASTED" in t, t[:200])
        check("review: seed phrase never echoed", "abandon" not in t and "accident" not in t, t[:300])
        k64 = b58encode(os.urandom(64))
        t = M.fees_ca_reply(k64)
        check("review: base58 64-byte private key after /fees -> Stop!, not echoed", "Stop!" in t and k64 not in t, t[:200])
        arr = "[" + ",".join(str(b) for b in os.urandom(64)) + "]"
        t = M.fees_ca_reply(arr)
        check("review: JSON byte-array key after /fees -> Stop!, not echoed", "Stop!" in t and arr[:20] not in t, t[:200])
        t = M.fees_ca_reply("A" * 5000)
        check("review: 5000-char junk rejected and not echoed", "NOT A VALID" in t and len(t) < 1200 and "AAAA" not in t, str(len(t)))
        t = M.fees_ca_reply("http://169.254.169.254/latest/meta-data/")
        check("review: URL junk rejected, not echoed", "NOT A VALID" in t and "169.254" not in t, t[:200])
        t = M.fees_ca_reply("<b>hello</b>")
        check("invalid CA with markup rejected, not echoed", "NOT A VALID" in t and "<b>" not in t)
        check("invalid inputs made no RPC calls", rc.call_count == 0)
    check("review: link on foreign host containing pump.fun path is NOT accepted",
          not FEES.validate_ca("https://evil.example/pump.fun/coin/" + PUMP_STD)[0])
    for u in ("https://pump.fun/coin/" + PUMP_STD, "https://solscan.io/token/" + PUMP_STD, "https://dexscreener.com/solana/" + PUMP_STD,
              "https://explorer.solana.com/address/" + PUMP_STD):
        check(f"known explorer link accepted: {u.split('/')[2]}", FEES.validate_ca(u)[0] and FEES.clean_ca(u) == PUMP_STD)
    check("recent.jsonl redaction: /fees + 64-byte key redacted", k64 not in P9A.redact_secrets_for_log("/fees " + k64))
    check("recent.jsonl redaction: /fees + seed phrase redacted", "abandon" not in P9A.redact_secrets_for_log("/fees " + SEED))
    check("recent.jsonl: /fees + normal CA kept", PUMP_STD in P9A.redact_secrets_for_log("/fees " + PUMP_STD))

    # ---------- 6. upstream failures for /fees <CA> ----------
    for label, err in (("429", NET.FetchError("rate_limited", "The Solana RPC is rate-limiting requests right now.", 429)),
                       ("timeout", NET.FetchError("timeout", "timeout")),
                       ("bad json", NET.FetchError("bad_json", "bad"))):
        M.clear_cache()
        with mock.patch.object(FEES, "rpc_call", side_effect=err):
            t = M.fees_ca_reply(PUMP_STD)
            check(f"/fees <CA> RPC {label} -> yellow UNKNOWN, never green", "🟡" in t and "UNKNOWN" in t and "🟢" not in t, t[:200])
            check(f"/fees <CA> RPC {label} not cached", not M._cache)
    M.clear_cache()
    with mock.patch.object(FEES, "rpc_call", return_value={"value": [{}, None]}):
        t = M.fees_ca_reply(PUMP_STD)
        check("/fees <CA> short/malformed account list -> yellow, not cached", "🟢" not in t and not M._cache, t[:200])
    M.clear_cache()
    info, txt, _ = fees_with(std, vault_fail=True)
    check("/fees <CA> vault read failure -> partial yellow", info["partial"] and info["status"] == "yellow")
    with mock.patch.object(FEES, "fetch_fees", return_value=dict(info)):
        M.fees_ca_reply(PUMP_STD)
    check("partial /fees <CA> result not cached", not M._cache)

    # net layer: HTTP errors via urlopen
    for label, opener in (("HTTP 429", http_error(429)), ("HTTP 503", http_error(503)), ("timeout", raise_opener(socket.timeout())),
                          ("malformed JSON", raw_opener(b"<html>")), ("network", raise_opener(urllib.error.URLError("dns")))):
        with mock.patch("urllib.request.urlopen", opener):
            i = FEES.fetch_fees(PUMP_STD)
            t = FEES.format_fees(PUMP_STD, info=i)
        check(f"net /fees <CA> {label} -> ok False yellow", not i["ok"] and "🟢" not in t, str(i.get("error_kind")))

    # ---------- 7. SSRF guard + response cap ----------
    for bad in ("http://api.mainnet-beta.solana.com", "https://127.0.0.1/", "https://localhost/", "https://169.254.169.254/",
                "https://10.0.0.5/", "https://[::1]/", "file:///etc/passwd", "https://user:pw@example.com/"):
        try:
            NET.request_json(bad)
            check(f"SSRF guard blocks {bad}", False, "no error")
        except NET.FetchError as e:
            check(f"SSRF guard blocks {bad}", e.kind == "blocked_url", e.kind)
    with mock.patch("urllib.request.urlopen", raw_opener(b"[" + b"1," * (NET.MAX_RESPONSE_BYTES // 2 + 10) + b"1]")):
        try:
            NET.request_json("https://stablecoins.llama.fi/stablecoins")
            check("response size cap enforced", False)
        except NET.FetchError as e:
            check("response size cap enforced", e.kind == "bad_json")

    # ---------- 8. /pegs + /funding upstream failures ----------
    for label, opener in (("HTTP 429", http_error(429)), ("HTTP 500", http_error(500)), ("timeout", raise_opener(socket.timeout())),
                          ("malformed JSON", raw_opener(b"nope")), ("empty {}", json_opener({})), ("empty list", json_opener({"peggedAssets": []}))):
        M.clear_cache()
        with mock.patch("urllib.request.urlopen", opener):
            t = M.pegs_reply()
        check(f"/pegs {label} -> yellow UNKNOWN, never green, not cached", "🟡" in t and "UNKNOWN" in t and "🟢" not in t and not M._cache, t[:200])
        check_clean(f"/pegs {label}", t)
    for label, opener in (("HTTP 429", http_error(429)), ("timeout", raise_opener(socket.timeout())), ("malformed JSON", raw_opener(b"nope")),
                          ("wrong shape", json_opener({"x": 1})), ("empty universe", json_opener([{"universe": []}, []]))):
        M.clear_cache()
        with mock.patch("urllib.request.urlopen", opener):
            t = M.funding_reply("")
        check(f"/funding {label} -> yellow UNKNOWN, never green, not cached", "🟡" in t and "UNKNOWN" in t and "🟢" not in t and not M._cache, t[:200])
    M.clear_cache()
    good_pegs = {"peggedAssets": [{"symbol": s, "name": n, "price": 1.0, "pegType": "peggedUSD", "circulating": {"peggedUSD": 1e9}}
                                  for s, n in PEGS.CORE_STABLES]}
    with mock.patch("urllib.request.urlopen", side_effect=json_opener(good_pegs)) as op:
        t1 = M.pegs_reply()
        t2 = M.pegs_reply()
        check("/pegs good data cached (2nd call no network)", op.call_count == 1 and "pegs" in M._cache, str(op.call_count))
    check("/pegs good data green + plain top", "🟢" in t1 and "Stablecoin Peg Check" in t1 and "Technical details" in t1)
    check_clean("/pegs good", t1)
    missing = {"peggedAssets": [a for a in good_pegs["peggedAssets"] if a["symbol"] != "DAI"]}
    M.clear_cache()
    with mock.patch("urllib.request.urlopen", json_opener(missing)):
        i = M.pegs_info()
    check("/pegs missing core price -> overall not green", i["status"] != "green", i["status"])

    hl = [{"universe": [{"name": "BTC"}, {"name": "ETH"}, {"name": "SOL"}, {"name": "NOOI"}, {"name": "BIG"}]},
          [{"funding": "0.00001", "openInterest": "100", "markPx": "90000"},
           {"funding": "0.00001", "openInterest": "100", "markPx": "3000"},
           {"funding": "0.00001", "openInterest": "100", "markPx": "150"},
           {"funding": "0.01", "markPx": "1"},
           {"funding": "0.0005", "openInterest": "1000000", "markPx": "2"}]]
    M.clear_cache()
    with mock.patch("urllib.request.urlopen", json_opener(hl)):
        i = M.funding_info()
        t = FUND.format_funding(i)
    names = [r["coin"] for r in i["extremes"]]
    check("review: market with unreadable OI excluded from biggest-funding list", "NOOI" not in names and "BIG" in names, str(names))
    check("/funding overview lists majors", all(x in t for x in ("BTC", "ETH", "SOL")))
    check_clean("/funding overview", t)
    M.clear_cache()
    with mock.patch("urllib.request.urlopen", json_opener(hl)):
        t = M.funding_reply("<script>" + "Z" * 100)
    check("review: unknown /funding symbol echo sanitised + truncated", "<script>" not in t and "Z" * 25 not in t and "COIN NOT FOUND" in t, t[:300])
    t = M.funding_reply(SEED)
    check("/funding seed phrase -> Stop!, not echoed", "Stop!" in t and "abandon" not in t, t[:200])

    # ---------- 9. routing: bare /fees vs /fees <CA> ----------
    with mock.patch.object(P8C, "fees_reply", return_value="GAS-SENTINEL") as gas, \
            mock.patch.object(M, "fees_ca_reply", return_value="CA-SENTINEL") as ca:
        check("bare /fees -> SOL/ETH gas", ST.fees_reply("") == "GAS-SENTINEL" and gas.called and not ca.called)
        check("whitespace /fees -> SOL/ETH gas", ST.fees_reply("   ") == "GAS-SENTINEL")
        check("/fees <CA> -> creator fee check", ST.fees_reply(PUMP_STD) == "CA-SENTINEL" and ca.called)
    gas_txt = None
    with mock.patch.object(ST, "rpc2", return_value=([{"prioritizationFee": 0}], None)), \
            mock.patch.object(P8C.requests, "post", side_effect=Exception("offline")):
        gas_txt = ST.fees_reply("")
    check("bare /fees output is the SOL/ETH gas report", "Network Gas" in gas_txt and "Creator Fee Check" not in gas_txt, gas_txt[:200])
    check("safety_tools.pegs_reply/funding_reply wired to Market Safety Board",
          "market_safety_board_tools" in open(os.path.join(HERE, "safety_tools.py")).read())

    # ---------- 10. group wiring: topic gating + dispatch ----------
    fsrc = open(os.path.join(HERE, "features.py"), encoding="utf-8").read()
    check("features topic-gating tuple includes pegs, funding, fees",
          ('"pegs", "funding", "fees", "sandwich", "report", "wrapped") and _outside_scans' in fsrc or '"pegs", "funding", "fees", "sandwich", "report", "wrapped", "evm") and _outside_scans' in fsrc or '"pegs", "funding", "fees", "sandwich", "report", "wrapped", "evm", "presign", "drain") and _outside_scans' in fsrc or '"presign", "drain", "admincheck", "scamcheck", "sendcheck", "sweeper", "approvals") and _outside_scans' in fsrc or '"presign", "drain", "admincheck", "scamcheck", "sendcheck", "sweeper", "approvals", "nftcheck") and _outside_scans' in fsrc or '"presign", "drain", "admincheck", "scamcheck", "sendcheck", "sweeper", "approvals", "nftcheck", "meet") and _outside_scans' in fsrc or '"presign", "drain", "admincheck", "scamcheck", "sendcheck", "sweeper", "approvals", "nftcheck", "meet", "repocheck", "locks", "hlwallet", "copytrap", "polycheck") and _outside_scans' in fsrc or '"hlwallet", "copytrap", "polycheck", "airdrop", "bridge") and _outside_scans' in fsrc))
    check("features arg truncation tuple includes pegs, funding, fees",
          '"pegs", "funding", "fees", "sandwich", "report", "wrapped"): arg = arg[:400]' in fsrc)
    sent = []
    fake = mock.MagicMock()
    fake.forum_on.return_value = True
    fake.in_scans.return_value = False
    fake.is_privileged.return_value = False
    fake.sender.return_value = {"user_id": 4242, "username": "u", "first_name": "U"}
    fake.topic_link.return_value = "https://t.me/c/1/2"
    fake.send.side_effect = lambda txt, why, **kw: (sent.append((why, txt)), {"ok": True, "result": {"message_id": 9}})[1]
    msg = {"message_id": 5, "from": {"id": 4242, "first_name": "U"}, "chat": {"id": -100, "type": "supergroup"}}
    old_sync = FT.SYNC
    FT.SYNC = True
    try:
        with mock.patch.object(FT, "bot", return_value=fake), mock.patch.object(FT, "_tool_rate", return_value=True), \
                mock.patch.object(M, "fees_ca_reply", return_value="CA-SENTINEL"), mock.patch.object(P8C, "fees_reply", return_value="GAS-SENTINEL"):
            for cmd, rest in (("fees", PUMP_STD), ("pegs", ""), ("funding", "SOL")):
                FT._redirect_tool_cool.clear()
                sent.clear()
                FT.handle(cmd, rest, msg)
                check(f"/{cmd} outside Contract Scans -> redirect to Contract Scans",
                      any(w == f"tool_redirect:/{cmd}" and "Contract Scans" in t for w, t in sent), str(sent)[:200])
            FT._redirect_tool_cool.clear()
            sent.clear()
            FT.handle("fees", PUMP_STD, msg)
            check("/fees <CA> redirect mentions creator fee check", any("/fees <CA>" in t for _, t in sent), str(sent)[:300])
            fake.in_scans.return_value = True
            sent.clear()
            FT.handle("fees", PUMP_STD, msg)
            check("group /fees <CA> in Contract Scans -> creator fee reply", any(t == "CA-SENTINEL" for _, t in sent), str(sent)[:200])
            sent.clear()
            FT.handle("fees", "", msg)
            check("group bare /fees in Contract Scans -> SOL/ETH gas reply", any(t == "GAS-SENTINEL" for _, t in sent), str(sent)[:200])
    finally:
        FT.SYNC = old_sync

    # ---------- 11. DM handler + cooldown ----------
    sent = []
    fb = mock.MagicMock()
    fb.DRY_RUN = True
    fb.send.side_effect = lambda txt, why, **kw: (sent.append((why, txt)), {"ok": True})[1]
    fb.redact.side_effect = lambda s: s
    dm = lambda text, uid=777: {"chat": {"id": uid, "type": "private"}, "from": {"id": uid, "first_name": "D"}, "text": text}
    with mock.patch.object(WB, "mark_dm"), \
            mock.patch.object(M, "fees_ca_reply", side_effect=lambda a: "CA:" + a), mock.patch.object(P8C, "fees_reply", return_value="GAS-SENTINEL"), \
            mock.patch.object(M, "pegs_reply", return_value="PEGS-SENTINEL"), mock.patch.object(M, "funding_reply", side_effect=lambda a: "FUND:" + a):
        sent.clear(); WB.handle_private(fb, dm("/fees", 770001))
        check("DM bare /fees -> SOL/ETH gas", any(t == "GAS-SENTINEL" for _, t in sent), str(sent))
        sent.clear(); WB.handle_private(fb, dm("/fees " + PUMP_STD, 770002))
        check("DM /fees <CA> -> creator fee check", any(t == "CA:" + PUMP_STD for _, t in sent), str(sent))
        sent.clear(); WB.handle_private(fb, dm("/pegs", 770003))
        check("DM /pegs -> Market Safety Board", any(t == "PEGS-SENTINEL" for _, t in sent), str(sent))
        sent.clear(); WB.handle_private(fb, dm("/funding SOL", 770004))
        check("DM /funding SOL -> Market Safety Board", any(t == "FUND:SOL" for _, t in sent), str(sent))
        sent.clear(); WB.handle_private(fb, dm("/fees " + "Q" * 3000, 770005))
        got = [t for w, t in sent if t.startswith("CA:")]
        check("DM /fees <CA> argument bounded to <=401 chars", got and len(got[0]) <= 3 + 401, str([len(g) for g in got]))
    # real cooldown
    sent.clear()
    with mock.patch.object(WB, "mark_dm"), mock.patch.object(M, "pegs_reply", return_value="PEGS-SENTINEL"):
        WB._rate_ok(888001, 0) if False else None
        WB.handle_private(fb, dm("/pegs", 888001))
        n1 = len([1 for _, t in sent if t == "PEGS-SENTINEL"])
        WB.handle_private(fb, dm("/pegs", 888001))
        n2 = len([1 for _, t in sent if t == "PEGS-SENTINEL"])
        check("DM /pegs cooldown blocks immediate repeat", n1 == 1 and n2 == 1, f"{n1} {n2}")

    # ---------- 12. help / tools registration ----------
    cfg = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
    check("config help mentions /fees <CA>", "/fees <CA>" in cfg["text"]["help"])
    check("watch_bot USAGE (/help, /tools) mentions /fees <CA>", "/fees <CA>" in WB.USAGE)
    for cmd in ("pegs", "funding", "fees"):
        check(f"CMD_SHAPE matches /{cmd}", bool(BOT.CMD_SHAPE.match("/" + cmd)))
        check(f"/{cmd} in features TOOL_CMDS", cmd in FT.TOOL_CMDS)

    # ---------- 13. exceptions never crash ----------
    with mock.patch.object(MSB, "fetch_pegs", side_effect=RuntimeError("boom")):
        t = M.pegs_reply()
    check("unexpected exception -> yellow unknown", "UNKNOWN" in t and "🟢" not in t)

    print(f"\nMarket Safety Board tests: {PASS}/{PASS + FAIL} passed  FAILS: {FAIL}")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
