"""Offline tests for the standing big-brand copycat-ticker watch."""
import json, sys, tempfile, unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import copycat_ticker_watch as W

PT = ZoneInfo("America/Dawson_Creek")
NOW = datetime(2026, 12, 2, 9, 30, tzinfo=PT)
NEW_MS = int((NOW - timedelta(hours=2)).timestamp() * 1000)
OLD_MS = int((NOW - timedelta(hours=48)).timestamp() * 1000)
OFFICIAL_PUMP = "pumpCmXqMfrsAkQ5r49WcJnRayYRqmXz6ae8H7H9Dfn"


def pair(symbol, mint, *, chain="solana", created=NEW_MS, name=None, liq=1000, fdv=2000):
    return {
        "chainId": chain,
        "pairCreatedAt": created,
        "fdv": fdv,
        "liquidity": {"usd": liq},
        "priceChange": {"h24": -90.0},
        "baseToken": {"symbol": symbol, "address": mint, "name": name or symbol},
    }


def brands_file(dirpath, extra=None):
    brands = {
        "_note": "test",
        "brands": [
            {
                "ticker": "ANTHROPIC",
                "aliases": [],
                "label": "Anthropic",
                "official_contract": "none official",
                "official_contract_note": "none",
                "sources": [],
                "verified_pt": "2026-12-02",
            },
            {
                "ticker": "NVIDIA",
                "aliases": ["NVDA"],
                "label": "NVIDIA",
                "official_contract": "none official",
                "official_contract_note": "none",
                "sources": [],
                "verified_pt": "2026-12-02",
            },
            {
                "ticker": "PUMP",
                "aliases": [],
                "label": "pump.fun",
                "official_contract": OFFICIAL_PUMP,
                "official_contract_note": "verified",
                "sources": [],
                "verified_pt": "2026-11-09",
            },
            {
                "ticker": "SAMALTMAN",
                "aliases": ["SAM"],
                "label": "Sam Altman",
                "official_contract": "none official",
                "official_contract_note": "none",
                "sources": [],
                "verified_pt": "2026-12-02",
                "alias_requires_name_hint": ["SAM"],
            },
        ],
    }
    if extra:
        brands["brands"].extend(extra)
    p = Path(dirpath) / "brands.json"
    p.write_text(json.dumps(brands))
    return p


class MatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        _, self.brands = W.load_brands(brands_file(self.tmp.name))
        self.by = W.ticker_map(self.brands)

    def tearDown(self):
        self.tmp.cleanup()

    def test_exact_ticker_copycat_when_none_official(self):
        p = pair("Anthropic", "L5Qv8d4e3xFf2EpG1gzny88Zg5e4nqytNE4kkbUpump")
        got = W.match_pair(p, self.by, now=NOW, lookback_h=36)
        self.assertIsNotNone(got)
        self.assertEqual(got[0]["_ticker"], "ANTHROPIC")

    def test_official_mint_not_flagged(self):
        p = pair("PUMP", OFFICIAL_PUMP)
        self.assertIsNone(W.match_pair(p, self.by, now=NOW, lookback_h=36))

    def test_copycat_pump_different_mint_is_flagged(self):
        p = pair("PUMP", "CopyPumpMint1111111111111111111111111111111")
        got = W.match_pair(p, self.by, now=NOW, lookback_h=36)
        self.assertIsNotNone(got)
        self.assertEqual(got[0]["_ticker"], "PUMP")

    def test_nvidians_does_not_match_nvidia(self):
        p = pair("NVIDIANS", "SomeMint111111111111111111111111111111111")
        self.assertIsNone(W.match_pair(p, self.by, now=NOW, lookback_h=36))

    def test_alias_nvda_matches_nvidia(self):
        p = pair("NVDA", "NvdaMint111111111111111111111111111111111")
        got = W.match_pair(p, self.by, now=NOW, lookback_h=36)
        self.assertIsNotNone(got)
        self.assertEqual(got[0]["_ticker"], "NVIDIA")
        self.assertEqual(got[1], "alias_match:NVDA")

    def test_old_pair_outside_lookback_skipped(self):
        p = pair("ANTHROPIC", "OldMint11111111111111111111111111111111111", created=OLD_MS)
        self.assertIsNone(W.match_pair(p, self.by, now=NOW, lookback_h=36))

    def test_non_solana_skipped(self):
        p = pair("ANTHROPIC", "EthMint11111111111111111111111111111111111", chain="ethereum")
        self.assertIsNone(W.match_pair(p, self.by, now=NOW, lookback_h=36))

    def test_sam_alias_requires_name_hint(self):
        bare = pair("SAM", "SamUnrelated11111111111111111111111111111", name="Sam")
        self.assertIsNone(W.match_pair(bare, self.by, now=NOW, lookback_h=36))
        hinted = pair("SAM", "SamAltmanMint1111111111111111111111111111", name="Sam Altman")
        got = W.match_pair(hinted, self.by, now=NOW, lookback_h=36)
        self.assertIsNotNone(got)
        self.assertEqual(got[0]["_ticker"], "SAMALTMAN")


class WatchRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.brands = brands_file(self.root)
        self.families = self.root / "ticker_families.json"
        self.drafts = self.root / "redflags_copycat_drafts.jsonl"
        self.hits = self.root / "copycat_ticker_watch.jsonl"
        self.live = self.root / "redflags_queue.jsonl"
        self.live.write_text("")  # empty live queue, must stay empty
        # seed an existing family member so we can test append-only / dedupe
        self.families.write_text(json.dumps({
            "_note": "PRIVATE",
            "families": {
                "ANTHROPIC": {
                    "root": "ANTHROPIC (test)",
                    "created_at": "2026-11-29T02:38:59-07:00",
                    "members": [{
                        "chain": "solana",
                        "mint": "ExistingAnthMint1111111111111111111111111",
                        "ticker": "Anthropic",
                        "first_seen_pt": "already there",
                        "batch": "old",
                        "classification": "prior",
                        "outcome_checks": [],
                        "source_urls": [],
                    }],
                }
            },
        }, indent=1))
        self.live_bytes = self.live.read_bytes()

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, pairs=None, network_pairs=None, run_dir=None, dry_run=False, lookback_h=36):
        def get_json(_url):
            return {"pairs": network_pairs or []}
        return W.run_watch(
            brands_path=self.brands,
            families_path=self.families,
            drafts_path=self.drafts,
            hits_path=self.hits,
            live_queue=self.live,
            run_dir=run_dir,
            pairs=pairs,
            lookback_h=lookback_h,
            sleep_s=0,
            get_json=get_json,
            network=network_pairs is not None,
            dry_run=dry_run,
            now=NOW,
            backup_dir=self.root,
        )

    def test_new_hit_appends_family_and_private_draft(self):
        mint = "L5Qv8d4e3xFf2EpG1gzny88Zg5e4nqytNE4kkbUpump"
        report = self._run(pairs=[pair("ANTHROPIC", mint)], network_pairs=None)
        self.assertTrue(report["ok"])
        self.assertEqual(report["n_new"], 1)
        self.assertTrue(report["live_queue_untouched"])
        data = json.loads(self.families.read_text())
        mints = [m["mint"] for m in data["families"]["ANTHROPIC"]["members"]]
        self.assertEqual(mints[0], "ExistingAnthMint1111111111111111111111111")  # unchanged
        self.assertIn(mint, mints)
        self.assertEqual(len(mints), 2)
        drafts = [json.loads(l) for l in self.drafts.read_text().splitlines() if l.strip()]
        self.assertEqual(len(drafts), 1)
        rec = drafts[0]
        self.assertTrue(rec["do_not_publish"])
        self.assertTrue(rec["private_draft"])
        self.assertTrue(rec["do_not_flush"])
        self.assertEqual(rec["decisions"][0]["mint"], mint)
        self.assertEqual(rec["decisions"][0]["official_contract"], "none official")
        self.assertTrue(rec["decisions"][0]["draft_only"])
        self.assertEqual(self.live.read_bytes(), self.live_bytes)

    def test_existing_member_not_rewritten(self):
        report = self._run(pairs=[pair("ANTHROPIC", "ExistingAnthMint1111111111111111111111111")])
        self.assertEqual(report["n_new"], 0)
        self.assertEqual(report["n_skipped_existing"], 1)
        data = json.loads(self.families.read_text())
        members = data["families"]["ANTHROPIC"]["members"]
        self.assertEqual(len(members), 1)
        self.assertEqual(members[0]["classification"], "prior")
        self.assertFalse(self.drafts.exists())

    def test_refuses_to_write_live_queue(self):
        with self.assertRaises(RuntimeError):
            W.run_watch(
                brands_path=self.brands,
                families_path=self.families,
                drafts_path=self.live,  # accidentally pointed at live queue
                hits_path=self.hits,
                live_queue=self.live,
                pairs=[pair("ANTHROPIC", "NewMint11111111111111111111111111111111111")],
                network=False,
                now=NOW,
            )
        self.assertEqual(self.live.read_bytes(), self.live_bytes)

    def test_dry_run_writes_nothing(self):
        before = self.families.read_text()
        report = self._run(pairs=[pair("ANTHROPIC", "DryMint11111111111111111111111111111111111")], dry_run=True)
        self.assertEqual(report["n_new"], 1)
        self.assertEqual(self.families.read_text(), before)
        self.assertFalse(self.drafts.exists())
        self.assertFalse(self.hits.exists())

    def test_run_dir_classification_ingested(self):
        run = self.root / "081300-0700"
        run.mkdir()
        (run / "RUN_NOTES.md").write_text("# Red Flags run r20261202_0813 (Wed Dec 2 2026)\n")
        mint = "L5Qv8d4e3xFf2EpG1gzny88Zg5e4nqytNE4kkbUpump"
        (run / "classifications_this_run.json").write_text(json.dumps([
            {"chain": "solana", "mint": mint, "symbol": "Anthropic", "section": "red_flags"}
        ]))
        report = self._run(run_dir=run, network_pairs=None)
        self.assertEqual(report["n_new"], 1)
        data = json.loads(self.families.read_text())
        member = [m for m in data["families"]["ANTHROPIC"]["members"] if m["mint"] == mint][0]
        self.assertIn("red_flags", member["classification"])
        self.assertIn("r20261202_0813", member["batch"])

    def test_network_results_filtered(self):
        raw = [
            pair("ANTHROPIC", "NewAnth11111111111111111111111111111111111"),
            pair("NVIDIANS", "Nvidians111111111111111111111111111111111"),
            pair("PUMP", OFFICIAL_PUMP),
            pair("PUMP", "FakePump111111111111111111111111111111111"),
            pair("ANTHROPIC", "OldAnth1111111111111111111111111111111111", created=OLD_MS),
        ]
        report = self._run(network_pairs=raw)
        mints = {m["mint"] for m in report["new_members"]}
        self.assertIn("NewAnth11111111111111111111111111111111111", mints)
        self.assertIn("FakePump111111111111111111111111111111111", mints)
        self.assertNotIn(OFFICIAL_PUMP, mints)
        self.assertNotIn("Nvidians111111111111111111111111111111111", mints)
        self.assertNotIn("OldAnth1111111111111111111111111111111111", mints)

    def test_never_invents_official_ca_in_draft(self):
        mint = "AnthCopy111111111111111111111111111111111"
        self._run(pairs=[pair("ANTHROPIC", mint)])
        rec = json.loads(self.drafts.read_text().splitlines()[0])
        self.assertEqual(rec["decisions"][0]["official_contract"], "none official")
        self.assertIn("no verified official", rec["decisions"][0]["note"].lower())


if __name__ == "__main__":
    unittest.main()
