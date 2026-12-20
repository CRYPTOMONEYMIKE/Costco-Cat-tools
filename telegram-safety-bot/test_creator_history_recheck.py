"""Offline tests for the 6-hour creator-history re-check. No network, no Telegram, no writes to live logs."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import creator_history_recheck as CHR

PT = ZoneInfo("America/Dawson_Creek")
WOOHAO_MINT = "BLVpn8ofkjnAzpWGaVpspZ5bHTeXDbXFgX4vn3fkpump"
FLAGGED = datetime(2026, 11, 11, 8, 15, tzinfo=PT)
DUE = datetime(2026, 11, 11, 14, 15, tzinfo=PT)
AT_220 = datetime(2026, 11, 11, 14, 20, tzinfo=PT)

WOOHAO = {
    "version": "three-section-v1",
    "chain": "solana",
    "mint": WOOHAO_MINT,
    "symbol": "woohao",
    "section": "red_flags",
    "reasons": [
        "unresolved security report: Creator history of rugged tokens  Creator has a history of rugging tokens."
    ],
    "note": "Private triage/rejected tracking; excluded from Worth a Second Look and Possible Mooner",
    "batch": "r20261111_0815",
    "private_note": "Unresolved RugCheck creator-history danger; +276% 6h then -30% 1h; held private, not published (weak evidence beyond the label).",
    "decided_at": "2026-11-11T08:25:00-07:00",
}

ERDOKEY = {
    "section": "red_flags",
    "mint": "AyaqW5BuezmyfQUw6fSN8aBU7i7yNtabkiFseExipump",
    "symbol": "ERDOKEY",
    "reasons": [
        "unresolved security report: Creator history of rugged tokens  Creator has a history of rugging tokens.",
        "unresolved security report: Low Liquidity $206.29 Low amount of liquidity in the token pool",
    ],
    "review_notes": "About 7 accounts posted near-identical '2x from my call' posts. At the 8:19 AM PT check the price was down ~95% over 6h.",
    "decided_at": "2026-11-11T08:25:00-07:00",
}

MOONER = {
    "section": "possible_mooner",
    "mint": "MintPM3333333333333333333333333333333333333",
    "symbol": "MOON",
    "reasons": [],
    "decided_at": "2026-11-11T08:25:00-07:00",
}


def dex_payload(mint, price=0.01698, fdv=13_000_000, liq=5_480_077.73, vol=None):
    vol = vol or {"h24": 1000, "h6": 800, "h1": 2924.76, "m5": 138.37}
    return {
        "url": "https://api.dexscreener.com/tokens/v1/solana/" + mint,
        "retrieved_at": "2026-11-11T14:20:00-07:00",
        "data": [{
            "chainId": "solana",
            "baseToken": {"address": mint, "symbol": "woohao"},
            "pairAddress": "D5YSMfk2Rzjm2SW4d6ZX9ge6jnNfMhpHB6JpF6NDu7XL",
            "priceUsd": str(price),
            "fdv": fdv,
            "marketCap": fdv,
            "liquidity": {"usd": liq},
            "volume": vol,
        }],
    }


class DetectorTests(unittest.TestCase):
    def test_woohao_is_creator_history_only(self):
        self.assertTrue(CHR.is_creator_history_only(WOOHAO))

    def test_erdo_key_is_not_only_the_label(self):
        self.assertFalse(CHR.is_creator_history_only(ERDOKEY))

    def test_other_sections_never_match(self):
        self.assertFalse(CHR.is_creator_history_only(MOONER))
        self.assertFalse(CHR.is_creator_history_only({"section": "red_flags", "reasons": [], "mint": "x"}))

    def test_review_notes_with_other_basis_excluded(self):
        d = dict(WOOHAO, private_note=None, review_notes="Price down ~97% during 10x-35x on my call posts; RugCheck creator-history danger.")
        self.assertFalse(CHR.is_creator_history_only(d))


class ScheduleAndDueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Path(self.tmp.name) / "creator_history_rechecks.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def test_schedule_is_six_hours_later_in_pacific(self):
        rec = CHR.build_schedule(WOOHAO, flagged_at=FLAGGED, now=FLAGGED)
        self.assertEqual(rec["flagged_at"], "2026-11-11T08:15:00-07:00")
        self.assertEqual(rec["due_at"], "2026-11-11T14:15:00-07:00")
        self.assertTrue(rec["due_at"].endswith("-07:00"))
        self.assertNotIn("Z", rec["due_at"])
        self.assertEqual(rec["timezone_label"], "Vancouver time")
        self.assertFalse(rec["posts_to_telegram"])
        self.assertEqual(rec["event"], "scheduled")

    def test_due_refuses_before_six_hours(self):
        rec = CHR.build_schedule(WOOHAO, flagged_at=FLAGGED, now=FLAGGED)
        CHR.append_event(self.log, rec)
        self.assertEqual(CHR.due(self.log, now=FLAGGED + timedelta(hours=5, minutes=59)), [])
        rows = CHR.due(self.log, now=DUE)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["mint"], WOOHAO_MINT)

    def test_sync_is_idempotent_and_skips_non_only_flags(self):
        cls = Path(self.tmp.name) / "classifications.jsonl"
        with cls.open("w") as f:
            f.write(json.dumps(WOOHAO) + "\n")
            f.write(json.dumps(ERDOKEY) + "\n")
            f.write(json.dumps(MOONER) + "\n")
        added = CHR.sync_from_classifications(cls, self.log, now=FLAGGED)
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0]["mint"], WOOHAO_MINT)
        again = CHR.sync_from_classifications(cls, self.log, now=FLAGGED)
        self.assertEqual(again, [])
        self.assertEqual(sum(1 for _ in self.log.read_text().splitlines() if _), 1)
        # A later official decided_at on the same Pacific day must not add a second schedule.
        later = dict(WOOHAO, decided_at="2026-11-11T08:25:00-07:00")
        with cls.open("w") as f:
            f.write(json.dumps(later) + "\n")
        third = CHR.sync_from_classifications(cls, self.log, now=FLAGGED)
        self.assertEqual(third, [])
        self.assertEqual(sum(1 for _ in self.log.read_text().splitlines() if _), 1)

    def test_observation_is_append_only_and_idempotent(self):
        sched = CHR.build_schedule(WOOHAO, flagged_at=FLAGGED, now=FLAGGED)
        CHR.append_event(self.log, sched)
        market = CHR.market_from_dex(WOOHAO_MINT, dex_payload(WOOHAO_MINT))
        rec, written = CHR.record_observation(
            self.log, sched, market, observed_at=AT_220, now=AT_220, unverified=True,
        )
        self.assertTrue(written)
        self.assertEqual(rec["price_usd"], 0.01698)
        self.assertEqual(rec["market_cap_usd"], 13_000_000)
        self.assertEqual(rec["fdv_usd"], 13_000_000)
        self.assertEqual(rec["liquidity_usd"], 5_480_077.73)
        self.assertEqual(rec["volume"]["h1"], 2924.76)
        self.assertEqual(rec["observed_at"], "2026-11-11T14:20:00-07:00")
        self.assertTrue(rec["unverified"])
        self.assertFalse(rec["posts_to_telegram"])
        self.assertEqual(rec["observation_latency_seconds"], 5 * 60)
        again, written2 = CHR.record_observation(self.log, sched, market, observed_at=AT_220, now=AT_220)
        self.assertFalse(written2)
        self.assertIsNone(again)
        lines = [l for l in self.log.read_text().splitlines() if l]
        self.assertEqual(len(lines), 2)  # schedule + one observation
        # original schedule line still present
        self.assertEqual(json.loads(lines[0])["event"], "scheduled")

    def test_run_due_uses_fetch_and_does_not_post(self):
        sched = CHR.build_schedule(WOOHAO, flagged_at=FLAGGED, now=FLAGGED)
        CHR.append_event(self.log, sched)
        calls = []
        def fetch(url, params=None):
            calls.append(url)
            self.assertTrue(url.startswith("https://api.dexscreener.com/"))
            return dex_payload(WOOHAO_MINT)
        rows = CHR.run_due(self.log, now=AT_220, fetch=fetch)
        self.assertEqual(len(rows), 1)
        rec, written = rows[0]
        self.assertTrue(written)
        self.assertEqual(rec["market_cap_usd"], 13_000_000)
        self.assertEqual(len(calls), 1)
        # second run is a no-op (already observed)
        rows2 = CHR.run_due(self.log, now=AT_220, fetch=lambda *a, **k: self.fail("duplicate fetch"))
        self.assertEqual(rows2, [])

    def test_append_never_deletes_or_rewrites(self):
        sched = CHR.build_schedule(WOOHAO, flagged_at=FLAGGED, now=FLAGGED)
        CHR.append_event(self.log, sched)
        first = self.log.read_text()
        CHR.append_event(self.log, {**sched, "event": "scheduled", "note": "duplicate schedule attempt preserved"})
        self.assertTrue(self.log.read_text().startswith(first))
        self.assertEqual(self.log.read_text().count("\n"), 2)

    def test_no_telegram_or_wallet_imports_in_module(self):
        src = Path(CHR.__file__).read_text()
        self.assertNotIn("import bot", src)
        self.assertNotIn("sendMessage", src)
        self.assertNotIn("requests.post", src)
        self.assertNotIn("private_key", src.lower())
        self.assertNotIn(".env", src)


if __name__ == "__main__":
    unittest.main()
