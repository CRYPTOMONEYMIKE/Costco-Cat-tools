"""Offline tests for post-crash call flags and promo-burst fake market-cap checks."""
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import promo_pattern_flags as PPF
import research

PT = ZoneInfo("America/Dawson_Creek")
MINT = "FJbyUWxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxpump"
# valid-looking length isn't required here; mint matching is exact string.


def ts(h, m=0, day=16):
    return datetime(2026, 11, day, h, m, tzinfo=PT)


def post(i, hour, minute, text, author="u1", mint=MINT, call=None, claims=None, via=False):
    t = ts(hour, minute)
    d = {
        "id": str(i),
        "author_id": author,
        "username": author,
        "text": text,
        "created_at_utc": t.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "mints": [] if via else [mint],
        "mints_via_referenced": [mint] if via else [],
        "claim_multiples": claims if claims is not None else [],
        "call_phrase": bool(call),
    }
    return d


def series_crash():
    """High $1,000,000 at 12:55, then $2,000 close at 13:15 (99.8% drop)."""
    # Use explicit FDV points so tests don't depend on supply math
    return [
        {"ts": ts(12, 55), "fdv_high_usd": 1_000_000, "fdv_close_usd": 900_000, "source": "GeckoTerminal 5-min OHLCV"},
        {"ts": ts(13, 15), "fdv_high_usd": 5_000, "fdv_close_usd": 2_000, "source": "GeckoTerminal 5-min OHLCV"},
        {"ts": ts(14, 0), "fdv_high_usd": 2_100, "fdv_close_usd": 1_600, "source": "GeckoTerminal 5-min OHLCV"},
    ]


class CallOrClaimTests(unittest.TestCase):
    def test_claim_multiples_and_phrase(self):
        self.assertTrue(PPF.is_call_or_claim_post(post(1, 14, 0, "22x up on my call", call=True, claims=[22])))
        self.assertTrue(PPF.is_call_or_claim_post(post(2, 14, 0, "hello", claims=[3.4])))
        self.assertTrue(PPF.is_call_or_claim_post(post(3, 14, 0, "up on my call $CAT")))
        self.assertFalse(PPF.is_call_or_claim_post(post(4, 14, 0, "just a ticker mention $CAT")))


class CrashFlagTests(unittest.TestCase):
    def test_call_after_80pct_drop_fires(self):
        p = post(1, 14, 40, "22x up on my call", call=True, claims=[22])
        r = PPF.assess_post_after_crash(p, series_crash(), mint=MINT, symbol="ROCCO", checked_at=ts(20, 33))
        self.assertEqual(r["status"], "compared")
        self.assertTrue(r["fires"])
        self.assertGreaterEqual(r["drop_pct"], 80)
        self.assertAlmostEqual(r["high_usd"], 1_000_000)
        self.assertAlmostEqual(r["fdv_at_post_usd"], 1_600)
        self.assertGreater(r["drop_pct"], 99)
        self.assertIn("Vancouver time", r["note"])
        self.assertIn("GeckoTerminal", r["note"])
        self.assertFalse(PPF._BANNED.search(r["note"]))

    def test_exactly_80_fires(self):
        series = [
            {"ts": ts(12, 0), "fdv_high_usd": 1000, "fdv_close_usd": 1000, "source": "test pool"},
            {"ts": ts(13, 0), "fdv_high_usd": 200, "fdv_close_usd": 200, "source": "test pool"},
        ]
        p = post(1, 13, 30, "5x on my call", claims=[5])
        r = PPF.assess_post_after_crash(p, series, checked_at=ts(14, 0))
        self.assertTrue(r["fires"])
        self.assertAlmostEqual(r["drop_pct"], 80.0)

    def test_just_under_80_does_not_fire(self):
        series = [
            {"ts": ts(12, 0), "fdv_high_usd": 1000, "fdv_close_usd": 1000, "source": "test pool"},
            {"ts": ts(13, 0), "fdv_high_usd": 201, "fdv_close_usd": 201, "source": "test pool"},
        ]
        p = post(1, 13, 30, "5x on my call", claims=[5])
        r = PPF.assess_post_after_crash(p, series, checked_at=ts(14, 0))
        self.assertEqual(r["status"], "compared")
        self.assertFalse(r["fires"])
        self.assertLess(r["drop_pct"], 80)

    def test_high_is_only_from_before_the_post(self):
        # A later spike after the post must not raise the pre-post high
        series = series_crash() + [
            {"ts": ts(16, 0), "fdv_high_usd": 5_000_000, "fdv_close_usd": 4_000_000, "source": "later"},
        ]
        p = post(1, 14, 40, "22x up on my call", call=True, claims=[22])
        r = PPF.assess_post_after_crash(p, series, checked_at=ts(20, 0))
        self.assertTrue(r["fires"])
        self.assertAlmostEqual(r["high_usd"], 1_000_000)

    def test_post_before_the_drop_does_not_fire(self):
        p = post(1, 13, 0, "22x up on my call", call=True, claims=[22])  # at 1:00 PM, last close is still 900k
        r = PPF.assess_post_after_crash(p, series_crash(), checked_at=ts(20, 0))
        self.assertEqual(r["status"], "compared")
        self.assertFalse(r["fires"])

    def test_non_claim_post_after_crash_does_not_fire(self):
        p = post(1, 14, 40, "looking at this ticker")
        r = PPF.assess_post_after_crash(p, series_crash(), checked_at=ts(20, 0))
        self.assertEqual(r["status"], "not_call_or_claim")
        self.assertFalse(r["fires"])

    def test_incomplete_without_series(self):
        p = post(1, 14, 40, "22x up on my call", call=True, claims=[22])
        r = PPF.assess_post_after_crash(p, [], checked_at=ts(20, 0))
        self.assertEqual(r["status"], "incomplete")
        self.assertFalse(r["fires"])

    def test_ohlcv_times_supply(self):
        supply = 1_000_000_000
        ohlcv = [
            [ts(12, 55).timestamp(), 0.001, 0.00143, 0.0009, 0.0012, 100],
            [ts(13, 15).timestamp(), 0.00001, 0.00002, 0.000001, 0.0000016, 10],
        ]
        series = [{"ohlcv_list": ohlcv, "supply": supply, "source": "GeckoTerminal 5-min OHLCV"}]
        p = post(1, 14, 40, "100x up on my call", call=True, claims=[100])
        r = PPF.assess_post_after_crash(p, series, symbol="ROCCO", checked_at=ts(20, 33))
        self.assertTrue(r["fires"])
        self.assertGreater(r["high_usd"], 1_000_000)
        self.assertLess(r["fdv_at_post_usd"], 10_000)

    def test_group_check_counts_accounts(self):
        posts = [
            post(1, 14, 40, "22x up on my call", author="a", call=True, claims=[22]),
            post(2, 15, 10, "50x up on my call", author="b", call=True, claims=[50]),
            post(3, 15, 20, "just chatting", author="c"),
        ]
        r = PPF.check_posts_after_crash(posts, series_crash(), mint=MINT, symbol="ROCCO", checked_at=ts(20, 33))
        self.assertTrue(r["fires"])
        self.assertEqual(r["n_call_claim_after_crash"], 2)
        self.assertEqual(r["n_accounts_after_crash"], 2)
        self.assertIn("2 call/claim posts", r["note"])
        self.assertFalse(PPF._BANNED.search(r["note"]))


class BurstFakeMcapTests(unittest.TestCase):
    def _burst_posts(self, include_fake_mcap=True, n=8, accounts=5):
        posts = []
        for i in range(n):
            author = f"u{(i % accounts) + 1}"
            if include_fake_mcap and i == 0:
                text = "this is at $1.2M MC already"
            else:
                text = "promo " + str(i)
            posts.append(post(100 + i, 19, i, text, author=author))  # 7:00, 7:01, ... all within 30 min
        return posts

    def test_burst_floor_and_fake_mcap_on_every_post(self):
        posts = self._burst_posts()
        obs = [{"pool_high_usd": 92_000, "source": "GeckoTerminal 5-min OHLCV high x observed supply"}]
        r = PPF.check_burst_fake_mcaps(posts, obs, mint=MINT, symbol="CAT", checked_at=ts(20, 33))
        self.assertTrue(r["burst"]["in_burst"])
        self.assertEqual(r["n_posts_checked"], 8)
        self.assertTrue(r["fires"])
        self.assertGreaterEqual(r["n_fired"], 1)
        self.assertTrue(r["fake_mcap_check"]["fires"])
        self.assertGreater(r["fake_mcap_check"]["ratio"], 3)
        self.assertEqual(len(r["checks"]), 8)
        # posts without an MC claim do not fire, but they were still checked
        non = [c for c in r["checks"] if not c.get("fires")]
        self.assertTrue(non)
        self.assertTrue(all(c.get("status") in ("incomplete", "compared") for c in r["checks"]))
        self.assertIn("Promo burst", r["note"])
        self.assertFalse(PPF._BANNED.search(r["note"]))

    def test_seven_posts_is_not_a_burst(self):
        posts = self._burst_posts(n=7, accounts=5)
        obs = [{"pool_high_usd": 92_000, "source": "pool"}]
        r = PPF.check_burst_fake_mcaps(posts, obs, mint=MINT, checked_at=ts(20, 0))
        self.assertFalse(r["burst"]["in_burst"])
        self.assertEqual(r["status"], "no_burst")
        self.assertFalse(r["fires"])
        self.assertEqual(r["n_posts_checked"], 0)

    def test_eight_posts_but_four_accounts_is_not_a_burst(self):
        posts = self._burst_posts(n=8, accounts=4)
        obs = [{"pool_high_usd": 92_000, "source": "pool"}]
        r = PPF.check_burst_fake_mcaps(posts, obs, mint=MINT, checked_at=ts(20, 0))
        self.assertFalse(r["burst"]["in_burst"])
        self.assertFalse(r["fires"])

    def test_posts_spread_over_more_than_30_min_are_not_a_burst(self):
        posts = []
        for i in range(8):
            # 10 minutes apart -> 70 min span, no 30-min window holds 8
            posts.append(post(200 + i, 18, i * 10 % 60, "promo", author=f"u{i+1}"))
            if i >= 6:
                posts[-1] = post(200 + i, 19, (i - 6) * 10, "promo", author=f"u{i+1}")
        # hours: 18:00, 18:10, 18:20, 18:30, 18:40, 18:50, 19:00, 19:10 — 8 posts, 70 min
        obs = [{"pool_high_usd": 92_000, "source": "pool"}]
        r = PPF.check_burst_fake_mcaps(posts, obs, mint=MINT, checked_at=ts(20, 0))
        self.assertFalse(r["burst"]["in_burst"])
        self.assertFalse(r["fires"])

    def test_burst_without_inflated_claim_does_not_fire(self):
        posts = [post(300 + i, 19, i, "promo only", author=f"u{(i%5)+1}") for i in range(8)]
        posts[0]["text"] = "$50K MC"  # under 3x of 92k
        obs = [{"pool_high_usd": 92_000, "source": "GeckoTerminal"}]
        r = PPF.check_burst_fake_mcaps(posts, obs, mint=MINT, checked_at=ts(20, 0))
        self.assertTrue(r["burst"]["in_burst"])
        self.assertEqual(r["n_posts_checked"], 8)
        self.assertFalse(r["fires"])
        self.assertIn("none fired", r["note"])

    def test_burst_ignores_retweet_prediction(self):
        posts = self._burst_posts(include_fake_mcap=False, n=8, accounts=5)
        posts[0]["text"] = "I think we get $10M before GTA 6"
        posts[0]["kind"] = "retweet"
        obs = [{"pool_high_usd": 92_000, "source": "GeckoTerminal"}]
        r = PPF.check_burst_fake_mcaps(posts, obs, mint=MINT, symbol="GTAVI", checked_at=ts(20, 33))
        self.assertTrue(r["burst"]["in_burst"])
        self.assertFalse(r["fires"])
        ignored = [c for c in r["checks"] if c.get("status") == "ignored"]
        self.assertTrue(ignored)
        self.assertIn(ignored[0]["ignore_reason"], ("retweet", "prediction"))


class ReviewAndClassifyTests(unittest.TestCase):
    def test_apply_auto_checks_sets_serious_unresolved(self):
        posts = [
            post(1, 14, 40, "22x up on my call", author="a", call=True, claims=[22]),
        ]
        review = PPF.apply_auto_checks(
            posts, series_crash(),
            [{"pool_high_usd": 1_000_000, "source": "GeckoTerminal"}],
            mint=MINT, symbol="ROCCO", checked_at=ts(20, 33),
        )
        self.assertTrue(review["serious_unresolved"])
        self.assertTrue(review["post_crash_check"]["fires"])
        assessment = {
            "mint": MINT, "symbol": "ROCCO", "chain": "solana",
            "score": 60, "watchlisted": True, "hard_blocks": [],
        }
        d = research.classify(assessment, review)
        self.assertEqual(d["section"], "red_flags")

    def test_review_update_noop_when_nothing_fires(self):
        crash = PPF.check_posts_after_crash(
            [post(1, 13, 0, "22x up on my call", call=True, claims=[22])],
            series_crash(), mint=MINT, checked_at=ts(20, 0),
        )
        burst = PPF.check_burst_fake_mcaps(
            [post(2, 19, 0, "hello")], [{"pool_high_usd": 92_000, "source": "p"}],
            mint=MINT, checked_at=ts(20, 0),
        )
        self.assertFalse(crash["fires"])
        self.assertFalse(burst["fires"])
        self.assertEqual(PPF.review_update(crash, burst), {})

    def test_format_entry_includes_crash_note(self):
        import research_publish as RP
        posts = [post(1, 14, 40, "22x up on my call", author="a", call=True, claims=[22])]
        crash = PPF.check_posts_after_crash(posts, series_crash(), mint=MINT, symbol="ROCCO", checked_at=ts(20, 33))
        text = RP.format_entry({
            "section": "red_flags",
            "symbol": "ROCCO",
            "mint": MINT,
            "review_notes": "Pool dropped after noon.",
            "post_crash_check": crash,
        })
        self.assertIn("ROCCO", text)
        self.assertIn(crash["note"], text)



class PublicBarTests(unittest.TestCase):
    def test_one_post_one_account_fires_but_stays_private(self):
        p = post(1, 14, 40, "22x up on my call", author="a", call=True, claims=[22])
        r = PPF.check_posts_after_crash([p], series_crash(), mint=MINT, symbol="ROCCO", checked_at=ts(20, 33))
        self.assertTrue(r["fires"])
        self.assertEqual(r["n_call_claim_after_crash"], 1)
        self.assertEqual(r["n_accounts_after_crash"], 1)
        self.assertFalse(r["public"])
        self.assertFalse(PPF.meets_public_post_crash_bar(r))
        self.assertIn("Kept private", r["public_reason"])
        review = PPF.apply_auto_checks(
            [p], series_crash(),
            [{"pool_high_usd": 1_000_000, "source": "GeckoTerminal"}],
            mint=MINT, symbol="ROCCO", checked_at=ts(20, 33),
        )
        self.assertTrue(review["serious_unresolved"])
        self.assertFalse(review["post_crash_check"]["public"])

    def test_two_accounts_are_public(self):
        posts = [
            post(1, 14, 40, "3x profit from my call", author="a", call=True, claims=[3]),
            post(2, 15, 10, "2.5X pump on my call", author="b", call=True, claims=[2.5]),
        ]
        r = PPF.check_posts_after_crash(posts, series_crash(), mint=MINT, checked_at=ts(20, 33))
        self.assertTrue(r["fires"])
        self.assertEqual(r["n_accounts_after_crash"], 2)
        self.assertTrue(r["public"])
        self.assertTrue(PPF.meets_public_post_crash_bar(r))
        self.assertIsNone(r["public_reason"])

    def test_three_posts_one_account_are_public(self):
        posts = [
            post(1, 14, 40, "2x on my call", author="solo", call=True, claims=[2]),
            post(2, 15, 0, "3x on my call", author="solo", call=True, claims=[3]),
            post(3, 15, 10, "4x on my call", author="solo", call=True, claims=[4]),
        ]
        r = PPF.check_posts_after_crash(posts, series_crash(), mint=MINT, checked_at=ts(20, 33))
        self.assertTrue(r["fires"])
        self.assertEqual(r["n_call_claim_after_crash"], 3)
        self.assertEqual(r["n_accounts_after_crash"], 1)
        self.assertTrue(r["public"])

    def test_two_posts_one_account_stay_private(self):
        posts = [
            post(1, 14, 40, "2x on my call", author="solo", call=True, claims=[2]),
            post(2, 15, 0, "3x on my call", author="solo", call=True, claims=[3]),
        ]
        r = PPF.check_posts_after_crash(posts, series_crash(), mint=MINT, checked_at=ts(20, 33))
        self.assertTrue(r["fires"])
        self.assertEqual(r["n_call_claim_after_crash"], 2)
        self.assertEqual(r["n_accounts_after_crash"], 1)
        self.assertFalse(r["public"])

    def test_nested_1min_decision_blocks_public(self):
        thin = {
            "section": "red_flags",
            "mint": MINT,
            "post_crash_check": {
                "5min": {"fires": False, "n_call_claim_after_crash": 0, "n_accounts_after_crash": 0},
                "1min": {"fires": True, "n_call_claim_after_crash": 1, "n_accounts_after_crash": 1},
            },
        }
        self.assertTrue(PPF.blocks_public_post_crash(thin))
        fat = dict(thin, post_crash_check={
            "1min": {"fires": True, "n_call_claim_after_crash": 2, "n_accounts_after_crash": 2},
        })
        self.assertFalse(PPF.blocks_public_post_crash(fat))

    def test_thin_crash_plus_fake_mcap_is_not_blocked(self):
        d = {
            "section": "red_flags",
            "mint": MINT,
            "post_crash_check": {"fires": True, "n_call_claim_after_crash": 1, "n_accounts_after_crash": 1},
            "fake_mcap_check": {"fires": True, "note": "claimed 10x the pool high"},
        }
        self.assertFalse(PPF.blocks_public_post_crash(d))
        d_unused = dict(d, fake_mcap_check={"fires": True, "override": "not_used: multi-token leaderboard"})
        self.assertTrue(PPF.blocks_public_post_crash(d_unused))




class FallbackSeriesTests(unittest.TestCase):
    """Nov 18 2026 8:39 AM Pacific: use a second FDV series when primary OHLCV is empty."""

    def test_fallback_used_when_primary_is_empty(self):
        p = post(1, 14, 40, "22x up on my call", call=True, claims=[22])
        r = PPF.check_posts_after_crash(
            [p], [], mint=MINT, symbol="Koda", checked_at=ts(20, 33),
            fallback_series=series_crash(),
        )
        self.assertEqual(r["series_origin"], "fallback")
        self.assertTrue(r["fires"])
        self.assertEqual(r["status"], "compared")

    def test_primary_preferred_over_fallback(self):
        p = post(1, 14, 40, "22x up on my call", call=True, claims=[22])
        r = PPF.check_posts_after_crash(
            [p], series_crash(), mint=MINT, checked_at=ts(20, 33),
            fallback_series=[{"ts": ts(12, 0), "fdv_high_usd": 9, "fdv_close_usd": 9, "source": "other"}],
        )
        self.assertEqual(r["series_origin"], "primary")
        self.assertAlmostEqual(r["high_usd"], 1_000_000)

    def test_both_empty_stays_incomplete(self):
        p = post(1, 14, 40, "22x up on my call", call=True, claims=[22])
        r = PPF.check_posts_after_crash(
            [p], [], mint=MINT, checked_at=ts(20, 33), fallback_series=[],
        )
        self.assertEqual(r["series_origin"], "missing")
        self.assertEqual(r["status"], "incomplete")
        self.assertFalse(r["fires"])

    def test_apply_auto_checks_passes_fallback(self):
        posts = [post(1, 14, 40, "22x up on my call", author="a", call=True, claims=[22])]
        review = PPF.apply_auto_checks(
            posts, [],
            [{"pool_high_usd": 1_000_000, "source": "GeckoTerminal"}],
            mint=MINT, symbol="Koda", checked_at=ts(20, 33),
            fallback_series=series_crash(),
        )
        self.assertTrue(review["post_crash_check"]["fires"])
        self.assertEqual(review["post_crash_check"]["series_origin"], "fallback")
        self.assertTrue(review["serious_unresolved"])


class CopiedPromoTextTests(unittest.TestCase):
    """Nov 18 2026 8:39 AM Pacific: copied promo text is supporting evidence only."""

    def _promo(self, i, minute, author, text, kind="quote"):
        p = post(i, 7, minute, text, author=author, call=True, claims=[13])
        p["kind"] = kind
        return p

    def test_template_across_accounts_is_supporting_only(self):
        posts = [
            self._promo(1, 0, "a", "Amazing 13x up on my call $GTI6\nTG eating massively\nDm for entry"),
            self._promo(2, 1, "b", "Smooth 23x up on my call $GTI6\nTG eating massively\nDm for entry"),
            self._promo(3, 2, "c", "15x up on my call $GrandPump\nTG eating massively\nDm for entry"),
        ]
        r = PPF.check_copied_promo_text(posts, mint=MINT, checked_at=ts(8, 23))
        self.assertTrue(r["fires"])
        self.assertFalse(r["standalone"])
        self.assertFalse(r["public"])
        self.assertGreaterEqual(r["n_accounts"], 3)
        self.assertIn("tg eating massively", r["templates"])
        self.assertIn("dm for entry", r["templates"])
        self.assertIn("Supporting evidence", r["note"])
        self.assertIn("not a standalone Red Flag", r["note"])
        self.assertIn("Vancouver time", r["note"])
        self.assertFalse(PPF._BANNED.search(r["note"]))
        # Public note must not name accounts or carry a full CA
        self.assertNotIn("author", r["note"].lower())
        self.assertNotRegex(r["note"], r"[1-9A-HJ-NP-Za-km-z]{32,}")

    def test_single_account_does_not_fire(self):
        posts = [
            self._promo(1, 0, "solo", "Amazing 13x up on my call $GTI6\nTG eating massively\nDm for entry"),
            self._promo(2, 1, "solo", "Smooth 23x up on my call $GTI6\nTG eating massively\nDm for entry"),
        ]
        r = PPF.check_copied_promo_text(posts, mint=MINT, checked_at=ts(8, 23))
        self.assertFalse(r["fires"])
        self.assertEqual(r["n_accounts"], 0)

    def test_exact_normalized_copy_without_template_still_flags(self):
        posts = [
            self._promo(1, 0, "a", "watch your entry gamble for now CA $KODA"),
            self._promo(2, 1, "b", "watch your entry gamble for now CA $BILLY"),
        ]
        r = PPF.check_copied_promo_text(posts, mint=MINT, checked_at=ts(8, 23))
        self.assertTrue(r["fires"])
        self.assertGreaterEqual(r["n_accounts"], 2)
        self.assertTrue(any(c["kind"] == "exact_norm" for c in r["clusters"]))

    def test_retweets_are_not_clustered(self):
        posts = [
            self._promo(1, 0, "a", "Amazing 13x up on my call\nTG eating massively\nDm for entry", kind="quote"),
            self._promo(2, 1, "b", "Amazing 13x up on my call\nTG eating massively\nDm for entry", kind="retweet"),
        ]
        r = PPF.check_copied_promo_text(posts, mint=MINT, checked_at=ts(8, 23))
        self.assertFalse(r["fires"])

    def test_does_not_set_serious_unresolved_alone(self):
        posts = [
            self._promo(1, 0, "a", "Amazing 13x up on my call $Koda\nTG eating massively\nDm for entry"),
            self._promo(2, 1, "b", "Amazing 13x up on my call $Koda\nTG eating massively\nDm for entry"),
        ]
        # No crash series, no inflated MC in a burst
        review = PPF.apply_auto_checks(
            posts, [], [{"pool_high_usd": 200_000, "source": "GeckoTerminal"}],
            mint=MINT, symbol="Koda", checked_at=ts(8, 23),
        )
        self.assertTrue(review["copied_promo_text"]["fires"])
        self.assertFalse(review.get("serious_unresolved"))
        self.assertFalse(review["post_crash_check"]["fires"])
        self.assertFalse(review["burst_fake_mcap_check"]["fires"])
        self.assertIn("Supporting evidence", review.get("review_notes_append") or "")
        ru = PPF.review_update(copied=review["copied_promo_text"])
        self.assertNotIn("serious_unresolved", ru)
        self.assertIn("copied_promo_text", ru)
        decision = {
            "section": "red_flags",
            "mint": MINT,
            "copied_promo_text": review["copied_promo_text"],
        }
        self.assertFalse(PPF.has_other_public_auto_flag(decision))
        self.assertFalse(PPF.blocks_public_post_crash(decision))




class OneMinutePublicBarTests(unittest.TestCase):
    """Nov 18 2026 8:58 PM Pacific: official public bar uses 1-minute candles.

    Motivating near-misses: Rubio (2 PM) and BUNC (8 PM). A 5-minute bar's
    close can sit after a mid-bar post and make a still-75% drop look like
    an 80%+ post-crash call.
    """

    def _series_5min(self):
        # High $100,000 at 12:05 (bar start). 12:25 bar close is the 12:30
        # price ($15,000 = 85% down), which is AFTER a 12:28 post.
        return [
            {"ts": ts(12, 5), "fdv_high_usd": 100_000, "fdv_close_usd": 95_000,
             "source": "GeckoTerminal 5-min OHLCV"},
            {"ts": ts(12, 25), "fdv_high_usd": 30_000, "fdv_close_usd": 15_000,
             "source": "GeckoTerminal 5-min OHLCV"},
            {"ts": ts(13, 35), "fdv_high_usd": 2_000, "fdv_close_usd": 1_000,
             "source": "GeckoTerminal 5-min OHLCV"},
        ]

    def _series_1min(self):
        # At 12:28 the close is still $25,000 (75% down, below the 80% flag).
        # By 12:30 it has reached $15,000. Later posts see $1,000.
        return [
            {"ts": ts(12, 5), "fdv_high_usd": 100_000, "fdv_close_usd": 95_000,
             "source": "GeckoTerminal 1-min OHLCV"},
            {"ts": ts(12, 28), "fdv_high_usd": 28_000, "fdv_close_usd": 25_000,
             "source": "GeckoTerminal 1-min OHLCV"},
            {"ts": ts(12, 30), "fdv_high_usd": 20_000, "fdv_close_usd": 15_000,
             "source": "GeckoTerminal 1-min OHLCV"},
            {"ts": ts(13, 39), "fdv_high_usd": 1_200, "fdv_close_usd": 1_000,
             "source": "GeckoTerminal 1-min OHLCV"},
        ]

    def _rubio_like_posts(self):
        # 12:28 mid-bar post from account A, then two later posts from B.
        return [
            post(1, 12, 28, "2x on my call", author="a", call=True, claims=[2]),
            post(2, 13, 39, "6x on my call", author="b", call=True, claims=[6]),
            post(3, 13, 40, "3x on my call", author="b", call=True, claims=[3]),
        ]

    def test_mid_bar_post_counts_on_5min_but_not_1min(self):
        posts = self._rubio_like_posts()
        r5 = PPF.check_posts_after_crash(posts, self._series_5min(), mint=MINT, checked_at=ts(14, 30))
        r1 = PPF.check_posts_after_crash(posts, self._series_1min(), mint=MINT, checked_at=ts(14, 30))
        self.assertTrue(r5["fires"])
        self.assertEqual(r5["n_call_claim_after_crash"], 3)
        self.assertEqual(r5["n_accounts_after_crash"], 2)
        self.assertTrue(r5["public"])
        self.assertTrue(r1["fires"])
        self.assertEqual(r1["n_call_claim_after_crash"], 2)
        self.assertEqual(r1["n_accounts_after_crash"], 1)
        self.assertFalse(r1["public"])
        # The 12:28 post is the one that 5-min wrongly counts
        mid_5 = [p for p in r5["posts"] if p["post_id"] == "1"][0]
        mid_1 = [p for p in r1["posts"] if p["post_id"] == "1"][0]
        self.assertTrue(mid_5["fires"])
        self.assertGreaterEqual(mid_5["drop_pct"], 80)
        self.assertFalse(mid_1["fires"])
        self.assertLess(mid_1["drop_pct"], 80)

    def test_official_public_bar_uses_1min_when_5min_would_publish(self):
        posts = self._rubio_like_posts()
        r = PPF.check_posts_after_crash_public_bar(
            posts, self._series_1min(), series_5min=self._series_5min(),
            mint=MINT, symbol="Rubio", checked_at=ts(14, 30),
        )
        self.assertTrue(r["fires"])
        self.assertFalse(r["public"])
        self.assertEqual(r["n_call_claim_after_crash"], 2)
        self.assertEqual(r["n_accounts_after_crash"], 1)
        self.assertEqual(r["public_bar_aggregate_min"], 1)
        self.assertTrue(r["5min"]["public"])
        self.assertFalse(r["1min"]["public"])
        self.assertIn("1-minute candles are the official public-bar decision", r["public_reason"])
        self.assertTrue(PPF.blocks_public_post_crash({"post_crash_check": r}))
        review = PPF.apply_auto_checks(
            posts, self._series_1min(),
            [{"pool_high_usd": 100_000, "source": "GeckoTerminal"}],
            mint=MINT, symbol="Rubio", checked_at=ts(14, 30),
            pool_series_5min=self._series_5min(),
        )
        self.assertTrue(review["serious_unresolved"])
        self.assertFalse(review["post_crash_check"]["public"])
        self.assertEqual(review["post_crash_check"]["public_bar_aggregate_min"], 1)

    def test_two_accounts_on_1min_still_public(self):
        posts = [
            post(1, 13, 39, "2x on my call", author="a", call=True, claims=[2]),
            post(2, 13, 40, "3x on my call", author="b", call=True, claims=[3]),
        ]
        r = PPF.check_posts_after_crash_public_bar(
            posts, self._series_1min(), series_5min=self._series_5min(),
            mint=MINT, checked_at=ts(14, 30),
        )
        self.assertTrue(r["public"])
        self.assertTrue(r["1min"]["public"])
        self.assertFalse(PPF.blocks_public_post_crash({"post_crash_check": r}))

    def test_prefers_nested_1min_over_top_level_5min_counts(self):
        # Stale row: top-level counts came from 5-min, 1-min is the official one.
        d = {
            "section": "red_flags",
            "mint": MINT,
            "post_crash_check": {
                "fires": True,
                "n_call_claim_after_crash": 4,
                "n_accounts_after_crash": 2,
                "public": True,
                "1min": {"fires": True, "n_call_claim_after_crash": 2, "n_accounts_after_crash": 1, "public": False},
                "5min": {"fires": True, "n_call_claim_after_crash": 4, "n_accounts_after_crash": 2, "public": True},
            },
        }
        crash = PPF.post_crash_from_decision(d)
        self.assertEqual(crash["n_accounts_after_crash"], 1)
        self.assertFalse(PPF.meets_public_post_crash_bar(crash))
        self.assertTrue(PPF.blocks_public_post_crash(d))


def series_fast_crash():
    """High $100,000 at 12:00, $8,000 close at 12:10 (92% drop in 10 minutes)."""
    return [
        {"ts": ts(12, 0), "fdv_high_usd": 100_000, "fdv_close_usd": 95_000, "source": "GeckoTerminal 1-min OHLCV"},
        {"ts": ts(12, 10), "fdv_high_usd": 12_000, "fdv_close_usd": 8_000, "source": "GeckoTerminal 1-min OHLCV"},
        {"ts": ts(12, 12), "fdv_high_usd": 9_000, "fdv_close_usd": 7_500, "source": "GeckoTerminal 1-min OHLCV"},
    ]


class FastCrashAlertTests(unittest.TestCase):
    def test_three_accounts_after_15min_drop_fires(self):
        posts = [
            post(1, 12, 12, "12x on my call", author="a", call=True, claims=[12]),
            post(2, 12, 13, "8x on my call", author="b", call=True, claims=[8]),
            post(3, 12, 14, "5x on my call", author="c", call=True, claims=[5]),
        ]
        r = PPF.check_fast_crash_alert(posts, series_fast_crash(), mint=MINT, symbol="FAST", checked_at=ts(12, 20))
        self.assertTrue(r["fires"], r)
        self.assertTrue(r["public"])
        self.assertTrue(r["fast_track"])
        self.assertTrue(r["needs_two_source_reverify"])
        self.assertEqual(r["n_accounts"], 3)
        self.assertGreaterEqual(r["drop_pct"], 80)
        self.assertLessEqual(r["minutes"], 15)
        self.assertIn("two-source re-check", r["note"])
        self.assertIn("12:00 PM", r["note"])
        self.assertNotRegex(r["note"], r"(?i)\b(scam|rug|fraud|liar)\b")

    def test_two_accounts_does_not_fire(self):
        posts = [
            post(1, 12, 12, "12x on my call", author="a", call=True, claims=[12]),
            post(2, 12, 13, "8x on my call", author="b", call=True, claims=[8]),
        ]
        r = PPF.check_fast_crash_alert(posts, series_fast_crash(), mint=MINT, checked_at=ts(12, 20))
        self.assertFalse(r["fires"])
        self.assertFalse(r["public"])
        self.assertEqual(r["n_accounts"], 2)
        self.assertIn("need 3", r["public_reason"])

    def test_slow_drop_does_not_fast_alert(self):
        # High an hour earlier: regular post-crash may fire, fast alert must not.
        series = [
            {"ts": ts(11, 0), "fdv_high_usd": 100_000, "fdv_close_usd": 95_000, "source": "1m"},
            {"ts": ts(12, 10), "fdv_high_usd": 12_000, "fdv_close_usd": 8_000, "source": "1m"},
        ]
        posts = [
            post(1, 12, 12, "12x on my call", author="a", call=True, claims=[12]),
            post(2, 12, 13, "8x on my call", author="b", call=True, claims=[8]),
            post(3, 12, 14, "5x on my call", author="c", call=True, claims=[5]),
        ]
        r = PPF.check_fast_crash_alert(posts, series, mint=MINT, checked_at=ts(12, 20))
        self.assertFalse(r["fires"], r)
        slow = PPF.check_posts_after_crash(posts, series, mint=MINT, checked_at=ts(12, 20))
        self.assertTrue(slow["fires"])

    def test_shallow_drop_does_not_fire(self):
        series = [
            {"ts": ts(12, 0), "fdv_high_usd": 100_000, "fdv_close_usd": 95_000, "source": "1m"},
            {"ts": ts(12, 10), "fdv_high_usd": 60_000, "fdv_close_usd": 50_000, "source": "1m"},
        ]
        posts = [
            post(1, 12, 12, "12x on my call", author="a", call=True, claims=[12]),
            post(2, 12, 13, "8x on my call", author="b", call=True, claims=[8]),
            post(3, 12, 14, "5x on my call", author="c", call=True, claims=[5]),
        ]
        r = PPF.check_fast_crash_alert(posts, series, mint=MINT, checked_at=ts(12, 20))
        self.assertFalse(r["fires"])

    def test_missing_series_is_incomplete(self):
        posts = [post(1, 12, 12, "12x on my call", author="a", call=True, claims=[12])]
        r = PPF.check_fast_crash_alert(posts, [], mint=MINT, checked_at=ts(12, 20))
        self.assertFalse(r["fires"])
        self.assertEqual(r["status"], "incomplete")

    def test_retweet_is_not_counted(self):
        posts = [
            post(1, 12, 12, "12x on my call", author="a", call=True, claims=[12]),
            post(2, 12, 13, "8x on my call", author="b", call=True, claims=[8]),
            dict(post(3, 12, 14, "RT @a: 12x on my call", author="c", call=True, claims=[12]), kind="retweet"),
        ]
        r = PPF.check_fast_crash_alert(posts, series_fast_crash(), mint=MINT, checked_at=ts(12, 20))
        self.assertFalse(r["fires"])
        self.assertEqual(r["n_accounts"], 2)

    def test_apply_auto_checks_attaches_fast_alert(self):
        posts = [
            post(1, 12, 12, "12x on my call", author="a", call=True, claims=[12]),
            post(2, 12, 13, "8x on my call", author="b", call=True, claims=[8]),
            post(3, 12, 14, "5x on my call", author="c", call=True, claims=[5]),
        ]
        review = PPF.apply_auto_checks(posts, series_fast_crash(), [], mint=MINT, symbol="FAST", checked_at=ts(12, 20))
        self.assertTrue(review["fast_alert_check"]["fires"])
        self.assertTrue(review["serious_unresolved"])
        self.assertIn("two-source re-check", review["review_notes_append"])

    def test_fast_alert_uses_same_closed_candle_filter_as_post_check(self):
        """Look-ahead on the unclosed bar must not inflate fast-alert counts.

        INUCRYPTED-style: two claims at 2:53 PM while the previous closed
        candle was only ~41% down; the 2:53 bar later closed near the bottom.
        Two later claims after the closed-candle 80% drop should count, and
        both post-crash and fast-alert must report the same 2 accounts.
        """
        series = [
            {"ts": ts(14, 52), "fdv_high_usd": 91_500, "fdv_close_usd": 54_100, "source": "1m"},
            # This close is AFTER a 14:53 post and must not be used for it.
            {"ts": ts(14, 53), "fdv_high_usd": 54_100, "fdv_close_usd": 2_300, "source": "1m"},
            {"ts": ts(14, 56), "fdv_high_usd": 2_300, "fdv_close_usd": 2_100, "source": "1m"},
            {"ts": ts(14, 57), "fdv_high_usd": 2_100, "fdv_close_usd": 1_500, "source": "1m"},
        ]
        posts = [
            post(1, 14, 53, "2.5x on my call", author="memexinsider", call=True, claims=[2.5]),
            post(2, 14, 53, "4x on my call", author="CryptoKittoll", call=True, claims=[4]),
            post(3, 14, 57, "2x on my call", author="smith_onsoll", call=True, claims=[2]),
            post(4, 14, 58, "35K to 85K — 2X clean", author="auronfxt", call=True, claims=[2]),
        ]
        crash = PPF.check_posts_after_crash(posts, series, mint=MINT, checked_at=ts(17, 40))
        fast = PPF.check_fast_crash_alert(posts, series, mint=MINT, checked_at=ts(17, 40))
        self.assertEqual(crash["n_call_claim_after_crash"], 2)
        self.assertEqual(crash["n_accounts_after_crash"], 2)
        self.assertEqual(fast["n_posts"], 2)
        self.assertEqual(fast["n_accounts"], 2)
        # Mid-bar 14:53 posts must not fire on either check.
        mid_ids = {"1", "2"}
        self.assertFalse(any(r["fires"] and r.get("post_id") in mid_ids for r in crash["posts"]))
        self.assertFalse(any(r["fires"] and r.get("post_id") in mid_ids for r in fast["posts"]))
        # Fast-alert still needs 3 accounts, so it does not fire; post-crash is public at 2.
        self.assertFalse(fast["fires"])
        self.assertTrue(crash["fires"])
        self.assertTrue(crash["public"])

    def test_post_crash_and_fast_alert_both_skip_retweets(self):
        posts = [
            post(1, 12, 12, "12x on my call", author="a", call=True, claims=[12]),
            post(2, 12, 13, "8x on my call", author="b", call=True, claims=[8]),
            dict(post(3, 12, 14, "RT @a: 12x on my call", author="c", call=True, claims=[12]), kind="retweet"),
        ]
        crash = PPF.check_posts_after_crash(posts, series_fast_crash(), mint=MINT, checked_at=ts(12, 20))
        fast = PPF.check_fast_crash_alert(posts, series_fast_crash(), mint=MINT, checked_at=ts(12, 20))
        self.assertEqual(crash["n_accounts_after_crash"], 2)
        self.assertEqual(fast["n_accounts"], 2)
        self.assertEqual(crash["n_call_claim_after_crash"], 2)
        self.assertEqual(fast["n_posts"], 2)




if __name__ == "__main__":
    unittest.main()
