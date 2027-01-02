#!/usr/bin/env python3
"""Tests for Cielo List Mover (/importlist). Telegram, the file download and Watch Bot are faked."""
import os
import tempfile
os.environ.setdefault("BAG_WATCH_DB", os.path.join(tempfile.mkdtemp(prefix="bwtest_"), "bw.sqlite"))   # never the live DB
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dm_waiting  # noqa: E402
import guided_base as GB  # noqa: E402
import guided_tools as G  # noqa: E402
import import_list_tg as I  # noqa: E402
from cieloimport import parse as P  # noqa: E402

W1 = "HyK6iUXzRqyFmDn9pX2FAiAgHmEDndSjrnVd3jDD98ad"
W2 = "J8UdKSem6pX2YRr3t8qtp9RhzNyKk8nhqN7H33ck1Hrd"
W3 = "7cRktf2DMBVGNTutKFfRW8EeVu8TnHWpiN7x9i5wjJWE"
W4 = "63AaQCC4cveZNH1MschY9xhKeSHRoJmP8sMXu7gRXgpT"
W5 = "21v2p92xmWyjhtErdtMWqwMPgVDEt97vRyRNtincUPyY"
EVM = "0x" + "ab" * 20
SEED = " ".join(["aban" + "don"] * 11 + ["ab" + "out"])
CSV = "wallet,label,chain\n%s,Whale A,solana\n%s,Dev guy,solana\n%s,eth one,ethereum\n%s,dup,solana\n" % (W1, W2, EVM, W1)


class FakeWB:
    """Watch Bot faked with a real in-memory SQLite copy of its two tables (so the cap check and rowcount are real)."""
    MAX_WALLETS_PER_USER = 4

    def __init__(self, have=(), bad=(), paused=0):
        import sqlite3
        import threading
        self.con = sqlite3.connect(":memory:", check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.executescript("""CREATE TABLE wallet_watches (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            wallet TEXT NOT NULL, label TEXT, added_at REAL NOT NULL, last_sig TEXT, last_sol REAL, last_tokens TEXT,
            last_checked REAL, last_status TEXT, UNIQUE(user_id, wallet));
            CREATE TABLE users (user_id INTEGER PRIMARY KEY, dm_ok INTEGER DEFAULT 0, dm_fails INTEGER DEFAULT 0,
            paused INTEGER DEFAULT 0);""")
        for w in have:
            self.con.execute("INSERT INTO wallet_watches(user_id,wallet,added_at) VALUES (11,?,1)", (w,))
        if paused:
            self.con.execute("INSERT INTO users(user_id, paused, dm_fails) VALUES (11, 1, 2)")
        self.con.commit()
        self.bad = set(bad)
        self._lock = threading.RLock()
        self.on_snapshot = None

    @property
    def rows(self):
        return [dict(r) for r in self.con.execute("SELECT user_id, wallet, label FROM wallet_watches ORDER BY id")]

    def list_wallet_watches(self, uid):
        return [r for r in self.rows if r["user_id"] == uid]

    def fetch_wallet_snapshot(self, addr):
        if self.on_snapshot:
            self.on_snapshot(addr)
        return {"ok": addr not in self.bad, "sol": 1.0, "tokens": {}, "latest_sig": "s"}

    def clean(self, s, n=24):
        return str(s)[:n]

    def db(self):
        return self.con

    def now(self):
        return 1.0


class FakeB:
    DRY_RUN = False
    CHAT_ID = -100

    def __init__(self):
        self.sent, self.acts, self.logs = [], [], []

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why, "chat_id": chat_id, "thread": thread, "markup": reply_markup})
        return {"ok": True}

    def act(self, method, why, **kw):
        self.acts.append((method, why, kw))
        return {"ok": True}

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def redact(self, s):
        return s

    def msg_thread(self, msg):
        return msg.get("message_thread_id")

    def is_privileged(self, msg):
        return False


def dm(text=None, doc=None, uid=11):
    m = {"message_id": 5, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}}
    if doc:
        m["document"] = doc
        if text:
            m["caption"] = text
    else:
        m["text"] = text
    return m


class T(unittest.TestCase):
    def setUp(self):
        I.SYNC = True
        I.SNAPSHOT_GAP = 0
        I.WB = FakeWB()
        I.DOWNLOADER = None
        I.cfg = lambda: {"mode": "public", "max_file_bytes": 200000, "user_cooldown_seconds": 0}
        I.COOL.clear()
        I.JOBS = GB.Jobs(1, 3)
        dm_waiting._state.clear()
        G.TOOL_MODULES = ("import_list_tg",)
        G._mods.clear()
        G._mods["import_list_tg"] = I

    def test_parse_csv(self):
        r = P.parse_list(CSV)
        self.assertEqual(r["wallets"], [(W1, "Whale A"), (W2, "Dev guy")])
        self.assertEqual(r["evm"], 1)
        self.assertEqual(r["dupes"], 1)
        self.assertFalse(r["secret"])

    def test_parse_pasted_lines(self):
        r = P.parse_list("%s  my main\n%s\n" % (W3, W4))
        self.assertEqual(r["wallets"], [(W3, "my main"), (W4, "")])

    def test_secret_anywhere_refuses_whole_list(self):
        for bad in (CSV + SEED + "\n", CSV + "\n".join(SEED.split()) + "\n", CSV + "x,private key," + "5" * 88 + "\n"):
            r = P.parse_list(bad)
            self.assertTrue(r["secret"])
            self.assertEqual(r["wallets"], [])

    def test_guided_file_flow(self):
        B = FakeB()
        I.DOWNLOADER = lambda doc: CSV
        self.assertTrue(G.handle_private(B, dm("/start importlist")))
        self.assertIn("Cielo", B.sent[-1]["text"])
        self.assertTrue(G.handle_private(B, dm(doc={"file_id": "f", "file_name": "cielo.csv", "file_size": 300})))
        self.assertIn("2 wallets added", B.sent[-1]["text"])
        self.assertIn("Whale A", B.sent[-1]["text"])
        self.assertIn("1 EVM wallet skipped", B.sent[-1]["text"])
        self.assertEqual([r["wallet"] for r in I.WB.rows], [W1, W2])

    def test_pasted_after_prompt(self):
        B = FakeB()
        G.handle_private(B, dm("/start importlist"))
        self.assertTrue(G.handle_private(B, dm("%s\n%s" % (W3, W4))))
        self.assertIn("2 wallets added", B.sent[-1]["text"])

    def test_cap_and_existing(self):
        I.WB = FakeWB(have=(W1, W2, W3))
        B = FakeB()
        I.run(B, dm("/importlist"), "\n".join([W1, W4, W5]), True)
        t = B.sent[-1]["text"]
        self.assertIn("1 wallet added", t)
        self.assertIn("1 already on your list", t)
        self.assertIn("1 not added because your list is full (4 wallets max)", t)
        self.assertEqual(len(I.WB.rows), 4)

    def test_snapshot_failure_counted(self):
        I.WB = FakeWB(bad=(W2,))
        B = FakeB()
        I.run(B, dm("/importlist"), W1 + "\n" + W2, True)
        self.assertIn("1 couldn't be read", B.sent[-1]["text"])

    def test_secret_in_dm_deleted(self):
        B = FakeB()
        G.handle_private(B, dm("/start importlist"))
        G.handle_private(B, dm(W1 + "\n" + SEED))
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts))
        self.assertIn("STOP", B.sent[-1]["text"])
        self.assertEqual(I.WB.rows, [])
        self.assertNotIn("aban" + "don", repr(B.logs) + repr(B.sent))

    def test_secret_file_refused(self):
        B = FakeB()
        I.DOWNLOADER = lambda doc: CSV + SEED
        I.run(B, dm(doc={"file_id": "f", "file_name": "x.csv"}), "", True)
        self.assertIn("STOP", B.sent[-1]["text"])
        self.assertEqual(I.WB.rows, [])

    def test_wrong_file_type(self):
        B = FakeB()
        I.run(B, dm(doc={"file_id": "f", "file_name": "x.zip", "mime_type": "application/zip"}), "", True)
        self.assertIn("CSV", B.sent[-1]["text"])

    def test_too_big(self):
        B = FakeB()

        def big(doc):
            raise ValueError("too large")
        I.DOWNLOADER = big
        I.run(B, dm(doc={"file_id": "f", "file_name": "x.csv"}), "", True)
        self.assertIn("too big", B.sent[-1]["text"])
        self.assertTrue(P.parse_list("a" * 300000)["too_big"])

    def test_no_wallets(self):
        B = FakeB()
        I.run(B, dm("/importlist"), EVM, True)
        self.assertIn("EVM", B.sent[-1]["text"])

    def test_group_points_to_dm_and_deletes_secret(self):
        B = FakeB()
        g = {"message_id": 9, "from": {"id": 3}, "chat": {"id": -100}, "message_thread_id": 2, "text": "/importlist " + W1}
        self.assertTrue(G.on_command(B, {}, g, "importlist", W1))
        self.assertIn("private chat", B.sent[-1]["text"])
        self.assertEqual(I.WB.rows, [])
        g2 = dict(g, text="/importlist " + SEED)
        G.on_command(B, {}, g2, "importlist", SEED)
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts))

    def test_redaction(self):
        self.assertEqual(I.redact_for_log("/importlist " + W1), "/importlist [wallet list]")
        self.assertEqual(I.redact_for_log("/cielo," + SEED), "/cielo [redacted potential secret]")
        self.assertIsNone(I.redact_for_log("/cieloxyz " + W1))
        self.assertIsNone(I.redact_for_log("hello"))

    def test_menu_and_off(self):
        self.assertEqual(G.menu_rows(), [[I.MENU_BUTTON]])
        I.cfg = lambda: {"mode": "off"}
        self.assertEqual(G.menu_rows(), [])
        self.assertFalse(G.handle_private(FakeB(), dm("/start importlist")))


class ReviewV1(T):
    """Kepler #2 Cielo List Mover review (Dec 29 2026)."""

    def test_2_numbered_seed_refused(self):
        words = (["aban" + "don"] * 11 + ["ab" + "out"])
        self.assertTrue(P.parse_list("\n".join("%d. %s" % (i + 1, w) for i, w in enumerate(words)))["secret"])
        self.assertTrue(P.parse_list("\n".join("%d) %s" % (i + 1, w) for i, w in enumerate(words)))["secret"])

    def test_2_seed_spread_over_lines_refused(self):
        words = (["aban" + "don"] * 11 + ["ab" + "out"])
        text = W1 + ",Whale\n" + "\n".join(" ".join(words[i:i + 4]) for i in range(0, 12, 4))
        self.assertTrue(P.parse_list(text)["secret"])
        self.assertTrue(P.parse_list("\n".join(" ".join(words[i:i + 3]) for i in range(0, 12, 3)))["secret"])

    def test_2_keypair_json_refused(self):
        arr = "[" + ",".join(str((i * 37) % 256) for i in range(64)) + "]"
        self.assertTrue(P.parse_list(arr)["secret"])
        self.assertTrue(P.parse_list(W1 + "\n" + arr)["secret"])

    def test_2_normal_labels_not_a_seed(self):
        p = P.parse_list("wallet,label\n%s,Whale A\n%s,Dev guy\nmy notes about these two wallets from last year" % (W1, W2))
        self.assertFalse(p["secret"])
        self.assertEqual(len(p["wallets"]), 2)

    def test_3_cap_rechecked_under_lock(self):
        I.WB = FakeWB(have=(W1, W2))
        wb = I.WB

        def racer(addr):   # /watchwallet adds two wallets while the import is fetching a snapshot
            if addr == W3 and len(wb.rows) == 2:
                wb.con.execute("INSERT INTO wallet_watches(user_id,wallet,added_at) VALUES (11,?,1)", (W5,))
                wb.con.execute("INSERT INTO wallet_watches(user_id,wallet,added_at) VALUES (11,?,1)", ("6" * 44,))
                wb.con.commit()
        wb.on_snapshot = racer
        res = I.import_wallets(11, [(W3, ""), (W4, "")])
        self.assertEqual(len(res[0]), 0)
        self.assertEqual(res[2], 2)
        self.assertEqual(len(wb.rows), 4)

    def test_3_ignored_insert_not_counted(self):
        wb = I.WB

        def racer(addr):
            if addr == W3:
                wb.con.execute("INSERT INTO wallet_watches(user_id,wallet,added_at) VALUES (11,?,1)", (W3,))
                wb.con.commit()
        wb.on_snapshot = racer
        res = I.import_wallets(11, [(W3, "")])
        self.assertEqual(res[0], [])
        self.assertEqual(res[1], 1)

    def test_4_pause_left_alone(self):
        I.WB = FakeWB(paused=1)
        I.import_wallets(11, [(W1, "")])
        u = dict(I.WB.con.execute("SELECT * FROM users WHERE user_id=11").fetchone())
        self.assertEqual((u["paused"], u["dm_ok"], u["dm_fails"]), (1, 1, 0))

    def test_5_one_wallet_per_row(self):
        p = P.parse_list("%s,Whale,%s\n" % (W1, W2))
        self.assertEqual(p["wallets"], [(W1, "Whale")])
        p = P.parse_list("token,wallet address,label\n%s,%s,Dev\n" % (W2, W1))
        self.assertEqual(p["wallets"], [(W1, "Dev")])

    def test_6_dates_and_urls_not_labels(self):
        p = P.parse_list("%s,2026-12-28T10:00:00Z,https://solscan.io/x,Whale\n%s,2026-12-28\n" % (W1, W2))
        self.assertEqual(p["wallets"], [(W1, "Whale"), (W2, "")])

    def test_7_urllib3_quiet(self):
        import logging
        self.assertGreaterEqual(logging.getLogger("urllib3").getEffectiveLevel(), logging.WARNING)

    def test_8_utf16_export(self):
        for enc in ("utf-16", "utf-16-be"):
            raw = CSV.encode(enc)
            if enc == "utf-16-be":
                raw = b"\xfe\xff" + raw
            self.assertEqual(len(P.parse_list(I.decode_bytes(raw))["wallets"]), 2)
        self.assertEqual(I.decode_bytes(b"\xef\xbb\xbfabc"), "abc")

    def test_9_cooldown_keeps_prompt_and_says_file_unread(self):
        B = FakeB()
        I.cfg = lambda: {"mode": "public", "max_file_bytes": 200000, "user_cooldown_seconds": 600}
        I.DOWNLOADER = lambda doc: CSV
        G.handle_private(B, dm("/importlist " + W3))
        G.handle_private(B, dm("/start importlist"))
        self.assertTrue(G.handle_private(B, dm(doc={"file_id": "f", "file_name": "cielo.csv"})))
        self.assertIn("didn't read your file", B.sent[-1]["text"])
        self.assertEqual(dm_waiting.current(11), "importlist")

    def test_secret_before_cooldown(self):
        # Wallet Age review #3: a pasted seed is deleted even when the member is on cooldown or the importer is busy
        B = FakeB()
        I.cfg = lambda: {"mode": "public", "max_file_bytes": 200000, "user_cooldown_seconds": 600}
        I.run(B, dm("/importlist " + W3), W3, True)
        I.run(B, dm("/importlist " + SEED), SEED, True)
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts))
        self.assertIn("STOP", B.sent[-1]["text"])
        I.COOL.clear()
        I.JOBS = GB.Jobs(1, 0)
        I.JOBS._open = 1
        B2 = FakeB()
        I.run(B2, dm("/importlist " + SEED), SEED, True)
        self.assertTrue(any(a[0] == "deleteMessage" for a in B2.acts))

    def test_file_after_tool_switched_off(self):
        B = FakeB()
        G.handle_private(B, dm("/start importlist"))
        I.cfg = lambda: {"mode": "off"}
        self.assertTrue(G.handle_private(B, dm(doc={"file_id": "f", "file_name": "cielo.csv"})))
        self.assertIn("didn't read your file", B.sent[-1]["text"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
