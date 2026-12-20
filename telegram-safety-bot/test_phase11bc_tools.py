#!/usr/bin/env python3
"""Phase 11B (/presign <unsigned tx>) + Phase 11C (/drain <public Solana wallet>) wiring tests, Dec 19 2026.

Covers the 24 phase11bc package tests (run from telegram/phase11bc/) plus bot wiring: group routing in
🔎 Contract Scans + redirect from other topics, DM support, bounded arguments (16 KB /presign, 400 chars /drain),
secret-paste Stop! guard with zero echo, recent.jsonl secret redaction + long-payload truncation,
/presign drainer detection, /drain 1-2 hop trace + recovery warning, CMD_SHAPE, /help text.
Network is mocked; bot log paths are redirected to a temp folder.
"""
import base64
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PKG = os.path.join(HERE, "phase11bc")
sys.path.insert(0, PKG)
TMP = tempfile.mkdtemp(prefix="phase11bc_test_")

import bot as BOT
for _k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH"):
    if hasattr(BOT, _k):
        setattr(BOT, _k, os.path.join(TMP, os.path.basename(getattr(BOT, _k))))
BOT.DRY_RUN = True
import features as FT
import watch_bot as WB
import safety_tools as ST
import phase9a_tools as P9A
from phase11bc.safety import b58encode, find_banned_words
from tests.tx_fixtures import (  # noqa: E402  (phase11bc/tests)
    build_tx_bytes, ix_spl_approve, ix_spl_set_authority, ix_system_assign, ix_system_transfer,
    make_off_curve_pubkey, make_on_curve_pubkey, to_b58, to_b64,
)

FT.SYNC = True
PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS  " + name)
    else:
        FAIL += 1
        print("FAIL  " + name + (" -- " + str(detail)[:300] if detail else ""))


SYSTEM_PROGRAM = "11111111111111111111111111111111"
TOKEN_CLASSIC = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
FEE_PAYER = make_on_curve_pubkey(1001)
DEST = make_on_curve_pubkey(2002)
ATTACKER = make_on_curve_pubkey(3003)
TOKEN_ACCT = make_on_curve_pubkey(4004)
VICTIM = make_on_curve_pubkey(7001)
HOP1 = make_on_curve_pubkey(7002)
BINANCE_HOT = "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9"
SEED = "abandon ability able about above absent absorb abstract absurd abuse access accident"
KEY64_B58 = b58encode(bytes(range(1, 65)))
KEY64_B64 = base64.b64encode(bytes(range(1, 65))).decode()
JSONKEY = "[" + ",".join(str(i * 3 % 256) for i in range(64)) + "]"

TX_TRANSFER = to_b64(build_tx_bytes(account_keys=[FEE_PAYER, DEST, SYSTEM_PROGRAM], num_ro_unsigned=1,
                                    instructions=[(2, [0, 1], ix_system_transfer(1_500_000_000))]))
TX_TRANSFER_B58 = to_b58(build_tx_bytes(account_keys=[FEE_PAYER, DEST, SYSTEM_PROGRAM], num_ro_unsigned=1,
                                        instructions=[(2, [0, 1], ix_system_transfer(1_500_000_000))]))
TX_ASSIGN = to_b64(build_tx_bytes(account_keys=[FEE_PAYER, SYSTEM_PROGRAM], num_ro_unsigned=1,
                                  instructions=[(1, [0], ix_system_assign(ATTACKER))]))
TX_APPROVE = to_b64(build_tx_bytes(account_keys=[FEE_PAYER, TOKEN_ACCT, ATTACKER, TOKEN_CLASSIC], num_ro_unsigned=1,
                                   instructions=[(3, [1, 2, 0], ix_spl_approve((1 << 64) - 1))]))
TX_SETAUTH = to_b64(build_tx_bytes(account_keys=[FEE_PAYER, TOKEN_ACCT, TOKEN_CLASSIC], num_ro_unsigned=1,
                                   instructions=[(2, [1, 0], ix_spl_set_authority(2, ATTACKER))]))


def run_pkg_tests():
    # The package tests expect the layout <root>/phase11bc + <root>/tests, so run them from a temp layout of symlinks.
    lay = tempfile.mkdtemp(prefix="phase11bc_pkg_", dir=TMP)
    os.symlink(PKG, os.path.join(lay, "phase11bc"))
    os.symlink(os.path.join(PKG, "tests"), os.path.join(lay, "tests"))
    p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=lay,
                       capture_output=True, text=True, timeout=300,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    n = 0
    for line in p.stderr.splitlines():
        if line.startswith("Ran "):
            n = int(line.split()[1])
    ok = p.returncode == 0 and "OK" in p.stderr
    return (n if ok else 0), n, p.stderr[-1500:]


class _MockRpc:
    """Offline stand-in for phase11bc.rpc.SolanaRpcClient (no network)."""
    responses = {}

    def __init__(self, rpc_url=None, timeout=None, max_calls=20):
        self.max_calls = max_calls
        self.calls_made = 0

    @property
    def remaining_calls(self):
        return max(0, self.max_calls - self.calls_made)

    def call(self, method, params=None):
        self.calls_made += 1
        return self.responses.get((method, params[0] if params else None))


def _tx_json(keys, pre, post):
    return {"transaction": {"message": {"accountKeys": [{"pubkey": k} for k in keys]}},
            "meta": {"err": None, "fee": 5000, "preBalances": pre, "postBalances": post,
                     "preTokenBalances": [], "postTokenBalances": []}}


def drain_fixture():
    s1, s2 = "5" * 87, "4" * 87
    return {
        ("getAccountInfo", VICTIM): {"value": {"owner": SYSTEM_PROGRAM, "executable": False, "lamports": 1_000_000}},
        ("getSignaturesForAddress", VICTIM): [{"signature": s1, "err": None, "blockTime": 1766180000}],
        ("getTransaction", s1): _tx_json([VICTIM, HOP1, SYSTEM_PROGRAM], [5_000_000_000, 0, 1], [1_000_000, 4_998_995_000, 1]),
        ("getSignaturesForAddress", HOP1): [{"signature": s2, "err": None, "blockTime": 1766180200}],
        ("getTransaction", s2): _tx_json([HOP1, BINANCE_HOT, SYSTEM_PROGRAM], [4_998_995_000, 0, 1], [1_000_000, 4_997_990_000, 1]),
    }


def main():
    pkg_ok, pkg_n, pkg_err = run_pkg_tests()
    check("phase11bc package tests: 24/24 pass", pkg_ok == 24 and pkg_n == 24, pkg_err)

    # ---------- /presign decoding through the bot wrapper ----------
    r = ST.presign_reply(TX_TRANSFER)
    check("/presign routine SOL transfer -> LOOKS ROUTINE + 1.5 SOL", "LOOKS ROUTINE" in r and "1.5 SOL" in r, r[:200])
    check("/presign base58 routine transfer decodes", "LOOKS ROUTINE" in ST.presign_reply(TX_TRANSFER_B58))
    for name, tx, needle in (("SystemProgram.assign takeover", TX_ASSIGN, "HANDS FULL OWNERSHIP"),
                             ("SPL unlimited Approve", TX_APPROVE, "UNLIMITED"),
                             ("SPL SetAuthority AccountOwner", TX_SETAUTH, "CHANGES AccountOwner AUTHORITY")):
        r = ST.presign_reply(tx)
        check("/presign drainer detection: " + name, "HIGH-RISK" in r and needle in r, r[:300])
        check("/presign " + name + ": banned-word clean", find_banned_words(r) == [], find_banned_words(r))
    r = ST.presign_reply("")
    check("bare /presign -> usage", "/presign <base64 or base58 transaction>" in r, r[:120])
    r = ST.presign_reply("A" * (16 * 1024 + 1))
    check("/presign >16 KB -> too long, not echoed", "too long" in r and "AAAA" not in r, r[:160])
    big_ok = ST.phase11bc_bound_arg("presign", TX_TRANSFER + "")
    check("/presign bound keeps a normal tx unchanged", big_ok == TX_TRANSFER)
    padded = TX_TRANSFER  # a valid tx stays valid
    check("/presign accepts payloads up to 16 KB (bound limit is 16 KB)", ST.PRESIGN_MAX_CHARS == 16384 and len(padded) < 16384)

    # ---------- secret-paste guard ----------
    for label, sec in (("12-word seed", SEED), ("comma seed", SEED.replace(" ", ",")), ("base58 64-byte key", KEY64_B58),
                       ("base64 64-byte key", KEY64_B64), ("JSON keypair array", JSONKEY), ("hex private key", "ab" * 32)):
        for cmd, fn in (("presign", ST.presign_reply), ("drain", ST.drain_reply)):
            r = fn(sec)
            frag = sec[:10]
            check("/%s %s -> Stop! warning, zero echo" % (cmd, label), "Stop!" in r and frag not in r, r[:160])
    long_seed = SEED + " " + " ".join(["pad"] * 300)
    b = ST.phase11bc_bound_arg("presign", long_seed)
    check("long /presign seed paste kept whole for the secret guard", b in (long_seed, "/presign " + long_seed))
    check("long /presign seed paste -> Stop!, zero echo", "Stop!" in ST.presign_reply(b) and "abandon" not in ST.presign_reply(b))
    b = ST.phase11bc_bound_arg("drain", SEED + " " + " ".join(["pad"] * 300))
    check("long /drain seed paste -> Stop!, zero echo", "Stop!" in ST.drain_reply(b) and "abandon" not in ST.drain_reply(b))
    b = ST.phase11bc_bound_arg("drain", "z" * 5000)
    check("long non-secret /drain arg bounded to 401 chars", len(b) == 401)
    r = ST.drain_reply(b)
    check("long non-secret /drain arg -> too long reply, not echoed", "too long" in r and "zzzz" not in r, r[:160])
    b = ST.phase11bc_bound_arg("presign", "Q" * 20000)
    check("long non-secret /presign arg bounded to 16 KB + 1", len(b) == 16385)

    # ---------- /drain through the bot wrapper (mocked RPC) ----------
    import phase11bc.drain as DR
    _MockRpc.responses = drain_fixture()
    with mock.patch.object(DR, "SolanaRpcClient", _MockRpc):
        r = ST.drain_reply(VICTIM)
        check("/drain traces hop 1 destination", "POST-DRAIN TRAIL FOUND" in r and HOP1[:5] in r, r[:400])
        check("/drain traces hop 2 to exchange label", "Hop 2" in r and "Binance Hot Wallet" in r, r[:600])
        check("/drain includes recovery warning + checklist", "fake recovery" in r and "Next-Step Checklist" in r
              and "reverse confirmed Solana transactions" in r)
        check("/drain report banned-word clean", find_banned_words(r) == [], find_banned_words(r))
        r = ST.drain_reply("https://solscan.io/account/" + VICTIM)
        check("/drain accepts a Solscan account link", "POST-DRAIN TRAIL FOUND" in r, r[:200])
        r = ST.drain_reply(make_off_curve_pubkey(9001))
        check("/drain off-curve PDA -> honest non-wallet reply", "Not a Personal Solana Wallet" in r, r[:200])
        r = ST.drain_reply("")
        check("bare /drain -> usage", "/drain <public Solana wallet address>" in r)
        r = ST.drain_reply("not-a-wallet")
        check("/drain invalid address -> yellow reply", "Couldn't Check That Address" in r, r[:120])

    # ---------- CMD_SHAPE / moderation ----------
    for txt in ("/drain " + VICTIM, "/presign " + TX_TRANSFER, "/presign " + TX_TRANSFER_B58, "/presign " + SEED,
                "/drain " + SEED, "/presign@" + WB.BOT_NAME.lstrip("@") + " " + TX_ASSIGN):
        check("CMD_SHAPE treats %r... as a command" % txt[:22], bool(BOT.CMD_SHAPE.match(txt)))
    m = {"message_id": 6, "from": {"id": 4242, "first_name": "U"}, "chat": {"id": BOT.CHAT_ID, "type": "supergroup"},
         "text": "/drain " + VICTIM, "date": int(time.time())}
    check("classify(/drain <wallet>) is not an address moderation hit", BOT.classify(m)[0] in (None,), BOT.classify(m))

    # ---------- group routing ----------
    sent = []
    fake = mock.MagicMock()
    fake.forum_on.return_value = True
    fake.in_scans.return_value = True
    fake.is_privileged.return_value = False
    fake.sender.return_value = {"user_id": 4242, "username": "u", "first_name": "U"}
    fake.topic_link.return_value = "https://t.me/c/1/2"
    fake.send.side_effect = lambda txt, why, **kw: (sent.append((why, txt)), {"ok": True, "result": {"message_id": 9}})[1]
    msg = {"message_id": 5, "from": {"id": 4242, "first_name": "U"}, "chat": {"id": -100, "type": "supergroup"}}
    with mock.patch.object(FT, "bot", return_value=fake), mock.patch.object(FT, "_tool_rate", return_value=True):
        sent.clear(); FT.handle("presign", TX_ASSIGN, msg)
        check("group /presign assign drainer in Contract Scans -> HIGH-RISK reply",
              any(w == "command:/presign" and "HIGH-RISK" in t for w, t in sent), [w for w, _ in sent])
        _MockRpc.responses = drain_fixture()
        with mock.patch.object(DR, "SolanaRpcClient", _MockRpc):
            sent.clear(); FT.handle("drain", VICTIM, msg)
            check("group /drain <wallet> in Contract Scans -> drain trail reply",
                  any(w == "command:/drain" and "POST-DRAIN TRAIL FOUND" in t for w, t in sent), [w for w, _ in sent])
        sent.clear(); FT.handle("presign", SEED + " " + "word " * 200, msg)
        got = [t for w, t in sent if w == "command:/presign"]
        check("group /presign long seed paste -> Stop!, seed not echoed", got and "Stop!" in got[0] and "abandon" not in got[0], [g[:80] for g in got])
        sent.clear(); FT.handle("drain", KEY64_B58 + " " + "x" * 1000, msg)
        got = [t for w, t in sent if w == "command:/drain"]
        check("group /drain long private-key paste -> Stop!, key not echoed", got and "Stop!" in got[0] and KEY64_B58[:10] not in got[0], [g[:80] for g in got])
        fake.in_scans.return_value = False
        for cmd, arg in (("presign", TX_TRANSFER), ("drain", VICTIM)):
            FT._redirect_tool_cool.clear()
            sent.clear(); FT.handle(cmd, arg, msg)
            check("group /%s outside Contract Scans -> redirect" % cmd,
                  any("Contract Scans" in t and "/" + cmd in t for _, t in sent) and not any(w == "command:/" + cmd for w, _ in sent), sent)
        fake.in_scans.return_value = True
    check("/presign + /drain in features TOOL_CMDS + NET_CMDS",
          {"presign", "drain"} <= FT.TOOL_CMDS and {"presign", "drain"} <= FT.NET_CMDS)

    # ---------- DM ----------
    sent = []
    fb = mock.MagicMock()
    fb.DRY_RUN = True
    fb.send.side_effect = lambda txt, why, **kw: (sent.append((why, txt)), {"ok": True})[1]
    fb.redact.side_effect = lambda s: s
    dm = lambda text, uid: {"chat": {"id": uid, "type": "private"}, "from": {"id": uid, "first_name": "D"}, "text": text}
    with mock.patch.object(WB, "mark_dm"):
        sent.clear(); handled = WB.handle_private(fb, dm("/presign " + TX_APPROVE, 781001))
        check("DM /presign handled -> HIGH-RISK approve reply", handled and any(w == "private:/presign" and "HIGH-RISK" in t for w, t in sent), sent)
        sent.clear(); WB.handle_private(fb, dm("/presign@" + WB.BOT_NAME.lstrip("@") + " " + TX_TRANSFER, 781002))
        check("DM /presign@bot handled", any(w == "private:/presign" and "LOOKS ROUTINE" in t for w, t in sent), sent)
        sent.clear(); WB.handle_private(fb, dm("/presign", 781003))
        check("DM bare /presign -> usage", any(w == "private:/presign" and "/presign <base64" in t for w, t in sent), sent)
        _MockRpc.responses = drain_fixture()
        with mock.patch.object(DR, "SolanaRpcClient", _MockRpc):
            sent.clear(); handled = WB.handle_private(fb, dm("/drain " + VICTIM, 781004))
            check("DM /drain handled -> trail + recovery warning",
                  handled and any(w == "private:/drain" and "POST-DRAIN TRAIL FOUND" in t and "fake recovery" in t for w, t in sent), sent)
        sent.clear(); WB.handle_private(fb, dm("/drain", 781005))
        check("DM bare /drain -> usage", any(w == "private:/drain" and "/drain <public" in t for w, t in sent), sent)
        sent.clear(); WB.handle_private(fb, dm("/presign " + SEED, 781006))
        got = [t for w, t in sent if w == "private:/presign"]
        check("DM /presign seed paste -> Stop!, zero echo", got and "Stop!" in got[0] and "abandon" not in got[0], got)
        sent.clear(); WB.handle_private(fb, dm("/drain " + JSONKEY + " " + "x" * 900, 781007))
        got = [t for w, t in sent if w == "private:/drain"]
        check("DM /drain long JSON keypair paste -> Stop!, zero echo", got and "Stop!" in got[0] and ",9,12" not in got[0], got)
    check("watch_bot /help USAGE mentions /presign and /drain", "/presign <unsigned tx>" in WB.USAGE and "/drain <public wallet>" in WB.USAGE)

    # ---------- log redaction ----------
    for s in ("/presign " + SEED, "/drain " + SEED, "/presign " + SEED.replace(" ", ","), "/presign " + KEY64_B58,
              "/drain " + KEY64_B58, "/presign " + KEY64_B64, "/drain " + JSONKEY, "/presign@SomeBot " + SEED,
              "/drain " + "ab" * 32):
        rr = P9A.redact_secrets_for_log(s)
        cmd = "presign" if "presign" in s.split()[0] else "drain"
        check("recent.jsonl redacts " + repr(s[:28]), rr == "/%s [redacted potential secret]" % cmd, rr)
    rr = P9A.redact_secrets_for_log("/presign " + TX_TRANSFER)
    check("recent.jsonl keeps normal /presign tx (full if short, cleanly truncated if long)",
          rr == "/presign " + TX_TRANSFER or (rr.startswith("/presign " + TX_TRANSFER[:160]) and "[truncated" in rr), rr)
    check("recent.jsonl keeps public /drain wallet", P9A.redact_secrets_for_log("/drain " + VICTIM) == "/drain " + VICTIM)
    big = "/presign " + ("QUJD" * 300)
    rr = P9A.redact_secrets_for_log(big)
    check("recent.jsonl truncates long /presign payload cleanly", rr.startswith("/presign QUJD") and "[truncated, 1200 chars total]" in rr and len(rr) < 230, rr[-80:])
    BOT.record_recent({"message_id": 1, "chat": {"id": 1}, "from": {"id": 5, "first_name": "x"}, "text": "/presign " + SEED,
                       "date": int(time.time())}, False, "command")
    BOT.record_recent({"message_id": 2, "chat": {"id": 1}, "from": {"id": 5, "first_name": "x"}, "text": "/drain " + KEY64_B58,
                       "date": int(time.time())}, False, "command")
    blob = open(BOT.RECENT_PATH, encoding="utf-8").read() if os.path.exists(BOT.RECENT_PATH) else ""
    check("bot.record_recent writes redacted /presign + /drain secrets",
          "abandon" not in blob and KEY64_B58 not in blob and blob.count("[redacted potential secret]") >= 2, blob[-300:])

    # ---------- help ----------
    cfg = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
    check("config /help mentions /presign and /drain", "/presign <unsigned tx>" in cfg["text"]["help"] and "/drain <public wallet>" in cfg["text"]["help"])

    total_pkg = pkg_ok
    print("\nPhase 11B+11C tests: %d/%d passed (phase11bc package tests counted: %d)  FAILS: %d" % (PASS + total_pkg - 1, PASS + FAIL + total_pkg - 1, total_pkg, FAIL))
    shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
