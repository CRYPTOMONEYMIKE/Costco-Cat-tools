"""Unit tests for the Rug-Proof Simulator Python port (mirrors the web app vitest suites plus Telegram helpers)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from rpsim import engine as E, render as R, sanitize as S, scoring as SC, share as SH, shuffle as SHU  # noqa: E402
from rpsim import secret_guard as SG  # noqa: E402
from rpsim.certificate import render_certificate  # noqa: E402
from rpsim.data import DEFAULT_CORRECT_SLOTS, DEFAULT_HANDLE, HANDLE_MAX_LENGTH, MISSION_COUNT, MISSIONS  # noqa: E402

BT = chr(96)


def answer(mission_id, correct, first_try=True):
    return {"missionId": mission_id, "choiceId": "%dx" % mission_id, "correct": correct, "firstTry": first_try}


class Missions(unittest.TestCase):
    def test_ten_missions(self):
        self.assertEqual(len(MISSIONS), MISSION_COUNT)
        self.assertEqual([m["id"] for m in MISSIONS], list(range(1, 11)))

    def test_choices(self):
        for m in MISSIONS:
            self.assertTrue(3 <= len(m["choices"]) <= 4)
            self.assertEqual(sum(1 for c in m["choices"] if c["correct"]), 1)
            self.assertGreater(len(m["proRule"]), 20)
            self.assertGreaterEqual(len(m["card"]["facts"]), 3)

    def test_no_ccat_as_scam(self):
        import json
        import re
        blob = json.dumps(MISSIONS, ensure_ascii=False)
        for p in (r"\$CCAT\b", r"\bCCAT\b", r"(?i)costco cat"):
            self.assertIsNone(re.search(p, blob))

    def test_example_hosts(self):
        import json
        m = [x for x in MISSIONS if x["id"] == 8][0]
        blob = json.dumps(m)
        self.assertIn("bulkswap.example", blob)
        self.assertIn("bu1kswap.example", blob)
        self.assertNotIn("bulkswap.app", blob)
        self.assertRegex(m["prompt"], "bulkswap\\.example")

    def test_default_slots(self):
        slots = [SHU.correct_choice_index(m) for m in MISSIONS]
        self.assertEqual(slots, DEFAULT_CORRECT_SLOTS)
        self.assertEqual(set(slots), {0, 1, 2, 3})


class Sanitize(unittest.TestCase):
    def test_default(self):
        for v in ("", "   ", None, 12):
            self.assertEqual(S.sanitize_handle(v), DEFAULT_HANDLE)

    def test_markup(self):
        self.assertEqual(S.sanitize_handle("<img src=x onerror=alert(1)>Scout"), "Scout")
        self.assertEqual(S.sanitize_handle("Cat<script>alert(1)<\/script>"), "Catalert1")
        self.assertEqual(S.sanitize_handle("A&lt;B&gt;C"), "ABC")
        self.assertEqual(S.sanitize_handle("Scout<>\"'" + BT), "Scout")

    def test_control_and_length(self):
        self.assertEqual(S.sanitize_handle("Ru\u0000g\nProof"), "RugProof")
        long = "WarehouseScoutHandleNameTooLong"
        self.assertEqual(len(S.sanitize_handle(long)), HANDLE_MAX_LENGTH)
        self.assertEqual(S.sanitize_handle(long), long[:HANDLE_MAX_LENGTH])

    def test_clean(self):
        self.assertEqual(S.sanitize_handle("  Dock   Scout_7  "), "Dock Scout_7")
        self.assertEqual(S.sanitize_handle("@pallet.scout"), "@pallet.scout")

    def test_clamp(self):
        self.assertEqual(len(S.clamp_handle_input("a" * 80)), HANDLE_MAX_LENGTH * 2)
        self.assertEqual(S.clamp_handle_input("Hi\u0007There"), "HiThere")


class Scoring(unittest.TestCase):
    def test_first_try(self):
        self.assertEqual(SC.score_from_answers([answer(1, True), answer(2, False), answer(3, True),
                                                answer(2, True, False)]), 2)

    def test_drill_does_not_change(self):
        a = [answer(1, False), answer(1, True, False)]
        self.assertEqual(SC.score_from_answers(a), 0)
        self.assertEqual(SC.recovered_count(a), 1)

    def test_perfect(self):
        self.assertEqual(SC.score_from_answers([answer(m["id"], True) for m in MISSIONS]), 10)

    def test_correct_choice(self):
        for m in MISSIONS:
            good = [c for c in m["choices"] if c["correct"]][0]
            bad = [c for c in m["choices"] if not c["correct"]][0]
            self.assertTrue(SC.is_correct_choice(m, good["id"]))
            self.assertFalse(SC.is_correct_choice(m, bad["id"]))

    def test_missed(self):
        a = [answer(1, True), answer(2, False), answer(2, True, False)]
        self.assertEqual(SC.missed_mission_ids(MISSIONS, a), [3, 4, 5, 6, 7, 8, 9, 10])
        self.assertEqual(SC.first_try_missed_ids(a), [2])

    def test_ranks(self):
        self.assertEqual(SC.rank_for_score(10), "Rug-Proof Legend")
        self.assertEqual(SC.rank_for_score(9), "Rug-Proof Legend")
        self.assertEqual(SC.rank_for_score(8), "Sharp Scout")
        self.assertEqual(SC.rank_for_score(6), "Sharp Scout")
        self.assertEqual(SC.rank_for_score(5), "Needs More Drills")
        self.assertEqual(SC.rank_for_score(0), "Needs More Drills")
        self.assertEqual(SC.rank_for_score(-4), "Needs More Drills")
        self.assertEqual(SC.rank_for_score(99), "Rug-Proof Legend")
        self.assertEqual(SC.rank_for_score(float("nan")), "Needs More Drills")

    def test_streak_progress(self):
        self.assertEqual(SC.next_streak(0, True), 1)
        self.assertEqual(SC.next_streak(3, True), 4)
        self.assertEqual(SC.next_streak(4, False), 0)
        self.assertEqual(SC.progress_label(1), "Mission 1 of 10")
        self.assertEqual(SC.progress_label(10), "Mission 10 of 10")


class Share(unittest.TestCase):
    def test_share(self):
        self.assertEqual(SH.format_share_text("Dock Scout", 9, 10), "\n".join([
            "Costco Cat Certified Rug-Proof", "Scout: Dock Scout", "Score: 9/10", "Rank: Rug-Proof Legend",
            "EDUCATIONAL SIMULATION", "NFA \u00b7 Research aid only", "costcocat.com"]))
        t = SH.format_share_text("<b>Hi</b>", 4)
        self.assertIn("Scout: Hi", t)
        self.assertIn("Rank: Needs More Drills", t)
        self.assertNotIn("<b>", t)
        self.assertIn("Scout: Costco Cat Scout", SH.format_share_text("   ", 7))

    def test_cert_data(self):
        d = SH.normalize_certificate_data({"handle": "<script>x<\/script>Legend", "score": 10, "total": 10,
                                           "rank": "Rug-Proof Legend", "completedOn": "December 23, 2026"})
        self.assertEqual(d["handle"], "xLegend")
        self.assertEqual(d["score"], 10)

    def test_png(self):
        png = render_certificate({"handle": "Dock Scout", "score": 9, "total": 10, "rank": "",
                                  "completedOn": "December 25, 2026"})
        self.assertTrue(png.startswith(b"\x89PNG"))
        import io
        from PIL import Image
        self.assertEqual(Image.open(io.BytesIO(png)).size, (1200, 675))


class Shuffle(unittest.TestCase):
    def test_place(self):
        placed = SHU.place_correct_choice(MISSIONS[0]["choices"], 3)
        self.assertTrue(placed[3]["correct"])

    def test_shuffle_keeps(self):
        shuffled = SHU.shuffle_mission_choices(MISSIONS, SHU.create_seeded_rng(42))
        for orig, m in zip(MISSIONS, shuffled, strict=True):
            self.assertEqual(sorted(c["id"] for c in m["choices"]), sorted(c["id"] for c in orig["choices"]))
            self.assertEqual(sum(1 for c in m["choices"] if c["correct"]), 1)

    def test_deterministic(self):
        a = [SHU.correct_choice_index(m) for m in SHU.shuffle_mission_choices(MISSIONS, SHU.create_seeded_rng(7))]
        b = [SHU.correct_choice_index(m) for m in SHU.shuffle_mission_choices(MISSIONS, SHU.create_seeded_rng(7))]
        self.assertEqual(a, b)
        self.assertTrue(any(s != 0 for s in a))

    def test_varied(self):
        seen = set()
        for seed in range(1, 25):
            for m in SHU.shuffle_mission_choices(MISSIONS, SHU.create_seeded_rng(seed)):
                seen.add(SHU.correct_choice_index(m))
        self.assertIn(0, seen)
        self.assertGreater(len(seen), 1)

    def test_plain(self):
        self.assertEqual(sorted(SHU.shuffle_choices(["a", "b", "c", "d"], SHU.create_seeded_rng(99))),
                         ["a", "b", "c", "d"])


def play(correct_plan, rng_seed=3):
    rng = SHU.create_seeded_rng(rng_seed)
    st = E.start_run(rng)
    for want in correct_plan:
        m = E.current_mission(st)
        pick = [c for c in m["choices"] if bool(c["correct"]) == want][0]
        st, ok = E.choose(st, pick["id"])
        if not ok:
            raise AssertionError("choice rejected")
        st, ok = E.continue_after_feedback(st)
        if not ok:
            raise AssertionError("continue rejected")
    return st, rng


class Engine(unittest.TestCase):
    def test_perfect_run(self):
        st, _ = play([True] * 10)
        self.assertEqual(st["screen"], "results")
        s = E.summary(st)
        self.assertEqual((s["score"], s["rank"], s["missed"]), (10, "Rug-Proof Legend", []))
        self.assertEqual(st["streak"], 10)

    def test_misses_and_drill(self):
        plan = [True, False, True, True, False, True, True, True, True, False]
        st, rng = play(plan)
        s = E.summary(st)
        self.assertEqual(s["score"], 7)
        self.assertEqual(s["rank"], "Sharp Scout")
        self.assertEqual(s["missed"], [2, 5, 10])
        st, ok = E.retry_missed(st, rng)
        self.assertTrue(ok and st["drillMode"])
        self.assertEqual(st["queue"], [2, 5, 10])
        for _ in range(3):
            m = E.current_mission(st)
            good = [c for c in m["choices"] if c["correct"]][0]
            st, _ = E.choose(st, good["id"])
            st, _ = E.continue_after_feedback(st)
        s = E.summary(st)
        self.assertEqual(st["screen"], "results")
        self.assertEqual((s["score"], s["recovered"], s["missed"]), (7, 3, []))

    def test_invalid_actions_ignored(self):
        st = E.initial_state()
        self.assertFalse(E.choose(st, "1a")[1])
        self.assertFalse(E.continue_after_feedback(st)[1])
        st = E.start_run(SHU.create_seeded_rng(1))
        self.assertFalse(E.choose(st, "nope")[1])
        st, _ = E.choose(st, E.current_mission(st)["choices"][0]["id"])
        self.assertFalse(E.choose(st, E.current_mission(st)["choices"][1]["id"])[1])


class Render(unittest.TestCase):
    def test_label_safe(self):
        import re
        st = E.start_run(SHU.create_seeded_rng(5))
        texts = [R.welcome(), R.usage(), R.mission_text(st)]
        for t in texts:
            self.assertNotIn("https://", t)
            self.assertIsNone(re.search(r"@[A-Za-z0-9_]", t))
            self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)
        for seed in range(30):
            st, _ = play([seed % 2 == 0] * 10, seed)
            self.assertLessEqual(len(R.results_text(st, "Scout").encode("utf-16-le")) // 2, 4096)

    def test_all_missions_render(self):
        longest = 0
        for seed in range(40):
            st = E.start_run(SHU.create_seeded_rng(seed))
            for _ in range(10):
                t = R.mission_text(st)
                longest = max(longest, len(t.encode("utf-16-le")) // 2)
                self.assertIn("Tap your answer below.", t)
                m = E.current_mission(st)
                st, _ = E.choose(st, m["choices"][0]["id"])
                self.assertIn("Pro Rule:", R.feedback_text(st))
                st, _ = E.continue_after_feedback(st)
        self.assertLess(longest, 4096)


class SecretGuard(unittest.TestCase):
    def test_secrets(self):
        phrase = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        for s in (phrase, " ".join(["abandon"] * 23 + ["art"]), ",".join(phrase.split()),
                  "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ",
                  "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318",
                  "[" + ",".join(["7"] * 64) + "]", '{"secretKey":[' + ",".join(["9"] * 64) + "]}",
                  "name " + phrase):
            self.assertTrue(SG.is_secret(s), s[:20])

    def test_public(self):
        for s in ("", "start", "name Dock Scout", "a", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
                  "https://solscan.io/token/EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"):
            self.assertFalse(SG.is_secret(s), s)


if __name__ == "__main__":
    unittest.main()
