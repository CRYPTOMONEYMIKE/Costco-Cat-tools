#!/usr/bin/env python3
"""Phase 1.5 / Phase 2 tests: Telegram lead ingestion, receipts of the day, SEO export, read helpers."""
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
import io

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import fixtures as FX  # noqa: E402
from rledger import db as D  # noqa: E402
from rledger import fmt as F  # noqa: E402
from rledger import ingest as I  # noqa: E402
from rledger import query as Q  # noqa: E402
from rledger import scoring as S  # noqa: E402
from rledger import seo as SEO  # noqa: E402
import cli  # noqa: E402


def fresh():
    tmp = tempfile.mkdtemp(prefix="rl_p2_")
    rf, rw = FX.build(tmp)
    path = os.path.join(tmp, "ledger.db")
    conn = D.connect(path)
    I.ingest_all(conn, rf, rw)
    S.recompute(conn, now_ts=FX.T0 + 30 * 86400)
    return tmp, rf, rw, path, conn


def label_safe(t):
    return (not re.search(r"@[A-Za-z0-9_]", t)
            and not re.search(r"[1-9A-HJ-NP-Za-km-z]{32,44}", t)
            and not any(b in t.lower() for b in ("dexscreener", "pump.fun", "birdeye", "photon", "bullx", "gmgn", "jup.ag"))
            and "NFA" in t)


class TgIngest(unittest.TestCase):
    def test_loads_callers_and_skips_existing_and_labels(self):
        tmp, rf, rw, path, conn = fresh()
        before = conn.execute("SELECT COUNT(*) FROM calls").fetchone()[0]
        leads = [
            {"mint": FX.MINT_A, "symbol": "TOKA", "x_users": ["caller_one", "tg_new_caller"], "fdv": 1000, "liq": 50},
            {"mint": FX.MINT_B, "symbol": "TOKB", "callers": ["forward", "late_party:collector_first_sight_up100"],
             "channel": "AlphaCallsChan", "h24": -95},
            {"mint": "So11111111111111111111111111111111111111112", "symbol": "SOL", "x_users": ["should_skip"]},
            {"mint": FX.MINT_C, "symbol": "TOKC", "fdv": 12},
        ]
        os.makedirs(rw, exist_ok=True)
        with open(os.path.join(rw, "tg_leads_screened.json"), "w", encoding="utf-8") as f:
            json.dump(leads, f)
        # dict shape in a candidate folder
        cand = os.path.join(rf, "candidates_2026-12-23_am")
        os.makedirs(cand, exist_ok=True)
        with open(os.path.join(cand, "tg_leads_screened.json"), "w", encoding="utf-8") as f:
            json.dump({"saved_at": "2026-12-23T08:00:00Z", "pairs": [
                {"mint": FX.MINT_C, "symbol": "TOKC", "x_authors": ["pair_author"]},
            ]}, f)
        out = I.ingest_tg_leads(conn, rw, rf)
        self.assertGreaterEqual(out["files"], 2)
        self.assertGreaterEqual(out["inserted"], 3)  # tg_new_caller, AlphaCallsChan, pair_author
        self.assertGreaterEqual(out["duplicates"], 1)  # caller_one already on TOKA
        handles = {r[0] for r in conn.execute("SELECT caller_handle FROM calls")}
        self.assertIn("tg_new_caller", handles)
        self.assertIn("AlphaCallsChan", handles)
        self.assertIn("pair_author", handles)
        self.assertNotIn("forward", handles)
        self.assertNotIn("should_skip", handles)
        plat = conn.execute("SELECT platform, post_url FROM calls WHERE caller_handle = 'AlphaCallsChan'").fetchone()
        self.assertEqual(plat[0], "telegram")
        self.assertIsNone(plat[1])
        n1 = conn.execute("SELECT COUNT(*) FROM calls").fetchone()[0]
        again = I.ingest_tg_leads(conn, rw, rf)
        n2 = conn.execute("SELECT COUNT(*) FROM calls").fetchone()[0]
        self.assertEqual(n1, n2)
        self.assertEqual(again["inserted"], 0)
        self.assertGreater(n1, before)
        down = conn.execute("SELECT seen_down_pct FROM tokens WHERE mint = ?", (FX.MINT_B,)).fetchone()[0]
        self.assertLessEqual(down, -90)

    def test_jsonl_and_missing_named_file(self):
        tmp, rf, rw, path, conn = fresh()
        line = json.dumps({"mint": FX.MINT_C, "sym": "TOKC", "x_callers": ["jsonl_caller"], "message_id": 44,
                           "platform": "telegram", "channel": "ChanLongName_123456789"})
        with open(os.path.join(rw, "tg_leads_extra.jsonl"), "w", encoding="utf-8") as f:
            f.write(line + "\n")
        out = I.ingest_tg_leads(conn, rw, rf)
        self.assertGreaterEqual(out["inserted"], 1)
        row = conn.execute("SELECT platform FROM calls WHERE caller_handle = 'ChanLongName_123456789'").fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row[0], "telegram")


class DayAndSeo(unittest.TestCase):
    def setUp(self):
        self.tmp, self.rf, self.rw, self.path, self.conn = fresh()

    def test_receipts_of_day_label_safe(self):
        d = Q.receipts_of_day(self.conn, now_ts=FX.T0 + 40 * 86400)
        self.assertIn(d["window"], ("24h", "all"))
        text = F.receipts_of_day_text(d)
        self.assertIn("RECEIPTS OF THE DAY", text)
        self.assertIn("repeat callers", text.lower())
        self.assertIn("crash rates", text.lower())
        self.assertIn("coordinated", text.lower())
        self.assertTrue(label_safe(text), text)

    def test_read_helpers(self):
        c = Q.get_caller_summary(self.conn, "caller_one")
        self.assertTrue(c["found"])
        t = Q.get_token_receipts(self.conn, "$TOKA")
        self.assertTrue(t["found"])
        top = Q.get_top_risk_callers(self.conn, 5, 1)
        self.assertTrue(top)
        self.assertIn("risk_score", top[0])

    def test_seo_bundle(self):
        out = os.path.join(self.tmp, "seo")
        res = SEO.export_seo(self.conn, out, caller_limit=10, token_limit=10)
        self.assertGreaterEqual(res["callers"], 1)
        self.assertGreaterEqual(res["tokens"], 1)
        index = open(os.path.join(out, "index.html"), encoding="utf-8").read()
        self.assertIn("costcocat.com", index)
        self.assertIn("/ledger", index)
        self.assertTrue(label_safe(index), index[:400])
        caller_html = [n for n in os.listdir(os.path.join(out, "callers")) if n.endswith(".html")]
        self.assertTrue(caller_html)
        html = open(os.path.join(out, "callers", caller_html[0]), encoding="utf-8").read()
        self.assertIn('meta name="description"', html)
        self.assertIn("FAQ", html)
        self.assertIn("t.me/CostcopussycatCCAT_bot", html)
        self.assertTrue(label_safe(html), html[:500])
        token_md = [n for n in os.listdir(os.path.join(out, "tokens")) if n.endswith(".md")]
        md = open(os.path.join(out, "tokens", token_md[0]), encoding="utf-8").read()
        self.assertIn("NFA", md)
        self.assertNotRegex(md, r"[1-9A-HJ-NP-Za-km-z]{32,44}")

    def test_cli_commands(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["--db", self.path, "receipts-of-day"])
        self.assertIn("RECEIPTS OF THE DAY", buf.getvalue())
        seo_dir = os.path.join(self.tmp, "seo_cli")
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["--db", self.path, "export-seo", "--out", seo_dir])
        self.assertTrue(os.path.exists(os.path.join(seo_dir, "index.json")))
        export_path = os.path.join(self.tmp, "export.json")
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["--db", self.path, "export-json", "--out", export_path])
        data = json.load(open(export_path, encoding="utf-8"))
        self.assertIn("seo", data)
        self.assertIn("callers", data["seo"])


if __name__ == "__main__":
    unittest.main()
