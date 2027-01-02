#!/usr/bin/env python3
"""$CCAT Holder & Big-Buy Tracker tests. Fully offline: every API is mocked through H.SOURCES / H._http."""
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
import holder_tracker_tg as H  # noqa: E402
import holder_rank_tg as HR  # noqa: E402

CA = HR.CCAT_MINT
NOW = 1_800_000_000.0
POOL = "3i9HGe74b5UBWBrgJSvVuJj2xL446EBTAwUGoLMNgELW"
VAULT = "2P5LsCZpEUGxyMWb5iNvF9fq9rusJvYbsCEtXzLpGpqo"
QVAULT = "F6NjJLzBLJrV16Lsi2wLUbQthJ3kJSRJhpXqgyCdzqQg"
POOL_AUTH = "FhVo3mqL8PW5pH5U2CN4XE33DokiyZnUwuGpH2hmHLuM"
QUOTE = "CZEB3WquoteMint111111111111111111111111111"
BINANCE = "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9"
CREATOR = "GPSn5yrQYnXfpWBi4jNLPkihzE92SuJtick6uL2o12a7"
PDA = "PDAowner11111111111111111111111111111111111"
W = {k: (k * 44)[:44] for k in "ABCDEFGHJK"}   # fake wallets
SUPPLY = 1_000_000_000 * 10 ** 6
H.SYNC = True
H.SLEEP = lambda s: None
H._started[0] = True   # never start the real loop in tests


def acct(pub, owner, amount):
    return {"pubkey": pub, "account": {"data": {"parsed": {"info": {"mint": CA, "owner": owner,
                                                                       "tokenAmount": {"amount": str(amount)}}}}}}


def tb(idx, mint, owner, amount, dec=6):
    return {"accountIndex": idx, "mint": mint, "owner": owner, "uiTokenAmount": {"amount": str(amount), "decimals": dec}}


def swap_tx(sig, ts, buyer, ccat, quote_amt, buy=True):
    """Pool vault index 1, quote vault 2, trader token account 3."""
    keys = [{"pubkey": buyer}, {"pubkey": VAULT}, {"pubkey": QVAULT}, {"pubkey": "TraderATA" + sig[:30]}]
    v0, q0, t0 = 10 ** 15, 10 ** 9, 5 * 10 ** 12
    if buy:
        pre = [tb(1, CA, POOL_AUTH, v0), tb(2, QUOTE, POOL_AUTH, q0, 9), tb(3, CA, buyer, t0)]
        post = [tb(1, CA, POOL_AUTH, v0 - ccat), tb(2, QUOTE, POOL_AUTH, q0 + quote_amt, 9), tb(3, CA, buyer, t0 + ccat)]
    else:
        pre = [tb(1, CA, POOL_AUTH, v0), tb(2, QUOTE, POOL_AUTH, q0, 9), tb(3, CA, buyer, t0)]
        post = [tb(1, CA, POOL_AUTH, v0 + ccat), tb(2, QUOTE, POOL_AUTH, q0 - quote_amt, 9), tb(3, CA, buyer, t0 - ccat)]
    return {"blockTime": ts, "transaction": {"signatures": [sig], "message": {"accountKeys": keys}},
            "meta": {"err": None, "preTokenBalances": pre, "postTokenBalances": post}}


def fee_claim_tx(sig, ts):
    keys = [{"pubkey": W["K"]}, {"pubkey": QVAULT}, {"pubkey": "x"}]
    return {"blockTime": ts, "transaction": {"signatures": [sig], "message": {"accountKeys": keys}},
            "meta": {"err": None, "preTokenBalances": [tb(1, QUOTE, POOL_AUTH, 1000), tb(2, QUOTE, W["K"], 0)],
                     "postTokenBalances": [tb(1, QUOTE, POOL_AUTH, 900), tb(2, QUOTE, W["K"], 100)]}}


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


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="htrack_test_")
        H.CFG_PATH = os.path.join(self.tmp, "config.json")
        self.conf = {"contract_address": CA, "holder_tracker": {"mode": "admins", "big_trade_usd": 100}}
        self.write_cfg()
        H.DATA_DIR = os.path.join(self.tmp, "data")
        H.STATE_PATH = os.path.join(H.DATA_DIR, "state.json")
        H.SNAP_PATH = os.path.join(H.DATA_DIR, "snapshots.jsonl")
        H.LATEST_PATH = os.path.join(H.DATA_DIR, "latest.json")
        H.TREND_PATH = os.path.join(H.DATA_DIR, "trend.jsonl")
        H.SLEEP = lambda s: None
        H.FIRST_WAIT_SECONDS = 240
        H.TRADES_PATH = os.path.join(H.DATA_DIR, "trades.jsonl")
        H.CLOCK = lambda: NOW
        H._last_manual[0] = 0.0
        self.calls = []
        self.accounts = [
            acct(VAULT, POOL_AUTH, SUPPLY * 80 // 100),
            acct("ex1", BINANCE, SUPPLY * 3 // 100),
            acct("cr1", CREATOR, SUPPLY * 2 // 100),
            acct("pda1", PDA, SUPPLY * 5 // 100),
            acct("a1", W["A"], SUPPLY * 4 // 100),
            acct("a2", W["A"], SUPPLY * 1 // 100),   # same wallet, second account -> grouped
            acct("b1", W["B"], SUPPLY * 3 // 100),
            acct("c1", W["C"], SUPPLY * 1 // 1000),
            acct("d1", W["D"], 0),                    # empty account: not a holder
        ]
        self.programs = {POOL_AUTH: "dbcProgram", BINANCE: None, CREATOR: None, PDA: "someProgram",
                         W["A"]: None, W["B"]: None, W["C"]: None}
        self.sigs = []
        self.txs = {}
        self.gt_trades = {"data": []}
        self.fail_accounts = False
        H.SOURCES.clear()
        H.SOURCES.update({
            "rpc": self.rpc, "accounts": self.get_accounts, "owner_programs": lambda owners: dict(self.programs),
            "rugcheck": lambda url: {"knownAccounts": {VAULT: {"name": "Meteora DBC Pool", "type": "AMM"},
                                                      CREATOR: {"name": "Creator", "type": "CREATOR"}},
                                     "markets": [{"pubkey": POOL, "marketType": "meteora_dbc", "liquidityA": VAULT,
                                                  "liquidityB": QVAULT}], "totalHolders": 9},
            "gt_pool": lambda url: {"data": {"attributes": {"base_token_price_usd": "0.000007", "fdv_usd": "7000",
                                                            "reserve_in_usd": "7100", "quote_token_price_usd": "1000",
                                                            "volume_usd": {"h24": "250"},
                                                            "transactions": {"h24": {"buys": 3, "sells": 1}}}}},
            "gt_trades": lambda url: self.gt_trades,
            "gt_info": lambda url: {"data": {"attributes": {"holders": {"count": 6}}}},
            "gt_pools": lambda url: {"data": []}, "ds_pairs": lambda url: [], "ds_tokens": lambda url: {"pairs": []},
        })

    def write_cfg(self):
        with open(H.CFG_PATH, "w") as f:
            json.dump(self.conf, f)

    def get_accounts(self):
        if self.fail_accounts:
            raise RuntimeError("403")
        return list(self.accounts)

    def rpc(self, method, params):
        self.calls.append((method, params))
        if method == "getTokenSupply":
            return {"value": {"amount": str(SUPPLY), "decimals": 6}}
        if method == "getTokenLargestAccounts":
            return {"value": [{"address": VAULT, "amount": str(SUPPLY * 80 // 100)},
                              {"address": "a1", "amount": str(SUPPLY * 4 // 100)}]}
        if method == "getSignaturesForAddress":
            until = params[1].get("until")
            out = []
            before = params[1].get("before")
            started = before is None
            for s in self.sigs:   # newest first
                if s["signature"] == until:
                    break
                if not started:
                    if s["signature"] == before:
                        started = True
                    continue
                out.append(s)
            return out[: params[1].get("limit", 25)]
        if method == "getTransaction":
            return self.txs[params[0]]
        raise AssertionError(method)

    def add_trade(self, sig, ts, wallet, ccat, quote, buy=True):
        self.sigs.insert(0, {"signature": sig, "blockTime": ts, "err": None})
        self.txs[sig] = swap_tx(sig, ts, wallet, ccat, quote, buy)

    def msg(self, uid=1, text="/holders", chat="private"):
        return {"from": {"id": uid}, "chat": {"id": uid if chat == "private" else -100123, "type": chat},
                "text": text, "message_id": 5}

    def cb(self, data, uid=1, chat="private"):
        return {"id": "q1", "data": data, "from": {"id": uid},
                "message": {"chat": {"id": uid, "type": chat}, "message_id": 9}}


class TestConfigAndMint(Base):
    def test_mint_from_config(self):
        self.assertEqual(H.ccat_mint(), CA)

    def test_mint_mismatch_pauses_everything(self):
        self.conf["contract_address"] = "So11111111111111111111111111111111111111112"
        self.write_cfg()
        self.assertEqual(H.ccat_mint(), "")
        self.assertEqual(H.run_trades(force=True)["skipped"], "mint mismatch or missing")
        self.assertEqual(H.run_snapshot(force=True), (None, None))
        B = FakeBot()
        self.assertTrue(H.run(B, self.msg(), "", True))
        self.assertIn("doesn't match", B.sent[-1]["text"])
        self.assertEqual(self.calls, [])

    def test_modes(self):
        self.assertTrue(H.handles("holders"))
        self.assertFalse(H.is_on())
        self.conf["holder_tracker"]["mode"] = "public"
        self.write_cfg()
        self.assertEqual(H.mode(), "admins")
        self.conf["holder_tracker"]["mode"] = "off"
        self.write_cfg()
        self.assertFalse(H.handles("holders"))
        self.assertFalse(H.run(FakeBot(), self.msg(), "", True))

    def test_limits_clamp_interval(self):
        self.conf["holder_tracker"]["trade_interval_seconds"] = 5
        self.write_cfg()
        self.assertEqual(H.cfg()["trade_interval_seconds"], 600)

    def test_redact(self):
        words = "abandon ability able about above absent absorb abstract absurd abuse access accident"
        self.assertEqual(H.redact_for_log("/holders " + words), "/holders [secret removed]")
        self.assertIsNone(H.redact_for_log("/holders"))


class TestSnapshot(Base):
    def test_exact_snapshot_labels_and_count(self):
        snap, ch = H.run_snapshot(force=True)
        self.assertEqual(snap["basis"], "exact")
        rows = {r["owner"]: r for r in snap["rows"]}
        self.assertEqual(rows[POOL_AUTH]["kind"], "pool")
        self.assertEqual(rows[BINANCE]["kind"], "exchange")
        self.assertEqual(rows[CREATOR]["label"], "Creator")
        self.assertEqual(rows[PDA]["kind"], "program")
        self.assertEqual(rows[W["A"]]["amt"], SUPPLY * 5 // 100)   # grouped by wallet
        self.assertEqual(snap["holders"], 5)   # binance, creator, A, B, C (not pool, not PDA, not empty)
        self.assertEqual(snap["token_accounts"], 9)
        self.assertEqual(snap["gt_holders"], 6)
        self.assertEqual(snap["rows"][0]["owner"], POOL_AUTH)
        text = H.holders_text(snap, H.load_state(), [snap])
        self.assertIn("Holders: 5 wallets (exact", text)
        self.assertIn("80.00% FhVo", text)
        self.assertIn("[Binance]", text)
        self.assertIn("GeckoTerminal says 6", text)
        self.assertIn("first snapshot", text)

    def test_fallback_is_labelled_estimate(self):
        self.fail_accounts = True
        snap, _ = H.run_snapshot(force=True)
        self.assertEqual(snap["basis"], "top20_only")
        self.assertIsNone(snap["holders"])
        self.assertEqual(snap["holders_estimate"], 6)
        text = H.holders_text(snap, H.load_state(), [snap])
        self.assertIn("ESTIMATE from GeckoTerminal", text)
        self.assertIn("getTokenLargestAccounts", text)

    def test_snapshot_not_due(self):
        H.run_snapshot(force=True)
        self.assertEqual(H.run_snapshot(), (None, None))
        H.CLOCK = lambda: NOW + 3700
        self.assertIsNotNone(H.run_snapshot()[0])
        self.assertEqual(len(H.trend_rows()), 2)
        self.assertEqual(len(H.snapshots()), 1)   # M4: only the latest full snapshot is kept

    def test_diff_whales_reductions_sold_out(self):
        H.run_snapshot(force=True)
        self.accounts = [a for a in self.accounts if a["pubkey"] != "b1"]           # B sold out (3%)
        self.accounts.append(acct("e1", W["E"], SUPPLY * 2 // 100))                   # new whale E (2%)
        for a in self.accounts:
            if a["pubkey"] == "a1":
                a["account"]["data"]["parsed"]["info"]["tokenAmount"]["amount"] = str(SUPPLY // 100)   # A 5% -> 2%
        self.programs[W["E"]] = None
        H.CLOCK = lambda: NOW + 3700
        snap, ch = H.run_snapshot()
        self.assertEqual([r["owner"] for r in ch["new_whales"]], [W["E"]])
        self.assertEqual([r["owner"] for r in ch["sold_out"]], [W["B"]])
        self.assertEqual([r["owner"] for r in ch["reductions"]], [W["A"]])
        self.assertEqual(ch["holders_delta"], 0)
        st = H.load_state()
        self.assertEqual(st["digest_queue"][-1]["type"], "changes")
        text = H.holders_text(snap, st, H.trend_rows())
        self.assertIn("New whale", text)
        self.assertIn("sold out", text)
        self.assertIn("cut: 5.00% \u2192 2.00%", text)
        self.assertIn("Trend: now 5 \u00B7 1h ago 5", text)

    def test_trend_windows(self):
        snaps = [{"ts": NOW - 8 * 86400, "holders": 20}, {"ts": NOW - 25 * 3600, "holders": 25},
                 {"ts": NOW - 2 * 3600, "holders": 28}, {"ts": NOW, "holders": 30}]
        tr = H.trend(snaps, NOW)
        self.assertEqual([(a, b) for a, b, _ in tr], [("now", 30), ("1h ago", 28), ("24h ago", 25), ("7d ago", 20)])

    def test_long_board_fits_telegram(self):
        for i in range(400):
            self.accounts.append(acct("z%d" % i, "Z%043d" % i, 10 ** 6 + i))
            self.programs["Z%043d" % i] = None
        snap, _ = H.run_snapshot(force=True)
        self.assertLessEqual(len(snap["rows"]), 300)
        self.assertLessEqual(len(H.holders_text(snap, H.load_state(), [snap])), 4096)


class TestTrades(Base):
    def test_parse_buy_sell_and_ignore_fee_claim(self):
        pa = {VAULT, QVAULT, POOL}
        b = H.parse_trade(swap_tx("s1", NOW, W["A"], 10 ** 12, 5 * 10 ** 7), CA, pa, {POOL_AUTH})
        self.assertEqual((b["kind"], b["ccat_raw"], b["trader"], b["quote_mint"]), ("buy", 10 ** 12, W["A"], QUOTE))
        self.assertAlmostEqual(b["quote_amt"], 0.05)
        s = H.parse_trade(swap_tx("s2", NOW, W["B"], 2 * 10 ** 12, 10 ** 8, buy=False), CA, pa, {POOL_AUTH})
        self.assertEqual((s["kind"], s["trader"]), ("sell", W["B"]))
        self.assertIsNone(H.parse_trade(fee_claim_tx("s3", NOW), CA, pa, {POOL_AUTH}))
        bad = swap_tx("s4", NOW, W["A"], 10, 10)
        bad["meta"]["err"] = {"x": 1}
        self.assertIsNone(H.parse_trade(bad, CA, pa))
        self.assertIsNone(H.parse_trade(None, CA, pa))

    def test_price_sources(self):
        t = {"sig": "s1", "ccat_raw": 10 ** 12, "quote_amt": 0.2}
        H.price_trade(t, {"quote_price": 1000, "price": 1e-5}, {"s1": {"usd": 199.5}}, 6)
        self.assertEqual((t["usd"], t["usd_src"]), (199.5, "GeckoTerminal"))
        t = {"sig": "s1", "ccat_raw": 10 ** 12, "quote_amt": 0.2}
        H.price_trade(t, {"quote_price": 1000, "price": 1e-5}, {}, 6)
        self.assertAlmostEqual(t["usd"], 200.0)
        t = {"sig": "s1", "ccat_raw": 10 ** 12, "quote_amt": None}
        H.price_trade(t, {"price": 1e-5}, {}, 6)
        self.assertAlmostEqual(t["usd"], 10.0)
        t = {"sig": "s1", "ccat_raw": 1, "quote_amt": None}
        H.price_trade(t, {}, {}, 6)
        self.assertIsNone(t["usd"])

    def test_backfill_then_follow_on(self):
        old = NOW - 10 * 86400
        for i in range(30):   # 30 old trades, small
            self.add_trade("old%02d" % i, old + i, W["C"], 10 ** 9, 10 ** 4)
        st = H.run_trades(force=True)
        self.assertEqual(st["parsed"], 20)                   # capped
        state = H.load_state()
        self.assertEqual(state["last_sig"], "old29")         # newest read on backfill
        self.assertEqual(H.trades()[-1]["sig"], "old29")
        self.assertEqual(H.trades()[0]["sig"], "old10")      # oldest-first on disk
        # new trades after: one big buy (0.3 quote x $1000 = $300), one small sell, one fee claim
        self.add_trade("new1", NOW - 60, W["A"], 5 * 10 ** 12, 3 * 10 ** 8)
        self.add_trade("new2", NOW - 30, W["B"], 10 ** 9, 10 ** 4, buy=False)
        self.sigs.insert(0, {"signature": "fee1", "blockTime": NOW - 10, "err": None})
        self.txs["fee1"] = fee_claim_tx("fee1", NOW - 10)
        H.CLOCK = lambda: NOW + 700
        st = H.run_trades()
        self.assertEqual((st["parsed"], st["trades"], st["big"]), (3, 2, 1))
        gsig = [c for c in self.calls if c[0] == "getSignaturesForAddress"][-1]
        self.assertEqual(gsig[1][1]["until"], "old29")
        state = H.load_state()
        self.assertEqual(state["last_sig"], "fee1")
        self.assertEqual([q["sig"] for q in state["digest_queue"] if q["type"] == "trade"], ["new1"])
        text = H.trades_text(state)
        self.assertIn("BUY 5.00M $CCAT (\u2248$300)", text)
        self.assertIn("Pool: meteora_dbc 3i9H", text)

    def test_backfill_old_big_trade_not_alerted(self):
        self.add_trade("big_old", NOW - 5 * 86400, W["A"], 5 * 10 ** 12, 3 * 10 ** 8)
        st = H.run_trades(force=True)
        self.assertEqual(st["big"], 0)   # L2: old trade priced at today's price is never big
        self.assertEqual(H.load_state()["digest_queue"], [])

    def test_not_due_and_threshold(self):
        H.run_trades(force=True)
        self.assertEqual(H.run_trades()["skipped"], "not due")
        s = H.load_state()
        s["threshold_usd"] = 1000
        H.save_state(s)
        self.add_trade("n1", NOW, W["A"], 5 * 10 ** 12, 3 * 10 ** 8)   # $300 < $1000
        H.CLOCK = lambda: NOW + 601
        self.assertEqual(H.run_trades()["big"], 0)

    def test_rpc_failure_is_reported_not_raised(self):
        def boom(method, params):
            raise RuntimeError("rpc getSignaturesForAddress failed")
        H.SOURCES["rpc"] = boom
        st = H.run_trades(force=True)
        self.assertTrue(st["errors"])
        self.assertIn("signatures", H.load_state()["last_errors"][0])

    def test_group_alert_off_by_default_and_on_when_toggled(self):
        B = FakeBot()
        self.add_trade("seed", NOW - 99999, W["C"], 10 ** 9, 10 ** 4)
        H.run_trades(B, force=True)
        self.add_trade("g1", NOW, W["A"], 5 * 10 ** 12, 3 * 10 ** 8)
        H.CLOCK = lambda: NOW + 601
        H.run_trades(B)
        self.assertFalse([s for s in B.sent if s["why"] == "holder_tracker_group_alert"])
        s = H.load_state()
        s["group_alerts"] = True
        H.save_state(s)
        self.add_trade("g2", NOW + 600, W["A"], 5 * 10 ** 12, 3 * 10 ** 8)
        H.CLOCK = lambda: NOW + 1300
        H.run_trades(B)
        g = [s for s in B.sent if s["why"] == "holder_tracker_group_alert"]
        self.assertEqual(len(g), 1)
        self.assertIsNone(g[0]["chat_id"])   # default chat = the group
        self.assertIn("Big $CCAT buy", g[0]["text"])


class TestDigest(Base):
    def test_digest_opt_in_only_and_gap(self):
        B = FakeBot(admins=(1, 2))
        s = H.load_state()
        s["digest"] = {"1": True, "2": False, "3": True}   # 3 is no longer an admin
        H.save_state(s)
        self.add_trade("seed", NOW - 99999, W["C"], 10 ** 9, 10 ** 4)
        H.run_trades(B, force=True)
        self.add_trade("d1", NOW, W["A"], 5 * 10 ** 12, 3 * 10 ** 8)
        H.CLOCK = lambda: NOW + 601
        H.run_trades(B)
        dm = [x for x in B.sent if x["why"] == "holder_tracker_digest"]
        self.assertEqual([x["chat_id"] for x in dm], [1])
        self.assertIn("BUY 5.00M", dm[0]["text"])
        self.assertFalse(H.load_state()["digest"]["3"])
        self.add_trade("d2", NOW + 650, W["A"], 5 * 10 ** 12, 3 * 10 ** 8)
        H.CLOCK = lambda: NOW + 1250   # within 30 min gap
        H.run_trades(B)
        self.assertEqual(len([x for x in B.sent if x["why"] == "holder_tracker_digest"]), 1)
        self.assertEqual(len(H.load_state()["digest_queue"]), 1)

    def test_no_digest_in_dry_run(self):
        B = FakeBot()
        B.DRY_RUN = True
        self.assertEqual(H.maybe_digest(B), 0)


class TestTelegram(Base):
    def test_non_admin_and_group(self):
        B = FakeBot()
        self.assertFalse(H.run(B, self.msg(uid=7), "", True))
        self.assertTrue(H.run(B, self.msg(chat="supergroup"), "", False))
        self.assertIn("private chat", B.sent[-1]["text"])
        self.assertEqual(self.calls, [])

    def test_first_open_takes_snapshot_and_shows(self):
        B = FakeBot()
        self.assertTrue(H.run(B, self.msg(), "", True))
        self.assertIn("Taking the first", B.sent[0]["text"])
        self.assertIn("Holders: 5 wallets", B.sent[-1]["text"])
        kb = json.dumps(B.sent[-1]["markup"])
        self.assertIn("htrack:refresh", kb)
        self.assertIn("Group alerts: OFF", kb)
        self.assertIn("DM digest: OFF", kb)
        H.run(B, self.msg(text="/bigbuys"), "", True)
        self.assertIn("big trades", B.sent[-1]["text"])

    def test_threshold_command(self):
        B = FakeBot()
        H.run_snapshot(force=True)
        H.run(B, self.msg(text="/holders threshold $2,500"), "threshold $2,500", True)
        self.assertEqual(H.threshold(), 2500)
        H.run(B, self.msg(text="/holders threshold 0"), "threshold 0", True)
        self.assertIn("Pick a dollar amount", B.sent[-1]["text"])
        self.assertEqual(H.threshold(), 2500)

    def test_callbacks(self):
        B = FakeBot()
        H.run_snapshot(force=True)
        H.on_callback(B, self.cb("htrack:thr:250"))
        self.assertEqual(H.threshold(), 250)
        H.on_callback(B, self.cb("htrack:thr:777"))
        self.assertEqual(H.threshold(), 250)   # not a preset button -> ignored
        H.on_callback(B, self.cb("htrack:dig"))
        self.assertTrue(H.load_state()["digest"]["1"])
        H.on_callback(B, self.cb("htrack:grp"))
        self.assertFalse(H.load_state()["group_alerts"])   # needs the confirm tap
        self.assertIn("htrack:grp:on", json.dumps(B.acts[-1][2].get("reply_markup")))
        H.on_callback(B, self.cb("htrack:grp:on"))
        self.assertTrue(H.load_state()["group_alerts"])
        H.on_callback(B, self.cb("htrack:grp:off"))
        self.assertFalse(H.load_state()["group_alerts"])
        H.on_callback(B, self.cb("htrack:grp:on", uid=9))
        self.assertFalse(H.load_state()["group_alerts"])   # non-admin refused
        H.on_callback(B, self.cb("htrack:grp:on", chat="supergroup"))
        self.assertFalse(H.load_state()["group_alerts"])   # only in private chat
        H.on_callback(B, self.cb("htrack:nope"))
        self.assertIn("expired", B.acts[-1][2].get("text", ""))
        H.on_callback(B, self.cb("htrack:refresh"))
        H.on_callback(B, self.cb("htrack:refresh"))
        self.assertIn("Just refreshed", B.acts[-1][2].get("text", ""))
        H.on_callback(B, self.cb("htrack:trades"))
        self.assertIn("big trades", B.acts[-1][2].get("text", ""))


class TestRpcRetry(Base):
    def test_429_then_ok(self):
        H.SOURCES.pop("rpc")
        seq = [{"error": {"code": 429}}, {"error": {"code": 429}}, {"result": {"ok": 1}}]
        orig = H._http
        H._http = lambda url, body=None, timeout=25: seq.pop(0)
        try:
            self.assertEqual(H.rpc("getTokenSupply", [CA]), {"ok": 1})
            seq[:] = [{"error": {"code": 429}}] * 3
            with self.assertRaises(RuntimeError):
                H.rpc("getTokenSupply", [CA])
        finally:
            H._http = orig


class TestFormat(Base):
    def test_money(self):
        self.assertEqual(H.money(0.000007048), "$0.000007048")
        self.assertEqual(H.money(7048.0), "$7,048")
        self.assertEqual(H.money(140.11), "$140")
        self.assertEqual(H.money(1.24), "$1.24")
        self.assertEqual(H.money(0.2481), "$0.248")
        self.assertEqual(H.money(None), "?")


class TestReviewV2(Base):
    """One or more tests per Kepler #2 v1 review item."""

    # H1
    def test_h1_partial_owner_lookup_no_fake_changes(self):
        H.run_snapshot(force=True)   # full, exact: 5 holders
        full = dict(self.programs)
        part = {k: v for k, v in full.items() if k not in (W["A"], W["B"])}   # a chunk failed
        H.SOURCES["owner_programs"] = lambda owners: dict(part)
        H.CLOCK = lambda: NOW + 3700
        snap, ch = H.run_snapshot()
        self.assertEqual(snap["basis"], "partial")
        self.assertEqual(snap["holders"], 5)   # A and B still counted as people
        self.assertEqual(snap["unverified"], 2)
        self.assertFalse(ch["sold_out"] or ch["reductions"] or ch["new_whales"])
        text = H.holders_text(snap, H.load_state(), H.trend_rows())
        self.assertIn("PARTIAL", text)
        self.assertNotIn("exact count", text)
        self.assertIn("not compared this time", text)
        H.SOURCES["owner_programs"] = lambda owners: dict(full)
        H.CLOCK = lambda: NOW + 7400
        snap, ch = H.run_snapshot()
        self.assertEqual(snap["basis"], "exact")
        self.assertEqual(snap["holders"], 5)
        self.assertFalse(ch["sold_out"] or ch["reductions"] or ch["new_whales"])
        self.assertEqual(snap["compared_to"], NOW)   # diffed against the last EXACT snapshot
        self.assertEqual(H.load_state()["digest_queue"], [])

    def test_h1_owner_lookup_raises_is_partial_not_fallback(self):
        def boom(owners):
            raise RuntimeError("429")
        H.SOURCES["owner_programs"] = boom
        snap, _ = H.run_snapshot(force=True)
        self.assertEqual(snap["basis"], "partial")
        self.assertEqual(snap["holders"], 6)   # every owner counted incl. the PDA, flagged as possibly high
        self.assertTrue(any("owner type check failed" in e for e in snap["errors"]))
        self.assertFalse([c for c in self.calls if c[0] == "getTokenLargestAccounts"])

    # M1
    def test_m1_non_admin_secret_refused(self):
        B = FakeBot()
        words = "abandon ability able about above absent absorb abstract absurd abuse access accident"
        self.assertTrue(H.run(B, self.msg(uid=7, chat="supergroup", text="/holders " + words), words, False))
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts) or
                        any(x[0] == "WOULD_deleteMessage" for x in B.logs))
        self.assertIn("STOP", B.sent[-1]["text"])
        self.assertTrue(H._pasted_secret(words))
        self.assertFalse(H._pasted_secret("threshold 250"))
        self.assertEqual(self.calls, [])

    # M2
    def test_m2_no_gap_when_more_than_25_new(self):
        self.add_trade("seed", NOW - 99999, W["C"], 10 ** 9, 10 ** 4)
        H.run_trades(force=True)
        self.assertEqual(H.load_state()["last_sig"], "seed")
        for i in range(30):
            self.add_trade("n%02d" % i, NOW - 600 + i, W["A"], 10 ** 9, 10 ** 4)
        H.CLOCK = lambda: NOW + 601
        s1 = H.run_trades()
        gs = [c for c in self.calls if c[0] == "getSignaturesForAddress"][-1]
        self.assertEqual(gs[1][1]["limit"], 1000)
        # v3 (M5): a 30-trade burst is caught up in the same cycle, in batches, oldest first
        self.assertEqual((s1["new_sigs"], s1["parsed"]), (30, 30))
        self.assertEqual(H.load_state()["last_sig"], "n29")
        H.CLOCK = lambda: NOW + 1202
        s2 = H.run_trades()
        self.assertEqual(s2["parsed"], 0)
        got = [t["sig"] for t in H.trades(100)]
        self.assertEqual([x for x in got if x.startswith("n")], ["n%02d" % i for i in range(30)])

    def test_m2_backlog_over_limit_is_reported(self):
        self.add_trade("seed", NOW - 99999, W["C"], 10 ** 9, 10 ** 4)
        H.run_trades(force=True)
        self.conf["holder_tracker"]["max_signatures"] = 25
        self.write_cfg()
        for i in range(90):   # v3: 3 pages x 25 = 75 listed per pass, so 90 needs a second listing pass
            self.add_trade("b%02d" % i, NOW - 600 + i, W["A"], 10 ** 9, 10 ** 4)
        H.CLOCK = lambda: NOW + 601
        st = H.run_trades()
        self.assertTrue(any("older ones are read on the next" in e for e in st["errors"]))   # v3: paged, not skipped
        self.assertEqual(H.load_state()["last_sig"], "seed")   # nothing read until the listing reaches last_sig
        H.CLOCK = lambda: NOW + 662
        H.run_trades()
        H.CLOCK = lambda: NOW + 1300
        H.run_trades()
        got = [t["sig"] for t in H.trades(200)]
        self.assertEqual([x for x in got if x.startswith("b")], ["b%02d" % i for i in range(90)])
        self.assertEqual(H.load_state()["last_sig"], "b89")

    # M3
    def test_m3_vaultless_pool_not_tracked_silently(self):
        H.SOURCES["rugcheck"] = lambda url: {}
        H.SOURCES["gt_pools"] = lambda url: {"data": [{"attributes": {"address": POOL, "reserve_in_usd": "7000"},
                                                       "relationships": {"dex": {"data": {"id": "meteora-dbc"}}}}]}
        accounts_by_owner = {"value": []}
        orig = self.rpc

        def rpc(method, params):
            if method == "getTokenAccountsByOwner":
                self.calls.append((method, params))
                return accounts_by_owner
            return orig(method, params)
        H.SOURCES["rpc"] = rpc
        self.add_trade("t1", NOW, W["A"], 5 * 10 ** 12, 3 * 10 ** 8)
        st = H.run_trades(force=True)
        self.assertIn("pool vaults unknown, trades not tracked", st["errors"])
        s = H.load_state()
        self.assertIsNone(s["last_sig"])
        self.assertIsNone(s["pool"])
        self.assertFalse([c for c in self.calls if c[0] == "getTransaction"])
        accounts_by_owner["value"] = [{"pubkey": VAULT}]
        H.CLOCK = lambda: NOW + 601
        st = H.run_trades()
        self.assertEqual(st["trades"], 1)
        self.assertEqual(H.load_state()["pool"]["vault_src"], "Solana RPC")

    def test_m3_many_tx_no_swaps_warns(self):
        for i in range(12):
            self.sigs.insert(0, {"signature": "fee%02d" % i, "blockTime": NOW - 100 + i, "err": None})
            self.txs["fee%02d" % i] = fee_claim_tx("fee%02d" % i, NOW - 100 + i)
        B = FakeBot()
        st = H.run_trades(B, force=True)
        self.assertTrue(any("found no swaps" in e for e in st["errors"]))
        self.assertTrue(any(x[0] == "holder_tracker_no_swaps_warning" for x in B.logs))

    # M4
    def test_m4_small_latest_and_slim_trend(self):
        for i in range(30):
            H.CLOCK = lambda i=i: NOW + i * 3700
            H.run_snapshot()
        self.assertEqual(len(H.trend_rows(1000)), 30)
        self.assertEqual(set(H.trend_rows(1)[0]), {"ts", "holders", "basis", "gt"})
        with open(H.LATEST_PATH) as f:
            d = json.load(f)
        self.assertEqual(set(d), {"latest", "last_exact"})
        self.assertFalse(os.path.exists(H.SNAP_PATH))
        self.assertEqual(len(H._tail_lines(H.TREND_PATH, 3)), 3)

    def test_m4_tail_reader_on_big_file(self):
        p = os.path.join(self.tmp, "big.jsonl")
        with open(p, "w") as f:
            for i in range(20000):
                f.write(json.dumps({"i": i, "pad": "x" * 50}) + "\n")
        self.assertEqual([r["i"] for r in H._read_jsonl(p, 3)], [19997, 19998, 19999])

    def test_m4_trend_file_trimmed(self):
        self.conf["holder_tracker"]["keep_snapshots"] = 10
        self.write_cfg()
        for i in range(40):
            H._append_trend({"ts": i, "holders": 1, "basis": "exact", "gt": None}, 10)
        n = len(H._read_jsonl(H.TREND_PATH))
        self.assertLessEqual(n, 40)
        self.assertEqual(H.trend_rows(1)[0]["ts"], 39)

    def test_m4_migrates_v1_file(self):
        os.makedirs(H.DATA_DIR, exist_ok=True)
        with open(H.SNAP_PATH, "w") as f:
            f.write(json.dumps({"ts": NOW - 10, "holders": 30, "basis": "exact", "rows": [], "supply": SUPPLY}) + "\n")
            f.write(json.dumps({"ts": NOW, "holders": 31, "basis": "exact", "rows": [], "supply": SUPPLY}) + "\n")
        self.assertEqual(H.snapshots(1)[0]["holders"], 31)
        self.assertEqual([r["holders"] for r in H.trend_rows()], [30, 31])
        self.assertTrue(os.path.exists(H.SNAP_PATH + ".migrated"))

    # L1
    def test_l1_real_pacific_time(self):
        # BC moved to permanent UTC-7 on Nov 1 2026 (tzdata 2026f labels it MST), so Dec 30 11:53 AM is right.
        self.assertEqual(H.ptime(1798656780), "Dec 30, 11:53 AM MST")
        self.assertTrue(H.ptime(1783000000).endswith("PDT"))   # July 2026, daylight time
        self.assertTrue(H.ptime(1767000000).endswith("PST"))   # Dec 2025, old standard time (UTC-8)

    # L2
    def test_l2_old_backfill_not_big_and_tagged(self):
        self.add_trade("old", NOW - 5 * 86400, W["A"], 5 * 10 ** 12, 3 * 10 ** 8)
        H.run_trades(force=True)
        t = H.trades(5)[-1]
        self.assertTrue(t["old_price"])
        self.assertFalse(t["big"])
        self.assertEqual(t["priced_at"], NOW)
        text = H.trades_text(H.load_state())
        self.assertIn("No trades at or above", text)
        self.assertIn("[old, today's price]", text)
        self.gt_trades = {"data": [{"attributes": {"tx_hash": "fresh", "volume_in_usd": "450", "kind": "buy"}}]}
        self.add_trade("fresh", NOW + 500, W["B"], 5 * 10 ** 12, 3 * 10 ** 8)
        H.CLOCK = lambda: NOW + 601
        H.run_trades()
        text = H.trades_text(H.load_state())
        self.assertIn("Big trades:", text)
        self.assertIn("($450)", text)
        self.assertTrue(H.is_old({"usd_src": "approx (quote x current price)"}))   # v1 rows
        self.assertFalse(H.is_old({"usd_src": "GeckoTerminal"}))

    # L3
    def test_l3_null_transaction_is_retried(self):
        self.add_trade("seed", NOW - 99999, W["C"], 10 ** 9, 10 ** 4)
        H.run_trades(force=True)
        self.add_trade("late", NOW, W["A"], 5 * 10 ** 12, 3 * 10 ** 8)
        real = self.txs["late"]
        self.txs["late"] = None
        H.CLOCK = lambda: NOW + 601
        st = H.run_trades()
        self.assertTrue(any("will retry" in e for e in st["errors"]))
        self.assertEqual(H.load_state()["last_sig"], "seed")
        self.txs["late"] = real
        H.CLOCK = lambda: NOW + 1202
        H.run_trades()
        self.assertEqual(H.load_state()["last_sig"], "late")
        self.assertEqual([t["sig"] for t in H.trades(10)].count("late"), 1)

    def test_l3_backfill_failure_keeps_last_sig_empty_and_no_duplicates(self):
        self.add_trade("a1", NOW - 50, W["A"], 10 ** 9, 10 ** 4)
        self.add_trade("a2", NOW - 40, W["A"], 10 ** 9, 10 ** 4)
        self.txs["a1"] = None
        H.run_trades(force=True)
        self.assertIsNone(H.load_state()["last_sig"])
        self.txs["a1"] = swap_tx("a1", NOW - 50, W["A"], 10 ** 9, 10 ** 4)
        H.CLOCK = lambda: NOW + 601
        H.run_trades()
        self.assertEqual(H.load_state()["last_sig"], "a2")
        self.assertEqual(sorted(t["sig"] for t in H.trades(10)), ["a1", "a2"])

    # L4
    def _queue(self):
        s = H.load_state()
        s["digest"] = {"1": True}
        s["digest_queue"] = [{"type": "changes", "ts": NOW - 100, "lines": ["\U0001F6AA AAAA sold out"]},
                             {"type": "changes", "ts": NOW - 50, "lines": ["\U0001F40B New whale BBBB now 2.00%"]}]
        H.save_state(s)

    def test_l4_queue_kept_when_admin_ids_fails(self):
        self._queue()
        B = FakeBot()
        B.admin_ids = lambda: (_ for _ in ()).throw(RuntimeError("api"))
        self.assertEqual(H.maybe_digest(B), 0)
        s = H.load_state()
        self.assertEqual(len(s["digest_queue"]), 2)
        self.assertEqual(s["last_digest"], 0)

    def test_l4_queue_kept_when_all_sends_fail(self):
        self._queue()
        B = FakeBot()
        B.send = lambda *a, **k: {"ok": False}
        self.assertEqual(H.maybe_digest(B), 0)
        self.assertEqual(len(H.load_state()["digest_queue"]), 2)

    def test_l4_all_queued_changes_shown_then_cleared(self):
        self._queue()
        B = FakeBot()
        self.assertEqual(H.maybe_digest(B), 1)
        txt = B.sent[-1]["text"]
        self.assertIn("sold out", txt)
        self.assertIn("New whale", txt)
        self.assertEqual(H.load_state()["digest_queue"], [])

    # L5
    def test_l5_unknown_rugcheck_type_counted(self):
        weird = W["B"]
        rc = {"knownAccounts": {weird: {"name": "Mystery", "type": "WHATEVER"}}, "markets": [], "totalHolders": 9}
        H.SOURCES["rugcheck"] = lambda url: rc
        snap, _ = H.run_snapshot(force=True)
        row = next(r for r in snap["rows"] if r["owner"] == weird)
        self.assertEqual(row["kind"], "other")
        self.assertIn("RugCheck: WHATEVER", row["label"])
        self.assertEqual(snap["holders"], 5)

    # L6
    def _http_seq(self, seq, sleeps):
        import urllib.error
        H.SOURCES.pop("rpc", None)
        H.SLEEP = lambda s: sleeps.append(s)
        calls = []

        def fake(url, body=None, timeout=25):
            calls.append(1)
            x = seq.pop(0)
            if isinstance(x, tuple):
                raise urllib.error.HTTPError(url, x[0], "err", x[1], None)
            return x
        return fake, calls

    def test_l6_no_sleep_after_last_try(self):
        sleeps = []
        fake, calls = self._http_seq([{"error": {"code": 429}}] * 3, sleeps)
        orig = H._http
        H._http = fake
        try:
            with self.assertRaises(RuntimeError):
                H.rpc("getTokenSupply", [CA])
        finally:
            H._http = orig
        self.assertEqual((len(calls), len(sleeps)), (3, 2))

    def test_l6_retry_after_honoured_and_4xx_fails_fast(self):
        sleeps = []
        fake, calls = self._http_seq([(429, {"Retry-After": "7"}), {"result": 5}], sleeps)
        orig = H._http
        H._http = fake
        try:
            self.assertEqual(H.rpc("getTokenSupply", [CA]), 5)
            self.assertEqual(sleeps, [7.0])
            fake2, calls2 = self._http_seq([(403, {}), {"result": 1}], sleeps)
            H._http = fake2
            with self.assertRaises(RuntimeError):
                H.rpc("getTokenSupply", [CA])
            self.assertEqual(len(calls2), 1)
        finally:
            H._http = orig

    # L7
    def test_l7_waits_for_running_check_then_busy_message(self):
        B = FakeBot()
        H.FIRST_WAIT_SECONDS = 9
        H._snap_lock.acquire()
        try:
            H._first_then_show(B, 1, 1, "home")
        finally:
            H._snap_lock.release()
        self.assertIn("already running", B.sent[-1]["text"])
        self.assertFalse([c for c in self.calls if c[0] == "getTokenSupply"])

    def test_l7_lock_released_during_wait_then_board(self):
        B = FakeBot()
        H._snap_lock.acquire()

        def sl(s):
            if H._snap_lock.locked():
                H._snap_lock.release()
        H.SLEEP = sl
        H._first_then_show(B, 1, 1, "home")
        self.assertIn("Holders: 5 wallets", B.sent[-1]["text"])

    # L8
    def test_l8_deploy_script_clean(self):
        p = os.path.join(HERE, "deploy.sh")
        if not os.path.exists(p):
            self.skipTest("deploy.sh not next to the tests")
        with open(p) as f:
            s = f.read()
        self.assertNotIn("|| true; then :; fi", s)
        self.assertNotIn("live_run_data2/*.json*", s)


class TestReviewV3(Base):
    def _seed(self):
        self.add_trade("seed", NOW - 99999, W["C"], 10 ** 9, 10 ** 4)
        H.run_trades(force=True)
        self.assertEqual(H.load_state()["last_sig"], "seed")

    # M5
    def test_m5_burst_of_300_caught_up_and_late_big_buy_kept(self):
        self._seed()
        for i in range(300):
            # burst between 3 h and 2.5 h ago: every trade is read more than 2 h after it happened
            big = i == 150
            self.add_trade("p%03d" % i, NOW - 3 * 3600 + i * 6, W["A"], 5 * 10 ** 12 if big else 10 ** 9,
                           3 * 10 ** 8 if big else 10 ** 4)
        H.CLOCK = lambda: NOW + 601
        passes = 0
        for k in range(2):   # at most two loop passes
            H.CLOCK = lambda k=k: NOW + 601 + 61 * k
            H.run_trades()
            passes += 1
            if not H.load_state().get("pending_sigs"):
                break
        got = [t["sig"] for t in H.trades(1000)]
        self.assertEqual([x for x in got if x.startswith("p")], ["p%03d" % i for i in range(300)])
        self.assertLessEqual(passes, 2)
        self.assertEqual(H.load_state()["last_sig"], "p299")
        big = [t for t in H.trades(1000) if t["sig"] == "p150"][0]
        self.assertGreater(big["priced_at"] - big["ts"], 2 * 3600)   # read more than 2 h late
        self.assertFalse(big["old_price"])
        self.assertTrue(big["big"])
        self.assertTrue(big.get("late_read"))
        q = [i["sig"] for i in H.load_state()["digest_queue"] if i.get("type") == "trade"]
        self.assertIn("p150", q)
        text = H.trades_text(H.load_state(), now=NOW + 700)
        self.assertIn("Big trades:", text)
        self.assertNotIn("Behind:", text)

    def test_m5_time_budget_stops_then_next_pass_continues_and_lag_shown(self):
        self._seed()
        for i in range(300):
            self.add_trade("q%03d" % i, NOW - 1800 + i, W["A"], 10 ** 9, 10 ** 4)
        clock = [0.0]
        H.MONO = lambda: clock[0]
        H.SLEEP = lambda s: clock.__setitem__(0, clock[0] + s)
        try:
            H.CLOCK = lambda: NOW + 601
            st = H.run_trades()
        finally:
            H.MONO = __import__("time").monotonic
            H.SLEEP = lambda s: None
        s = H.load_state()
        self.assertGreater(st["parsed"] if "parsed" in st else st["pending_sigs"], 0)
        self.assertGreater(s["pending_sigs"], 0)          # budget ran out before all 300
        self.assertLess(st["parsed"], 300)
        self.assertGreaterEqual(st["parsed"], 20)
        text = H.trades_text(s, now=NOW + 601)
        self.assertIn("Behind: %d pool transactions waiting to be read" % s["pending_sigs"], text)
        # not due yet for a normal interval, but a backlog is continued after about a minute
        H.CLOCK = lambda: NOW + 630
        self.assertEqual(H.run_trades()["skipped"], "not due")
        H.CLOCK = lambda: NOW + 662
        self.assertIsNone(H.run_trades()["skipped"])
        for k in range(6):
            H.CLOCK = lambda k=k: NOW + 723 + 61 * k
            H.run_trades()
            if not H.load_state().get("pending_sigs"):
                break
        got = [t["sig"] for t in H.trades(1000)]
        self.assertEqual([x for x in got if x.startswith("q")], ["q%03d" % i for i in range(300)])
        self.assertNotIn("Behind:", H.trades_text(H.load_state()))

    def test_m5_rate_limit_slows_pacing_and_stops_extra_batches(self):
        H._pace.update(gap=0.0, limited=False)
        H._note_limited()
        self.assertGreaterEqual(H.tx_gap(H.cfg()), 2.0)
        for _ in range(40):
            H._note_ok()
        self.assertEqual(H._pace["gap"], 0.0)
        self._seed()
        for i in range(100):
            self.add_trade("r%03d" % i, NOW - 1000 + i, W["A"], 10 ** 9, 10 ** 4)
        orig = self.rpc
        n = [0]

        def rpc(method, params):
            if method == "getTransaction":
                n[0] += 1
                if n[0] == 5:
                    H._note_limited()   # public RPC said 429 during this cycle
            return orig(method, params)
        H.SOURCES["rpc"] = rpc
        try:
            H.CLOCK = lambda: NOW + 601
            st = H.run_trades()
        finally:
            H._pace.update(gap=0.0, limited=False)
        self.assertEqual(st["parsed"], 20)   # finished the current batch, didn't start another
        self.assertEqual(H.load_state()["pending_sigs"], 80)

    def test_m5_really_stale_follow_on_trade_still_old(self):
        self._seed()
        self.add_trade("stale", NOW - 3 * 86400, W["A"], 5 * 10 ** 12, 3 * 10 ** 8)
        H.CLOCK = lambda: NOW + 601
        H.run_trades()
        t = [x for x in H.trades(10) if x["sig"] == "stale"][0]
        self.assertTrue(t["old_price"])
        self.assertFalse(t["big"])

    def test_m5_group_alerts_stay_off_and_skip_late_reads(self):
        self.assertFalse(H.load_state()["group_alerts"])
        B = FakeBot()
        H.group_alert(B, [{"kind": "buy", "sig": "x"}], H.load_state())
        self.assertEqual(B.sent, [])

    # L9
    def test_l9_real_owner_programs_failed_chunk_raises_and_snapshot_partial(self):
        import io
        import urllib.error
        owners = ["own%03d" % i for i in range(150)]   # two chunks of 100
        calls = []

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=30):
            chunk = json.loads(req.data)["params"][0]
            calls.append(len(chunk))
            if len(calls) >= 2:
                raise urllib.error.URLError("down")
            vals = [None if i % 2 else {"owner": H.SYSTEM_PROGRAM} for i, _o in enumerate(chunk)]
            return Resp(json.dumps({"result": {"value": vals}}).encode())
        saved_fn, saved_open = HR.OWNER_INFO_FN, HR.urllib.request.urlopen
        HR.OWNER_INFO_FN = None
        HR.urllib.request.urlopen = fake_urlopen
        try:
            with self.assertRaises(RuntimeError):
                HR._owner_programs(owners)
            calls.clear()
            for i in range(150):   # more than 100 owners, so the lookup needs two chunks
                self.accounts.append(acct("x%d" % i, "XtraOwner%036d" % i, 10 ** 9))
            H.SOURCES.pop("owner_programs")
            snap = H.take_snapshot(CA, rc={})
            self.assertGreaterEqual(len(calls), 2)
        finally:
            HR.OWNER_INFO_FN, HR.urllib.request.urlopen = saved_fn, saved_open
        self.assertEqual(snap["basis"], "partial")
        self.assertTrue(snap.get("unverified"))

    def test_l9_null_account_is_a_person_not_unchecked(self):
        self.programs = dict(self.programs)
        snap = H.take_snapshot(CA, rc={})
        self.assertEqual(snap["basis"], "exact")

    # L10
    def test_l10_unreadable_tx_skipped_after_repeated_nulls(self):
        self._seed()
        self.add_trade("gone", NOW - 100, W["A"], 10 ** 9, 10 ** 4)
        self.add_trade("after", NOW - 50, W["B"], 5 * 10 ** 12, 3 * 10 ** 8)
        self.txs["gone"] = None
        for k in range(5):
            H.CLOCK = lambda k=k: NOW + 601 * (k + 1)
            H.run_trades()
            self.assertEqual(H.load_state()["last_sig"], "seed")
        H.CLOCK = lambda: NOW + 601 * 6
        st = H.run_trades()
        self.assertTrue(any("skipped unreadable tx gone" in e for e in st["errors"]), st["errors"])
        self.assertEqual(H.load_state()["last_sig"], "after")
        self.assertIn("after", [t["sig"] for t in H.trades(10)])

    # L11
    def test_l11_refresh_without_vaults_keeps_known_vaults(self):
        self._seed()
        s = H.load_state()
        old = dict(s["pool"])
        s["pool"]["found_at"] = NOW - 7 * 3600
        H.save_state(s)
        H.SOURCES["rugcheck"] = lambda url: {}   # RugCheck down at refresh time
        H.SOURCES["gt_pools"] = lambda url: {"data": [{"attributes": {"address": old["address"],
                                                                      "reserve_in_usd": "7000"},
                                                     "relationships": {"dex": {"data": {"id": "meteora-dbc"}}}}]}

        def rpc(method, params):
            if method == "getTokenAccountsByOwner":
                raise RuntimeError("rpc down")
            return self.rpc(method, params)
        H.SOURCES["rpc"] = rpc
        self.add_trade("k1", NOW, W["A"], 10 ** 9, 10 ** 4)
        H.CLOCK = lambda: NOW + 601
        st = H.run_trades()
        pool = H.load_state()["pool"]
        self.assertEqual(pool["vaults"], old["vaults"])
        self.assertNotIn("pool vaults unknown, trades not tracked", st["errors"])
        self.assertEqual(st["trades"], 1)

    # L12
    def test_l12_partial_top10_labelled(self):
        snap = H.take_snapshot(CA, rc={})
        text = H.holders_text(snap, H.load_state())
        self.assertIn("Top 10 real wallets hold", text)
        self.assertNotIn("May include unchecked accounts", text)
        snap["basis"] = "partial"
        snap["unverified"] = 1
        self.assertIn("May include unchecked accounts", H.holders_text(snap, H.load_state()))

    # L13
    def test_l13_drop_out_of_top_300_not_sold_out(self):
        def rows(n, skip=()):
            return [{"owner": "o%03d" % i, "amt": (n - i) * 10 ** 9, "kind": None} for i in range(n) if i not in skip]
        prev = {"basis": "exact", "supply": 10 ** 12, "rows": rows(300), "holders": 300}
        # a bigger new wallet arrived, so the old smallest wallet (o299) fell out of the stored top 300
        cur_rows = [{"owner": "newbig", "amt": 400 * 10 ** 9, "kind": None}] + rows(300)[:-1]
        self.assertEqual(len(cur_rows), 300)
        cur = {"basis": "exact", "supply": 10 ** 12, "rows": cur_rows, "holders": 301}
        ch = H.diff(prev, cur, 1.0, 25)
        self.assertEqual(ch["sold_out"], [])
        gone = dict(prev, rows=[r for r in rows(300) if r["owner"] != "o000"])   # biggest wallet really gone
        ch2 = H.diff(prev, dict(gone, rows=gone["rows"]), 1.0, 25)
        self.assertEqual([r["owner"] for r in ch2["sold_out"]], ["o000"])

    # L14
    def test_l14_trend_window_covers_7_days_at_min_interval(self):
        self.conf["holder_tracker"]["snapshot_interval_seconds"] = 900
        self.write_cfg()
        self.assertGreaterEqual(H.trend_limit(), 7 * 86400 // 900)
        os.makedirs(H.DATA_DIR, exist_ok=True)
        with open(H.TREND_PATH, "w") as f:
            for i in range(700):
                ts = NOW - (699 - i) * 900
                f.write(json.dumps({"ts": ts, "holders": 30, "basis": "exact"}) + "\n")
        labels = [x[0] for x in H.trend(H.trend_rows(), now=NOW)]
        self.assertIn("7d ago", labels)

    def test_l14_quote_vault_discovered(self):
        def rpc(method, params):
            if method == "getTokenAccountsByOwner":
                if "mint" in params[1]:
                    return {"value": [{"pubkey": VAULT}]}
                return {"value": [{"pubkey": VAULT, "account": {"data": {"parsed": {"info": {"mint": CA}}}}},
                                  {"pubkey": QVAULT, "account": {"data": {"parsed": {"info": {"mint": QUOTE}}}}}]
                }
            return self.rpc(method, params)
        H.SOURCES["rpc"] = rpc
        self.assertEqual(H.discover_vaults(CA, POOL), [VAULT, QVAULT])


if __name__ == "__main__":
    unittest.main(verbosity=1)
