import os, sys, json, tempfile, unittest, hashlib
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent))
os.environ["PREPUMP_ROOT"] = tempfile.mkdtemp(prefix="prepump_cc_")
import common, callercluster as cc, caller_timing, outcomes

T0 = 1_800_000_000.0  # arbitrary epoch used as "launch"

def post(handle, ts, mint="MINT1", url=None, price=None, liq=None):
    return {"handle": handle, "mint": mint, "post_ts": ts, "post_time": common.iso(ts),
            "post_url": url or f"https://x.com/{handle}/s/{int(ts)}", "price_at_ingest": price, "liq": liq, "ingest_ts": ts, "source": "test"}

KNOWN = {f"c{i}" for i in range(1, 16)} | {"alice", "bob", "carol", "dave", "erin", "frank", "gina", "hank", "ivy"}

def eight(start, step=30, mint="MINT1"):
    """8 known callers, first at `start`, then every `step` seconds."""
    return [post(f"c{i}", start + (i - 1) * step, mint) for i in range(1, 9)]

class TestClusterPure(unittest.TestCase):
    def test_reaches_8_not_7(self):
        posts7 = eight(T0)[:7]
        self.assertIsNone(cc.earliest_cluster(cc.first_posts_by_handle(posts7, KNOWN), 8, 15 * 60))
        cl = cc.earliest_cluster(cc.first_posts_by_handle(eight(T0), KNOWN), 8, 15 * 60)
        self.assertIsNotNone(cl)
        self.assertEqual(cl["n"], 8)
        self.assertEqual(cl["t0"], T0 + 7 * 30)          # 8th unique handle
        self.assertEqual(cl["window_start"], T0)

    def test_same_handle_counts_once(self):
        posts = eight(T0) + [post("c1", T0 + 10), post("c1", T0 + 20)]  # repeats of c1
        first = cc.first_posts_by_handle(posts, KNOWN)
        self.assertEqual(len(first), 8)
        self.assertEqual(first["c1"]["post_ts"], T0)

    def test_unknown_handle_ignored(self):
        posts = eight(T0)[:7] + [post("stranger", T0 + 200)]
        self.assertIsNone(cc.earliest_cluster(cc.first_posts_by_handle(posts, KNOWN), 8, 15 * 60))

    def test_window_boundary(self):
        # 8th post exactly 15:00 after the first still counts; 15:01 does not
        ok = [post(f"c{i}", T0 if i == 1 else T0 + 15 * 60, "M") if i in (1, 8) else post(f"c{i}", T0 + 60 * i, "M") for i in range(1, 9)]
        # clearer construction:
        ok = [post("c1", T0)] + [post(f"c{i}", T0 + 60 * i) for i in range(2, 8)] + [post("c8", T0 + 15 * 60)]
        cl = cc.earliest_cluster(cc.first_posts_by_handle(ok, KNOWN), 8, 15 * 60)
        self.assertIsNotNone(cl); self.assertEqual(cl["t0"], T0 + 15 * 60)
        late = [post("c1", T0)] + [post(f"c{i}", T0 + 60 * i) for i in range(2, 8)] + [post("c8", T0 + 15 * 60 + 1)]
        self.assertIsNone(cc.earliest_cluster(cc.first_posts_by_handle(late, KNOWN), 8, 15 * 60))

    def test_launch_window(self):
        self.assertTrue(cc.near_launch(T0 + 15 * 60, T0, 15 * 60, 15 * 60))
        self.assertFalse(cc.near_launch(T0 + 15 * 60 + 1, T0, 15 * 60, 15 * 60))
        self.assertTrue(cc.near_launch(T0 - 15 * 60, T0, 15 * 60, 15 * 60))
        self.assertFalse(cc.near_launch(T0 - 15 * 60 - 1, T0, 15 * 60, 15 * 60))
        self.assertIsNone(cc.near_launch(T0, None, 15 * 60, 15 * 60))


class TestDetectAndLedger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); common.close_db(); common.set_root(self.tmp.name)
    def tearDown(self):
        common.close_db(); self.tmp.cleanup()

    def _seed_launch(self, mint="MINT1", created=T0, liq=20000, price=1.0, name="TKN"):
        common.ins("pools", {"pool": "POOL1", "mint": mint, "name": name, "dex": "raydium", "quote": "SOL",
                             "created_ts": created, "discovered_ts": created + 10, "status": "eligible", "hot": 0, "d0": "{}"})
        common.ins("snapshots", {"pool": "POOL1", "stage": "D0", "ts": created + 30, "age_min": 0.5, "missed": 0,
                                 "price": price, "fdv": 50000, "liq": liq, "dx_price": price, "dx_liq": liq})

    def _ingest(self, posts):
        led = caller_timing.LED()
        for p in posts:
            led.append("post", f"{p['handle']}|{p['mint']}|{p['post_url']}", p, ts=p["post_ts"])

    def test_hit_emits_once_with_baseline_and_callers(self):
        self._seed_launch()
        posts = eight(T0 + 60)  # 8th at T0+60+7*30 = T0+270, well inside launch+15min
        self._ingest(posts)
        status, payload = cc.detect_for_mint("MINT1", posts, known=KNOWN)
        self.assertEqual(status, "hit")
        self.assertEqual(payload["n_callers"], 8)
        row = cc.emit_observation("MINT1", payload, source="test")
        self.assertIsNotNone(row)
        self.assertEqual(row["data"]["n_callers"], 8)
        self.assertEqual(len(row["data"]["callers"]), 8)
        self.assertEqual(row["data"]["is_scam_verdict"], False)
        self.assertEqual(row["data"]["is_automatic_red_flag"], False)
        self.assertIsNotNone(row["data"]["entry_price_paper"])
        self.assertEqual(row["data"]["liq"], 20000)
        self.assertEqual(row["data"]["mcap"], 50000)
        self.assertIsNone(cc.emit_observation("MINT1", payload, source="test"))  # once
        ok, n, *_ = cc.LED().verify(); self.assertTrue(ok); self.assertEqual(n, 1)
        w = common.db().execute("SELECT * FROM watch WHERE mint='MINT1'").fetchone()
        self.assertEqual(w["tier"], "A"); self.assertGreaterEqual(w["until_ts"] - w["added_ts"], 190 * 3600)

    def test_outside_launch_is_diagnostic_not_a_hit(self):
        self._seed_launch()
        posts = eight(T0 + 20 * 60)  # starts 20 min after launch; 8th even later
        status, payload = cc.detect_for_mint("MINT1", posts, known=KNOWN)
        self.assertEqual(status, "outside_launch")
        d = cc.emit_diagnostic("outside_launch", "MINT1", payload)
        self.assertIsNotNone(d)
        self.assertEqual(len(cc.LED().rows("observation")), 0)
        self.assertEqual(len(cc.LED().rows("diagnostic")), 1)

    def test_pending_then_resolved_when_launch_arrives(self):
        posts = eight(T0 + 60)
        status, payload = cc.detect_for_mint("MINT1", posts, known=KNOWN, as_of=T0 + 120)
        self.assertEqual(status, "pending_launch")
        self._seed_launch()
        status, payload = cc.detect_for_mint("MINT1", posts, known=KNOWN)
        self.assertEqual(status, "hit")

    def test_unresolved_after_max_wait(self):
        posts = eight(T0 + 60)
        t8 = posts[-1]["post_ts"]
        status, _ = cc.detect_for_mint("MINT1", posts, known=KNOWN, as_of=t8 + 25 * 3600)
        self.assertEqual(status, "unresolved_no_launch_time")


class TestOutcomesAndScorecard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); common.close_db(); common.set_root(self.tmp.name)
    def tearDown(self):
        common.close_db(); self.tmp.cleanup()

    def _prices(self, mint, t0, series, step=300, liq=20000):
        for i, p in enumerate(series):
            if p is None:
                common.ins("prices", {"mint": mint, "ts": t0 + i * step, "price": None, "liq": 0.0, "pair": "GONE"})
            else:
                L = liq(i) if callable(liq) else liq
                common.ins("prices", {"mint": mint, "ts": t0 + i * step, "price": p, "liq": L, "pair": "PAIR"})

    def _obs(self, mint, t0, price, liq=20000, source="test"):
        led = cc.LED()
        return led.append("observation", mint, {"mint": mint, "t0": common.iso(t0), "t0_unix": t0, "n_callers": 8,
            "callers": [], "entry_price_paper": price, "liq": liq, "source": source, "created_ts": t0 - 120,
            "is_scam_verdict": False, "is_automatic_red_flag": False}, ts=t0)

    def test_pumped_drained_and_median_vs_control(self):
        cfg = cc.ccfg(); t0 = T0
        # observation: pumps to 2.5x then holds; not drained
        self._obs("HIT", t0, 1.0)
        # 1h of 5-min samples (12) then out to 7d+ so every horizon can close
        n = int(8 * 24 * 60 / 5) + 10
        series = [1.0, 1.2, 2.5] + [2.0] * (n - 3)
        self._prices("HIT", t0 + 300, series, step=300, liq=20000)
        # control: no pump, later drains
        led = cc.LED()
        led.append("control", "HIT|PCTRL", {"for_observation": "HIT", "mint": "CTRL", "pool": "PCTRL",
                    "t0": common.iso(t0), "t0_unix": t0, "entry_price_paper": 1.0, "liq": 20000, "source": "test"}, ts=t0)
        cseries = [1.0, 0.9, 0.8] + [0.7] * 20 + [0.0] + [0.0] * (n - 24)
        def cliq(i): return 0.0 if i >= 23 else 20000
        self._prices("CTRL", t0 + 300, cseries, step=300, liq=cliq)

        as_of = t0 + (168 + 5) * 3600
        n_out = cc.score_outcomes(cfg, as_of=as_of)
        self.assertEqual(n_out, 8)  # 2 rows x 4 horizons
        self.assertEqual(cc.score_outcomes(cfg, as_of=as_of), 0)  # idempotent
        outs = {r["id"]: r["data"] for r in cc.LED().rows("outcome")}
        self.assertEqual(outs["HIT|1h"]["pumped"], 1)
        self.assertEqual(outs["HIT|1h"]["drained"], 0)
        self.assertEqual(outs["HIT|7d"]["pumped"], 1)
        self.assertEqual(outs["HIT|PCTRL|1h"]["pumped"], 0)
        self.assertEqual(outs["HIT|PCTRL|24h"]["pumped"], 0)
        self.assertEqual(outs["HIT|PCTRL|24h"]["drained"], 1)
        self.assertEqual(outs["HIT|PCTRL|24h"]["rugged"], 1)
        # median return on the observation 24h is positive
        self.assertGreater(outs["HIT|24h"]["ret_end"], 0)
        ok, n, *_ = cc.LED().verify(); self.assertTrue(ok); self.assertEqual(n, 2 + 8)

    def test_scorecard_and_draft_asterisk(self):
        # one observation so the section renders
        cc.LED().append("observation", "M", {"mint": "M", "t0": common.iso(T0), "t0_unix": T0, "n_callers": 8,
            "callers": [{"handle": "c1"}], "source": "test", "symbol": "X", "age_at_t0_min": 3.0, "price_lag_min": 0})
        text = cc.md_section()
        aster = "*Many callers posting a coin in a short window isn't proof of a scam. It can also be normal marketing. We're tracking what happens next and will share the numbers."
        self.assertIn(aster, text)
        self.assertIn("not a scam verdict", text.lower())
        self.assertIn("not an automatic Red Flag", text)
        self.assertIn("INSUFFICIENT DATA", text)
        draft = (HERE.parent / "drafts" / "11_caller_cluster.md").read_text()
        self.assertIn("DRAFT - DO NOT SEND", draft)
        self.assertIn(aster, draft)
        self.assertIn("Nothing here has been posted", draft)

    def test_frozen_prepump_config_untouched(self):
        fz = json.loads((HERE.parent / "frozen_hashes.json").read_text())
        def sha(name):
            return hashlib.sha256((HERE.parent / name).read_bytes()).hexdigest()
        self.assertEqual(sha("config.json"), fz["files"]["config.json"])
        self.assertEqual(sha("rugwarn_config.json"), fz["files"]["rugwarn_config.json"])
        self.assertEqual(sha("rugfilter_config.json"), fz["files"]["rugfilter_config.json"])
        # new file is registered and matches
        self.assertEqual(sha("callercluster_config.json"), fz["files"]["callercluster_config.json"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
