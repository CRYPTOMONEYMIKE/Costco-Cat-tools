"""Offline tests for cross-mint promo-text families. No network, no Telegram, no file writes to the live store."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import template_text_check as TTC

PT = ZoneInfo("America/Dawson_Creek")
RUN = Path("/workspace/telegram/research_drafts/2026-11-21/142100-0700")
NOW = datetime(2026, 11, 21, 15, 29, tzinfo=PT)

CLAWDIA = "EhYZ1zUAYNX9cWDRPxUPCExQAjged26Mb7Kvywu5pump"
PI = "C8ELvJqaSpfcEAUU1kExrJbD28y8PjwTVooj8gnVpump"
GTAVI = "JD7ZPyfru7QbthacQF3Db3Xiw4pNbqV3duZVXXWypump"
SYMBOLS = {CLAWDIA: "CLAWDIA", PI: "PI", GTAVI: "GTAVI"}


def load_run_posts():
    return TTC.load_posts_from_run(RUN)


class Normalize(unittest.TestCase):
    def test_strips_tickers_cas_urls_numbers_emojis_handles(self):
        raw = (
            "Smooth 11x profit from my call $PI\n"
            "Tg eating massively 🔥\n"
            "Dm for entry\n"
            f"{PI} https://t.co/bB4H9iXSkc @Delta1000X"
        )
        norm = TTC.normalize_text(raw)
        self.assertIn("tg eating massively", norm)
        self.assertIn("dm for entry", norm)
        self.assertNotIn("pi", norm.split())
        self.assertNotIn(PI.lower(), norm)
        self.assertNotIn("http", norm)
        self.assertNotIn("t.co", norm)
        self.assertNotRegex(norm, r"\d")
        self.assertNotIn("@", norm)
        self.assertNotIn("🔥", norm)


class RealRunFamilies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.posts = load_run_posts()
        cls.analysis = TTC.analyze(
            cls.posts, now=NOW, mint_symbols=SYMBOLS, checked_at=NOW,
        )

    def test_loaded_real_posts(self):
        self.assertGreater(len(self.posts), 100)

    def test_tg_eating_links_clawdia_pi_gtavi(self):
        families = [f for f in self.analysis["families"] if f["kind"] == "template_phrase"]
        # Combined family and/or the individual phrases should cover all three
        covered = set()
        hit = None
        for f in families:
            tmpl = (f.get("template") or "").lower()
            if "tg eating massively" in tmpl or "dm for entry" in tmpl:
                mints = set(f["mints"])
                if {CLAWDIA, PI, GTAVI} <= mints:
                    hit = f
                    break
                covered |= mints
        if hit is None:
            self.assertTrue(
                {CLAWDIA, PI, GTAVI} <= covered,
                f"CLAWDIA/PI/GTAVI not linked. families={[(f['template'], f['n_mints'], f['symbols']) for f in families]}",
            )
        else:
            self.assertGreaterEqual(hit["n_mints"], 3)
        # One-liner for each of the three names at least 2 other tokens
        for mint in (CLAWDIA, PI, GTAVI):
            line = self.analysis["one_liners"].get(mint) or TTC.one_liner_for_mint(mint, self.analysis["families"])
            self.assertIsNotNone(line, mint)
            self.assertRegex(line, r"Same promo text posted on ([2-9]|[1-9]\d+) other tokens in the last 24h\.")
            self.assertNotRegex(line, r"(?i)\b(scam|rug|fraud|liar)\b")

    def test_devils_pump_and_botched_caller_multi_mint(self):
        multi = [f for f in self.analysis["families"] if f["kind"] == "multi_mint_account"]
        accounts = {a.lower() for f in multi for a in f["accounts"]}
        self.assertIn("devils_pump", accounts, [f["accounts"] for f in multi])
        self.assertIn("botched_caller", accounts, [f["accounts"] for f in multi])
        for name in ("devils_pump", "Botched_caller"):
            fams = [f for f in multi if name.lower() in {a.lower() for a in f["accounts"]}]
            self.assertTrue(fams, name)
            self.assertGreaterEqual(fams[0]["n_mints"], 3, fams[0])

    def test_supporting_evidence_only(self):
        self.assertFalse(self.analysis["standalone"])
        self.assertFalse(self.analysis["public"])
        self.assertTrue(self.analysis["early_lead"])
        self.assertIn("Supporting evidence only", self.analysis["note"])
        self.assertNotRegex(self.analysis["note"], r"(?i)\b(scam|rug|fraud|liar)\b")

    def test_retweets_excluded(self):
        # No family post should be a retweet
        posts_by_id = {p.get("id"): p for p in self.posts}
        for f in self.analysis["families"]:
            for rec in f["posts"]:
                raw = posts_by_id.get(rec.get("id")) or {}
                self.assertNotEqual((raw.get("kind") or "").lower(), "retweet", rec)


class SyntheticRules(unittest.TestCase):
    def test_same_text_same_mint_is_not_a_cross_mint_family(self):
        t = NOW - timedelta(hours=1)
        mint = "MintAAAAAAAAAAAAAAA111111111111111111111111"
        posts = [
            {"id": "1", "username": "a", "author_id": "a", "kind": "original",
             "text": "TG eating massively. Dm for entry. come through.",
             "mints": [mint], "created_at_utc": t.isoformat()},
            {"id": "2", "username": "b", "author_id": "b", "kind": "original",
             "text": "TG eating massively. Dm for entry. come through.",
             "mints": [mint], "created_at_utc": t.isoformat()},
        ]
        r = TTC.analyze(posts, now=NOW, checked_at=NOW)
        text_fams = [f for f in r["families"] if f["kind"] != "multi_mint_account"]
        self.assertEqual(text_fams, [])
        self.assertIsNone(TTC.one_liner_for_mint(mint, r["families"]))

    def test_near_identical_across_two_mints(self):
        t = NOW - timedelta(hours=1)
        m1 = "MintBBBBBBBBBBBBBBBB111111111111111111111111"
        m2 = "MintCCCCCCCCCCCCCCCC111111111111111111111111"
        posts = [
            {"id": "1", "username": "a", "author_id": "a", "kind": "original",
             "text": "Smooth 10x up on my call $FOO. Early group print. Check bio.",
             "mints": [m1], "created_at_utc": t.isoformat()},
            {"id": "2", "username": "b", "author_id": "b", "kind": "original",
             "text": "Smooth 12x up on my call $BAR. Early group print. Check bio.",
             "mints": [m2], "created_at_utc": t.isoformat()},
        ]
        r = TTC.analyze(posts, now=NOW, checked_at=NOW, include_multi_mint_accounts=False)
        self.assertTrue(r["fires"])
        mints = set()
        for f in r["families"]:
            mints.update(f["mints"])
        self.assertEqual(mints, {m1, m2})
        self.assertEqual(r["one_liners"][m1], "Same promo text posted on 1 other token in the last 24h.")

    def test_two_mints_in_three_hours_is_not_a_multi_mint_account(self):
        m1, m2, m3 = "M1xxAAAAAAAAAAAA111111111111111111111111", "M2xxBBBBBBBBBBBB111111111111111111111111", "M3xxCCCCCCCCCCCC111111111111111111111111"
        posts = [
            {"id": "1", "username": "solo", "author_id": "solo", "kind": "original",
             "text": "my call on token one today everyone",
             "mints": [m1], "created_at_utc": (NOW - timedelta(hours=3)).isoformat()},
            {"id": "2", "username": "solo", "author_id": "solo", "kind": "original",
             "text": "my call on token two today everyone",
             "mints": [m2], "created_at_utc": (NOW - timedelta(hours=2, minutes=30)).isoformat()},
            {"id": "3", "username": "solo", "author_id": "solo", "kind": "original",
             "text": "my call on token three today everyone",
             "mints": [m3], "created_at_utc": (NOW - timedelta(minutes=10)).isoformat()},
        ]
        r = TTC.analyze(posts, now=NOW, checked_at=NOW)
        multi = [f for f in r["families"] if f["kind"] == "multi_mint_account"]
        self.assertEqual(multi, [])

    def test_record_is_append_only(self):
        tmp = tempfile.TemporaryDirectory()
        path = Path(tmp.name) / "template_text_families.json"
        fam1 = [{
            "kind": "template_phrase",
            "template": "tg eating massively",
            "mints": [CLAWDIA, PI],
            "accounts": ["a"],
            "posts": [{"id": "1", "url": "https://x.com/a/status/1"}],
        }]
        first = TTC.record_families(fam1, path=path, now=NOW)
        self.assertEqual(first["added"], 1)
        self.assertTrue(path.is_file())
        # Second write of the same family is skipped; a new family is appended
        fam2 = fam1 + [{
            "kind": "template_phrase",
            "template": "dm for entry",
            "mints": [CLAWDIA, GTAVI],
            "accounts": ["b"],
            "posts": [{"id": "2", "url": "https://x.com/b/status/2"}],
        }]
        second = TTC.record_families(fam2, path=path, now=NOW + timedelta(minutes=1))
        self.assertEqual(second["added"], 1)
        self.assertEqual(second["total"], 2)
        doc = json.loads(path.read_text())
        self.assertEqual(len(doc["families"]), 2)
        self.assertEqual(doc["families"][0]["template"], "tg eating massively")
        self.assertEqual(doc["families"][1]["template"], "dm for entry")
        # A backup was written before the second edit
        baks = list(Path(tmp.name).glob("template_text_families.json.bak-*"))
        self.assertTrue(baks)
        tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
