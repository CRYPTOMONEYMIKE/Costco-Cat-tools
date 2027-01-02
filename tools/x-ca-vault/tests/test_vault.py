#!/usr/bin/env python3
"""Offline tests for the X CA Receipt Vault. Network is mocked; nothing is posted."""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import vault  # noqa: E402

BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
PUMP = "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr"
SOL_LINK = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
EVM = "0x6982508145454Ce325dDbE47a25d4ec3d2311933"
EVM2 = "0xAbCdEf0123456789aBcDeF0123456789AbCdEf01"


class FakeResp:
    def __init__(self, status, data):
        self.status_code = status
        self._d = data

    def json(self):
        return self._d

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("HTTP %d" % self.status_code)


class FakeSession:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, headers=None, timeout=None):
        self.calls.append(url)
        for key, val in self.routes.items():
            if key in url:
                if isinstance(val, Exception):
                    raise val
                return FakeResp(*val)
        return FakeResp(404, {})


def dex(symbol, mcap, liq, ca, chain="solana"):
    return {"pairs": [{"chainId": chain, "pairAddress": "pair" + symbol,
                       "baseToken": {"address": ca, "symbol": symbol, "name": symbol},
                       "marketCap": mcap, "liquidity": {"usd": liq}}]}


class ExtractionTests(unittest.TestCase):
    def test_solana_plain(self):
        got = vault.extract_cas("aping this one CA: %s lfg" % BONK)
        self.assertEqual([g["ca"] for g in got], [BONK])
        self.assertEqual(got[0]["chain"], "solana")

    def test_evm_plain_lowercased(self):
        got = vault.extract_cas("new eth gem %s" % EVM2)
        self.assertEqual(got, [{"ca": EVM2.lower(), "chain": "evm", "via": "text"}])

    def test_pumpfun_and_dexscreener_links(self):
        text = ("launch https://pump.fun/coin/%s and chart https://dexscreener.com/solana/%s?t=1 "
                "plus https://dexscreener.com/ethereum/%s.") % (PUMP, SOL_LINK, EVM)
        got = {g["ca"]: g for g in vault.extract_cas(text)}
        self.assertEqual(got[PUMP]["via"], "pump.fun")
        self.assertEqual(got[SOL_LINK]["via"], "dexscreener")
        self.assertEqual(got[EVM.lower()]["chain"], "ethereum")

    def test_dedupes_text_and_link(self):
        got = vault.extract_cas("%s https://pump.fun/%s" % (BONK, BONK))
        self.assertEqual(len(got), 1)

    def test_ignores_words_and_short_strings(self):
        self.assertEqual(vault.extract_cas("CongratulationsEveryonexxxxxxxxxxxxxxxxxx hello 12345"), [])
        self.assertEqual(vault.extract_cas("0x1234 too short 0x" + "g" * 40), [])

    def test_long_signature_not_taken(self):
        sig = "4" * 22 + "Kt9aB3xQ" * 8   # 86 chars, like a tx signature
        self.assertEqual(vault.extract_cas(sig), [])

    def test_is_solana_address(self):
        self.assertTrue(vault.is_solana_address(BONK))
        self.assertFalse(vault.is_solana_address("0" * 40))


class VaultDbTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="vault_test_")
        self.db = os.path.join(self.tmp, "v.sqlite")
        self.conn = vault.connect(self.db)

    def tearDown(self):
        self.conn.close()

    def tweet(self, tid, text, uid="42", uname="caller_one", created="2026-12-20T10:00:00Z"):
        return {"id": tid, "text": text, "author_id": uid, "username": uname, "created_at": created}

    def test_schema_tables(self):
        names = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({"accounts", "username_history", "ca_receipts", "token_snapshots"} <= names)

    def test_archive_and_skip_no_ca(self):
        r = vault.ingest_tweet(self.tweet("1001", "CA %s" % BONK), source="redflags", conn=self.conn)
        self.assertTrue(r["stored"])
        r2 = vault.ingest_tweet(self.tweet("1002", "gm everyone"), conn=self.conn)
        self.assertFalse(r2["stored"])
        row = self.conn.execute("SELECT * FROM ca_receipts WHERE tweet_id='1001'").fetchone()
        self.assertEqual(row["status"], "active")
        self.assertEqual(json.loads(row["extracted_cas"])[0]["ca"], BONK)
        self.assertEqual(json.loads(row["sources"]), ["redflags"])
        vault.ingest_tweet(self.tweet("1001", "CA %s" % BONK), source="launch-radar", conn=self.conn)
        rows = self.conn.execute("SELECT sources FROM ca_receipts").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(json.loads(rows[0]["sources"]), ["redflags", "launch-radar"])

    def test_x_api_v2_payload_and_entities(self):
        payload = {"data": [{"id": "2001", "text": "buy https://t.co/abc", "author_id": "77",
                            "created_at": "2026-12-21T00:00:00Z",
                            "entities": {"urls": [{"url": "https://t.co/abc",
                                                  "expanded_url": "https://pump.fun/coin/" + PUMP}]}},
                           {"id": "2002", "text": "no ca here", "author_id": "77"}],
                   "includes": {"users": [{"id": "77", "username": "evm_promoter", "name": "EVM"}]}}
        res = vault.ingest_x_payload(payload, source="copycat-radar", conn=self.conn)
        self.assertEqual(res["seen"], 2)
        self.assertEqual(res["stored"], 1)
        row = self.conn.execute("SELECT username_at_time, extracted_cas FROM ca_receipts WHERE tweet_id='2001'").fetchone()
        self.assertEqual(row["username_at_time"], "evm_promoter")
        self.assertEqual(json.loads(row["extracted_cas"])[0]["ca"], PUMP)

    def test_missing_id_rejected(self):
        r = vault.ingest_tweet({"text": BONK}, conn=self.conn)
        self.assertFalse(r["stored"])

    def test_username_change_detection(self):
        vault.ingest_tweet(self.tweet("3001", BONK, uid="55", uname="old_name"), conn=self.conn,
                           seen_at="2026-12-01T00:00:00Z")
        r = vault.ingest_tweet(self.tweet("3002", PUMP, uid="55", uname="new_name"), conn=self.conn,
                               seen_at="2026-12-10T00:00:00Z")
        self.assertTrue(r["username_changed"])
        # lookup by the OLD handle still finds the account through username_history
        h_old = vault.account_history("@old_name", conn=self.conn, live_grade=False)
        h_new = vault.account_history("new_name", conn=self.conn, live_grade=False)
        self.assertEqual(len(h_old["receipts"]), 2)
        self.assertEqual(len(h_new["receipts"]), 2)
        self.assertEqual(h_new["username_changes"], 1)
        self.assertEqual([x["username"] for x in h_new["username_history"]], ["old_name", "new_name"])
        self.assertEqual(h_new["current_username"], "new_name")

    def test_case_only_change_is_not_a_rename(self):
        vault.observe_account(self.conn, "9", "SameName")
        self.assertFalse(vault.observe_account(self.conn, "9", "samename"))

    def test_placeholder_merge(self):
        vault.ingest_tweet({"id": "4001", "text": BONK, "username": "noid"}, conn=self.conn)
        vault.ingest_tweet(self.tweet("4002", PUMP, uid="88", uname="noid"), conn=self.conn)
        ids = {r[0] for r in self.conn.execute("SELECT DISTINCT user_id FROM ca_receipts")}
        self.assertEqual(ids, {"88"})
        self.assertIsNone(self.conn.execute("SELECT 1 FROM accounts WHERE user_id='u:noid'").fetchone())

    def test_deleted_by_complete_timeline(self):
        vault.ingest_tweet(self.tweet("5001", BONK), conn=self.conn)
        vault.ingest_tweet(self.tweet("5002", PUMP), conn=self.conn)
        partial = vault.apply_timeline("caller_one", [self.tweet("5001", BONK)], complete=False, conn=self.conn)
        self.assertEqual(partial["newly_deleted"], [])
        full = vault.apply_timeline("caller_one", [self.tweet("5001", BONK)], complete=True, conn=self.conn)
        self.assertEqual(full["newly_deleted"], ["5002"])
        row = self.conn.execute("SELECT status, deleted_detected_at FROM ca_receipts WHERE tweet_id='5002'").fetchone()
        self.assertEqual(row["status"], "deleted")
        self.assertTrue(row["deleted_detected_at"])
        h = vault.account_history("caller_one", conn=self.conn, live_grade=False)
        self.assertEqual(h["deleted_count"], 1)
        # shows up again -> back to active
        back = vault.apply_timeline("caller_one", [self.tweet("5002", PUMP)], complete=False, conn=self.conn)
        self.assertEqual(back["restored"], ["5002"])

    def test_deleted_by_id_lookup(self):
        vault.ingest_tweet(self.tweet("6001", BONK), conn=self.conn)
        vault.ingest_tweet(self.tweet("6002", PUMP), conn=self.conn)
        vault.ingest_tweet(self.tweet("6003", SOL_LINK), conn=self.conn)
        out = vault.apply_id_lookup({"6001": True, "6002": False, "6003": None, "9999": False}, conn=self.conn)
        self.assertEqual(out["newly_deleted"], ["6002"])
        self.assertEqual(out["still_active"], ["6001"])
        self.assertEqual(sorted(out["skipped"]), ["6003", "9999"])
        st = dict(self.conn.execute("SELECT tweet_id, status FROM ca_receipts").fetchall())
        self.assertEqual(st, {"6001": "active", "6002": "deleted", "6003": "active"})

    def test_normalize_handle(self):
        self.assertEqual(vault.normalize_handle("@Some_One"), "Some_One")
        self.assertEqual(vault.normalize_handle("https://x.com/Some_One/status/1"), "Some_One")
        self.assertIsNone(vault.normalize_handle("bad handle!"))
        self.assertIsNone(vault.normalize_handle("a" * 16))


class GradingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="vault_grade_")
        self.conn = vault.connect(os.path.join(self.tmp, "g.sqlite"))

    def tearDown(self):
        self.conn.close()

    def test_grade_rules(self):
        alive = vault.grade_token(BONK, dex_pairs=dex("BONK", 2e9, 5e6, BONK)["pairs"], rug={"score_normalised": 1, "risks": []})
        self.assertEqual(alive["verdict"], "alive")
        dead = vault.grade_token(PUMP, dex_pairs=dex("PUMPX", 8000, 2000, PUMP)["pairs"], rug={})
        self.assertEqual(dead["verdict"], "dead")
        rugged = vault.grade_token(PUMP, dex_pairs=dex("PUMPX", 3000, 50, PUMP)["pairs"], rug={})
        self.assertEqual(rugged["verdict"], "rugged")
        rugflag = vault.grade_token(PUMP, dex_pairs=dex("PUMPX", 3e6, 5e5, PUMP)["pairs"],
                                    rug={"risks": [{"name": "Liquidity rugged", "level": "danger"}]})
        self.assertEqual(rugflag["verdict"], "rugged")
        gone = vault.grade_token(PUMP, dex_pairs=[], rug={"risks": []})
        self.assertEqual(gone["verdict"], "dead")
        err = vault.grade_token(PUMP, dex_pairs=None, dex_error="timeout")
        self.assertEqual(err["verdict"], "unknown")
        evm = vault.grade_token(EVM.lower(), dex_pairs=dex("PEPE", 1e9, 1e7, EVM, "ethereum")["pairs"])
        self.assertEqual((evm["verdict"], evm["chain"], evm["symbol"]), ("alive", "ethereum", "PEPE"))

    def test_snapshot_uses_mocked_apis_and_tracks_peak(self):
        s1 = FakeSession({"dexscreener": (200, dex("BONK", 1000000, 50000, BONK)),
                          "rugcheck": (200, {"score_normalised": 3, "risks": [], "lpLockedPct": 100})})
        a = vault.snapshot_token(BONK, conn=self.conn, session=s1, max_age=0)
        self.assertEqual(a["verdict"], "alive")
        self.assertEqual(a["rugcheck_score"], 3)
        self.assertTrue(any("api.dexscreener.com/latest/dex/tokens/" + BONK in c for c in s1.calls))
        self.assertTrue(any("api.rugcheck.xyz/v1/tokens/" + BONK + "/report/summary" in c for c in s1.calls))
        s2 = FakeSession({"dexscreener": (200, dex("BONK", 400000, 50000, BONK)), "rugcheck": (200, {"risks": []})})
        b = vault.snapshot_token(BONK, conn=self.conn, session=s2, max_age=0)
        self.assertEqual(b["peak_mcap"], 1000000)
        self.assertEqual(b["latest_mcap"], 400000)

    def test_evm_skips_rugcheck_and_network_error_is_unknown(self):
        s = FakeSession({"dexscreener": (200, dex("PEPE", 1e9, 1e7, EVM, "ethereum"))})
        vault.snapshot_token(EVM.lower(), conn=self.conn, session=s)
        self.assertFalse(any("rugcheck" in c for c in s.calls))
        s2 = FakeSession({"dexscreener": ConnectionError("down"), "rugcheck": ConnectionError("down")})
        u = vault.snapshot_token(PUMP, conn=self.conn, session=s2)
        self.assertEqual(u["verdict"], "unknown")

    def test_history_report_and_free_text_hides_deleted(self):
        vault.ingest_tweet({"id": "7001", "text": BONK, "author_id": "5", "username": "promo"}, conn=self.conn)
        vault.ingest_tweet({"id": "7002", "text": PUMP, "author_id": "5", "username": "promo2"}, conn=self.conn)
        vault.apply_id_lookup({"7002": False}, conn=self.conn)
        s = FakeSession({"dexscreener": (200, {"pairs": []}), "rugcheck": (200, {"risks": []})})
        h = vault.account_history("promo", conn=self.conn, session=s)
        self.assertEqual(h["deleted_count"], 1)
        free = vault.format_telegram(h, tier="free")
        holder = vault.format_telegram(h, tier="holder")
        self.assertIn("Holders unlock", free)
        self.assertNotIn("Deleted CA receipts:", free)
        self.assertIn("Deleted CA receipts: 1", holder)
        self.assertIn("Serial-promoter risk", holder)
        for bad in ("doxxed", "doxed", "zero minimum"):
            self.assertNotIn(bad, (free + holder).lower())
        exp = vault.export_json(conn=self.conn)
        self.assertNotIn("deleted", json.dumps(exp["accounts"]["promo"]["free"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
