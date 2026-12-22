"""Offline tests for stepped_claims.py (Dec 1 rule N). No network, no Telegram."""
import datetime
import unittest
from zoneinfo import ZoneInfo

import stepped_claims as SC

TZ = ZoneInfo("America/Dawson_Creek")
MINT = "8qe7mX3Dt9ZdYe4NrizF9s6bvpVj2CDJ9N9FZGdXpump"
T0 = datetime.datetime(2026, 12, 1, 13, 16, tzinfo=TZ)


def post(handle, text, minutes=0, seconds=0, mint=MINT):
    t = T0 + datetime.timedelta(minutes=minutes, seconds=seconds)
    return {
        "username": handle,
        "text": text,
        "mints": [mint],
        "created_at_pt": t.isoformat(),
        "url": f"https://x.com/{handle}/status/{int(t.timestamp())}",
    }


class FindTests(unittest.TestCase):
    def test_charity_style_2x_4x_6x_in_one_minute(self):
        posts = [
            post("moonrunner001", "2x on my call", seconds=0),
            post("moonrunner001", "4x on my call", seconds=30),
            post("moonrunner001", "6x on my call", seconds=55),
        ]
        r = SC.find(posts, mint=MINT)
        self.assertTrue(r["fires"])
        self.assertEqual(r["pattern"], "stepped claims")
        self.assertEqual(r["n_sequences"], 1)
        self.assertEqual(r["sequences"][0]["multiples"], [2.0, 4.0, 6.0])
        self.assertEqual(r["sequences"][0]["handle"], "moonrunner001")
        self.assertEqual(
            r["note"],
            "Stepped claims: one account posted 2x, then 4x, then 6x on this token within 1 minute.",
        )
        self.assertNotIn("@", r["note"])
        self.assertNotIn("moonrunner001", r["note"])
        self.assertIn("@moonrunner001", r["run_notes"])

    def test_outside_default_window_does_not_fire(self):
        # SWORDCAT-style 24x/30x/54x across 4 minutes — outside 90s.
        posts = [
            post("kraven_calls", "24x up on my call", minutes=0),
            post("kraven_calls", "30x up on my call", minutes=2),
            post("kraven_calls", "54x up on my call", minutes=4),
        ]
        r = SC.find(posts, mint=MINT, window_sec=90)
        self.assertFalse(r["fires"])
        r2 = SC.find(posts, mint=MINT, window_sec=300)
        self.assertTrue(r2["fires"])
        self.assertIn("within 5 minutes", r2["note"])

    def test_non_escalating_does_not_fire(self):
        posts = [
            post("a", "6x on my call", seconds=0),
            post("a", "4x on my call", seconds=20),
            post("a", "2x on my call", seconds=40),
        ]
        r = SC.find(posts, mint=MINT)
        self.assertFalse(r["fires"])

    def test_different_accounts_or_tokens_are_not_combined(self):
        posts = [
            post("a", "2x on my call", seconds=0),
            post("b", "4x on my call", seconds=10),
            post("a", "2x on my call", seconds=0, mint="OtherMint1111111111111111111111111111"),
            post("a", "6x on my call", seconds=20, mint="OtherMint1111111111111111111111111111"),
        ]
        r = SC.find(posts, mint=MINT)
        self.assertFalse(r["fires"])
        r2 = SC.find(posts, mint="OtherMint1111111111111111111111111111")
        self.assertTrue(r2["fires"])

    def test_two_step_pair_within_90s_fires(self):
        posts = [
            post("t", "2x on my call", seconds=0),
            post("t", "4x on my call", seconds=80),
        ]
        r = SC.find(posts, mint=MINT)
        self.assertTrue(r["fires"])
        self.assertEqual(r["sequences"][0]["multiples"], [2.0, 4.0])

    def test_configurable_window(self):
        posts = [
            post("t", "2x", seconds=0),
            post("t", "4x", seconds=120),
        ]
        self.assertFalse(SC.find(posts, mint=MINT, window_sec=90)["fires"])
        self.assertTrue(SC.find(posts, mint=MINT, window_sec=120)["fires"])


if __name__ == "__main__":
    unittest.main()
