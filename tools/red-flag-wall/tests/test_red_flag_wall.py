"""Unit tests for the Red Flag Wall Python port (mirrors the web app vitest suites plus Telegram helpers)."""
import io
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from PIL import Image  # noqa: E402

from rfw import receipt_card as RC, render as R, sanitize as S, search as SE, share as SH  # noqa: E402
from rfw import secret_guard as SG  # noqa: E402
from rfw.data import CASE_STUDIES, CATEGORIES, SEVERITIES  # noqa: E402

FORBIDDEN = ["$ccat", "costco cat", "costcocat", "doxx"]


def flatten(study):
    return "\n".join([study["id"], study["title"], study["pattern"], study["category"], study["severity"], study["chain"],
                      study["fictionalTicker"], study["summary"], study["lesson"], *study["redFlags"],
                      *study["spotChecks"], *[v for s in study["timeline"] for v in (s["title"], s["detail"])]])


class Cases(unittest.TestCase):
    def test_count(self):
        self.assertTrue(8 <= len(CASE_STUDIES) <= 10)

    def test_archetypes(self):
        blob = " | ".join("%s %s" % (s["pattern"], s["title"]) for s in CASE_STUDIES).lower()
        for a in ("copy-paste dev rings", "serial ruggers", "fake liquidity lock", "bundled launch", "copycat tickers",
                  "wallet drainer", "freeze-authority", "fake airdrop"):
            self.assertIn(a, blob)

    def test_structure(self):
        for s in CASE_STUDIES:
            self.assertTrue(4 <= len(s["timeline"]) <= 5)
            self.assertTrue(3 <= len(s["spotChecks"]) <= 4)
            self.assertGreaterEqual(len(s["redFlags"]), 3)
            self.assertIn(s["category"], CATEGORIES)
            self.assertIn(s["severity"], SEVERITIES)

    def test_never_ccat(self):
        for s in CASE_STUDIES:
            text = flatten(s).lower()
            for f in FORBIDDEN:
                self.assertNotIn(f, text)

    def test_unique_ids(self):
        ids = [s["id"] for s in CASE_STUDIES]
        self.assertEqual(len(set(ids)), len(ids))


class Sanitize(unittest.TestCase):
    def test_non_strings(self):
        for v in (None, 12, {"a": 1}):
            self.assertEqual(S.sanitize_search_query(v), "")

    def test_markup(self):
        self.assertEqual(S.sanitize_search_query("<script>alert(1)</script>"), "scriptalert(1)/script")
        self.assertEqual(S.sanitize_search_query("freeze\u0000authority"), "freezeauthority")
        self.assertEqual(S.sanitize_search_query('  fake   "lock"  '), "fake lock")

    def test_schemes(self):
        self.assertEqual(S.sanitize_search_query("javascript:alert(1)"), "alert(1)")
        self.assertEqual(S.sanitize_search_query("data:text/html,hi"), "text/html,hi")

    def test_cap(self):
        self.assertEqual(len(S.sanitize_search_query("a" * 120)), 80)

    def test_trailing_space(self):
        self.assertEqual(S.sanitize_search_input("freeze "), "freeze ")
        self.assertEqual(S.sanitize_search_query("freeze "), "freeze")

    def test_display(self):
        self.assertEqual(S.sanitize_display_text("<b>Critical</b>\u0007"), "bCritical/b")
        self.assertEqual(S.sanitize_display_text({"title": "x"}), "")

    def test_id(self):
        self.assertEqual(S.sanitize_id("Fake-LP<script>"), "fake-lpscript")
        self.assertEqual(S.sanitize_id("../etc/passwd"), "etcpasswd")

    def test_urls(self):
        self.assertTrue(S.is_safe_http_url("https://costcocat.com"))
        self.assertFalse(S.is_safe_http_url("javascript:alert(1)"))
        self.assertFalse(S.is_safe_http_url("data:text/html,hi"))


class Search(unittest.TestCase):
    freeze = next(s for s in CASE_STUDIES if s["id"] == "freeze-authority-honeypots")

    def test_matches(self):
        for q in ("Freeze-Authority", "honeypot", "freeze authority", "Solana"):
            self.assertTrue(SE.matches_query(self.freeze, q))
        self.assertFalse(SE.matches_query(self.freeze, "freeze ethereum"))
        self.assertTrue(SE.matches_query(self.freeze, "   "))
        self.assertTrue(SE.matches_query(self.freeze, "<<<>>>"))

    def test_filters(self):
        self.assertEqual(len(SE.filter_cases(CASE_STUDIES, "", "All", "All")), len(CASE_STUDIES))
        h = SE.filter_cases(CASE_STUDIES, "", "Honeypots", "All")
        self.assertTrue(h and all(s["category"] == "Honeypots" for s in h))
        m = SE.filter_cases(CASE_STUDIES, "", "All", "Medium")
        self.assertTrue(m and all(s["severity"] == "Medium" for s in m))
        c = SE.filter_cases(CASE_STUDIES, "solana", "Honeypots", "Critical")
        self.assertTrue(c and all(s["category"] == "Honeypots" and s["severity"] == "Critical" and s["chain"] == "Solana"
                                  for s in c))
        self.assertEqual(SE.filter_cases(CASE_STUDIES, "zzzz-not-a-pattern", "All", "All"), [])
        self.assertEqual([s["id"] for s in SE.filter_cases(CASE_STUDIES, "<freeze>", "All", "All")],
                         [s["id"] for s in SE.filter_cases(CASE_STUDIES, "freeze", "All", "All")])

    def test_find(self):
        self.assertEqual(SE.find_case_by_id(CASE_STUDIES, "serial-ruggers")["title"], "Serial Ruggers on Repeat")
        self.assertIsNone(SE.find_case_by_id(CASE_STUDIES, "missing-case"))


class Share(unittest.TestCase):
    def test_summary(self):
        s = CASE_STUDIES[0]
        t = SH.format_share_summary(s)
        for part in ("EDUCATIONAL CASE STUDY", s["title"], "Top red flags:", "How to spot it in 15 seconds:",
                     SH.NFA_LINE, "costcocat.com"):
            self.assertIn(part, t)
        self.assertNotRegex(t, "[<>]")
        block = t.split("How to spot it in 15 seconds:")[0]
        self.assertIn("1. ", block)
        self.assertIn("3. ", block)
        self.assertNotIn("4. ", block)

    def test_model(self):
        s = CASE_STUDIES[1]
        m = SH.build_receipt_card_model(s)
        self.assertEqual((m["width"], m["height"]), (1200, 675))
        self.assertEqual(m["badge"], "EDUCATIONAL CASE STUDY")
        self.assertEqual(m["title"], s["title"])
        self.assertEqual(len(m["flags"]), 3)
        self.assertEqual(m["nfa"], "NFA \u00b7 Research aid only")
        self.assertEqual(m["site"], "costcocat.com")
        self.assertIn("Costco Cat", m["brand"])


class Card(unittest.TestCase):
    def test_png(self):
        for s in CASE_STUDIES:
            png = RC.render_receipt_card(s)
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(Image.open(io.BytesIO(png)).size, (1200, 675))

    def test_wrap_two_lines(self):
        lines = RC.wrap_text(lambda t: len(t) * 10, "one two three four five six", 90)
        self.assertLessEqual(len(lines), 2)


class TelegramHelpers(unittest.TestCase):
    def test_label_safe(self):
        for s in CASE_STUDIES:
            for t in (R.case_text(s), R.checklist_text(s), R.share_text(s)):
                self.assertNotIn("costcocat.com", t)
                self.assertLess(len(t), 4096)
        self.assertIn("costcocat.\u2060com", R.share_text(CASE_STUDIES[0]))

    def test_list_pages(self):
        t1 = R.list_text({"page": 0})
        t2 = R.list_text({"page": 1})
        self.assertIn("page 1/2", t1)
        self.assertIn("10. ", t2)
        self.assertNotIn("10. ", t1)

    def test_secret_guard(self):
        phrase = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        self.assertTrue(SG.is_secret(phrase))
        self.assertTrue(SG.is_secret(" ".join(["abandon"] * 23 + ["art"])))
        self.assertFalse(SG.is_secret("freeze authority"))
        self.assertFalse(SG.is_secret("serial-ruggers"))


if __name__ == "__main__":
    unittest.main()
