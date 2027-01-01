"""Offline test for outcomes rotation (Dec 28 2026 disk trim)."""
import gzip, json, os, sqlite3, tempfile, unittest
from datetime import datetime, timedelta
from pathlib import Path
import caller_vs_random as C
import cvr_rotate_outcomes as R

class Rotation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="TEST_cvr_rot_")
        self.root = Path(self.tmp.name) / "cvr"; self.root.mkdir()
        self.old = C.set_paths(root=self.root)
    def tearDown(self):
        for l in C.L.values():
            l.close()
        C.set_paths(**self.old); self.tmp.cleanup()

    def _write(self, n, start, step_h=6):
        led = C.L["outcomes"]
        for i in range(n):
            ts = start + timedelta(hours=step_h * i)
            body = {"id": f"outcome|census|M{i}|t|1h", "version": C.VERSION, "written_at": ts.isoformat(timespec="seconds"),
                    "data": {"arm": "census", "mint": f"M{i}", "horizon_h": 1}, "prev_hash": led._last if led._ids is not None else None}
            led.append(body["id"], body["data"])
        # rewrite written_at is impossible (append-only); instead set written_at by controlling clock? use direct file edit below

    def test_rotate_keeps_chain_ids_and_rows(self):
        led = C.L["outcomes"]
        for i in range(40):
            led.append(f"outcome|census|M{i}|t|1h", {"arm": "census", "mint": f"M{i}", "horizon_h": 1})
        path = self.root / "outcomes.jsonl"
        lines = path.read_text().splitlines()
        # backdate the first 25 rows: rebuild file with recomputed chain (test fixture only)
        now = datetime.now(R.PT)
        rows = [json.loads(l) for l in lines]
        prev = "0" * 64
        out = []
        for i, r in enumerate(rows):
            r.pop("hash")
            r["written_at"] = (now - timedelta(days=30 - i * 0.7)).isoformat(timespec="seconds")
            r["prev_hash"] = prev
            r["hash"] = C.hashlib.sha256(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest()
            prev = r["hash"]
            out.append(json.dumps(r, default=str))
        path.write_text("\n".join(out) + "\n")
        led.close(); C.L["outcomes"] = led = C.Ledger("outcomes")
        self.assertTrue(led.verify())
        before = [r["id"] for r in led.iter_rows()]
        n_before = led.row_count()
        res = R.rotate(self.root, min_archive_bytes=1)
        self.assertIn("archive", res, res)
        self.assertLess(res["live_bytes_after"], res["live_bytes_before"])
        led.close(); C.L["outcomes"] = led = C.Ledger("outcomes")   # fresh process
        self.assertEqual([r["id"] for r in led.iter_rows()], before)
        self.assertTrue(led.verify())
        self.assertEqual(led.row_count(), n_before)
        for rid in before:
            self.assertTrue(led.has(rid), rid)
        # appending after rotation continues the chain
        led.append("outcome|census|NEW|t|1h", {"arm": "census"})
        self.assertTrue(led.verify())
        self.assertIsNone(led.append(before[0], {"arm": "census"}))   # archived id is not re-appended
        st = led.index_status()
        self.assertTrue(st["ok"], st)
        live_rows = [json.loads(l) for l in path.read_text().splitlines()]
        cutoff = (datetime.now(R.PT) - timedelta(days=7)).isoformat(timespec="seconds")
        self.assertTrue(all(r["written_at"] >= cutoff for r in live_rows))
        # a long-running process that loaded before rotation sees the shrink and keeps the index
        led2 = C.Ledger("outcomes")
        # simulate stale in-memory offset
        led2._refresh()
        led2._off = res["live_bytes_before"]
        self.assertTrue(led2.has(before[0]))

if __name__ == "__main__":
    unittest.main()
