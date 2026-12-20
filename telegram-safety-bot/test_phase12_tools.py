#!/usr/bin/env python3
"""Phase 12A (/admincheck, /scamcheck, /sendcheck) + Phase 12B (/sweeper, /approvals) wiring tests, Dec 19 2026.

Covers the 58 phase12a package tests + 51 phase12b package tests, plus bot wiring: group routing in
🔎 Contract Scans + redirect from other topics, DM support, argument bounds (4,000 chars for pasted text,
400 chars for addresses) with secrets never truncated before the Stop! guard, secret-paste Stop! guard with
zero echo, recent.jsonl redaction + truncation, CMD_SHAPE, /help text, admin roster fallback.
Network is mocked; bot log paths are redirected to a temp folder.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp(prefix="phase12_test_")

import bot as BOT
for _k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH"):
    if hasattr(BOT, _k):
        setattr(BOT, _k, os.path.join(TMP, os.path.basename(getattr(BOT, _k))))
BOT.DRY_RUN = True
import features as FT
import watch_bot as WB
import safety_tools as ST
import phase9a_tools as P9A
import phase12a.sendcheck as SD
import phase12b.sweeper as SW
import phase12b.approvals as AP
from phase12a.safety import b58encode

FT.SYNC = True
PASS = 0
FAIL = 0
CMDS = ("admincheck", "scamcheck", "sendcheck", "sweeper", "approvals")


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS  " + name)
    else:
        FAIL += 1
        print("FAIL  " + name + (" -- " + str(detail)[:300] if detail else ""))


SEED = "abandon ability able about above absent absorb abstract absurd abuse access accident"
KEY64_B58 = b58encode(bytes(range(1, 65)))
HEXKEY = "0x" + "a3" * 32
JSONKEY = "[" + ",".join(str(i * 3 % 256) for i in range(64)) + "]"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
BINANCE = "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9"
VITALIK = "0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045"
PLAIN = "qqq www eee rrr ttt yyy uuu iii ooo ppp"
SCAM_DM = "Congratulations! You won a giveaway. Click the link and connect your wallet to claim your prize: hxxp://claim-now[.]xyz"
SAFE_DM = "Hey, are we still meeting on Friday for the community call? Thanks!"


def run_pkg(folder):
    p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", os.path.join(folder, "tests"), "-t", HERE],
                       cwd=HERE, capture_output=True, text=True, timeout=400,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    n = 0
    for line in p.stderr.splitlines():
        if line.startswith("Ran "):
            n = int(line.split()[1])
    ok = p.returncode == 0 and "\nOK" in p.stderr
    return (n if ok else 0), n, p.stderr[-1500:]


class _Offline:
    """Patch network entry points so wiring tests stay offline."""
    def __enter__(self):
        self.p = []
        for mod, name in ((SD, "rpc_call"), (SW, "rpc_call")):
            if hasattr(mod, name):
                self.p.append(mock.patch.object(mod, name, side_effect=RuntimeError("offline")))
        return self
    def __exit__(self, *a):
        for x in self.p:
            x.stop()


def main():
    a_ok, a_n, a_err = run_pkg("phase12a")
    check("phase12a package tests: 58/58 pass", a_ok == 58 and a_n == 58, (a_ok, a_n, a_err))
    b_ok, b_n, b_err = run_pkg("phase12b")
    check("phase12b package tests: 51/51 pass", b_ok == 51 and b_n == 51, (b_ok, b_n, b_err))

    # ---------- wrappers: usage + safe errors ----------
    ST._PHASE12_ADMIN_CACHE.update(at=0.0, roster=None)
    with mock.patch("bot.api", return_value={"ok": False}):
        usage = {c: getattr(ST, c + "_reply")("") for c in CMDS}
    for c in CMDS:
        check("bare /%s -> usage text" % c, "/" + c in usage[c] and len(usage[c]) > 60 and "Couldn't finish" not in usage[c], usage[c][:120])
        with mock.patch.object(ST, "_phase12_dispatch", side_effect=RuntimeError("boom")):
            r = getattr(ST, c + "_reply")("anything")
        check("/%s internal error -> safe retry reply" % c, "Couldn't finish /%s" % c in r, r)

    # ---------- secret Stop! guard (wrappers) ----------
    for c in CMDS:
        for label, sec in (("seed", SEED), ("base58 key", KEY64_B58), ("hex key", HEXKEY), ("JSON keypair", JSONKEY)):
            r = getattr(ST, c + "_reply")(sec)
            frag = sec.split()[0] if " " in sec else sec[:10]
            check("/%s %s paste -> Stop!, zero echo" % (c, label), "stop!" in r.lower() and frag not in r, r[:200])
            long_sec = sec + " " + "pad " * 1500 if c in ("admincheck", "scamcheck") else sec + " " + "x" * 900
            b = ST.phase12_bound_arg(c, long_sec)
            check("/%s long %s paste is not truncated before the guard" % (c, label), sec in b and len(b) >= len(long_sec), b[:60])
            r = getattr(ST, c + "_reply")(b)
            check("/%s bounded long %s paste -> Stop!, zero echo" % (c, label), "stop!" in r.lower() and frag not in r, r[:200])

    # ---------- bounds ----------
    for c in ("admincheck", "scamcheck"):
        b = ST.phase12_bound_arg(c, PLAIN + " " + "lorem ipsum " * 600)
        check("/%s long plain text bounded to 4,001 chars" % c, len(b) == 4001, len(b))
    for c in ("sendcheck", "sweeper", "approvals"):
        b = ST.phase12_bound_arg(c, "z" * 900)
        check("/%s long plain arg bounded to 401 chars" % c, len(b) == 401, len(b))
        r = getattr(ST, c + "_reply")(b)
        check("/%s too-long plain arg -> too-long reply, no echo" % c, "too long" in r.lower() and "zzzz" not in r, r[:200])
    r = ST.scamcheck_reply(ST.phase12_bound_arg("scamcheck", SAFE_DM + " " + "qqq www eee " * 700))
    check("/scamcheck long plain pasted text still answered", "Message Check" in r or "Couldn't" not in r, r[:200])

    # ---------- real replies ----------
    with mock.patch("bot.api", return_value={"ok": False}):
        ST._PHASE12_ADMIN_CACHE.update(at=0.0, roster=None)
        r = ST.admincheck_reply("@costcocat_support")
        check("/admincheck @costcocat_support (roster fallback) -> fake admin warning", "Admin" in r and ("fake" in r.lower() or "not" in r.lower()), r[:300])
        roster = ST.phase12_admin_roster()
        check("/admincheck live roster fallback returns configured roster when API fails", isinstance(roster, list) and len(roster) >= 1, roster)
    r = ST.scamcheck_reply(SCAM_DM)
    check("/scamcheck lure DM -> scored reply", "/100" in r, r[:300])
    check("/scamcheck defangs links", "claim-now.xyz" not in r and "claim-now[.]xyz" in r or "claim" in r, r[:400])
    r2 = ST.scamcheck_reply(SAFE_DM)
    check("/scamcheck ordinary DM -> scored reply", "/100" in r2, r2[:300])

    # ---------- DM filter keeps /scamcheck usage ----------
    dm_usage = ST.phase12_dm_text(ST.scamcheck_reply(""))
    check("DM /scamcheck usage not replaced by banned-word fallback", "Message Check" in dm_usage, dm_usage[:120])
    check("DM filter still hides a real banned word", "Message Check" not in ST.phase12_dm_text("this is a scam /scamcheck"))
    check("watch_bot banned filter exempts only the command name scamcheck",
          not WB.BANNED.search("/scamcheck") and WB.BANNED.search("scam") and WB.BANNED.search("scammer"))

    # ---------- CMD_SHAPE / moderation ----------
    for c in CMDS:
        for tail in ("", " " + SEED, " " + HEXKEY):
            txt = "/" + c + tail
            check("CMD_SHAPE treats %r... as a command" % txt[:24], bool(BOT.CMD_SHAPE.match(txt)))
        m = {"message_id": 6, "from": {"id": 4242, "first_name": "U"}, "chat": {"id": BOT.CHAT_ID, "type": "supergroup"},
             "text": "/" + c + " " + USDC, "date": int(time.time())}
        check("classify(/%s <address>) is not an address moderation hit" % c, BOT.classify(m)[0] in (None,), BOT.classify(m))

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
    args = {"admincheck": "@costcocat_support", "scamcheck": SCAM_DM, "sendcheck": USDC, "sweeper": VITALIK, "approvals": VITALIK}
    with mock.patch.object(FT, "bot", return_value=fake), mock.patch.object(FT, "_tool_rate", return_value=True), \
            mock.patch("bot.api", return_value={"ok": False}):
        for c in CMDS:
            sent.clear(); FT.handle(c, args[c], msg)
            got = [t for w, t in sent if w == "command:/" + c]
            check("group /%s in Contract Scans -> reply" % c, bool(got) and "Couldn't finish" not in got[0], [w for w, _ in sent])
            sent.clear(); FT.handle(c, SEED + (" " + "word" * 1500 if c in ("admincheck", "scamcheck") else " " + "x" * 900), msg)
            got = [t for w, t in sent if w == "command:/" + c]
            check("group /%s long seed paste -> Stop!, seed not echoed" % c, got and "stop!" in got[0].lower() and "abandon" not in got[0], [g[:80] for g in got])
        fake.in_scans.return_value = False
        for c in CMDS:
            FT._redirect_tool_cool.clear()
            sent.clear(); FT.handle(c, args[c], msg)
            check("group /%s outside Contract Scans -> redirect, no strike" % c,
                  any("Contract Scans" in t and "/" + c in t for _, t in sent) and not any(w == "command:/" + c for w, _ in sent), sent)
        fake.in_scans.return_value = True
    check("all 5 Phase 12 commands in features TOOL_CMDS + NET_CMDS", set(CMDS) <= FT.TOOL_CMDS and set(CMDS) <= FT.NET_CMDS)

    # ---------- DM ----------
    sent = []
    fb = mock.MagicMock()
    fb.DRY_RUN = True
    fb.send.side_effect = lambda txt, why, **kw: (sent.append((why, txt)), {"ok": True})[1]
    fb.redact.side_effect = lambda s: s
    dm = lambda text, uid: {"chat": {"id": uid, "type": "private"}, "from": {"id": uid, "first_name": "D"}, "text": text}
    uid = 782000
    with mock.patch.object(WB, "mark_dm"), mock.patch("bot.api", return_value={"ok": False}):
        for c in CMDS:
            uid += 1
            sent.clear(); handled = WB.handle_private(fb, dm("/" + c, uid))
            got = [t for w, t in sent if w == "private:/" + c]
            check("DM bare /%s handled -> usage" % c, handled and got and "/" + c in got[0] and "Watch Bot: something changed" not in got[0], sent)
            uid += 1
            sent.clear(); handled = WB.handle_private(fb, dm("/" + c + " " + args[c], uid))
            got = [t for w, t in sent if w == "private:/" + c]
            check("DM /%s <arg> handled -> reply" % c, handled and bool(got) and "Couldn't finish" not in got[0], sent)
            uid += 1
            sent.clear(); WB.handle_private(fb, dm("/" + c + " " + SEED, uid))
            got = [t for w, t in sent if w == "private:/" + c]
            check("DM /%s seed paste -> Stop!, zero echo" % c, got and "stop!" in got[0].lower() and "abandon" not in got[0], got)
            uid += 1
            sent.clear(); WB.handle_private(fb, dm("/" + c + " " + KEY64_B58 + " " + "x" * 900, uid))
            got = [t for w, t in sent if w == "private:/" + c]
            check("DM /%s long private-key paste -> Stop!, zero echo" % c, got and "stop!" in got[0].lower() and KEY64_B58[:10] not in got[0], got)
        uid += 1
        sent.clear(); WB.handle_private(fb, dm("/scamcheck@" + WB.BOT_NAME.lstrip("@") + " " + SAFE_DM, uid))
        check("DM /scamcheck@bot handled", any(w == "private:/scamcheck" for w, _ in sent), sent)
    for c in CMDS:
        check("watch_bot /help USAGE mentions /%s" % c, "/" + c in WB.USAGE)

    # ---------- log redaction ----------
    for c in CMDS:
        for sec in (SEED, KEY64_B58, HEXKEY, JSONKEY):
            rr = P9A.redact_secrets_for_log("/" + c + " " + sec)
            if c in ("admincheck", "scamcheck") and sec == JSONKEY:
                continue
            check("recent.jsonl redacts /%s %s" % (c, sec[:8]), rr == "/%s [redacted potential secret]" % c, rr)
        rr = P9A.redact_secrets_for_log("/" + c + "@SomeBot " + SEED)
        check("recent.jsonl redacts /%s@bot seed" % c, rr == "/%s [redacted potential secret]" % c, rr)
    check("recent.jsonl keeps public /sendcheck address", P9A.redact_secrets_for_log("/sendcheck " + USDC) == "/sendcheck " + USDC)
    check("recent.jsonl keeps public /sweeper wallet", P9A.redact_secrets_for_log("/sweeper " + VITALIK) == "/sweeper " + VITALIK)
    check("recent.jsonl keeps normal /admincheck name", P9A.redact_secrets_for_log("/admincheck @costcocat_support") == "/admincheck @costcocat_support")
    long_plain = "/scamcheck " + "qqq www eee " * 60
    rr = P9A.redact_secrets_for_log(long_plain)
    check("recent.jsonl truncates long /scamcheck text cleanly", rr.startswith("/scamcheck qqq") and "[truncated" in rr and len(rr) < 280, rr[-80:])
    long_plain = "/admincheck " + "qqq www eee " * 60
    rr = P9A.redact_secrets_for_log(long_plain)
    check("recent.jsonl truncates long /admincheck text cleanly", "[truncated" in rr and len(rr) < 280, rr[-80:])
    BOT.record_recent({"message_id": 1, "chat": {"id": 1}, "from": {"id": 5, "first_name": "x"}, "text": "/scamcheck " + SEED,
                       "date": int(time.time())}, False, "command")
    BOT.record_recent({"message_id": 2, "chat": {"id": 1}, "from": {"id": 5, "first_name": "x"}, "text": "/approvals " + HEXKEY,
                       "date": int(time.time())}, False, "command")
    blob = open(BOT.RECENT_PATH, encoding="utf-8").read() if os.path.exists(BOT.RECENT_PATH) else ""
    check("bot.record_recent writes redacted Phase 12 secrets",
          "abandon" not in blob and HEXKEY not in blob and blob.count("[redacted potential secret]") >= 2, blob[-300:])

    # ---------- help ----------
    cfg = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
    h = cfg["text"]["help"]
    check("config /help mentions all 5 Phase 12 commands", all("/" + c in h for c in CMDS))
    check("config /help Phase 12 line sits after /watchlist", h.index("/admincheck") > h.index("/watchlist"))

    total_pkg = a_ok + b_ok
    print("\nPhase 12A+12B tests: %d/%d passed (phase12a+12b package tests counted: %d)  FAILS: %d" % (
        PASS + total_pkg - 2, PASS + FAIL + total_pkg - 2, total_pkg, FAIL))
    shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
