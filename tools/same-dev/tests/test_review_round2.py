"""Kepler #2 review fix L1 (Dec 29 2026): an incomplete funding lookup must be shown."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from samedev import render  # noqa: E402


def rep(funding):
    return {"kind": "token", "mint": "M" * 32, "creator": "C" * 32, "others": [], "funding": funding,
            "sources_ok": True, "token": {"symbol": "TEST", "mcap": 1000, "liquidity": 500, "status": "alive"},
            "icon": "x", "verdict": "v",
            "history_flag": False, "held": 0, "checked": 0, "coins": []}


class FundingNote(unittest.TestCase):
    def test_incomplete_history_note_is_shown(self):
        try:
            text = render.render_report(rep({"funder": None, "checked": False, "complete": False,
                                             "note": "history lookup incomplete", "lamports": 0}))
        except Exception:
            text = render.render_token(rep({"funder": None, "checked": False, "complete": False,
                                            "note": "history lookup incomplete", "lamports": 0}))
        self.assertIn("Funding wallet: not checked (history lookup incomplete)", text)

    def test_no_note_when_funding_not_requested(self):
        fn = getattr(render, "render_report", None) or render.render_token
        try:
            text = fn(rep({"funder": None, "checked": False, "complete": False, "note": "", "lamports": 0}))
        except Exception:
            text = render.render_token(rep({"funder": None, "checked": False, "complete": False, "note": "", "lamports": 0}))
        self.assertNotIn("Funding wallet", text)


if __name__ == "__main__":
    unittest.main()
