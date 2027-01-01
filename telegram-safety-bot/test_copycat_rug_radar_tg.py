#!/usr/bin/env python3
"""Copycat & Rug Radar tests. Fully offline: every API is mocked (R.SOURCES, TS.HTTP_IMPL, TS.gather)."""
import json
import os
import sys
import tempfile
import unittest

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = "/workspace/telegram"
sys.path.insert(0, HERE)
if LIVE not in sys.path:
    sys.path.insert(1, LIVE)
import copycat_rug_radar_tg as R  # noqa: E402
import token_scanner_tg as TS  # noqa: E402

CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
NOW = 1_800_000_000.0
M = {k: (k * 40)[:43] + "p" for k in "ABCDEFGHJK"}   # fake but base58-shaped mints
R.BRANDS_PATH = os.path.join(LIVE, "prepump_system", "copycat_brand_tickers.json")
R.WATCH_PATH = os.path.join(LIVE, "prepump_system", "copycat_ticker_watch.py")
R.SYNC = True
R.CLOCK = lambda: NOW
R._started[0] = True   # never start the real background loop in tests


class FakeBot:
    DRY_RUN = False
    CHAT_ID = -100123

    def __init__(self, admins=(1,)):
        self.sent, self.acts, self.logs, self.admins = [], [], [], set(admins)

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why, "chat_id": chat_id, "markup": reply_markup})
        return {"ok": True}

    def act(self, method, why, **p):
        self.acts.append((method, why, p))
        return {"ok": True}

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def admin_ids(self):
        return set(self.admins)

    def is_privileged(self, msg):
        return (msg.get("from") or {}).get("id") in self.admins

    def msg_thread(self, msg):
        return None


def facts(sym, name, **kw):
    f = {"chain": "solana", "addr": "x", "symbol": sym, "name": name, "liquidity": 9000.0, "mc": 30000.0, "vol24": 50000.0,
         "created": NOW - 1800, "mint_auth": False, "freeze_auth": False, "lp_locked": 100.0, "on_curve": False,
         "top10": 20.0, "creator_pct": 1.0, "holders": 300, "insiders": 0, "risks": [], "flagged_dead": False,
         "dex_id": "pumpswap", "launchpad": "", "sources": ["DexScreener", "RugCheck", "Solana RPC"], "errors": []}
    f.update(kw)
    return f


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="radar_test_")
        R.CFG_PATH = os.path.join(self.tmp, "config.json")
        self.conf = {"contract_address": CA, "copycat_rug_radar": {"mode": "admins", "max_scans_per_cycle": 10,
                                                        "user_cooldown_seconds": 0, "group_pointer_cooldown_seconds": 0}}
        self.write_cfg()
        R.DATA_DIR = os.path.join(self.tmp, "data")
        R.STATE_PATH = os.path.join(R.DATA_DIR, "state.json")
        R.FLAGGED_PATH = os.path.join(R.DATA_DIR, "flagged.json")
        R.DRAFTS_PATH = os.path.join(self.tmp, "rw", "redflags_radar_drafts.jsonl")
        R.POSTED_PATH = os.path.join(self.tmp, "rw", "redflags_posted.json")
        R.COPYCAT_DRAFTS_PATH = os.path.join(self.tmp, "rw", "redflags_copycat_drafts.jsonl")
        os.makedirs(os.path.join(self.tmp, "rw"))
        with open(R.POSTED_PATH, "w") as f:
            json.dump({M["K"]: {"symbol": "OLD", "posted_tg": True}}, f)
        R._last_manual[0] = 0.0
        R._user_cd.clear()   # v4: per-user cooldown is module state
        R._group_cd.clear()
        self.scans = []
        self.facts = {
            M["A"]: facts("GEMINI", "Gemini Heist", freeze_auth="F1"),
            M["B"]: facts("ETT", "Elon The Thief"),
            M["C"]: facts("CCAT", "Costco Cat"),
            M["D"]: facts("CHILL", "Chill Dog"),          # clean, not a copycat -> not flagged
            M["E"]: facts("RISKY", "Risky Frog", mint_auth="M1", top10=80.0, lp_locked=0.0),
            M["F"]: facts("WOJAK", "Wojak Two"),          # copies trending WOJAK
            M["K"]: facts("OLD", "Old Posted"),
        }
        R.SOURCES.clear()
        feed = [{"chainId": "solana", "tokenAddress": M[k]} for k in "ABCDEK"] + [{"chainId": "ethereum", "tokenAddress": "0x1"}]
        R.SOURCES.update({
            "ds_profiles": lambda url: feed,
            "ds_boosts": lambda url: [],
            "ds_top_boosts": lambda url: [{"chainId": "solana", "tokenAddress": M["G"]}],
            "ds_cto": lambda url: None,   # a dead source never stops the sweep
            "gt_new": lambda url: [{"mint": M["F"], "symbol": "WOJAK", "name": "Wojak Two", "created": NOW - 600, "liq": 5000}],
            "gt_trend": lambda url: [{"mint": M["H"], "symbol": "WOJAK", "name": "Wojak", "created": NOW - 86400 * 9, "liq": 2e6}],
            "ds_search": lambda q: [{"mint": CA, "symbol": "CCAT", "name": "Costco Cat", "liq": 1e5, "created": NOW - 86400 * 90}],
            "names": lambda mints: {m: {"symbol": self.facts[m]["symbol"], "name": self.facts[m]["name"], "liquidity_usd": 9000}
                                    for m in mints if m in self.facts} | ({M["G"]: {"symbol": "BIGC", "name": "Big Coin", "liquidity_usd": 4e6}}
                                                                        if M["G"] in mints else {}),
            "scan": self.fake_scan,
        })

    def write_cfg(self):
        with open(R.CFG_PATH, "w") as f:
            json.dump(self.conf, f)

    def fake_scan(self, mint):
        self.scans.append(mint)
        f = dict(self.facts.get(mint) or facts("UNK", "Unknown"))
        sc = TS.score(f, now=NOW)
        return f, sc

    def flagged(self):
        return {r["mint"]: r for r in R.load_flagged()}


class TestMatching(Base):
    def test_brand_and_celebrity_names(self):
        self.assertEqual(R.brand_hit("GEMINI", "Gemini Heist", "x")[0], "GEMINI")
        self.assertEqual(R.brand_hit("HEIST", "Gemini Heist", "x")[0], "GEMINI")
        self.assertEqual(R.brand_hit("STARLINK", "Starlink", "x")[0], "STARLINK")
        self.assertEqual(R.brand_hit("ETT", "Elon The Thief", "x")[0], "ELON")
        self.assertEqual(R.brand_hit("ELONTHIEF", "", "x")[0], "ELON")
        if "TRUMP" in R.brand_map():   # L5 (Dec 30 2026): TRUMP is now on the verified brand list with its official mint
            self.assertEqual(R.brand_hit("TRUMPCAT", "", "x")[0], "TRUMP")
            self.assertEqual(R.brand_hit("TRUMPCAT", "", "x")[2], "6p6xgHyF7AeE6TZkSmFsko444wqoP15icUSqi2jfGiPN")
        else:
            self.assertEqual(R.brand_hit("TRUMPCAT", "", "x")[:3:2], ("TRUMP", ""))   # extra celebrity list: official unknown
        cc = R.copycat_reasons({"mint": "x", "symbol": "TRUMP", "name": "Good morning"}, {}, CA)
        if "TRUMP" in R.brand_map():   # L5: TRUMP now has a verified official contract on the brand list
            self.assertEqual(cc[0][0], "brand")
            self.assertIn("Official Solana contract:", cc[0][1])
        else:
            self.assertEqual(cc[0][0], "name")
            self.assertNotIn("No verified official", cc[0][1])
        self.assertIsNone(R.brand_hit("MELON", "Melon", "x"))
        self.assertIsNone(R.brand_hit("PUMPCAT", "Pump Cat", "x"))         # PUMP is exact-ticker only
        self.assertIsNone(R.brand_hit("BONK", "Bonk", "x"))
        self.assertEqual(R.brand_hit("ZZZ", "", "x", extras=["DOGWIF"]) , None)
        self.assertEqual(R.brand_hit("DOGWIFX", "", "x", extras=["DOGWIF"])[0], "DOGWIF")

    def test_official_mint_not_a_copycat(self):
        bm = R.brand_map()
        official = bm["PUMP"]["_official"]
        self.assertIsNotNone(official)
        self.assertIsNone(R.brand_hit("PUMP", "Pump", official))
        self.assertEqual(R.brand_hit("PUMP", "Pump", "other")[0], "PUMP")

    def test_ccat_copy(self):
        self.assertTrue(R.ccat_hit("CCAT", "", "x", CA))
        self.assertTrue(R.ccat_hit("XCAT", "CostcoCat Inu", "x", CA))
        self.assertTrue(R.ccat_hit("CPUSS", "Costco Pussy", "x", CA))
        self.assertFalse(R.ccat_hit("CCAT", "Costco Cat", CA, CA))
        self.assertFalse(R.ccat_hit("COST", "Costco Wholesale", "x", CA))

    def test_ccat_ticker_clash_vs_name_copy(self):
        cc = R.copycat_reasons({"mint": "x", "symbol": "CCAT", "name": "Crash Cat"}, {}, CA)
        self.assertEqual(cc[0][0], "ccat_ticker")
        cc = R.copycat_reasons({"mint": "x", "symbol": "CCAT", "name": "Costco Cat"}, {}, CA)
        self.assertEqual([k for k, _ in cc], ["ccat"])

    def test_old_ccat_ticker_search_hits_ignored(self):
        R.SOURCES["ds_search"] = lambda q: [{"mint": M["J"], "symbol": "CCAT", "name": "Crash Cat", "liq": 1, "created": NOW - 86400 * 30},
                                            {"mint": M["G"], "symbol": "CCAT", "name": "Costco Cat 2", "liq": 1, "created": NOW - 86400 * 30}]
        cands, _t, _s = R.collect(86400.0, NOW)
        self.assertNotIn(M["J"], cands)
        self.assertIn(M["G"], cands)

    def test_trending_copy(self):
        idx = R.trending_index([{"mint": "T1", "symbol": "WOJAK", "name": "Wojak", "liq": 5}, {"mint": "T2", "symbol": "WOJAK", "name": "", "liq": 50}])
        self.assertEqual(R.trend_hit({"mint": "N", "symbol": "$wojak", "name": ""}, idx)["mint"], "T2")
        self.assertIsNone(R.trend_hit({"mint": "T2", "symbol": "WOJAK"}, idx))
        self.assertIsNone(R.trend_hit({"mint": "N", "symbol": "WO"}, R.trending_index([{"mint": "T", "symbol": "WO"}])))

    def test_rugcheck_copycat_risk(self):
        cc = R.copycat_reasons({"mint": "x", "symbol": "ABC", "name": "Abc"}, {}, CA, facts={"risks": [{"name": "Copycat token"}]})
        self.assertEqual(cc[0][0], "rugcheck")

    def test_risk_rules(self):
        f = facts("A", "A", mint_auth="m", freeze_auth="f", lp_locked=10.0, top10=70.0, creator_pct=15.0, created=NOW - 600)
        sc = {"total": 20}
        flags = R.risk_flags(f, sc, NOW)
        for s in ("mint authority ON", "freeze authority ON", "LP not locked", "top 10 hold 70%", "creator holds 15%", "very new", "safescan 20/100"):
            self.assertTrue(any(s in x for x in flags), s)
        self.assertTrue(R.high_risk(f, sc))
        clean = facts("A", "A", created=NOW - 86400 * 3)
        self.assertEqual(R.risk_flags(clean, {"total": 80}, NOW), [])
        self.assertFalse(R.high_risk(clean, {"total": 80}))
        curve = facts("A", "A", lp_locked=0.0, on_curve=True, top10=60.0)
        self.assertFalse(any("LP" in x for x in R.risk_flags(curve, {"total": 50}, NOW)))


class TestSweep(Base):
    def test_full_sweep(self):
        st = R.run_cycle(None, now=NOW)
        self.assertEqual(st["sources"]["ds_cto"], -1)
        self.assertNotIn(M["K"], self.scans)      # already posted as a Red Flag
        self.assertNotIn(CA, self.scans)          # our own CA is never scanned/flagged
        fl = self.flagged()
        self.assertIn(M["A"], fl)
        self.assertIn(M["B"], fl)
        self.assertIn(M["C"], fl)
        self.assertIn(M["E"], fl)
        self.assertIn(M["F"], fl)
        self.assertNotIn(M["D"], fl)
        self.assertEqual(fl[M["C"]]["copycat"][0][0], "ccat")
        self.assertEqual(fl[M["F"]]["copycat"][0][0], "trending")
        self.assertTrue(any("freeze" in x for x in fl[M["A"]]["risks"]))
        self.assertEqual(st["skipped_posted"], 1)
        # copycats are scanned before plain new tokens
        self.assertLess(self.scans.index(M["A"]), self.scans.index(M["D"]))
        # second sweep: nothing is scanned again (seen dedupe)
        self.scans.clear()
        st2 = R.run_cycle(None, now=NOW + 600)
        self.assertEqual(self.scans, [])
        self.assertEqual(st2["new"], 0)

    def test_budget_overflow_goes_to_pending(self):
        self.conf["copycat_rug_radar"]["max_scans_per_cycle"] = 2
        self.write_cfg()
        st = R.run_cycle(None, now=NOW)
        self.assertEqual(st["scanned"], 2)
        self.assertGreater(st["pending"], 0)
        R.SOURCES["ds_profiles"] = lambda url: []   # gone from the feed, still scanned from pending
        R.SOURCES["gt_new"] = lambda url: []
        before = set(self.scans)
        R.run_cycle(None, now=NOW + 600)
        self.assertTrue(set(self.scans) - before)

    def test_old_plain_tokens_skipped_without_scan(self):
        R.SOURCES["gt_new"] = lambda url: [{"mint": M["J"], "symbol": "OLDY", "name": "Oldy", "created": NOW - 86400 * 5, "liq": 1}]
        R.run_cycle(None, now=NOW)
        self.assertNotIn(M["J"], self.scans)
        self.assertIn(M["J"], R.load_state()["seen"])

    def test_scan_errors_retry_then_give_up(self):
        R.SOURCES["ds_profiles"] = lambda url: [{"chainId": "solana", "tokenAddress": M["J"]}]
        R.SOURCES["gt_new"] = lambda url: []
        R.SOURCES["scan"] = lambda m: ({"sources": [], "errors": ["rugcheck"]}, None)
        for i in range(3):
            R.run_cycle(None, now=NOW + i * 600)
        self.assertIn(M["J"], R.load_state()["seen"])

    def test_caps(self):
        self.conf["copycat_rug_radar"].update({"keep_flagged": 20, "keep_seen": 200, "keep_pending": 10})
        self.write_cfg()
        rows = [{"mint": "Z%043d" % i, "flagged_at": NOW - i, "score": 10} for i in range(50)]
        R.save_flagged(rows, 999)
        R.run_cycle(None, now=NOW)
        self.assertLessEqual(len(R.load_flagged()), 20)
        st = R.load_state()
        st["seen"] = {"S%043d" % i: NOW - i for i in range(500)}
        st["seen"]["OLD"] = NOW - 86400 * 30
        R.save_state(st)
        R.run_cycle(None, now=NOW + 1)
        seen = R.load_state()["seen"]
        self.assertLessEqual(len(seen), 200 + 20)
        self.assertNotIn("OLD", seen)

    def test_never_posts_to_group(self):
        B = FakeBot()
        R.run_cycle(B, now=NOW)
        self.assertFalse([s for s in B.sent if s["chat_id"] in (None, B.CHAT_ID)])


class TestDigest(Base):
    def test_off_by_default(self):
        B = FakeBot()
        R.run_cycle(B, now=NOW)
        self.assertEqual(B.sent, [])

    def test_on_sends_to_admin_only_with_gap(self):
        B = FakeBot(admins=(1,))
        st = R.load_state()
        st["digest"] = {"1": True, "2": True}   # 2 is no longer an admin
        R.save_state(st)
        stats = R.run_cycle(B, now=NOW)
        self.assertEqual(stats["digest_sent"], 1)
        self.assertEqual(B.sent[0]["chat_id"], 1)
        self.assertIn("Radar digest", B.sent[0]["text"])
        self.assertFalse(R.load_state()["digest"].get("2"))   # v4 M3: removed users are dropped
        # within the gap: queued, not sent
        R.SOURCES["gt_new"] = lambda url: [{"mint": M["J"], "symbol": "STARLINK", "name": "Starlink", "created": NOW, "liq": 1}]
        self.facts[M["J"]] = facts("STARLINK", "Starlink")
        R.run_cycle(B, now=NOW + 600)
        self.assertEqual(len(B.sent), 1)
        self.assertIn(M["J"], R.load_state()["digest_queue"])
        R.run_cycle(B, now=NOW + 2400)
        self.assertEqual(len(B.sent), 2)
        self.assertEqual(R.load_state()["digest_queue"], [])


class TestTelegram(Base):
    def pmsg(self, uid=1, chat="private", text="/radar"):
        return {"from": {"id": uid}, "chat": {"id": uid if chat == "private" else -100123, "type": chat}, "text": text, "message_id": 5}

    def cb(self, data, uid=1, chat="private"):
        return {"id": "cb1", "data": data, "from": {"id": uid}, "message": {"message_id": 9, "chat": {"id": uid, "type": chat}}}

    def test_admin_only(self):
        B = FakeBot(admins=(1,))
        self.assertFalse(R.run(B, self.pmsg(uid=7), "", True))
        self.conf["copycat_rug_radar"]["mode"] = "off"
        self.write_cfg()
        self.assertFalse(R.handles("radar"))
        self.assertFalse(R.run(B, self.pmsg(), "", True))
        self.conf["copycat_rug_radar"]["mode"] = "public"   # v3: public = everyone, private chat only
        self.write_cfg()
        self.assertEqual(R.mode(), "public")
        self.assertTrue(R.run(B, self.pmsg(uid=7), "", True))
        self.conf["copycat_rug_radar"]["mode"] = "admins"
        self.write_cfg()

    def test_group_gets_pointer_only(self):
        B = FakeBot()
        R.run_cycle(None, now=NOW)
        self.assertTrue(R.run(B, self.pmsg(chat="supergroup"), "", False))
        self.assertIn("private chat", B.sent[0]["text"])
        self.assertNotIn(M["A"], B.sent[0]["text"])

    def test_screen_and_buttons(self):
        B = FakeBot()
        R.run_cycle(None, now=NOW)
        self.assertTrue(R.run(B, self.pmsg(), "", True))
        out = B.sent[0]
        self.assertIn("Copycat & Rug Radar", out["text"])
        self.assertIn(M["C"], out["text"])
        self.assertNotIn(M["D"], out["text"])
        self.assertLessEqual(len(out["text"]), 4096)
        datas = [b["callback_data"] for row in out["markup"]["inline_keyboard"] for b in row]
        self.assertIn("rradar:dig", datas)
        self.assertTrue(any(d.startswith("rradar:d:") for d in datas))
        self.assertTrue(all(len(d.encode()) <= 64 for d in datas))
        self.assertTrue(any("OFF" in b["text"] for row in out["markup"]["inline_keyboard"] for b in row))
        # copycat of $CCAT is listed first
        first = out["text"].split("\n1. ", 1)[1].split("\n2. ")[0]
        self.assertIn(M["C"], first)

    def test_digest_toggle(self):
        B = FakeBot()
        R.on_callback(B, self.cb("rradar:dig"))
        self.assertTrue(R.load_state()["digest"]["1"])
        R.on_callback(B, self.cb("rradar:dig"))
        self.assertFalse(R.load_state()["digest"].get("1"))   # v4 M3: OFF removes the entry

    def test_draft_saved_never_posted_and_deduped(self):
        B = FakeBot()
        R.run_cycle(None, now=NOW)
        R.on_callback(B, self.cb("rradar:d:" + M["A"]))
        with open(R.DRAFTS_PATH) as f:
            rows = [json.loads(x) for x in f]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["do_not_publish"] and rows[0]["private_draft"])
        txt = rows[0]["text"]
        self.assertTrue(txt.startswith("\U0001F6A9 Red Flag: $GEMINI"))
        self.assertIn("On-chain receipts", txt)
        self.assertIn("freeze authority ON", txt)
        self.assertIn("NFA", txt)
        self.assertNotIn(M["A"], txt)           # public text: short CA only
        self.assertIn(R.short_ca(M["A"]), txt)
        self.assertEqual(B.sent[-1]["chat_id"], 1)   # shown to the admin in DM only
        R.on_callback(B, self.cb("rradar:d:" + M["A"]))
        with open(R.DRAFTS_PATH) as f:
            self.assertEqual(len(f.readlines()), 1)
        self.assertFalse([s for s in B.sent if s["chat_id"] in (None, B.CHAT_ID)])

    def test_draft_refused_for_posted_and_unknown(self):
        B = FakeBot()
        R.on_callback(B, self.cb("rradar:d:" + M["K"]))
        self.assertIn("Already posted", B.acts[-1][2]["text"])
        R.on_callback(B, self.cb("rradar:d:" + M["J"]))
        self.assertIn("no longer", B.acts[-1][2]["text"])
        self.assertFalse(os.path.exists(R.DRAFTS_PATH))

    def test_callback_guards(self):
        B = FakeBot(admins=(1,))
        R.on_callback(B, self.cb("rradar:home", uid=7))
        self.assertIn("admins only", B.acts[-1][2]["text"])
        R.on_callback(B, self.cb("rradar:home", chat="supergroup"))
        self.assertIn("private chat", B.acts[-1][2]["text"])
        R.on_callback(B, self.cb("rradar:bogus"))
        self.assertIn("expired", B.acts[-1][2]["text"])

    def test_sweep_now_rate_limited(self):
        B = FakeBot()
        R.on_callback(B, self.cb("rradar:run"))
        self.assertIn("Sweep started", B.acts[-1][2]["text"])
        self.assertTrue(R.load_state().get("last_run"))
        R.on_callback(B, self.cb("rradar:run"))
        self.assertIn("just ran", B.acts[-1][2]["text"])

    def test_draft_label_safety(self):
        r = {"mint": M["A"], "symbol": "RUGME", "name": "Scam Token", "score": 10, "verdict": "High risk", "copycat": [],
             "flagged_at": NOW, "created": NOW - 100}
        txt = R.draft_text(r, NOW)
        txt = txt.replace(R.DISCLAIMER, "")   # v4 L2: our own fixed disclaimer says "rug pull" on purpose
        self.assertIsNone(TS.BANNED.search(txt.replace("[hidden]", "")))

    def test_drafts_capped(self):
        self.conf["copycat_rug_radar"]["keep_drafts"] = 20
        self.write_cfg()
        for i in range(30):
            R.save_draft({"mint": "Q%043d" % i, "symbol": "Q", "name": "", "flagged_at": NOW}, 1, NOW)
        with open(R.DRAFTS_PATH) as f:
            self.assertEqual(len(f.readlines()), 20)

    def test_redact_and_secret(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        self.assertIsNone(R.redact_for_log("hello"))
        self.assertEqual(R.redact_for_log("/radar " + seed), "/radar [secret removed]")


class TestFetchers(unittest.TestCase):
    def tearDown(self):
        TS.HTTP_IMPL = None

    def test_parsers(self):
        gt = {"data": [{"attributes": {"name": "ABC / SOL", "pool_created_at": "2026-12-30T18:00:00Z", "reserve_in_usd": "1234.5"},
                        "relationships": {"base_token": {"data": {"id": "solana_" + M["A"]}}}},
                       {"attributes": {}, "relationships": {"base_token": {"data": {"id": "solana_bad"}}}}],
              "included": [{"id": "solana_" + M["A"], "attributes": {"symbol": "ABC", "name": "Abc Coin"}}]}
        calls = []

        def fake(url, timeout):
            calls.append(url)
            if "geckoterminal" in url:
                return 200, gt
            if "search" in url:
                return 200, {"pairs": [{"chainId": "solana", "baseToken": {"address": M["B"], "symbol": "CCAT", "name": "Costco Cat"},
                                        "liquidity": {"usd": 10}, "pairCreatedAt": 1_800_000_000_000}, {"chainId": "bsc"}]}
            return 200, [{"chainId": "solana", "tokenAddress": M["C"]}, {"chainId": "base", "tokenAddress": "0x1"}]
        TS.HTTP_IMPL = fake
        rows = R.fetch_gt(R.GT_NEW)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["symbol"], "ABC")
        self.assertAlmostEqual(rows[0]["liq"], 1234.5)
        self.assertTrue(rows[0]["created"] > 1.7e9)
        self.assertEqual(R.fetch_ds_feed(R.DS_FEEDS[0][1]), [{"chainId": "solana", "tokenAddress": M["C"]}])
        s = R.fetch_ds_search("costco cat")
        self.assertEqual(s[0]["mint"], M["B"])
        self.assertIn("costco%20cat", calls[-1])
        TS.HTTP_IMPL = lambda url, timeout: (429, None)
        self.assertIsNone(R.fetch_ds_feed(R.DS_FEEDS[0][1]))

    def test_scan_token_reuses_safescan_and_caches(self):
        seen = {}
        g, ff, sc = TS.gather, TS.facts_from, TS.score
        try:
            TS.gather = lambda kind, addr, hint=None: seen.setdefault("gather", (kind, addr)) and {"x": 1}
            TS.facts_from = lambda d: facts("ABC", "Abc")
            TS.score = lambda f: {"total": 30, "verdict": ("R", "High risk"), "red": []}
            TS.cache_clear()
            f, s = R.scan_token(M["A"])
            self.assertEqual(seen["gather"], ("sol", M["A"]))
            self.assertEqual(s["total"], 30)
            self.assertIsNotNone(TS.cache_get("sol:%s:" % M["A"]))
            TS.facts_from = lambda d: {"unknown_token": True, "sources": []}  # nosec B105 - a flag, not a password
            self.assertIsNone(R.scan_token(M["B"])[1])
        finally:
            TS.gather, TS.facts_from, TS.score = g, ff, sc
            TS.cache_clear()


# ---------------- Kepler #2 review fixes (Dec 30 2026): H1, M1, M2, L1-L8 ----------------
import subprocess  # noqa: E402


class TestReviewFixes(Base):
    def setUp(self):
        super().setUp()
        R._sched.update({"last_attempt": 0.0, "fails": 0, "next_ok": 0.0})
        R._stop.clear()

    def tearDown(self):
        R._stop.clear()
        R._sched.update({"last_attempt": 0.0, "fails": 0, "next_ok": 0.0})

    def dig(self, uid=1):
        return {"id": "c", "data": "rradar:dig", "from": {"id": uid},
                "message": {"message_id": 9, "chat": {"id": uid, "type": "private"}}}

    # H1
    def test_h1_failed_sweep_does_not_retry_every_30s(self):
        calls = []
        orig = R._cycle

        def boom(B, now):
            calls.append(now)
            raise OSError("disk full")
        R._cycle = boom
        try:
            B = FakeBot()
            self.assertEqual(R.loop_tick(B, NOW), "error")
            self.assertEqual(R.loop_tick(B, NOW + 30), "wait")
            self.assertEqual(R.loop_tick(B, NOW + 60), "wait")
            self.assertEqual(R.loop_tick(B, NOW + 599), "wait")
            self.assertEqual(len(calls), 1)
            self.assertEqual(R.loop_tick(B, NOW + 600), "error")        # 1st backoff = interval
            self.assertEqual(len(calls), 2)
            self.assertEqual(R.loop_tick(B, NOW + 600 + 1199), "wait")   # 2nd backoff = 2x interval
            self.assertEqual(len(calls), 2)
            self.assertEqual(R.loop_tick(B, NOW + 600 + 1200), "error")
            self.assertEqual(len(calls), 3)
            self.assertEqual(R._sched["fails"], 3)
            self.assertTrue(any(a == "copycat_rug_radar_backoff" for a, _ in B.logs))
            err = [kw for a, kw in B.logs if a == "copycat_rug_radar_error"][0]
            self.assertIn("disk full", err.get("detail", ""))           # L1: message logged with the type
        finally:
            R._cycle = orig

    def test_h1_backoff_caps_and_success_resets(self):
        self.assertEqual([R.backoff_seconds(600, n) for n in (0, 1, 2, 3, 4, 9)], [600, 600, 1200, 2400, 3600, 3600])
        R._sched.update({"last_attempt": NOW, "fails": 4, "next_ok": NOW + 3600})
        self.assertEqual(R.loop_tick(FakeBot(), NOW + 3600), "swept")
        self.assertEqual(R._sched["fails"], 0)
        self.assertEqual(R.loop_tick(FakeBot(), NOW + 3630), "wait")

    def test_h1_normal_cadence_unchanged(self):
        B = FakeBot()
        self.assertEqual(R.loop_tick(B, NOW), "swept")
        self.assertEqual(R.loop_tick(B, NOW + 300), "wait")
        self.assertEqual(R.loop_tick(B, NOW + 600), "swept")

    # M1
    def _toggle_during_scan(self, B, state):
        real = self.fake_scan

        def slow(m):
            if not state["toggled"]:
                state["toggled"] = True
                R.on_callback(B, self.dig())
            return real(m)
        R.SOURCES["scan"] = slow
        return state

    def test_m1_digest_toggle_on_during_sweep_is_kept(self):
        B = FakeBot()
        state = self._toggle_during_scan(B, {"toggled": False})
        R.run_cycle(B, now=NOW)
        self.assertTrue(state["toggled"])
        self.assertTrue(R.load_state()["digest"].get("1"), "toggle ON during sweep was undone")

    def test_m1_digest_toggle_off_during_sweep_is_kept(self):
        B = FakeBot()
        st = R.load_state()
        st["digest"] = {"1": True}
        R.save_state(st)
        self._toggle_during_scan(B, {"toggled": False})
        R.run_cycle(B, now=NOW)
        self.assertFalse(R.load_state()["digest"].get("1"))

    def test_m1_sweep_results_still_saved(self):
        R.run_cycle(None, now=NOW)
        st = R.load_state()
        self.assertEqual(st["last_run"], NOW)
        self.assertTrue(st["seen"])

    # M2
    def test_m2_draft_headline_for_brand_with_official_mint(self):
        official = R.brand_map()["PUMP"]["_official"]
        self.facts[M["J"]] = facts("PUMP", "Pump Fun 2")
        R.SOURCES["gt_new"] = lambda url: [{"mint": M["J"], "symbol": "PUMP", "name": "Pump Fun 2", "created": NOW - 60, "liq": 5}]
        R.run_cycle(None, now=NOW)
        r = self.flagged()[M["J"]]
        self.assertEqual(r.get("brand_official"), official)
        head = R.draft_text(r, NOW).split("\n")[0]
        self.assertNotIn("no verified official", head)
        self.assertIn("the real token is " + R.short_ca(official), head)
        old = dict(r)   # record saved before this fix: read the official contract from the stored reason
        old.pop("brand_official", None)
        old.pop("brand_label", None)
        self.assertIn("the real token is " + R.short_ca(official), R.draft_text(old, NOW).split("\n")[0])

    def test_m2_brand_without_official_keeps_old_headline(self):
        R.run_cycle(None, now=NOW)
        head = R.draft_text(self.flagged()[M["A"]], NOW).split("\n")[0]   # GEMINI: none official
        self.assertIn("no verified official Solana token", head)

    # L1
    def test_l1_shutdown_stops_quietly_and_keeps_progress(self):
        B = FakeBot()
        real = self.fake_scan

        def scan(m):
            out = real(m)
            if len(self.scans) >= 6:
                R._stop.set()
            return out
        R.SOURCES["scan"] = scan
        res = R.run_cycle(B, now=NOW)
        self.assertTrue(res.get("stopped"))
        self.assertEqual(len(self.scans), 6)
        self.assertFalse([a for a, _ in B.logs if a == "copycat_rug_radar_error"])
        self.assertTrue([a for a, _ in B.logs if a == "copycat_rug_radar_stopped"])
        seen = set(R.load_state()["seen"])
        self.assertGreaterEqual(len(set(self.scans) & seen), 5)
        self.assertNotIn("last_run", R.load_state())
        R._stop.clear()
        done = set(self.scans)
        self.scans.clear()
        R.run_cycle(None, now=NOW + 600)
        self.assertFalse(set(self.scans) & (done & seen))   # finished work is not redone

    def test_l1_shutdown_runtimeerror_logged_as_stopped(self):
        B = FakeBot()

        def scan(m):
            R._stop.set()
            raise RuntimeError("cannot schedule new futures after interpreter shutdown")
        R.SOURCES["scan"] = scan
        res = R.run_cycle(B, now=NOW)
        self.assertTrue(res.get("stopped"))
        self.assertFalse([a for a, _ in B.logs if a == "copycat_rug_radar_error"])

    # L2
    def test_l2_cross_process_lock(self):
        os.makedirs(R.DATA_DIR, exist_ok=True)
        code = ("import fcntl,sys,time\nf=open(sys.argv[1],'a+')\nfcntl.flock(f.fileno(), fcntl.LOCK_EX)\n"
                "print('locked', flush=True)\ntime.sleep(20)\n")
        p = subprocess.Popen([sys.executable, "-c", code, os.path.join(R.DATA_DIR, R.SWEEP_LOCK_NAME)], stdout=subprocess.PIPE)
        try:
            self.assertEqual(p.stdout.readline().strip(), b"locked")
            res = R.run_cycle(None, now=NOW)
            self.assertTrue(res.get("busy") and res.get("locked_elsewhere"))
            self.assertEqual(self.scans, [])
        finally:
            p.kill()
            p.wait()
            p.stdout.close()   # v2 L5
        self.assertNotIn("busy", R.run_cycle(None, now=NOW))

    # L3
    def test_l3_tmp_files_unique_and_stale_cleaned(self):
        import time as _t
        R.run_cycle(None, now=NOW)
        R.save_draft({"mint": M["A"], "symbol": "A", "name": "", "flagged_at": NOW}, 1, NOW)
        names = os.listdir(R.DATA_DIR) + os.listdir(os.path.dirname(R.DRAFTS_PATH))
        self.assertFalse([n for n in names if ".tmp" in n])
        old = os.path.join(R.DATA_DIR, "state.json.tmp999")
        new = os.path.join(R.DATA_DIR, ".flagged.json.abc123.tmp")
        fresh = os.path.join(R.DATA_DIR, "flagged.json.tmp111")
        for p in (old, new, fresh):
            with open(p, "w") as f:
                f.write("{}")
        past = _t.time() - 7200
        os.utime(old, (past, past))
        os.utime(new, (past, past))
        self.assertEqual(R._clean_stale_tmp(), 2)
        self.assertFalse(os.path.exists(old) or os.path.exists(new))
        self.assertTrue(os.path.exists(fresh))

    # L4
    def test_l4_trending_noise_filtered(self):
        idx = R.trending_index([{"mint": "T1", "symbol": "2027", "name": "2027", "liq": 5},
                                {"mint": "T2", "symbol": "Max", "name": "Max", "liq": 5},
                                {"mint": "T3", "symbol": "WOJAK", "name": "Wojak", "liq": 5}])
        self.assertIsNone(R.trend_hit({"mint": "N", "symbol": "2027", "name": "Live Until 2027"}, idx))
        self.assertIsNone(R.trend_hit({"mint": "N", "symbol": "2028", "name": "2028"},
                                      R.trending_index([{"mint": "T", "symbol": "2028", "name": "2028", "liq": 1}])))
        self.assertIsNone(R.trend_hit({"mint": "N", "symbol": "Max", "name": "Pontifex Maximus"}, idx))
        self.assertEqual(R.trend_hit({"mint": "N", "symbol": "WJK", "name": "Wojak"}, idx)["mint"], "T3")  # name matches too
        self.assertEqual(R.trend_hit({"mint": "N", "symbol": "WOJAK", "name": "Other"}, idx)["mint"], "T3")

    # L7
    def test_l7_digest_details(self):
        B = FakeBot(admins=(1,))
        B.is_privileged = lambda msg: (msg.get("from") or {}).get("id") in (1, 5)   # 5 privileged but not in admin_ids
        st = R.load_state()
        st["digest"] = {"5": True}
        R.save_state(st)
        stats = R.run_cycle(B, now=NOW)
        self.assertEqual(stats["digest_sent"], 1)
        self.assertTrue(R.load_state()["digest"]["5"])
        self.assertLessEqual(len(B.sent[0]["text"]), 3900)
        st = R.load_state()   # L7c: nobody subscribed -> queue cleared
        st["digest"] = {}
        st["digest_queue"] = [M["A"], M["B"]]
        R.save_state(st)
        R.run_cycle(B, now=NOW + 600)
        self.assertEqual(R.load_state()["digest_queue"], [])

    def test_l7a_fit_applied(self):
        import inspect
        self.assertIn("fit(text)", inspect.getsource(R.maybe_digest))

    # L8a
    def test_l8a_non_admin_secret_after_radar_deleted_in_group(self):
        import guided_tools
        seed = " ".join(["abandon"] * 11 + ["about"])
        self.assertTrue(R._pasted_secret(seed))
        self.assertFalse(R._pasted_secret(""))
        B = FakeBot(admins=(1,))
        msg = {"from": {"id": 7}, "chat": {"id": -100123, "type": "supergroup"}, "text": "/radar " + seed, "message_id": 5}
        handled = guided_tools.on_command(B, {}, msg, "radar", seed)
        self.assertTrue(handled)
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts), B.acts)
        B2 = FakeBot(admins=(1,))
        self.assertFalse(R.run(B2, msg, seed, False))   # still admins only

    # L5
    def test_l5_trump_melania_official_contracts(self):
        bm = R.brand_map()
        if "TRUMP" not in bm:
            self.skipTest("brand file not updated yet")
        T, ME = "6p6xgHyF7AeE6TZkSmFsko444wqoP15icUSqi2jfGiPN", "FUAfBo2jgks6gB4Z4LfZkqSZgzNucisEHqnNebaRxM1P"
        self.assertEqual(bm["TRUMP"]["_official"], T)
        self.assertEqual(bm["MELANIA"]["_official"], ME)
        self.assertIsNone(R.brand_hit("TRUMP", "Official Trump", T))       # the real token is not a copycat
        self.assertIsNone(R.brand_hit("MELANIA", "Melania Meme", ME))
        cc = R.copycat_reasons({"mint": "x", "symbol": "TRUMP", "name": "Good morning"}, {}, CA)
        self.assertEqual(cc[0][0], "brand")
        self.assertIn("Official Solana contract: " + R.short_ca(T), cc[0][1])
        head = R.draft_text({"mint": M["A"], "symbol": "TRUMP", "name": "Good morning", "copycat": cc,
                             "brand_official": T, "brand_label": "Trump", "flagged_at": NOW}, NOW).splitlines()[0]
        self.assertIn("may be using the Trump name; the real token is " + R.short_ca(T), head)


# ---------------- Kepler #2 v2 re-review notes (Dec 30 2026): v2 L1-L5 ----------------
class TestV2Notes(Base):
    def setUp(self):
        super().setUp()
        R._stop.clear()

    def tearDown(self):
        R._stop.clear()

    # v2 L1
    def test_v2_l1_name_matching_trending_ticker_respects_ticker_rule(self):
        idx = R.trending_index([{"mint": "T2", "symbol": "Max", "name": "Pontifex Maximus", "liq": 5},
                                {"mint": "T4", "symbol": "WIFOUT", "name": "Dogwifhat", "liq": 5}])
        self.assertIsNone(R.trend_hit({"mint": "N", "symbol": "XYZQ", "name": "Max"}, idx))       # 3-letter trending ticker
        self.assertIsNone(R.trend_hit({"mint": "N", "symbol": "XYZQ", "name": "WIF"},
                                      R.trending_index([{"mint": "T5", "symbol": "WIF", "name": "dogwifhat", "liq": 1}])))
        # name equals a trending NAME: fair flag, stays
        self.assertEqual(R.trend_hit({"mint": "N", "symbol": "PM2", "name": "Pontifex Maximus"}, idx)["mint"], "T2")
        # name equals a 4+ letter trending ticker: allowed
        self.assertEqual(R.trend_hit({"mint": "N", "symbol": "ZZZZ", "name": "Wifout"}, idx)["mint"], "T4")
        # name equals an all-digit trending ticker: never
        self.assertIsNone(R.trend_hit({"mint": "N", "symbol": "QQQQ", "name": "2027"},
                                      R.trending_index([{"mint": "T6", "symbol": "2027", "name": "Live Until 2027"}])))
        self.assertIn("symbols", idx)
        self.assertIn("names", idx)

    # v2 L2
    def test_v2_l2_shutdown_runtimeerror_without_stop_flag(self):
        B = FakeBot()

        def scan(m):
            raise RuntimeError("cannot schedule new futures after interpreter shutdown")
        R.SOURCES["scan"] = scan
        self.assertFalse(R._stop.is_set())
        res = R.run_cycle(B, now=NOW)
        self.assertTrue(res.get("stopped"), res)
        self.assertFalse([a for a, _ in B.logs if a == "copycat_rug_radar_error"])
        self.assertTrue([a for a, _ in B.logs if a == "copycat_rug_radar_stopped"])

    def test_v2_l2_other_runtimeerror_still_an_error(self):
        B = FakeBot()

        def scan(m):
            raise RuntimeError("something else")
        R.SOURCES["scan"] = scan
        res = R.run_cycle(B, now=NOW)
        self.assertEqual(res.get("error"), "RuntimeError")

    def test_v2_l2_threading_exit_hook_registered(self):
        import threading
        hooks = getattr(threading, "_threading_atexits", None)
        if hooks is None:
            self.skipTest("no threading atexit list on this Python")
        # threading wraps each hook in a lambda; check ours is registered by its wrapped function
        wrapped = [getattr(h, "__closure__", None) for h in hooks]
        funcs = [c.cell_contents for w in wrapped if w for c in w]
        self.assertTrue(any(f == R._stop.set for f in funcs), "stop hook not registered with threading")

    # v2 L3
    def test_v2_l3_digest_sent_without_holding_io_lock(self):
        B = FakeBot(admins=(1,))
        st = R.load_state()
        st["digest"] = {"1": True}
        R.save_state(st)
        seen = {"free": None, "toggle_ok": None}
        orig = B.send

        def send(text, why, **kw):
            got = R._io_lock.acquire(blocking=False)
            seen["free"] = got
            if got:
                R._io_lock.release()
            # a toggle from another thread must not block while the DM is being sent
            done = []

            def tap():
                R.on_callback(B, {"id": "c", "data": "rradar:dig", "from": {"id": 1},
                                  "message": {"message_id": 9, "chat": {"id": 1, "type": "private"}}})
                done.append(1)
            th = __import__("threading").Thread(target=tap)
            th.start()
            th.join(5)
            seen["toggle_ok"] = bool(done)
            return orig(text, why, **kw)
        B.send = send
        stats = R.run_cycle(B, now=NOW)
        self.assertEqual(stats["digest_sent"], 1)
        self.assertTrue(seen["free"], "digest DM was sent while _io_lock was held")
        self.assertTrue(seen["toggle_ok"], "digest toggle blocked during send")
        after = R.load_state()
        self.assertFalse(after["digest"].get("1"), "toggle OFF during the send was lost")
        self.assertEqual(after["digest_queue"], [])
        self.assertEqual(after["last_digest"], NOW)

    def test_v2_l3_turn_off_non_admin_merged_after_send(self):
        B = FakeBot(admins=(1,))
        st = R.load_state()
        st["digest"] = {"1": True, "2": True}
        R.save_state(st)
        stats = R.run_cycle(B, now=NOW)
        self.assertEqual(stats["digest_sent"], 1)
        after = R.load_state()
        self.assertFalse(after["digest"].get("2"))
        self.assertTrue(after["digest"]["1"])

    def test_v2_l3_gap_keeps_queue(self):
        B = FakeBot(admins=(1,))
        st = R.load_state()
        st["digest"] = {"1": True}
        R.save_state(st)
        R.run_cycle(B, now=NOW)
        R.SOURCES["gt_new"] = lambda url: [{"mint": M["J"], "symbol": "STARLINK", "name": "Starlink", "created": NOW, "liq": 1}]
        self.facts[M["J"]] = facts("STARLINK", "Starlink")
        R.run_cycle(B, now=NOW + 600)
        self.assertIn(M["J"], R.load_state()["digest_queue"])

    # v2 L4
    def test_v2_l4_stopped_sweep_queues_new_flags_for_digest(self):
        B = FakeBot()
        st = R.load_state()
        st["digest"] = {"1": True}
        R.save_state(st)
        real = self.fake_scan

        def scan(m):
            out = real(m)
            if len(self.scans) >= 6:
                R._stop.set()
            return out
        R.SOURCES["scan"] = scan
        res = R.run_cycle(B, now=NOW)
        self.assertTrue(res.get("stopped"))
        flagged = set(self.flagged())
        q = R.load_state()["digest_queue"]
        self.assertTrue(flagged, "expected some flags before the stop")
        self.assertTrue(flagged <= set(q), (flagged, q))
        self.assertLessEqual(len(q), 50)
        self.assertTrue(R.load_state()["digest"]["1"])

    def test_v2_l4_stopped_sweep_no_queue_without_subscribers(self):
        B = FakeBot()
        real = self.fake_scan

        def scan(m):
            out = real(m)
            if len(self.scans) >= 6:
                R._stop.set()
            return out
        R.SOURCES["scan"] = scan
        R.run_cycle(B, now=NOW)
        self.assertEqual(R.load_state().get("digest_queue") or [], [])

    # v2 INFO
    def test_v2_info_files_keep_0644(self):
        self.test_v4_m4_state_and_drafts_are_0600()

    def test_v4_m4_state_and_drafts_are_0600(self):
        import stat
        R.run_cycle(None, now=NOW)
        R.save_draft({"mint": M["A"], "symbol": "A", "name": "", "flagged_at": NOW}, 1, NOW)
        for p in (R.STATE_PATH, R.DRAFTS_PATH):
            self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600, p)   # v4 M4
        self.assertEqual(stat.S_IMODE(os.stat(R.FLAGGED_PATH).st_mode), 0o644, R.FLAGGED_PATH)


# ---------------- v3: /radar public (Dec 30 2026) ----------------
class TestPublicMode(Base):
    def pmsg(self, uid=7, chat="private", text="/radar"):
        return {"from": {"id": uid}, "chat": {"id": uid if chat == "private" else -100123, "type": chat}, "text": text, "message_id": 5}

    def cb(self, data, uid=7, chat="private"):
        return {"id": "cb1", "data": data, "from": {"id": uid}, "message": {"message_id": 9, "chat": {"id": uid, "type": chat}}}

    def set_mode(self, m):
        self.conf["copycat_rug_radar"]["mode"] = m
        self.write_cfg()

    def test_public_member_can_use_radar_in_private(self):
        self.set_mode("public")
        B = FakeBot(admins=(1,))
        R.run_cycle(None, now=NOW)
        self.assertTrue(R.run(B, self.pmsg(uid=7), "", True))
        out = B.sent[-1]
        self.assertIn("Copycat & Rug Radar", out["text"])
        self.assertNotIn("(admins only)", out["text"])
        self.assertNotIn("Admins only.", out["text"])
        self.assertIn(M["C"], out["text"])

    def test_public_group_gets_pointer_only(self):
        self.set_mode("public")
        B = FakeBot(admins=(1,))
        R.run_cycle(None, now=NOW)
        self.assertTrue(R.run(B, self.pmsg(uid=7, chat="supergroup"), "", False))
        self.assertIn("private chat", B.sent[-1]["text"])
        self.assertNotIn("admins only", B.sent[-1]["text"])
        self.assertNotIn(M["A"], B.sent[-1]["text"])
        self.assertNotIn(M["C"], B.sent[-1]["text"])

    def test_public_member_callbacks_private_only(self):
        self.set_mode("public")
        B = FakeBot(admins=(1,))
        R.run_cycle(None, now=NOW)
        R.on_callback(B, self.cb("rradar:home"))
        self.assertTrue(any(a[0] == "editMessageText" for a in B.acts))
        R.on_callback(B, self.cb("rradar:dig"))
        self.assertTrue(R.load_state()["digest"].get("7"))
        R.on_callback(B, self.cb("rradar:d:" + M["A"]))   # v4 M1: members can no longer draft
        self.assertIn("admins only", B.acts[-1][2]["text"])
        self.assertFalse(os.path.exists(R.DRAFTS_PATH))
        R.on_callback(B, self.cb("rradar:d:" + M["A"], uid=1))   # an admin still can
        with open(R.DRAFTS_PATH) as f:
            rows = [json.loads(x) for x in f]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["do_not_publish"] and rows[0]["private_draft"])
        self.assertEqual(B.sent[-1]["chat_id"], 1)
        R.on_callback(B, self.cb("rradar:home", chat="supergroup"))
        self.assertIn("private chat", B.acts[-1][2]["text"])
        self.assertFalse([s for s in B.sent if s["chat_id"] in (None, B.CHAT_ID)])

    def test_public_member_digest_kept_on(self):
        self.set_mode("public")
        B = FakeBot(admins=(1,))
        st = R.load_state()
        st["digest"] = {"7": True}
        R.save_state(st)
        stats = R.run_cycle(B, now=NOW)
        self.assertEqual(stats["digest_sent"], 1)
        self.assertEqual(B.sent[-1]["chat_id"], 7)
        self.assertTrue(R.load_state()["digest"]["7"])
        self.assertNotIn("Admins only.", B.sent[-1]["text"])

    def test_admins_mode_still_blocks_members(self):
        self.set_mode("admins")
        B = FakeBot(admins=(1,))
        self.assertFalse(R.run(B, self.pmsg(uid=7), "", True))
        R.on_callback(B, self.cb("rradar:home"))
        self.assertIn("admins only", B.acts[-1][2]["text"])
        st = R.load_state()
        st["digest"] = {"7": True, "1": True}
        R.save_state(st)
        R.run_cycle(B, now=NOW)
        self.assertFalse(R.load_state()["digest"].get("7"))

    def test_off_blocks_everyone(self):
        self.set_mode("off")
        B = FakeBot(admins=(1,))
        self.assertFalse(R.run(B, self.pmsg(uid=1), "", True))
        self.assertFalse(R.run(B, self.pmsg(uid=7), "", True))

    def test_public_menu_button_visible_to_members(self):
        import free_tools_menu as FM
        if not hasattr(FM, "_hide_admins_only_rug_radar"):
            self.skipTest("menu helper missing")
        self.set_mode("public")
        old = getattr(FM.VIEWER, "info", None)
        try:
            FM.VIEWER.info = {"private": True, "admin": False}
            self.assertFalse(FM._hide_admins_only_rug_radar())
            FM.VIEWER.info = {"private": False, "admin": False}
            self.assertTrue(FM._hide_admins_only_rug_radar())   # group menu: still hidden, list stays in DM
            self.set_mode("admins")
            FM.VIEWER.info = {"private": True, "admin": False}
            self.assertTrue(FM._hide_admins_only_rug_radar())
            FM.VIEWER.info = {"private": True, "admin": True}
            self.assertFalse(FM._hide_admins_only_rug_radar())
        finally:
            FM.VIEWER.info = old


if __name__ == "__main__":
    unittest.main()


# ---------------- v4: Kepler #2 v3 review fixes (Dec 30 2026) ----------------
class TestV4Fixes(Base):
    def pmsg(self, uid=7, chat="private", text="/radar"):
        return {"from": {"id": uid}, "chat": {"id": uid if chat == "private" else -100123, "type": chat}, "text": text, "message_id": 5}

    def cb(self, data, uid=7, chat="private"):
        return {"id": "cb1", "data": data, "from": {"id": uid}, "message": {"message_id": 9, "chat": {"id": uid, "type": chat}}}

    def set_cfg(self, **kw):
        self.conf["copycat_rug_radar"].update(kw)
        self.write_cfg()

    @staticmethod
    def buttons(markup):
        return [b["callback_data"] for row in (markup or {}).get("inline_keyboard", []) for b in row]

    # M1 + L1
    def test_v4_m1_member_cannot_draft_or_sweep(self):
        self.set_cfg(mode="public")
        B = FakeBot(admins=(1,))
        R.run_cycle(None, now=NOW)
        R.save_draft({"mint": M["B"], "symbol": "B", "name": "", "flagged_at": NOW}, 1, NOW)
        R.on_callback(B, self.cb("rradar:d:" + M["A"], uid=7))
        self.assertIn("admins only", B.acts[-1][2]["text"])
        with open(R.DRAFTS_PATH) as f:
            rows = [json.loads(x) for x in f]
        self.assertEqual([r["mint"] for r in rows], [M["B"]])   # admin draft untouched
        self.assertFalse([s for s in B.sent if s["why"] == "radar:draft"])
        R._last_manual[0] = 0.0
        R.on_callback(B, self.cb("rradar:run", uid=7))
        self.assertIn("admins only", B.acts[-1][2]["text"])
        self.assertEqual(R._last_manual[0], 0.0)

    def test_v4_m1_member_screen_hides_admin_buttons(self):
        self.set_cfg(mode="public")
        B = FakeBot(admins=(1,))
        R.run_cycle(None, now=NOW)
        R.run(B, self.pmsg(uid=7), "", True)
        datas = self.buttons(B.sent[-1]["markup"])
        self.assertFalse([d for d in datas if d.startswith("rradar:d:")])
        self.assertNotIn("rradar:run", datas)
        self.assertIn("rradar:home", datas)
        self.assertIn("rradar:dig", datas)
        self.assertNotIn("Draft", B.sent[-1]["text"])
        R.run(B, self.pmsg(uid=1), "", True)
        datas = self.buttons(B.sent[-1]["markup"])
        self.assertTrue([d for d in datas if d.startswith("rradar:d:")])
        self.assertIn("rradar:run", datas)

    def test_v4_m1_member_draft_flood_cannot_evict_admin_drafts(self):
        self.set_cfg(mode="public", keep_drafts=20)
        B = FakeBot(admins=(1,))
        R.run_cycle(None, now=NOW)
        R.save_draft({"mint": M["B"], "symbol": "B", "name": "", "flagged_at": NOW}, 1, NOW)
        for i in range(30):
            R.on_callback(B, self.cb("rradar:d:" + M["A"], uid=100 + i))
        with open(R.DRAFTS_PATH) as f:
            self.assertEqual([json.loads(x)["mint"] for x in f], [M["B"]])

    # M2
    def test_v4_m2_user_cooldown_on_command_and_buttons(self):
        self.set_cfg(mode="public", user_cooldown_seconds=3)
        B = FakeBot(admins=(1,))
        R.run_cycle(None, now=NOW)
        for _ in range(25):
            R.run(B, self.pmsg(uid=7), "", True)
        self.assertEqual(len(B.sent), 1)
        for _ in range(25):
            R.on_callback(B, self.cb("rradar:home", uid=7))
        self.assertFalse([a for a in B.acts if a[0] == "editMessageText"])
        self.assertIn("wait", B.acts[-1][2]["text"])
        R.run(B, self.pmsg(uid=8), "", True)   # another user is not blocked
        self.assertEqual(len(B.sent), 2)

    def test_v4_m2_group_pointer_shared_cooldown(self):
        self.set_cfg(mode="public", group_pointer_cooldown_seconds=30)
        B = FakeBot(admins=(1,))
        for uid in range(10, 35):
            R.run(B, self.pmsg(uid=uid, chat="supergroup"), "", False)
        self.assertEqual(len(B.sent), 1)
        self.assertIn("private chat", B.sent[0]["text"])

    def test_v4_m2_secret_checked_before_cooldown(self):
        self.set_cfg(mode="admins", user_cooldown_seconds=30)
        B = FakeBot(admins=(1,))
        R.run(B, self.pmsg(uid=1), "", True)
        seed = " ".join(["abandon"] * 11 + ["about"])
        R.run(B, self.pmsg(uid=1, text="/radar " + seed), seed, True)
        self.assertTrue(any("STOP" in s["text"] for s in B.sent), [s["text"][:40] for s in B.sent])

    def test_v4_run_trusts_message_chat_type(self):
        B = FakeBot(admins=(1,))
        R.run_cycle(None, now=NOW)
        R.run(B, self.pmsg(uid=1, chat="supergroup"), "", True)   # dispatcher says private, message says group
        self.assertIn("private chat", B.sent[-1]["text"])
        self.assertNotIn(M["A"], B.sent[-1]["text"])

    # M3 + L3
    def test_v4_m3_subscriber_cap_and_off_removes_entry(self):
        self.set_cfg(mode="public", max_digest_subscribers=2)
        B = FakeBot(admins=(1,))
        for uid in (7, 8, 9):
            R.on_callback(B, self.cb("rradar:dig", uid=uid))
        d = R.load_state()["digest"]
        self.assertEqual(sorted(d), ["7", "8"])
        self.assertIn("full", B.acts[-1][2]["text"])
        R.on_callback(B, self.cb("rradar:dig", uid=7))
        self.assertEqual(sorted(R.load_state()["digest"]), ["8"])

    def test_v4_m3_sends_are_paced_and_batched(self):
        self.set_cfg(mode="public", digest_batch_per_sweep=5, digest_send_gap_seconds=0.1)
        B = FakeBot(admins=(1,))
        st = R.load_state()
        st["digest"] = {str(u): True for u in range(100, 112)}
        R.save_state(st)
        naps = []
        old = R.SLEEP
        R.SLEEP = lambda s: naps.append(s)
        try:
            stats = R.run_cycle(B, now=NOW)
            self.assertEqual(stats["digest_sent"], 5)
            self.assertEqual(len(naps), 4)
            self.assertTrue(R.load_state().get("digest_round"))
            R.run_cycle(B, now=NOW + 600)    # continues the round even inside the 30 min gap
            R.run_cycle(B, now=NOW + 1200)
        finally:
            R.SLEEP = old
        ids = [s["chat_id"] for s in B.sent if s["why"] == "radar_digest"]
        self.assertEqual(sorted(ids), list(range(100, 112)))   # everyone once, nobody twice
        self.assertIsNone(R.load_state().get("digest_round"))

    def test_v4_m3_stops_sending_when_switched_off(self):
        self.set_cfg(mode="public")
        B = FakeBot(admins=(1,))
        st = R.load_state()
        st["digest"] = {str(u): True for u in range(100, 106)}
        R.save_state(st)
        orig = B.send

        def send(text, why, **kw):
            res = orig(text, why, **kw)
            if why == "radar_digest":
                self.set_cfg(mode="off")
            return res
        B.send = send
        R.run_cycle(B, now=NOW)
        self.assertEqual(len([s for s in B.sent if s["why"] == "radar_digest"]), 1)

    def test_v4_l3_429_not_counted_and_retry_after_honored(self):
        B = FakeBot(admins=(1,))
        st = R.load_state()
        st["digest"] = {"1": True}
        R.save_state(st)
        orig = B.send
        B.send = lambda text, why, **kw: {"ok": False, "error_code": 429, "parameters": {"retry_after": 90}}
        stats = R.run_cycle(B, now=NOW)
        self.assertEqual(stats["digest_sent"], 0)
        self.assertTrue(R.load_state()["digest_queue"])
        B.send = orig
        R.run_cycle(B, now=NOW + 60)     # still inside retry_after
        self.assertEqual(B.sent, [])
        R.run_cycle(B, now=NOW + 120)
        self.assertEqual([s["chat_id"] for s in B.sent], [1])
        self.assertEqual(R.load_state()["digest_queue"], [])

    def test_v4_l3_403_unsubscribes(self):
        self.set_cfg(mode="public")
        B = FakeBot(admins=(1,))
        st = R.load_state()
        st["digest"] = {"7": True, "8": True}
        R.save_state(st)
        orig = B.send

        def send(text, why, **kw):
            if kw.get("chat_id") == 7:
                return {"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked by the user"}
            return orig(text, why, **kw)
        B.send = send
        R.run_cycle(B, now=NOW)
        d = R.load_state()["digest"]
        self.assertNotIn("7", d)
        self.assertTrue(d["8"])

    def test_v4_l3_turn_off_during_round_skips_that_user(self):
        self.set_cfg(mode="public")
        B = FakeBot(admins=(1,))
        st = R.load_state()
        st["digest"] = {"7": True, "8": True}
        R.save_state(st)
        orig = B.send

        def send(text, why, **kw):
            res = orig(text, why, **kw)
            if kw.get("chat_id") == 7:
                with R._io_lock:
                    s2 = R.load_state()
                    s2["digest"].pop("8", None)
                    R.save_state(s2)
            return res
        B.send = send
        R.run_cycle(B, now=NOW)
        self.assertEqual([s["chat_id"] for s in B.sent if s["why"] == "radar_digest"], [7])

    # M4
    def test_v4_m4_existing_0644_files_tightened_even_with_umask(self):
        import stat
        old = os.umask(0)
        try:
            R.run_cycle(None, now=NOW)
            R.save_draft({"mint": M["A"], "symbol": "A", "name": "", "flagged_at": NOW}, 1, NOW)
            for p in (R.STATE_PATH, R.DRAFTS_PATH):
                os.chmod(p, 0o644)
            R.load_state()
            R._load_drafts()
            for p in (R.STATE_PATH, R.DRAFTS_PATH):
                self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600, p)
            R.save_state(R.load_state())
            R.save_draft({"mint": M["B"], "symbol": "B", "name": "", "flagged_at": NOW}, 1, NOW)
            for p in (R.STATE_PATH, R._state_bak(), R.DRAFTS_PATH):
                self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600, p)
        finally:
            os.umask(old)
        self.assertFalse([n for n in os.listdir(R.DATA_DIR) if n.endswith(".tmp")])

    # L2
    def test_v4_l2_wording_is_not_definite(self):
        B = FakeBot(admins=(1,))
        R.run_cycle(None, now=NOW)
        text, _m = R.screen(1)
        self.assertIn("not proof of copying or of a rug pull", text)
        self.assertIn("does not mean a coin is safe", text)
        self.assertNotIn("Copies the", text)
        rec = R.load_flagged()[0]
        d = R.draft_text(rec, NOW)
        self.assertIn("not proof of copying or of a rug pull", d)
        self.assertNotIn("launched later", R.draft_text({"mint": M["F"], "symbol": "WOJAK", "name": "Wojak Two",
                                                        "copycat": [["trending", "x"]], "flagged_at": NOW}, NOW))
        self.assertIn("shares a ticker or name with a trending coin", R.draft_text(
            {"mint": M["F"], "symbol": "WOJAK", "name": "Wojak Two", "copycat": [["trending", "x"]], "flagged_at": NOW}, NOW))
        st = R.load_state()
        st["digest"] = {"1": True}
        R.save_state(st)
        R.run_cycle(B, now=NOW + 10)
        dg = [s for s in B.sent if s["why"] == "radar_digest"]
        if dg:
            self.assertIn("not proof of copying or of a rug pull", dg[0]["text"])

    # L4
    def test_v4_l4_damaged_state_is_not_overwritten(self):
        R.run_cycle(None, now=NOW)
        st = R.load_state()
        st["digest"] = {"1": True}
        R.save_state(st)          # backup now holds the subscription
        R.save_state(R.load_state())
        with open(R.STATE_PATH, "w") as f:
            f.write("{not json")
        os.remove(R._state_bak())
        with self.assertRaises(R.StateCorrupt):
            R.save_state({"seen": {}})
        with open(R.STATE_PATH) as f:
            self.assertEqual(f.read(), "{not json")
        B = FakeBot(admins=(1,))
        self.assertTrue(R.run(B, self.pmsg(uid=1), "", True))
        self.assertIn("can't be loaded", B.sent[-1]["text"])
        R.on_callback(B, self.cb("rradar:dig", uid=1))
        self.assertIn("went wrong", B.acts[-1][2]["text"])
        with open(R.STATE_PATH) as f:
            self.assertEqual(f.read(), "{not json")

    def test_v4_l4_damaged_state_recovers_from_backup(self):
        R.run_cycle(None, now=NOW)
        st = R.load_state()
        st["digest"] = {"1": True}
        R.save_state(st)
        R.save_state(R.load_state())
        with open(R.STATE_PATH, "w") as f:
            f.write("garbage")
        self.assertTrue(R.load_state()["digest"].get("1"))
        R.save_state(R.load_state())
        self.assertTrue(R.load_state()["digest"].get("1"))
        self.assertTrue(os.path.exists(R.STATE_PATH + ".corrupt"))
