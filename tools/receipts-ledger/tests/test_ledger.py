#!/usr/bin/env python3
"""Unit + integration tests for the Costco Cat Receipts Ledger. Offline: no network, temp DB, synthetic fixtures.
Run: cd /workspace/tools/receipts-ledger && python3 -m unittest discover -s tests -v"""
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import fixtures as FX  # noqa: E402
from rledger import db as D  # noqa: E402
from rledger import fmt as F  # noqa: E402
from rledger import ingest as I  # noqa: E402
from rledger import prices as P  # noqa: E402
from rledger import query as Q  # noqa: E402
from rledger import scoring as S  # noqa: E402


def fresh():
    tmp = tempfile.mkdtemp(prefix="rl_test_")
    rf, rw = FX.build(tmp)
    path = os.path.join(tmp, "ledger.db")
    conn = D.connect(path)
    return tmp, rf, rw, path, conn


class Schema(unittest.TestCase):
    def test_tables_and_columns(self):
        _, _, _, _, conn = fresh()
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for t in ("callers", "calls", "outcome_snapshots", "clusters", "tokens", "candles", "meta"):
            self.assertIn(t, tables)
        cols = lambda t: {r[1] for r in conn.execute("PRAGMA table_info(%s)" % t)}  # noqa: E731
        self.assertTrue({"handle", "platform", "first_seen", "total_calls", "rug_count", "avg_1h_return", "avg_24h_return", "avg_7d_return",
                         "coordinated_cluster_count", "risk_score", "last_updated"} <= cols("callers"))
        self.assertTrue({"id", "caller_handle", "platform", "mint", "ticker", "post_url", "post_text", "posted_at", "mc_at_call",
                         "price_at_call", "peak_mc_after", "liq_at_call", "source_batch", "raw_json"} <= cols("calls"))
        self.assertTrue({"call_id", "horizon", "checked_at", "price", "mc", "liq", "return_pct", "is_rug"} <= cols("outcome_snapshots"))
        self.assertTrue({"cluster_id", "mint", "ticker", "window_start", "window_end", "caller_count", "caller_handles_json", "notes"} <= cols("clusters"))
        self.assertEqual(D.get_meta(conn, "schema_version"), str(D.SCHEMA_VERSION))

    def test_readonly_connection_refuses_writes(self):
        _, _, _, path, conn = fresh()
        conn.close()
        ro = D.connect(path, readonly=True)
        with self.assertRaises(sqlite3.OperationalError):
            ro.execute("INSERT INTO meta(k, v) VALUES ('x', 'y')")

    def test_parse_ts_and_snowflake(self):
        self.assertEqual(D.parse_ts("2026-12-25T02:42:32.000Z"), D.parse_ts("2026-12-24T19:42:32-07:00"))
        self.assertEqual(D.parse_ts(1798166460000), 1798166460.0)
        self.assertIsNone(D.parse_ts("garbage"))
        self.assertAlmostEqual(I.snowflake_ts(FX.post_id_at(FX.T0 + 77)), FX.T0 + 77, delta=0.01)
        self.assertAlmostEqual(I.snowflake_ts("2136291472961941865"), D.parse_ts("2026-12-25T02:42:32Z"), delta=1)


class Backfill(unittest.TestCase):
    def setUp(self):
        self.tmp, self.rf, self.rw, self.path, self.conn = fresh()
        self.out = I.ingest_all(self.conn, self.rf, self.rw)
        self.rec = S.recompute(self.conn, now_ts=FX.T0 + 30 * 86400)

    def test_counts(self):
        self.assertEqual(self.out["redflags_dirs"]["folders"], 2)
        self.assertEqual(self.out["redflags_dirs"]["calls"], 5)          # 4 valid TOKA posts + 1 TOKB, invalid/unrelated skipped
        self.assertEqual(self.out["repeat_callers"]["calls"], 2)
        self.assertEqual(self.out["after_crash_claims"]["calls"], 1)
        st = Q.stats(self.conn)
        self.assertEqual(st["calls"], 8)
        self.assertEqual(st["callers"], 6)
        self.assertEqual(st["redflag_tokens"], 1)

    def test_idempotent(self):
        I.ingest_all(self.conn, self.rf, self.rw)
        S.recompute(self.conn, now_ts=FX.T0 + 30 * 86400)
        self.assertEqual(Q.stats(self.conn)["calls"], 8)

    def test_price_at_call_and_crash_detection(self):
        r = self.conn.execute("SELECT price_at_call, mc_at_call FROM calls WHERE caller_handle = 'caller_one' AND mint = ?", (FX.MINT_A,)).fetchone()
        self.assertEqual(r[0], 1.0)
        self.assertEqual(r[1], 1e9)
        t = self.conn.execute("SELECT crash_at, crash_drop_pct, redflag_posted_at FROM tokens WHERE mint = ?", (FX.MINT_A,)).fetchone()
        self.assertEqual(D.parse_ts(t[0]), FX.T0 + 20 * 60)
        self.assertLessEqual(t[1], -80)
        self.assertIsNotNone(t[2])

    def test_post_crash_claims(self):
        kinds = dict(self.conn.execute("SELECT caller_handle, claim_kind FROM calls WHERE mint = ?", (FX.MINT_A,)).fetchall())
        self.assertEqual(kinds["caller_four"], "post_crash_claim")     # claim after detected crash
        self.assertEqual(kinds["caller_seven"], "post_crash_claim")    # from after_crash_claim_counts.json
        self.assertEqual(kinds["caller_one"], "promo")
        k = self.conn.execute("SELECT claim_kind FROM calls WHERE caller_handle = 'caller_one' AND mint = ?", (FX.MINT_C,)).fetchone()[0]
        self.assertEqual(k, "post_crash_claim")                        # pct_below_pool_high_at_post <= -80

    def test_snapshots_from_saved_candles(self):
        rows = self.conn.execute("SELECT c.caller_handle, s.return_pct, s.is_rug FROM outcome_snapshots s JOIN calls c ON c.id = s.call_id "
                                 "WHERE s.horizon = '1h' AND c.mint = ?", (FX.MINT_A,)).fetchall()
        got = {r[0]: (r[1], r[2]) for r in rows}
        self.assertEqual(got["caller_one"], (-98.0, 1))                # 1.0 -> 0.02
        self.assertNotIn("24h", {r[0] for r in self.conn.execute("SELECT horizon FROM outcome_snapshots")})  # not covered by 2h of candles
        latest = self.conn.execute("SELECT return_pct FROM outcome_snapshots WHERE horizon = 'latest'").fetchall()
        self.assertEqual([r[0] for r in latest], [-98.0])

    def test_caller_aggregates(self):
        c = Q.caller(self.conn, "@Caller_One")
        self.assertTrue(c["found"])
        self.assertEqual(c["total_calls"], 3)                           # TOKA, TOKB, TOKC
        self.assertEqual(c["rug_count"], 3)                             # TOKA 1h -98%, TOKB verified crash after post, TOKC seen down
        self.assertEqual(c["post_crash_claims"], 1)
        self.assertEqual(c["avg_1h_return"], -98.0)
        self.assertGreaterEqual(c["coordinated_cluster_count"], 1)
        self.assertGreater(c["risk_score"], 50)
        self.assertIsNone(Q.caller(self.conn, "not a handle!"))
        self.assertFalse(Q.caller(self.conn, "nobody_here")["found"])
        self.assertEqual(Q.norm_handle("https://x.com/caller_one/status/123"), "caller_one")

    def test_receipts_resolution(self):
        for q in ("$TOKA", "toka", FX.MINT_A, FX.MINT_A[:8]):
            d = Q.receipts(self.conn, q)
            self.assertTrue(d["found"], q)
            self.assertEqual(d["mint"], FX.MINT_A)
        d = Q.receipts(self.conn, "$TOKA")
        self.assertEqual(d["callers"], 5)
        self.assertEqual(d["post_crash_claims"], 2)
        self.assertEqual(len(d["clusters"]), 1)
        self.assertFalse(Q.receipts(self.conn, "$NOPE")["found"])

    def test_leaderboard_and_export(self):
        lb = Q.leaderboard(self.conn, "risk", 5, min_calls=1)
        self.assertEqual(lb[0]["handle"].lower(), "caller_one")
        ex = Q.export_json(self.conn)
        self.assertEqual(len(ex["calls"]), 8)
        self.assertNotIn("raw_json", ex["calls"][0])
        json.dumps(ex)

    def test_ingest_posts_file(self):
        p = os.path.join(self.tmp, "feed.json")
        FX.dump({"posts": [{"id": FX.post_id_at(FX.T0 + 7000), "username": "new_caller", "text": "$TOKA again " + FX.MINT_A}]}, p)
        out = I.ingest_posts_file(self.conn, p, batch="copycat_watch")
        self.assertEqual(out["calls"], 1)
        self.assertEqual(self.conn.execute("SELECT ticker FROM calls WHERE caller_handle = 'new_caller'").fetchone()[0], "TOKA")


class Math(unittest.TestCase):
    def test_return_and_rug(self):
        self.assertEqual(S.return_pct(1.0, 2.0), 100.0)
        self.assertEqual(S.return_pct(2.0, 0.1), -95.0)
        self.assertIsNone(S.return_pct(0, 1))
        self.assertIsNone(S.return_pct(None, 1))
        self.assertTrue(S.is_rug(-90))
        self.assertFalse(S.is_rug(-89.9))
        self.assertTrue(S.is_rug(-75, liq=500))
        self.assertFalse(S.is_rug(-75, liq=5000))
        self.assertFalse(S.is_rug(None))

    def test_risk_score(self):
        self.assertIsNone(S.risk_score(0, 0, 0, 0, None))
        self.assertEqual(S.risk_score(10, 0, 0, 0, 20), 0.0)
        self.assertEqual(S.risk_score(4, 4, 3, 3, -60), 100.0)
        self.assertEqual(S.risk_score(4, 2, 0, 0, -10), 30.0)        # 45*0.5 + 15*0.5
        self.assertEqual(S.risk_label(80), "very high")
        self.assertEqual(S.risk_label(10), "low")
        self.assertEqual(S.risk_label(None), "not enough data")

    def test_clusters(self):
        base = 1000
        calls = [("a", base, "same text http://x"), ("b", base + 600, "same text"), ("c", base + 1200, "other"),
                 ("a", base + 1300, "dup author"), ("d", base + 9000, "late"), ("e", base + 9100, "late"), ("f", base + 20000, "x")]
        cl = S.find_clusters(calls)
        self.assertEqual(len(cl), 1)
        start, end, handles, ident = cl[0]
        self.assertEqual(handles, ["a", "b", "c"])
        self.assertEqual(ident, 2)
        self.assertEqual(S.find_clusters(calls, min_callers=2)[1][2], ["d", "e"])
        self.assertEqual(S.find_clusters([("a", None, "")]), [])

    def test_claim_info(self):
        self.assertEqual(I.claim_info("10x up on my call $X"), ("claim", 10.0))
        self.assertEqual(I.claim_info("Sweet 22X pump from my call"), ("claim", 22.0))
        self.assertEqual(I.claim_info("new CA dropping"), ("promo", None))

    def test_parse_candles_shapes(self):
        gt = {"data": {"attributes": {"ohlcv_list": [[20, 1, 1, 1, 2, 5], [10, 1, 1, 1, 1, 5]]}}}
        be = [{"unixTime": 10, "o": 1, "h": 1, "l": 1, "c": 1, "vUsd": 3}]
        self.assertEqual([r[0] for r in I.parse_candles(gt)], [10, 20])
        self.assertEqual(I.parse_candles(be)[0][4], 1.0)
        self.assertEqual(I.parse_candles([[1, 0, 0, 0, 0, 0]]), [])     # zero price dropped


class ScoreDueMocked(unittest.TestCase):
    def test_score_due_with_mocked_sources(self):
        tmp, rf, rw, path, conn = fresh()
        I.ingest_all(conn, rf, rw)
        calls = {"ds": 0, "gt": 0}

        def fake_ds(mint):
            calls["ds"] += 1
            return {"pool": "PooL1111111111111111111111111111111111111", "price": 0.5, "fdv": 5e8, "liq": 800, "created": FX.T0}

        def fake_gt(pool, tf, before_ts, limit=1000):
            calls["gt"] += 1
            step = 60 if tf == "minute" else 3600
            start = FX.T0 - 3600
            return [(t, 1.0, 1.0, 1.0, 1.0 if t < FX.T0 + 86400 else 4.0, 1.0) for t in range(start, int(before_ts) + 1, step)]

        P.dexscreener, P.gt_ohlcv = fake_ds, fake_gt
        out = P.score_due(conn, now_ts=FX.T0 + 30 * 86400, max_mints=10, pace=0)
        self.assertGreater(out["snapshots"], 0)
        self.assertGreater(calls["gt"], 0)
        r = conn.execute("SELECT s.return_pct FROM outcome_snapshots s JOIN calls c ON c.id = s.call_id "
                         "WHERE c.caller_handle = 'caller_six' AND s.horizon = '7d'").fetchone()
        self.assertEqual(r[0], 300.0)                                   # 1.0 at call -> 4.0 after 24h
        # second run: nothing left to fetch for scored mints
        out2 = P.score_due(conn, now_ts=FX.T0 + 30 * 86400, max_mints=10, pace=0)
        self.assertEqual(out2["mints_due"], 0)

    def test_live_fallback_and_misses(self):
        tmp, rf, rw, path, conn = fresh()
        I.ingest_all(conn, rf, rw)
        P.dexscreener = lambda mint: {"pool": "PooL1111111111111111111111111111111111111", "price": 0.01, "fdv": 1e7, "liq": 500}
        P.gt_ohlcv = lambda *a, **k: None
        now = FX.T0 + 3600 + 600                                        # 1h horizons just passed -> live fallback allowed
        P.score_due(conn, now_ts=now, max_mints=10, pace=0)
        src = {r[0] for r in conn.execute("SELECT source FROM outcome_snapshots WHERE horizon = '1h'")}
        self.assertIn("dexscreener_live", src)
        P.dexscreener = lambda mint: None
        conn2 = fresh()[4]
        I.ingest_all(conn2, rf, rw)
        P.score_due(conn2, now_ts=FX.T0 + 30 * 86400, max_mints=10, pace=0)
        self.assertGreater(conn2.execute("SELECT COUNT(*) FROM score_misses").fetchone()[0], 0)


class Formatting(unittest.TestCase):
    def setUp(self):
        _, rf, rw, _, self.conn = fresh()
        I.ingest_all(self.conn, rf, rw)
        S.recompute(self.conn, now_ts=FX.T0 + 30 * 86400)

    def assert_label_safe(self, text):
        self.assertNotRegex(text, r"@[A-Za-z0-9_]")
        self.assertIsNone(re.search(r"[1-9A-HJ-NP-Za-km-z]{32,44}", text), "full CA leaked")
        for bad in ("dexscreener", "pump.fun", "birdeye", "photon", "bullx", "gmgn", "axiom", "jup.ag"):
            self.assertNotIn(bad, text.lower())
        self.assertIn("NFA", text)
        self.assertLessEqual(len(text), 4096)

    def test_caller_card(self):
        t = F.caller_card(Q.caller(self.conn, "caller_one"))
        self.assert_label_safe(t)
        self.assertIn("CALLER LEDGER: caller_one", t)
        self.assertIn("3 of 3", t)
        self.assertIn("AAAAbb\u2026pump", t)
        self.assert_label_safe(F.caller_card(Q.caller(self.conn, "nobody")))
        self.assert_label_safe(F.caller_card(None))

    def test_receipts_card(self):
        t = F.receipts_card(Q.receipts(self.conn, "$TOKA"))
        self.assert_label_safe(t)
        self.assertIn("RECEIPTS: $TOKA", t)
        self.assertIn("Crashed", t)
        self.assertIn("Coordinated push", t)
        self.assertIn("Red Flag posted", t)
        self.assert_label_safe(F.receipts_card(Q.receipts(self.conn, "$NOPE")))

    def test_safe_guard(self):
        t = F.safe("hi @someone CA " + FX.MINT_A + "\nbuy at https://dexscreener.com/solana/x\nok NFA")
        self.assertNotIn("@someone", t)
        self.assertNotIn(FX.MINT_A, t)
        self.assertNotIn("dexscreener", t)
        self.assertEqual(F.short_ca(FX.MINT_A), "AAAAbb\u2026pump")
        self.assertEqual(F.pct(-97.66), "-98%")
        self.assertEqual(F.money(182280), "$182.3k")

    def test_leaderboard_text(self):
        self.assert_label_safe(F.leaderboard_text(Q.leaderboard(self.conn, min_calls=1)))


class Cli(unittest.TestCase):
    def test_cli_end_to_end(self):
        import cli
        tmp = tempfile.mkdtemp(prefix="rl_cli_")
        rf, rw = FX.build(tmp)
        db = os.path.join(tmp, "c.db")
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["--db", db, "ingest", "--redflags-root", rf, "--research-work", rw])
        self.assertEqual(json.loads(buf.getvalue())["stats"]["calls"], 8)
        for args, needle in ((["caller", "caller_one"], "CALLER LEDGER"), (["receipts", "$TOKA"], "RECEIPTS"),
                             (["leaderboard", "--min-calls", "1"], "Highest-risk"), (["stats"], '"calls": 8'),
                             (["score-due", "--offline"], "snapshots"), (["recompute"], "clusters")):
            buf = io.StringIO()
            with redirect_stdout(buf):
                cli.main(["--db", db] + args)
            self.assertIn(needle, buf.getvalue(), args)
        out = os.path.join(tmp, "export.json")
        with redirect_stdout(io.StringIO()):
            cli.main(["--db", db, "export-json", "--out", out])
        with open(out, encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)["calls"]), 8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
