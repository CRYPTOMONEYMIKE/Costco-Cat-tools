"""Offline tests for Worth a Second Look launch-gate evaluator. No network, no posts."""
import hashlib, json, os, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import second_look_eval as E
import observe

PT = timezone(timedelta(hours=-7))
PREREG = E._parse(E.PREREGISTERED_AT)

def mk_mint(i):
    # Unique valid-looking base58 mints; pad a counter so 0..N never collide.
    a = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    body = "".join(a[(i + j * 13) % 58] for j in range(32))
    tail = a[i % 58] + a[(i // 58) % 58] + a[(i // 58 ** 2) % 58]
    return (body + tail + "pump")[:44]

def write_jsonl(path, rows):
    Path(path).write_text("".join(json.dumps(r) + "\n" for r in rows))

def sl_row(mint, symbol, batch, decided_at, extra=None):
    d = {
        "version": "three-section-v1",
        "chain": "solana",
        "mint": mint,
        "symbol": symbol,
        "section": "second_look",
        "draft_only": True,
        "batch": batch,
        "decided_at": decided_at,
        "entry": {
            "why_interesting": "x",
            "specific_concern": "y",
            "missing_evidence": "z",
            "next_checks": "n",
        },
    }
    if extra:
        d.update(extra)
    return d

def blocked_row(mint, symbol, batch, decided_at, note, section="not_listed"):
    return {
        "version": "three-section-v1",
        "chain": "solana",
        "mint": mint,
        "symbol": symbol,
        "section": section,
        "batch": batch,
        "decided_at": decided_at,
        "reasons": ["No section criteria met"],
        "private_note": note,
    }


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="TEST_sl_eval_")
        self.root = Path(self.tmp.name)
        (self.root / "obs").mkdir()
        self.cls = self.root / "classifications.jsonl"
        self.cls.write_text("")
        self.old = E.set_paths(
            root=self.root / "ledgers",
            classifications=self.cls,
            pools_db=self.root / "missing.db",
            obs_root=self.root / "obs",
        )

    def tearDown(self):
        E.set_paths(**self.old)
        self.tmp.cleanup()

    def write_cls(self, rows):
        write_jsonl(self.cls, rows)


class Constants(unittest.TestCase):
    def test_lock_values_match_preregistration(self):
        self.assertFalse(E.POSTING_ENABLED)
        self.assertEqual(E.PREREGISTERED_AT, "2026-11-10T20:45:00-07:00")
        self.assertEqual(E.MIN_PICKS_24H, 90)
        self.assertEqual(E.MIN_MATCHED_24H, 90)
        self.assertEqual(E.ALL_RANDOM_FRAC, 0.02)
        self.assertEqual(E.ALL_RANDOM_FLOOR, 400)
        self.assertEqual(E.ALL_RANDOM_CAP, 800)
        self.assertEqual(E.MATCHED_PER_PICK, 3)
        self.assertEqual(E.HORIZONS_H, (1, 6, 24, 168))
        self.assertEqual(E.COST_IN, 0.03)
        self.assertEqual(E.COST_OUT, 0.03)
        self.assertTrue(E.PREREG_PATH.exists())
        text = E.PREREG_PATH.read_text()
        self.assertIn("2026-11-10T20:45:00-07:00", text)
        self.assertIn("50 unique forward", text)
        self.assertIn("2%", text)
        self.assertIn("Amendment A2", text)
        self.assertIn("90 unique forward", text)
        self.assertIn("2026-11-10 10:15 PM PT", text)
        self.assertNotIn("POSTING_ENABLED = True", Path(E.__file__).read_text())

    def test_never_publish(self):
        with self.assertRaises(RuntimeError):
            E.never_publish("please post this")

    def test_power_numbers(self):
        # Locked planning figures: sd=70 pp, 20/30/40 point edges
        self.assertEqual(E.n_per_arm_mean(70, 20), 193)
        self.assertEqual(E.n_per_arm_mean(70, 30), 86)
        self.assertEqual(E.n_per_arm_mean(70, 40), 49)


class CostsAndStats(unittest.TestCase):
    def test_net_from_gross(self):
        # +30% gross -> (1.30 * 0.97 / 1.03) - 1 ≈ +22.52%
        self.assertAlmostEqual(E.net_from_gross(0.30) * 100, 22.427, places=3)
        # dead / -100% stays -100%
        self.assertAlmostEqual(E.net_from_gross(-1.0), -1.0)
        self.assertAlmostEqual(E.net_from_gross_pct(-100), -1.0)
        self.assertIsNone(E.net_from_gross(None))

    def test_bootstrap_reproducible_and_direction(self):
        a = [0.2] * 30 + [0.1] * 20  # clearly better
        b = [-0.5] * 50
        c1 = E.bootstrap_diff_ci(a, b, E.mean, n_boot=500)
        c2 = E.bootstrap_diff_ci(a, b, E.mean, n_boot=500)
        self.assertEqual(c1, c2)
        self.assertGreater(c1[0], 0)
        self.assertIsNone(E.bootstrap_diff_ci([1], [2], E.mean))


class Detector(unittest.TestCase):
    def test_second_look_never_blocked(self):
        rec = sl_row(mk_mint(1), "FAIR", "r1", "2026-11-10T02:22:00-07:00",
                     {"private_note": "Repeat-caller lead (X100mave); automatic Possible Mooner block under proposed rule"})
        self.assertFalse(E.is_repeat_caller_block(rec))

    def test_private_mooner_block(self):
        rec = blocked_row(mk_mint(2), "LEONIDA", "r1413", "2026-11-10T14:20:00-07:00",
                          "Ranked #1 but promoted mainly by listed repeat callers; private Mooner block")
        self.assertTrue(E.is_repeat_caller_block(rec))

    def test_unrelated_not_listed_is_not_block(self):
        rec = blocked_row(mk_mint(3), "XCOIN", "r1", "2026-11-10T14:20:00-07:00",
                          "Thin liquidity, nothing else notable", section="not_listed")
        rec["private_note"] = "Thin liquidity, nothing else notable"
        self.assertFalse(E.is_repeat_caller_block(rec))


class Ingest(Base):
    def test_first_t0_wins_and_cohorts(self):
        m_old = mk_mint(10)
        m_new = mk_mint(11)
        m_dup = mk_mint(12)
        self.write_cls([
            sl_row(m_old, "OLD", "r1", "2026-11-09T14:21:00-07:00"),
            sl_row(m_dup, "FAIR", "r2", "2026-11-10T02:22:00-07:00"),
            sl_row(m_dup, "FAIR", "r3", "2026-11-10T20:50:00-07:00"),  # later reclass, ignored
            sl_row(m_new, "NEW", "r4", "2026-11-10T20:50:00-07:00"),
        ])
        added = E.ingest_picks()
        self.assertEqual(len(added), 3)
        self.assertEqual(E.ingest_picks(), [])  # append-only, no dupes
        by = {r["data"]["mint"]: r["data"] for r in E.rows("picks")}
        self.assertEqual(by[m_old]["cohort"], "pre_gate")
        self.assertEqual(by[m_new]["cohort"], "forward")
        self.assertEqual(by[m_dup]["t0"], "2026-11-10T02:22:00-07:00")
        self.assertEqual(by[m_dup]["cohort"], "pre_gate")
        self.assertEqual(len(E.rows("picks")), 3)

    def test_blocked_not_mixed_with_picks(self):
        p, b = mk_mint(20), mk_mint(21)
        self.write_cls([
            sl_row(p, "NIHAO", "r1", "2026-11-10T20:50:00-07:00"),
            blocked_row(b, "HOLD", "r1", "2026-11-10T20:50:00-07:00",
                        "Ranked #1 but promoted mainly by listed repeat callers (private Mooner block)"),
        ])
        E.ingest_picks(); E.ingest_blocked()
        self.assertEqual({r["data"]["mint"] for r in E.rows("picks")}, {p})
        self.assertEqual({r["data"]["mint"] for r in E.rows("blocked_repeat_caller")}, {b})
        self.assertEqual(E.rows("blocked_repeat_caller")[0]["data"]["cohort"], "forward")


class AllRandom(Base):
    def test_planned_n_floor_cap_frac(self):
        self.assertEqual(E.planned_all_random_n(0), 0)
        self.assertEqual(E.planned_all_random_n(100), 100)          # universe < floor -> all
        self.assertEqual(E.planned_all_random_n(9582), 400)         # 2% = 191 -> floor 400
        self.assertEqual(E.planned_all_random_n(30000), 600)        # 2%
        self.assertEqual(E.planned_all_random_n(50000), 800)        # cap

    def test_no_lock_before_day_close_or_before_prereg(self):
        uni = [{"mint": mk_mint(i)} for i in range(500)]
        # Nov 9 closed long ago but is before the prereg day — no official sample
        row, _ = E.sample_all_random("2026-11-09", universe=uni, now="2026-11-10T21:00:00-07:00")
        self.assertIsNone(row)
        # Nov 10 is not closed at 9 PM PT
        row, _ = E.sample_all_random("2026-11-10", universe=uni, now="2026-11-10T21:00:00-07:00")
        self.assertIsNone(row)
        self.assertEqual(E.rows("all_random"), [])

    def test_lock_after_close_is_deterministic_and_idempotent(self):
        uni = [{"mint": mk_mint(i)} for i in range(1000)]
        now = "2026-11-11T00:15:00-07:00"
        row, written = E.sample_all_random("2026-11-10", universe=uni, now=now)
        self.assertTrue(written)
        self.assertEqual(row["data"]["sampled_n"], 400)  # 2% of 1000 = 20 -> floor 400
        self.assertAlmostEqual(row["data"]["pct_of_universe"], 40.0)
        row2, written2 = E.sample_all_random("2026-11-10", universe=list(reversed(uni)), now=now)
        self.assertFalse(written2)
        self.assertIsNone(row2)
        # reproduce in a sibling dir
        other = Path(tempfile.mkdtemp(prefix="TEST_sl_eval2_"))
        E.set_paths(root=other, classifications=self.cls, pools_db=self.root / "missing.db", obs_root=self.root / "obs")
        r3, _ = E.sample_all_random("2026-11-10", universe=list(reversed(uni)), now=now)
        self.assertEqual(r3["data"]["mints"], row["data"]["mints"])


class Matched(Base):
    def test_match_excludes_pick_and_is_seeded(self):
        pick_mint = mk_mint(0)
        key = observe.match_key({"state": "observed", "pair_age_hours": 10, "fdv_usd": 500000, "liquidity_usd": 60000})
        self.assertIsNotNone(key)
        E.append_once("picks", f"pick|{pick_mint}", "pick", {
            "mint": pick_mint, "t0": "2026-11-10T21:00:00-07:00", "cohort": "forward", "match_key": key,
        })
        uni = []
        for i in range(1, 12):
            uni.append({
                "mint": mk_mint(i),
                "match_key": key,
                "safety": {"eligible_floor": True},
                "market": {"state": "observed", "pair_age_hours": 10, "fdv_usd": 500000, "liquidity_usd": 60000},
            })
        # one hard-blocked should be skipped
        uni[0]["safety"] = {"eligible_floor": False}
        pick = E.rows("picks")[0]
        row = E.sample_matched_for_pick(pick, uni)
        self.assertEqual(row["data"]["state"], "matched")
        self.assertEqual(len(row["data"]["controls"]), 3)
        self.assertNotIn(pick_mint, row["data"]["controls"])
        self.assertNotIn(mk_mint(1), row["data"]["controls"])  # ineligible
        # idempotent
        self.assertIsNone(E.sample_matched_for_pick(pick, uni))
        # reproduce
        other = Path(tempfile.mkdtemp(prefix="TEST_sl_eval3_"))
        E.set_paths(root=other, classifications=self.cls, pools_db=self.root / "missing.db", obs_root=self.root / "obs")
        E.append_once("picks", f"pick|{pick_mint}", "pick", {
            "mint": pick_mint, "t0": "2026-11-10T21:00:00-07:00", "cohort": "forward", "match_key": key,
        })
        r2 = E.sample_matched_for_pick(E.rows("picks")[0], uni)
        self.assertEqual(r2["data"]["controls"], row["data"]["controls"])


class Gate(Base):
    def _load_arm(self, arm, n, net, cohort="forward", horizon=24, t0="2026-11-11T12:00:00-07:00"):
        for i in range(n):
            mint = mk_mint(1000 + hash(arm) % 1000 + i)
            if arm == "second_look":
                E.append_once("picks", f"pick|{mint}", "pick", {"mint": mint, "t0": t0, "cohort": cohort})
            elif arm == "matched_random":
                # store as its own control mint; attach cohort via a dummy matched row per mint
                E.append_once("matched_random", f"matched|parent{mint}", "matched", {
                    "pick_mint": f"parent{mint}", "pick_t0": t0, "cohort": cohort, "controls": [mint], "state": "partial",
                })
            scored = {
                "state": "same_pool_observed",
                "gross": net, "gross_pct": net * 100,
                "net": net, "net_pct": net * 100,
                "net10": net, "net10_pct": net * 100,
                "entry_price": 1, "exit_price": 1 + net, "exit_liq": 5000,
            }
            E.record_outcome(arm, mint, t0, horizon, scored, source="test")

    def test_insufficient_n(self):
        self._load_arm("second_look", 5, -0.2)
        self._load_arm("matched_random", 5, -0.4)
        g = E.gate_status(24)
        self.assertEqual(g["code"], "draft_only_insufficient_n")
        self.assertFalse(g["beats"])
        self.assertFalse(g["live"])
        self.assertFalse(g["posting_enabled"])
        self.assertIsNone(g["mean_diff_ci"])

    def test_beats_still_draft_only(self):
        self._load_arm("second_look", 90, 0.15)
        self._load_arm("matched_random", 90, -0.40)
        g = E.gate_status(24)
        self.assertTrue(g["beats"])
        self.assertEqual(g["code"], "draft_only_beats_awaiting_mike_approval")
        self.assertFalse(g["live"])
        self.assertFalse(g["posting_enabled"])
        self.assertTrue(g["mike_approval_still_required"])
        self.assertGreater(g["mean_diff_ci"][0], 0)
        self.assertGreater(g["median_diff_ci"][0], 0)

    def test_does_not_beat(self):
        self._load_arm("second_look", 90, -0.80)
        self._load_arm("matched_random", 90, -0.20)
        g = E.gate_status(24)
        self.assertFalse(g["beats"])
        self.assertEqual(g["code"], "draft_only_does_not_beat")
        self.assertFalse(g["live"])

    def test_pre_gate_does_not_count(self):
        self._load_arm("second_look", 90, 0.15, cohort="pre_gate")
        self._load_arm("matched_random", 90, -0.40, cohort="pre_gate")
        g = E.gate_status(24)
        self.assertEqual(g["code"], "draft_only_insufficient_n")
        self.assertEqual(g["n_forward_sl_24h_or_horizon"], 0)


class TickAndScorecard(Base):
    def test_tick_never_posts_and_md_has_gate(self):
        m = mk_mint(30)
        self.write_cls([sl_row(m, "NEW", "rX", "2026-11-10T21:00:00-07:00")])
        out = E.tick(now="2026-11-10T21:05:00-07:00")
        self.assertFalse(out["posted"])
        self.assertEqual(out["picks_added"], 1)
        self.assertEqual(out["gate"], "draft_only_insufficient_n")
        md, g = E.md_section("2026-11-10")
        self.assertIn("draft-only", md.lower())
        self.assertIn("## 19.", md)
        self.assertIn("matched random", md.lower())
        self.assertIn("all-launch random", md.lower())
        self.assertIn("Repeat-caller-blocked", md)
        self.assertFalse(g["live"])
        # tick refuses if someone flips the flag in a test monkeypatch is enough
        self.assertFalse(E.POSTING_ENABLED)

    def test_score_return_dead(self):
        r = E.score_return(1.0, 0.5, 200, vanished=False)
        self.assertEqual(r["state"], "dead")
        self.assertEqual(r["gross"], -1.0)
        r2 = E.score_return(1.0, 1.3, 8000)
        self.assertEqual(r2["state"], "same_pool_observed")
        self.assertAlmostEqual(r2["gross"], 0.3)


class TgStillBlocked(unittest.TestCase):
    def test_existing_publication_gates_untouched(self):
        src = (Path(__file__).resolve().parent / "tg.py").read_text()
        self.assertIn('if kind in ("possible_mooner", "second_look")', src)
        self.assertIn("draft-only until reviewed evidence publication gate", src)
        rp = (Path(__file__).resolve().parent / "research_publish.py").read_text()
        self.assertIn("ONLY red_flags may ever be published", rp)


if __name__ == "__main__":
    unittest.main()
