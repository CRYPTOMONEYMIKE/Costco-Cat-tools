#!/usr/bin/env python3
"""Phase 13A test suite: /nftcheck (Solana Spam/Drainer NFT & cNFT Link/Metadata Checker).

Runs:
  1. Standalone phase13a package unit tests (phase13a.tests.test_phase13a)
  2. Bot wiring checks (safety_tools, watch_bot DM, features Contract Scans + redirect,
     bot.CMD_SHAPE, config.json /help, phase9a_tools log redaction)
  3. End-to-end mocked-RPC & secret-paste Stop! / recent.jsonl zero-leak tests
  4. Optional non-flaky live-smoke check against free public Solana RPC (tolerates 429/offline cleanly)
"""

import base64
import json
import os
import re
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bot as BOT
import features as FT
import phase9a_tools as P9A
import safety_tools as ST
import watch_bot as WB
from phase13a import (
    SECRET_WARNING,
    RpcError,
    SolanaNftRpcClient,
    analyze_nftcheck,
    defang_url,
    derive_metadata_pda,
    inspect_nft_metadata,
)
from phase13a.tests.test_phase13a import (
    SAMPLE_MINT_1,
    SAMPLE_MINT_2,
    SAMPLE_WALLET,
    FakeNftRpcClient,
    _build_metaplex_bytes,
)

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}" + (f" -- {detail}" if detail else ""))


def check_clean(label, txt):
    low = (txt or "").lower()
    check(f"{label}: no banned words", not bool(WB.BANNED.search(txt or "")), (txt or "")[:200])
    for ai in ("delve", "tapestry", "game-changer", "in conclusion", "navigate the"):
        check(f"{label}: no AI giveaway '{ai}'", ai not in low)


def main():
    global PASS, FAIL

    # 1. Run standalone package unit tests
    loader = unittest.TestLoader()
    suite = loader.discover(os.path.join(HERE, "phase13a", "tests"), pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=0)
    res = runner.run(suite)
    pkg_count = res.testsRun
    pkg_ok = res.wasSuccessful()
    check(f"phase13a package tests ({pkg_count} tests)", pkg_ok, f"errors={len(res.errors)} failures={len(res.failures)}")

    # 2. Bot wiring checks
    check("safety_tools exports nftcheck_reply", hasattr(ST, "nftcheck_reply") and callable(ST.nftcheck_reply))
    check("safety_tools exports phase13a_bound_arg", hasattr(ST, "phase13a_bound_arg") and callable(ST.phase13a_bound_arg))
    check("safety_tools exports phase13a_secret_pasted", hasattr(ST, "phase13a_secret_pasted") and callable(ST.phase13a_secret_pasted))
    check("features.NET_CMDS includes nftcheck", "nftcheck" in FT.NET_CMDS)
    check("features.TOOL_CMDS includes nftcheck", "nftcheck" in FT.TOOL_CMDS)
    check("bot.CMD_SHAPE matches /nftcheck <wallet>", bool(BOT.CMD_SHAPE.match(f"/nftcheck {SAMPLE_WALLET}")))
    check("bot.CMD_SHAPE matches bare /nftcheck", bool(BOT.CMD_SHAPE.match("/nftcheck")))
    check("bot.CMD_SHAPE matches /nftcheck@CostcopussycatCCAT_bot <wallet>", bool(BOT.CMD_SHAPE.match(f"/nftcheck@CostcopussycatCCAT_bot {SAMPLE_WALLET}")))

    cfg = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
    check("config.json /help mentions /nftcheck", "/nftcheck" in cfg["text"]["help"])
    check("watch_bot.USAGE mentions /nftcheck", "/nftcheck" in WB.USAGE)

    # Check features.py Contract Scans redirect tuple
    fsrc = open(os.path.join(HERE, "features.py"), encoding="utf-8").read()
    check("features.py redirects /nftcheck outside Contract Scans", '"nftcheck") and _outside_scans' in fsrc or '"nftcheck", "meet") and _outside_scans' in fsrc or '"nftcheck", "meet", "repocheck", "locks", "hlwallet", "copytrap", "polycheck") and _outside_scans' in fsrc or '"hlwallet", "copytrap", "polycheck", "airdrop", "bridge") and _outside_scans' in fsrc)

    # 3. Secret-paste Stop! guard & recent.jsonl log redaction
    SEED = "abandon ability able about above absent absorb abstract absurd abuse access accident"
    HEX64 = "a1b2c3d4" * 8
    JSONKEY = "[" + ",".join(str(i) for i in range(64)) + "]"

    for label, sec in (("seed", SEED), ("hex64", HEX64), ("jsonkey", JSONKEY)):
        check(f"phase13a_secret_pasted detects {label}", ST.phase13a_secret_pasted("nftcheck", sec))
        rep = ST.nftcheck_reply(sec)
        check(f"nftcheck_reply({label}) -> Stop! zero echo", "Stop!" in rep and sec[:16] not in rep, rep[:160])
        # Even oversized secret (>400 chars) is NOT truncated before Stop!
        big_sec = (" " * 420) + sec
        bounded = ST.phase13a_bound_arg("nftcheck", big_sec)
        check(f"phase13a_bound_arg keeps oversized {label} for Stop!", bounded.startswith("/nftcheck "))
        red = P9A.redact_secrets_for_log("/nftcheck " + sec)
        check(f"phase9a_tools redacts /nftcheck {label}", "[redacted potential secret]" in red and sec[:12] not in red, red)

    # Public address NOT redacted
    pub_line = "/nftcheck " + SAMPLE_WALLET
    check("phase9a_tools keeps public /nftcheck wallet", P9A.redact_secrets_for_log(pub_line) == pub_line)
    long_line = "/nftcheck " + ("A" * 300)
    red_long = P9A.redact_secrets_for_log(long_line)
    check("phase9a_tools truncates long /nftcheck arg", "[truncated" in red_long and len(red_long) < 250, red_long)

    # Test bot.record_recent writes redacted /nftcheck secret
    with tempfile.TemporaryDirectory() as td:
        old_rp = BOT.RECENT_PATH
        BOT.RECENT_PATH = os.path.join(td, "recent.jsonl")
        try:
            BOT.record_recent(
                {"message_id": 1, "chat": {"id": 1}, "from": {"id": 5, "first_name": "x"}, "text": "/nftcheck " + SEED, "date": int(time.time())},
                False,
                "command",
            )
            blob = open(BOT.RECENT_PATH, encoding="utf-8").read()
        finally:
            BOT.RECENT_PATH = old_rp
    check("bot.record_recent redacts /nftcheck seed", "abandon" not in blob and "[redacted potential secret]" in blob, blob)

    # 4. Over-length non-secret argument cleanly rejected
    over_rep = ST.nftcheck_reply("A" * 450)
    check("over-length /nftcheck rejected cleanly", "too long" in over_rep.lower() and "🟡" in over_rep)
    check_clean("over-length", over_rep)

    # 5. End-to-end mocked DM execution via watch_bot.handle_private
    sent = []

    class DummyBot:
        DRY_RUN = True
        def send(self, text, why="", chat_id=None, **kw):
            sent.append((text, why, chat_id))
            return {"ok": True, "result": {"message_id": 1}}
        def log(self, *a, **kw):
            pass

    orig_fn = ST.nftcheck_reply
    try:
        fake_client = FakeNftRpcClient(
            has_helius=True,
            das_assets={
                "items": [
                    {
                        "id": SAMPLE_MINT_1,
                        "content": {
                            "json_uri": "https://arweave.net/dm1",
                            "metadata": {
                                "name": "Claim 2000 USDC — pumps.fan",
                                "symbol": "VOUCHER",
                                "description": "Visit https://pumps.fan/claim to redeem your voucher.",
                                "attributes": [],
                            },
                            "links": {"external_url": "https://pumps.fan/claim"},
                        },
                        "compression": {"compressed": True},
                        "grouping": [{"group_key": "collection", "verified": False}],
                    }
                ],
                "total": 1,
            },
        )
        ST.nftcheck_reply = lambda arg="": orig_fn(arg, client=fake_client)
        WB._rate.clear() if hasattr(WB, '_rate') else None
        handled = WB.handle_private(
            DummyBot(),
            {"chat": {"id": 999777}, "from": {"id": 999777, "first_name": "Mike"}, "text": f"/nftcheck {SAMPLE_WALLET}"},
        )
        check("watch_bot.handle_private handles /nftcheck DM", handled is True and len(sent) == 1)
        if sent:
            dm_txt, dm_why, dm_cid = sent[0]
            check("DM reply tagged private:/nftcheck", dm_why == "private:/nftcheck" and dm_cid == 999777)
            check("DM reply flags spam cNFT & defangs pumps[.]fan", "🔴 HIGH RISK" in dm_txt and "pumps[.]fan" in dm_txt and "https://pumps.fan" not in dm_txt, dm_txt[:300])
            check_clean("DM reply", dm_txt)
    finally:
        ST.nftcheck_reply = orig_fn

    # 6. lookalike_v2 integration test on real lookalike domains
    nft_look = {
        "mint": SAMPLE_MINT_1,
        "name": "Pump Voucher",
        "symbol": "PUMP",
        "uri": "https://arweave.net/test",
        "description": "Claim at https://pumps.fan/drop",
        "external_url": "https://pumps.fan/drop",
        "compressed": True,
        "collection_verified": False,
    }
    assess = inspect_nft_metadata(nft_look)
    check("lookalike_v2 flags pumps.fan inside NFT metadata as high risk", assess["risk"] == "high" and assess["score"] >= 60, str(assess))
    check("pumps.fan defanged in assessment", any("pumps[.]fan" in l["url"] for l in assess["links"]))

    # 7. Non-flaky live public RPC smoke test (tolerates network/429 cleanly)
    try:
        live_res = analyze_nftcheck(SAMPLE_MINT_1, client=SolanaNftRpcClient(helius_api_key="", timeout=8.0))
        live_rep = live_res["reply"]
        check("live public RPC smoke test returns clean formatted reply", isinstance(live_rep, str) and "Technical Details" in live_rep and "Not financial advice" in live_rep)
        check_clean("live smoke", live_rep)
    except Exception as e:
        check("live public RPC smoke test never raises", False, str(e))

    total = PASS + FAIL + pkg_count
    print(f"\nPhase 13A tests: {PASS + pkg_count}/{total} passed (package tests counted: {pkg_count})  FAILS: {FAIL}")
    sys.exit(1 if (FAIL or not pkg_ok) else 0)


if __name__ == "__main__":
    main()
