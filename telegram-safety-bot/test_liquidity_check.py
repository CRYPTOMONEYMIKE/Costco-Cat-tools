"""Offline tests for the liquidity sanity check (liquidity_check.py) and its wiring into research.py,
research_publish.py and redflags.py. Fixtures: saved h1t / shiken / Steve data from the Nov 10 2026 8:19 AM PT run.
No network, no Telegram, no file writes."""
import copy
import json
import unittest
from pathlib import Path
from unittest import mock

import liquidity_check as LC
import research
import research_publish as RP

FX = Path(__file__).resolve().parent / "test_fixtures" / "liquidity"
H1T = "8QCqrCmjCTmFarmq8SxCryuxzMBLVEWasbFaZQgXpump"
SHIKEN = "BEd8GoJccoDA9gpfYdxqGupVFZwKrMWWMHnJYqnrpump"
STEVE = "5JHHcudrqibzuc4S9tGgthmfLNoRof4E3KWWGQsrpump"
SOLQ = "So11111111111111111111111111111111111111112"


def load(name):
    with open(FX / name) as fh:
        return json.load(fh)


def record(key, mint):
    dx, rc = load(key + "_dx_pairs.json"), load(key + "_rc_report.json")
    p = dx[0]
    return {"chain": "solana", "mint": mint, "role": "candidate",
            "market": {"fdv_usd": 5_000_000, "liquidity_usd": p["liquidity"]["usd"], "pair_age_hours": 12,
                       "pool": p["pairAddress"], "txns": {"h1": {"buys": 80, "sells": 60}}, "raw_pair": p},
            "sources": {"security": {"data": rc}}}


class AssessFixtureTests(unittest.TestCase):
    def test_h1t_mismatch_uses_rugcheck_number(self):
        r = LC.assess_pairs(load("h1t_dx_pairs.json"), load("h1t_rc_report.json"), H1T)
        self.assertEqual(r["status"], "liquidity_display_mismatch")
        self.assertAlmostEqual(r["effective_liquidity_usd"], r["rugcheck_liquidity_usd"])
        self.assertLess(r["effective_liquidity_usd"], 6000)
        self.assertGreater(r["dexscreener_liquidity_usd"], 1e9)
        self.assertEqual(r["quote_symbol"], "SPCX")
        self.assertFalse(r["quote_is_standard"])
        self.assertTrue(r["quote_authorities"]["freezeAuthority"])
        joined = " ".join(r["reasons"])
        self.assertIn("differ by", joined)
        self.assertIn("while RugCheck below", joined)
        self.assertIn("live", joined)
        self.assertIn("lower RugCheck figure", r["note"])

    def test_shiken_mismatch_standard_quote(self):
        r = LC.assess_pairs(load("shiken_dx_pairs.json"), load("shiken_rc_report.json"), SHIKEN)
        self.assertEqual(r["status"], "liquidity_display_mismatch")
        self.assertTrue(r["quote_is_standard"])
        self.assertLess(r["effective_liquidity_usd"], 4000)
        self.assertGreater(r["dexscreener_liquidity_usd"], 8e6)
        self.assertFalse(any("quote token" in x for x in r["reasons"]))

    def test_steve_ok_uses_lower_of_two(self):
        r = LC.assess_pairs(load("steve_dx_pairs.json"), load("steve_rc_report.json"), STEVE)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["effective_liquidity_usd"], min(r["dexscreener_liquidity_usd"], r["rugcheck_liquidity_usd"]))
        self.assertIsNone(r["note"])


class AssessRuleTests(unittest.TestCase):
    def rc(self, liq, markets=None):
        d = {"totalMarketLiquidity": liq}
        if markets is not None:
            d["markets"] = markets
        return d

    def test_failsafe_no_report(self):
        for rc in (None, {}, {"totalMarketLiquidity": None}, {"totalMarketLiquidity": "n/a"}, {"totalMarketLiquidity": -5}, "x"):
            r = LC.assess(100000, rc)
            self.assertEqual(r["status"], "liquidity_unverified", rc)
            self.assertIsNone(r["effective_liquidity_usd"])
            self.assertIn("not counted", r["note"])

    def test_ratio_boundary_both_directions(self):
        self.assertEqual(LC.assess(50000, self.rc(10000))["status"], "ok")            # exactly 5x
        self.assertEqual(LC.assess(50001, self.rc(10000))["status"], "liquidity_display_mismatch")
        self.assertEqual(LC.assess(10000, self.rc(50001))["status"], "liquidity_display_mismatch")
        self.assertEqual(LC.assess(10000, self.rc(50001))["effective_liquidity_usd"], 10000)  # lower one wins

    def test_mismatch_note_names_the_lower_source(self):
        """Wording only: the note must name whichever source actually provided the lower figure."""
        rc_lower = LC.assess(50001, self.rc(10000))
        self.assertEqual(rc_lower["status"], "liquidity_display_mismatch")
        self.assertEqual(rc_lower["effective_liquidity_usd"], 10000)
        self.assertIn("lower RugCheck figure", rc_lower["note"])
        self.assertNotIn("lower DexScreener figure", rc_lower["note"])

        dx_lower = LC.assess(10000, self.rc(50001))
        self.assertEqual(dx_lower["status"], "liquidity_display_mismatch")
        self.assertEqual(dx_lower["effective_liquidity_usd"], 10000)
        self.assertIn("lower DexScreener figure", dx_lower["note"])
        self.assertNotIn("lower RugCheck figure", dx_lower["note"])

    def test_dex_over_1m_rc_under_50k(self):
        r = LC.assess(1_200_000, self.rc(49_000))
        self.assertEqual(r["status"], "liquidity_display_mismatch")
        r = LC.assess(1_200_000, self.rc(400_000))
        self.assertEqual(r["status"], "ok")

    def test_one_source_zero(self):
        self.assertEqual(LC.assess(5000, self.rc(0))["status"], "liquidity_display_mismatch")
        self.assertEqual(LC.assess(0, self.rc(0))["status"], "ok")

    def mk(self, mint_a=None, freeze_a=None):
        return [{"pubkey": "POOL", "mintA": "BASE", "mintB": "QQQ",
                 "mintBAccount": {"mintAuthority": mint_a, "freezeAuthority": freeze_a}}]

    def test_nonstandard_quote_authorities(self):
        live_f = LC.assess(20000, self.rc(20000, self.mk(freeze_a="X")), "QQQ", "POOL", "Q")
        self.assertEqual(live_f["status"], "liquidity_display_mismatch")
        live_m = LC.assess(20000, self.rc(20000, self.mk(mint_a="X")), "QQQ", "POOL", "Q")
        self.assertEqual(live_m["status"], "liquidity_display_mismatch")
        clean = LC.assess(20000, self.rc(20000, self.mk()), "QQQ", "POOL", "Q")
        self.assertEqual(clean["status"], "ok")
        unknown = LC.assess(20000, self.rc(20000, []), "QQQ", "POOL", "Q")
        self.assertEqual(unknown["status"], "liquidity_unverified")
        self.assertIsNone(unknown["effective_liquidity_usd"])

    def test_standard_quotes_skip_authority_rule(self):
        for q in LC.STANDARD_QUOTES:
            r = LC.assess(20000, self.rc(20000, []), q)
            self.assertEqual(r["status"], "ok", q)
        self.assertIn(SOLQ, LC.STANDARD_QUOTES)

    def test_garbage_inputs_never_raise(self):
        for dx in (None, "x", float("nan"), -1, True):
            LC.assess(dx, self.rc(1000))
        LC.assess_pairs(None, None)
        LC.assess_pairs([None, 3, {}], {"markets": "bad"})


class WatchlistWiringTests(unittest.TestCase):
    def test_h1t_and_shiken_blocked_and_rc_number_scored(self):
        for key, mint in (("h1t", H1T), ("shiken", SHIKEN)):
            rec = record(key, mint)
            a = research.watchlist_score(rec)
            self.assertFalse(a["eligible"], key)
            self.assertTrue(any(b.startswith("liquidity_display_mismatch") for b in a["hard_blocks"]), key)
            self.assertEqual(a["components"]["pool_liquidity"], 0, key)        # RC $3-5k, never the displayed $M/$B
            self.assertEqual(a["liquidity_check"]["status"], "liquidity_display_mismatch")
            self.assertEqual(research.ranked_watchlist([rec])["ranked"], [])
            d = research.classify(a)
            self.assertEqual(d["section"], "red_flags")
            self.assertEqual(d["liquidity_check"]["status"], "liquidity_display_mismatch")

    def test_steve_fixture_not_marked(self):
        a = research.watchlist_score(record("steve", STEVE))
        self.assertEqual(a["liquidity_check"]["status"], "ok")
        self.assertFalse(any("liquidity" in b for b in a["hard_blocks"]))

    def test_lower_rc_number_used_for_points(self):
        rec = record("steve", STEVE)
        rec["market"]["liquidity_usd"] = 60000
        rec["sources"]["security"]["data"]["totalMarketLiquidity"] = 20000
        self.assertEqual(research.watchlist_score(rec)["components"]["pool_liquidity"], 15)   # 20k tier, not 60k tier
        rec["market"]["liquidity_usd"] = 20000
        rec["sources"]["security"]["data"]["totalMarketLiquidity"] = 60000
        self.assertEqual(research.watchlist_score(rec)["components"]["pool_liquidity"], 15)

    def test_unverified_gets_no_liquidity_credit(self):
        rec = record("steve", STEVE)
        rec["market"]["liquidity_usd"] = 900000
        rec["sources"]["security"]["data"].pop("totalMarketLiquidity")
        a = research.watchlist_score(rec)
        self.assertEqual(a["components"]["pool_liquidity"], 0)
        self.assertEqual(a["liquidity_check"]["status"], "liquidity_unverified")
        self.assertTrue(any("liquidity_unverified" in u for u in a["unchecked"]))
        self.assertTrue(any("liquidity_unverified" in f for f in a["flags"]))
        rec["sources"] = {}                                   # whole security source missing
        a = research.watchlist_score(rec)
        self.assertEqual(a["components"]["pool_liquidity"], 0)
        self.assertEqual(a["liquidity_check"]["status"], "liquidity_unverified")

    def test_unverified_not_hard_block(self):
        rec = record("steve", STEVE)
        rec["sources"]["security"]["data"].pop("totalMarketLiquidity")
        a = research.watchlist_score(rec)
        self.assertFalse(any("liquidity" in b for b in a["hard_blocks"]))


class DraftNoteTests(unittest.TestCase):
    def test_note_in_group_text_and_no_banned_words(self):
        a = research.watchlist_score(record("h1t", H1T))
        d = research.classify(a)
        d["review_notes"] = ""            # force the reasons-based path as well as the note
        text = RP.format_red_flags_post([d])
        # Nov 22 2026: public posts say "Liquidity unverified." and do not quote a number.
        self.assertIn("Liquidity unverified.", text)
        self.assertNotIn("Liquidity display mismatch", text)
        self.assertNotIn("lower RugCheck figure", text)
        d2 = dict(d, review_notes="Posted analyst note.")
        self.assertIn("Liquidity unverified.", RP.format_entry(d2))
        self.assertNotIn("Liquidity display mismatch", RP.format_entry(d2))

    def test_publish_note_does_not_quote_a_number_when_sources_disagree(self):
        lc = LC.assess(10000, {"totalMarketLiquidity": 50001})
        d = {"symbol": "T", "mint": STEVE, "section": "red_flags", "review_notes": "x",
             "liquidity_check": lc}
        text = RP.format_entry(d)
        self.assertIn("Liquidity unverified.", text)
        self.assertNotIn("Liquidity display mismatch", text)
        self.assertNotIn("lower DexScreener figure", text)
        self.assertNotIn("$10.0k", text)
        self.assertNotIn("$50.0k", text)
        # Private check result still keeps the figures for review.
        self.assertIn("Liquidity display mismatch", lc["note"])
        self.assertIn("lower DexScreener figure", lc["note"])
        self.assertEqual(lc["effective_liquidity_usd"], 10000)

    def test_private_mismatch_note_is_stripped_from_review_notes(self):
        lc = LC.assess(10000, {"totalMarketLiquidity": 50001})
        d = {"symbol": "T", "mint": STEVE, "section": "red_flags",
             "review_notes": lc["note"], "liquidity_check": lc}
        text = RP.format_entry(d)
        self.assertIn("Liquidity unverified.", text)
        self.assertNotIn("Liquidity display mismatch", text)
        self.assertNotIn("lower DexScreener figure", text)

    def test_no_note_when_ok(self):
        d = {"symbol": "T", "mint": STEVE, "section": "red_flags", "review_notes": "x"}
        self.assertNotIn("Liquidity", RP.format_entry(d))

    def test_unverified_note(self):
        d = {"symbol": "T", "mint": STEVE, "section": "red_flags", "review_notes": "x",
             "liquidity_check": {"status": "liquidity_unverified", "note": None}}
        self.assertIn("Liquidity unverified.", RP.format_entry(d))
        self.assertNotIn("could not be verified", RP.format_entry(d))


class RedflagsScannerTests(unittest.TestCase):
    """redflags.py analyse() with saved data; network and sleeps mocked."""
    @classmethod
    def setUpClass(cls):
        import redflags
        cls.RF = redflags

    def market(self, key, mint):
        with mock.patch.object(self.RF, "get", return_value=load(key + "_dx_pairs.json")), \
             mock.patch.object(self.RF.time, "sleep"):
            return self.RF.dex_market([mint])[mint]

    def test_h1t_mismatch_flag_and_checked_liquidity(self):
        mk = self.market("h1t", H1T)
        self.assertEqual(mk["quote_symbol"], "SPCX")
        t = self.RF.analyse(H1T, mk, load("h1t_rc_report.json"))
        self.assertEqual(t["liquidity_check"]["status"], "liquidity_display_mismatch")
        self.assertIn("liquidity_display_mismatch", {f["key"] for f in t["flags"]})
        self.assertLess(t["metrics"]["liquidity_usd"]["value"], 6000)
        self.assertGreater(t["metrics"]["liquidity_usd_dexscreener"]["value"], 1e9)
        self.assertFalse(self.RF.passed_ok(t))
        self.assertIn("RugCheck", t["flags"][0]["text"] if t["flags"][0]["key"] == "liquidity_display_mismatch" else
                      [f for f in t["flags"] if f["key"] == "liquidity_display_mismatch"][0]["text"])

    def test_shiken_mismatch(self):
        t = self.RF.analyse(SHIKEN, self.market("shiken", SHIKEN), load("shiken_rc_report.json"))
        self.assertEqual(t["liquidity_check"]["status"], "liquidity_display_mismatch")
        self.assertLess(t["metrics"]["liquidity_usd"]["value"], 4000)

    def test_rugcheck_unavailable_is_unverified_never_passing(self):
        mk = self.market("steve", STEVE)
        t = self.RF.analyse(STEVE, mk, None)
        self.assertEqual(t["liquidity_check"]["status"], "liquidity_unverified")
        self.assertTrue(t["liquidity_unverified"])
        self.assertIsNone(t["metrics"]["liquidity_usd"]["value"])
        self.assertNotIn("liq_to_mcap_pct", t["metrics"])
        self.assertFalse(self.RF.passed_ok(t))

    def test_rugcheck_missing_liquidity_field_is_unverified(self):
        rc = load("steve_rc_report.json"); rc.pop("totalMarketLiquidity")
        t = self.RF.analyse(STEVE, self.market("steve", STEVE), rc)
        self.assertEqual(t["liquidity_check"]["status"], "liquidity_unverified")
        self.assertFalse(self.RF.passed_ok(t))

    def test_ok_token_keeps_normal_flow(self):
        t = self.RF.analyse(STEVE, self.market("steve", STEVE), load("steve_rc_report.json"))
        self.assertEqual(t["liquidity_check"]["status"], "ok")
        self.assertNotIn("liquidity_display_mismatch", {f["key"] for f in t["flags"]})
        self.assertEqual(t["metrics"]["liquidity_usd"]["value"],
                         round(min(t["metrics"]["liquidity_usd_dexscreener"]["value"], t["metrics"]["liquidity_usd_rugcheck"]["value"])))


class ClusterSanityTests(unittest.TestCase):
    def test_steve_network_unreconciled(self):
        rc = load("steve_rc_report.json")
        supply = rc["token"]["supply"]
        known = {a for a, v in (rc.get("knownAccounts") or {}).items() if (v or {}).get("type") in ("AMM", "LOCKER")}
        pcts = [h["pct"] for h in rc["topHolders"] if h["owner"] not in known and h["address"] not in known]
        net = max(rc["insiderNetworks"], key=lambda n: n["currentHolding"])
        self.assertGreater(100 * net["currentHolding"] / supply, 30)
        self.assertFalse(LC.cluster_claim_is_reconciled(net, pcts, supply))

    def test_plausible_network_passes(self):
        net = {"size": 4, "currentHolding": 10, "activeAccounts": 4}
        self.assertTrue(LC.cluster_claim_is_reconciled(net, [5, 4, 3, 3, 2], 100))


if __name__ == "__main__":
    unittest.main()
