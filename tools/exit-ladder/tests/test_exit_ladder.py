"""Unit tests for the Exit Ladder Python port (offline)."""
import json
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from el import math as M  # noqa: E402
from el import parse as P  # noqa: E402
from el.check import run  # noqa: E402
from el.scenarios import LADDER_PRESETS, SCENARIOS, default_inputs, rung, scenario_by_id  # noqa: E402


def zero_fee(**over):
    base = default_inputs()
    fees = {"botFeePct": 0, "slippagePct": 0, "priorityFeeSol": 0, "solPriceUsd": 150}
    fees.update(over.pop("fees", {}))
    base.update(over)
    base["fees"] = fees
    return base


class PositionSizing(unittest.TestCase):
    def test_25pct_stop_60_budget_240_position(self):
        p = M.size_position(zero_fee(bankrollUsd=2000, riskMode="percent", riskPct=3, stopMode="percent", stopLossPct=25))
        self.assertAlmostEqual(p["riskBudgetUsd"], 60, 8)
        self.assertAlmostEqual(p["positionUsd"], 240, 8)
        self.assertAlmostEqual(p["maxLossUsd"], 60, 8)
        self.assertAlmostEqual(p["positionPctOfBankroll"], 12, 8)

    def test_dollar_max_loss(self):
        p = M.size_position(zero_fee(bankrollUsd=2000, riskMode="maxLoss", maxLossUsd=50, riskPct=3, stopMode="percent", stopLossPct=20))
        self.assertAlmostEqual(p["riskBudgetUsd"], 50, 8)
        self.assertAlmostEqual(p["positionUsd"], 250, 8)
        self.assertAlmostEqual(p["maxLossUsd"], 50, 8)

    def test_filled_stop_inside_budget_after_fees(self):
        i = default_inputs()
        i.update(stopMode="percent", stopLossPct=25, riskMode="percent", riskPct=3)
        i["fees"] = {"botFeePct": 1, "slippagePct": 2, "priorityFeeSol": 0.001, "solPriceUsd": 150}
        p = M.size_position(i)
        self.assertAlmostEqual(p["maxLossUsd"], 60, 6)
        self.assertGreater(p["positionUsd"], 0)
        self.assertLess(p["positionUsd"], 240)

    def test_bankroll_cap(self):
        p = M.size_position(zero_fee(bankrollUsd=100, riskMode="maxLoss", maxLossUsd=100, stopMode="percent", stopLossPct=10))
        self.assertAlmostEqual(p["positionUsd"], 100, 8)
        self.assertTrue(any("capped" in n for n in p["notes"]))


class RugZero(unittest.TestCase):
    def test_zero_fees(self):
        p = M.size_position(zero_fee(bankrollUsd=2000, riskMode="percent", riskPct=3, stopMode="rugZero"))
        self.assertEqual(p["stopFraction"], 1)
        self.assertAlmostEqual(p["positionUsd"], 60, 8)
        self.assertAlmostEqual(p["maxLossUsd"], 60, 8)

    def test_priority_fee_subtracted(self):
        i = default_inputs()
        i.update(stopMode="rugZero", riskMode="maxLoss", maxLossUsd=60)
        i["fees"] = {"botFeePct": 1, "slippagePct": 4, "priorityFeeSol": 0.002, "solPriceUsd": 150}
        p = M.size_position(i)
        self.assertAlmostEqual(p["cashOutlayUsd"], 60, 8)
        self.assertAlmostEqual(p["maxLossUsd"], 60, 8)
        self.assertAlmostEqual(p["positionUsd"], 59.7, 8)


class Ladder(unittest.TestCase):
    def test_moonbag(self):
        c = M.validate_ladder(LADDER_PRESETS["initialOut"]["rungs"])
        self.assertTrue(c["valid"])
        self.assertAlmostEqual(c["allocatedPct"], 90, 8)
        self.assertAlmostEqual(c["moonbagPct"], 10, 8)

    def test_over_100(self):
        c = M.validate_ladder([rung("a", "Too much", 2, 60), rung("b", "Also too much", 3, 50)])
        self.assertFalse(c["valid"])
        self.assertAlmostEqual(c["allocatedPct"], 110, 8)
        self.assertRegex(" ".join(c["errors"]), "must not exceed 100%")

    def test_nonpositive_multiplier(self):
        self.assertFalse(M.validate_ladder([rung("bad", "Bad", 0, 10)])["valid"])

    def test_house_money(self):
        i = zero_fee(stopMode="rugZero", riskMode="maxLoss", maxLossUsd=100, bankrollUsd=2000,
                     rungs=LADDER_PRESETS["initialOut"]["rungs"])
        plan = M.plan_trade(i)
        self.assertAlmostEqual(plan["position"]["positionUsd"], 100, 8)
        self.assertAlmostEqual(plan["ladder"]["rungs"][0]["cumulativeGrossUsd"], 100, 8)
        self.assertEqual(plan["ladder"]["houseMoneyRungId"], "io-2x")
        self.assertTrue(plan["ladder"]["rungs"][0]["isHouseMoney"])
        self.assertAlmostEqual(plan["ladder"]["moonbagPct"], 10, 8)
        self.assertAlmostEqual(plan["ladder"]["rungs"][2]["remainingPct"], 10, 8)

    def test_recover_cash(self):
        i = zero_fee(stopMode="rugZero", riskMode="maxLoss", maxLossUsd=100)
        self.assertAlmostEqual(M.sell_pct_to_recover_cash(i, M.size_position(i), 2), 50, 8)

    def test_invalid_no_rows(self):
        i = zero_fee(rungs=[rung("a", "A", 2, 80), rung("b", "B", 3, 40)])
        lad = M.build_ladder(i, M.size_position(i))
        self.assertFalse(lad["valid"])
        self.assertEqual(lad["rungs"], [])

    def test_mcap_target_must_be_positive(self):
        c = M.validate_ladder([{"id": "mcap-bad", "label": "Bad mcap", "targetMode": "mcap", "multiplier": 2,
                                "targetMcap": 0, "sellPct": 10}])
        self.assertFalse(c["valid"])
        self.assertRegex(" ".join(c["errors"]), "target market cap above 0")


class Fees(unittest.TestCase):
    def test_drag(self):
        d = M.compute_fee_drag(100, {"botFeePct": 1, "slippagePct": 2, "priorityFeeSol": 0.001, "solPriceUsd": 150})
        keep = 0.99 * 0.98
        self.assertAlmostEqual(d["priorityFeeUsd"], 0.15, 8)
        self.assertAlmostEqual(d["cashOutlayUsd"], 100.15, 8)
        self.assertAlmostEqual(d["tokensMidValueUsd"], 100 * keep, 8)
        self.assertAlmostEqual(d["immediateSellNetUsd"], 100 * keep * keep - 0.15, 8)
        self.assertAlmostEqual(d["roundTripDragUsd"], 100.15 - (100 * keep * keep - 0.15), 8)
        self.assertGreater(d["roundTripDragPctOfPosition"], 5)

    def test_zero(self):
        d = M.compute_fee_drag(250, {"botFeePct": 0, "slippagePct": 0, "priorityFeeSol": 0, "solPriceUsd": 150})
        self.assertAlmostEqual(d["roundTripDragUsd"], 0, 8)
        self.assertAlmostEqual(d["immediateSellNetUsd"], 250, 8)

    def test_zero_position(self):
        d = M.compute_fee_drag(0, {"botFeePct": 1, "slippagePct": 2, "priorityFeeSol": 0.001, "solPriceUsd": 150})
        self.assertEqual(d["cashOutlayUsd"], 0)
        self.assertEqual(d["roundTripDragUsd"], 0)
        self.assertEqual(d["roundTripDragPctOfPosition"], 0)
        self.assertEqual(d["roundTripDragPctOfCash"], 0)


class Drawdown(unittest.TestCase):
    def test_classic(self):
        self.assertAlmostEqual(M.recovery_gain_pct(50), 100, 8)
        self.assertAlmostEqual(M.recovery_gain_pct(80), 400, 8)
        self.assertAlmostEqual(M.recovery_gain_pct(90), 900, 8)
        self.assertEqual(M.recovery_gain_pct(0), 0)
        self.assertEqual(M.recovery_gain_pct(100), math.inf)

    def test_table(self):
        rows = M.drawdown_table([50, 80, 90])
        self.assertEqual([r["dropPct"] for r in rows], [50, 80, 90])
        self.assertEqual([r["remainingPct"] for r in rows], [50, 20, 10])
        self.assertAlmostEqual(rows[1]["gainToRecoverPct"], 400, 8)


class Survival(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(M.rugs_until_drawdown(2000, 60, 25), 8)
        self.assertEqual(M.rugs_until_drawdown(2000, 60, 50), 16)
        self.assertEqual(M.rugs_until_drawdown(2000, 60, 75), 25)

    def test_zero(self):
        self.assertEqual(M.rugs_until_drawdown(2000, 800, 25), 0)

    def test_uses_cash_outlay(self):
        plan = M.plan_trade(scenario_by_id("micro")["inputs"])
        self.assertAlmostEqual(plan["survival"]["lossPerFullRugUsd"], plan["position"]["cashOutlayUsd"], 8)
        self.assertEqual(plan["survival"]["rugsBeforeDrop25"], M.rugs_until_drawdown(2000, plan["position"]["cashOutlayUsd"], 25))


class Scenarios(unittest.TestCase):
    def test_micro(self):
        s = scenario_by_id("micro")
        self.assertEqual(s["inputs"]["entryMcapUsd"], 150000)
        self.assertEqual(s["inputs"]["stopMode"], "rugZero")
        self.assertEqual(s["inputs"]["fees"]["botFeePct"], 1)
        plan = M.plan_trade(s["inputs"])
        self.assertAlmostEqual(plan["position"]["maxLossUsd"], 60, 6)
        self.assertTrue(plan["ladder"]["valid"])
        self.assertRegex(plan["headline"], "bankroll")

    def test_swing(self):
        s = scenario_by_id("swing")
        self.assertEqual(s["inputs"]["stopLossPct"], 25)
        self.assertEqual(len(s["inputs"]["rungs"]), 3)
        plan = M.plan_trade(s["inputs"])
        self.assertTrue(plan["ladder"]["valid"])
        self.assertAlmostEqual(plan["position"]["maxLossUsd"], 40, 5)
        self.assertNotEqual(plan["position"]["warningLevel"], "red")

    def test_fomo(self):
        plan = M.plan_trade(scenario_by_id("fomo")["inputs"])
        self.assertAlmostEqual(plan["position"]["positionUsd"], 800, 6)
        self.assertAlmostEqual(plan["position"]["positionPctOfBankroll"], 40, 6)
        self.assertEqual(plan["position"]["warningLevel"], "red")
        self.assertRegex(plan["position"]["warningTitle"], "Over-sized")
        self.assertEqual(plan["survival"]["rugsBeforeDrop25"], 0)

    def test_zero_stop_position_note(self):
        i = default_inputs()
        i.update(stopMode="percent", stopLossPct=25, riskMode="maxLoss", maxLossUsd=0.2, bankrollUsd=2000)
        i["fees"] = {"botFeePct": 1, "slippagePct": 2, "priorityFeeSol": 0.001, "solPriceUsd": 150}
        p = M.size_position(i)
        self.assertEqual(p["positionUsd"], 0)
        self.assertRegex(" ".join(p["notes"]), r"planned position is \$0")

    def test_headline_alignment(self):
        plan = M.plan_trade(zero_fee(bankrollUsd=100, riskMode="maxLoss", maxLossUsd=100, stopMode="percent", stopLossPct=10))
        self.assertAlmostEqual(plan["position"]["maxLossUsd"], 10, 8)
        self.assertIn("Risking 10%", plan["headline"])
        self.assertIn("$10 max loss", plan["headline"])
        self.assertNotIn("Risking 100%", plan["headline"])

    def test_neutral_names(self):
        names = ["%s %s %s" % (s["name"], s["inputs"]["tokenSymbol"], s["inputs"]["tokenName"]) for s in SCENARIOS]
        self.assertEqual(names, ["Micro-Cap Memecoin Launch MICRO Micro-cap launch",
                                 "Mid-Cap Swing Trade SWING Mid-cap swing",
                                 "Over-Sized FOMO Warning FOMO Over-sized example"])


def _close(a, b, path=""):
    """Compare approved-web JSON output with the Python port; raises AssertionError on any mismatch."""
    if isinstance(a, dict):
        if not isinstance(b, dict) or set(a) != set(b):
            raise AssertionError((path, type(b).__name__, sorted(set(a) ^ set(b)) if isinstance(b, dict) else b))
        for k in a:
            _close(a[k], b[k], path + "." + k)
    elif isinstance(a, list):
        if not isinstance(b, list) or len(a) != len(b):
            raise AssertionError((path, "length"))
        for n, (x, y) in enumerate(zip(a, b, strict=True)):
            _close(x, y, "%s[%d]" % (path, n))
    elif a is None and isinstance(b, float) and math.isinf(b):
        return  # JSON.stringify writes Infinity as null
    elif isinstance(a, bool) or isinstance(b, bool) or a is None or b is None or isinstance(a, str):
        if a != b:
            raise AssertionError((path, a, b))
    elif isinstance(a, (int, float)):
        if not isinstance(b, (int, float)) or isinstance(b, bool):
            raise AssertionError((path, a, b))
        if math.isinf(a) or math.isinf(b):
            if a != b:
                raise AssertionError((path, a, b))
        elif abs(a - b) > 1e-9 * max(1.0, abs(a), abs(b)):
            raise AssertionError((path, a, b))
    elif a != b:
        raise AssertionError((path, a, b))


class ParityWithApprovedWebV2(unittest.TestCase):
    def test_parity(self):
        with open(os.path.join(HERE, "parity_cases.json"), encoding="utf-8") as f:
            cases = json.load(f)
        self.assertGreaterEqual(len(cases), 400)
        for n, c in enumerate(cases):
            plan = M.plan_trade(c["inputs"])
            js = c["plan"]
            for key in ("fees", "position", "ladder", "drawdowns", "survival", "headline", "subhead"):
                try:
                    _close(js[key], plan[key], key)
                except AssertionError as e:
                    raise AssertionError("case %d: %s" % (n, e)) from e
            rec = M.sell_pct_to_recover_cash(c["inputs"], plan["position"], 2)
            _close(c["recover2"], rec, "recover2")
            self.assertEqual(c["trims"], [M.trim_num(v) for v in (0.125, 2.345, 10.05, 33.333, 0.005, 99.995)])
            self.assertEqual(c["plains"], [M.format_plain_usd(v) for v in (0, 5, 59.7, 100, 1234.5, 0.12345, -12.5)])


class Parser(unittest.TestCase):
    def test_usage(self):
        for s in ("", "help", "?"):
            self.assertEqual(P.parse(s)["kind"], "usage")

    def test_scenarios(self):
        for s in ("micro", "SWING", "fomo"):
            r = P.parse(s)
            self.assertEqual(r["kind"], "plan")
            self.assertEqual(r["inputs"], scenario_by_id(s.lower())["inputs"])

    def test_default_custom(self):
        r = P.parse("2000 3")
        self.assertEqual(r["kind"], "plan")
        i = r["inputs"]
        self.assertEqual(i["bankrollUsd"], 2000)
        self.assertEqual(i["riskPct"], 3)
        self.assertEqual(i["stopMode"], "rugZero")
        self.assertEqual(i["ladderPreset"], "initialOut")
        self.assertIsNone(i["entryMcapUsd"])

    def test_stop_forms(self):
        for s in ("2000 3 stop=25", "2000 3 25%", "2000 3 stop 25"):
            i = P.parse(s)["inputs"]
            self.assertEqual((i["stopMode"], i["stopLossPct"]), ("percent", 25), s)

    def test_dollar_loss_and_ladder(self):
        i = P.parse("2000 $60 rug scalper")["inputs"]
        self.assertEqual(i["riskMode"], "maxLoss")
        self.assertEqual(i["maxLossUsd"], 60)
        self.assertEqual(i["ladderPreset"], "scalper")

    def test_custom_rungs(self):
        i = P.parse("1000 2 2x:50 5x:25 10x:15")["inputs"]
        self.assertEqual([(r["multiplier"], r["sellPct"]) for r in i["rungs"]], [(2, 50), (5, 25), (10, 15)])
        self.assertEqual(len({r["id"] for r in i["rungs"]}), 3)

    def test_options(self):
        i = P.parse("1000 2 fee=0.5 slip=1 pri=0.002 sol=200 mcap=150k price=0.001")["inputs"]
        self.assertEqual(i["fees"], {"botFeePct": 0.5, "slippagePct": 1, "priorityFeeSol": 0.002, "solPriceUsd": 200})
        self.assertEqual(i["entryMcapUsd"], 150000)
        self.assertEqual(i["entryPriceUsd"], 0.001)

    def test_suffix_bankroll(self):
        self.assertEqual(P.parse("2k 3")["inputs"]["bankrollUsd"], 2000)

    def test_errors(self):
        for s in ("abc", "2000 3 degen initial", "2000 150", "-5 3", "2000 3 stop=0", "1000 2 2x:50 scalper",
                  "2000 3 rug stop=20", "0 3", "2000 3 fee=abc", "micro 2000"):
            self.assertEqual(P.parse(s)["kind"], "error", s)

    def test_secrets_refused(self):
        phrase = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        for s in (phrase, "my seed phrase is " + phrase, " ".join("%d. %s" % (n + 1, w) for n, w in enumerate(phrase.split())),
                  "0x" + "ab" * 32, "[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33]",
                  "xprv" + "A" * 20):
            r = P.parse(s)
            self.assertEqual(r["kind"], "secret", s[:20])
            text, refused = run(s)
            self.assertTrue(refused)
            self.assertNotIn("abandon", text)
            self.assertNotIn("abab", text)


class Render(unittest.TestCase):
    def test_outputs_safe_and_short(self):
        for s in ("", "micro", "swing", "fomo", "2000 3", "2000 3 stop=25", "1000 2 2x:80 3x:40", "abc",
                  "1000000000 50 degen mcap=2b"):
            text, refused = run(s)
            self.assertFalse(refused)
            self.assertLess(len(text), 4096, s)
            self.assertNotIn("@", text)
            self.assertNotIn("http", text)
            low = text.lower()
            self.assertNotIn("doxx", low)
            self.assertNotIn("doxed", low)
            self.assertNotIn("zero minimum", low)
            self.assertNotIn("ccat", low)
            self.assertIn("Not affiliated with Costco Wholesale.", text)

    def test_priority_fee_shown(self):
        self.assertIn("priority 0.002 SOL", run("micro")[0])

    def test_fomo_red(self):
        self.assertIn("Over-sized position", run("fomo")[0])

    def test_house_money_marker(self):
        self.assertIn("house money", run("micro")[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
