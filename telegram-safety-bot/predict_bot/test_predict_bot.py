"""Tests for the points-only prediction game. Stdlib unittest; temp dirs; no network; the real bot and token are never used.
Run from /workspace/telegram:   python3 -m unittest predict_bot.test_predict_bot -v
"""
import os, random, re, sqlite3, tempfile, threading, shutil, unittest, datetime, json, sys
os.environ["DRY_RUN"] = "1"
from predict_bot import engine as E, hook
from predict_bot.engine import Engine, PredictError, split_pool, parse_pt

T0 = int(datetime.datetime(2026, 12, 2, 10, 0, tzinfo=E.PT).timestamp())   # Wed Dec 2 2026 10:00 PST

class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.t = [T0]
        self.e = Engine(self.tmp, clock=lambda: self.t[0])
    def tearDown(self): self.e.close(); shutil.rmtree(self.tmp, ignore_errors=True)
    def mk(self, opts=("Yes", "No"), hours=2, q="Will it rain in Vancouver on Friday?"):
        return self.e.create_market(1, q, list(opts), self.t[0] + hours * 3600)
    def close(self): self.t[0] += 3 * 3600
    def bal(self, uid): return self.e.mypoints(uid)["balance"]

class TestPayouts(Base):
    def test_split_pool_exact_random(self):
        rnd = random.Random(7)
        for _ in range(500):
            shares = [(i, rnd.randint(1, 500)) for i in range(rnd.randint(1, 9))]
            pool = sum(s for _, s in shares) + rnd.randint(0, 3000)
            out = split_pool(pool, shares)
            self.assertEqual(sum(out.values()), pool)
            tot = sum(s for _, s in shares)
            for k, s in shares: self.assertLessEqual(abs(out[k] - pool * s / tot), 1.0)

    def test_parimutuel_basic(self):
        m = self.mk()
        self.e.predict(2, "A", m, 1, 300); self.e.predict(3, "B", m, 2, 100); self.e.predict(4, "C", m, 1, 100)
        self.close()
        r = self.e.resolve(m, 1, "https://example.org/result", 1)
        self.assertEqual((r["pool"], r["winners"], r["bettors"]), (500, 2, 3))
        self.assertEqual((self.bal(2), self.bal(3), self.bal(4)), (1000 - 300 + 375, 900, 1000 - 100 + 125))
        self.assertEqual(self.e.audit(), [])

    def test_odd_pool_conserved(self):
        m = self.mk()
        for u, a in ((2, 33), (3, 33), (4, 34)): self.e.predict(u, "x", m, 1, a)
        self.e.predict(5, "y", m, 2, 10); self.close()
        self.e.resolve(m, 1, "https://example.org/x", 1)
        self.assertEqual(self.e.audit(), [])
        self.assertEqual(sum(self.bal(u) for u in (2, 3, 4, 5)), 4000)

    def test_one_sided_market_returns_stakes(self):
        m = self.mk(); self.e.predict(2, "A", m, 1, 200); self.e.predict(3, "B", m, 1, 50); self.close()
        self.e.resolve(m, 1, "https://example.org/x", 1)
        self.assertEqual((self.bal(2), self.bal(3)), (1000, 1000))

    def test_nobody_picked_winner_refunds(self):
        m = self.mk(("A", "B", "C")); self.e.predict(2, "A", m, 1, 200); self.e.predict(3, "B", m, 2, 50); self.close()
        r = self.e.resolve(m, 3, "https://example.org/x", 1)
        self.assertTrue(r["refunded"]); self.assertEqual((self.bal(2), self.bal(3)), (1000, 1000)); self.assertEqual(self.e.audit(), [])

    def test_void_refunds_and_blocks_resolve(self):
        m = self.mk(); self.e.predict(2, "A", m, 1, 200); self.e.predict(3, "B", m, 2, 50)
        r = self.e.void(m, "question was unclear", 1)
        self.assertEqual((r["refunded_users"], r["refunded"]), (2, 250))
        self.assertEqual((self.bal(2), self.bal(3)), (1000, 1000))
        self.close()
        with self.assertRaises(PredictError): self.e.resolve(m, 1, "https://example.org/x", 1)
        with self.assertRaises(PredictError): self.e.void(m, "again", 1)
        self.assertEqual(self.e.audit(), [])

    def test_cannot_resolve_twice(self):
        m = self.mk(); self.e.predict(2, "A", m, 1, 20); self.e.predict(3, "B", m, 2, 20); self.close()
        self.e.resolve(m, 1, "https://example.org/x", 1)
        with self.assertRaises(PredictError): self.e.resolve(m, 2, "https://example.org/y", 1)
        self.assertEqual(self.bal(2), 1020)

class TestRules(Base):
    def test_start_points_once(self):
        self.assertEqual(self.e.mypoints(9, "Z")["balance"], 1000)
        self.assertEqual(self.e.mypoints(9, "Z")["balance"], 1000)
        self.assertEqual(self.e.db.execute("select count(*) from ledger where uid=9").fetchone()[0], 1)

    def test_stake_limits(self):
        m = self.mk()
        with self.assertRaises(PredictError): self.e.predict(2, "A", m, 1, 5)
        with self.assertRaises(PredictError): self.e.predict(2, "A", m, 1, 501)
        self.e.predict(2, "A", m, 1, 400)
        with self.assertRaises(PredictError): self.e.predict(2, "A", m, 1, 101)       # 500 cap per market
        self.e.predict(2, "A", m, 1, 100)
        with self.assertRaises(PredictError): self.e.predict(2, "A", m, 2, 10)         # no switching sides
        with self.assertRaises(PredictError): self.e.predict(2, "A", m, 3, 10)         # bad option
        self.assertEqual(self.bal(2), 500)

    def test_cannot_spend_more_than_balance(self):
        c = E.Engine(tempfile.mkdtemp(), clock=lambda: self.t[0], cfg={"start_points": 100, "max_stake_per_market": 5000})
        m = c.create_market(1, "Will it snow in Whistler today?", ["Yes", "No"], self.t[0] + 7200)
        with self.assertRaises(PredictError): c.predict(2, "A", m, 1, 101)
        self.assertEqual(c.mypoints(2)["balance"], 100); self.assertEqual(c.audit(), [])

    def test_closed_market_rejects_predictions_and_resolve_waits_for_close(self):
        m = self.mk()
        with self.assertRaises(PredictError): self.e.resolve(m, 1, "https://example.org/x", 1)      # still open
        self.e.close_market(m, 1)
        with self.assertRaises(PredictError): self.e.predict(2, "A", m, 1, 10)
        self.e.resolve(m, 1, "https://example.org/x", 1)
        self.assertEqual(self.e.market(m)["status"], "resolved")

    def test_closes_on_time(self):
        m = self.mk(hours=1); self.e.predict(2, "A", m, 1, 10)
        self.t[0] += 3599; self.e.predict(2, "A", m, 1, 10)
        self.t[0] += 2
        with self.assertRaises(PredictError): self.e.predict(2, "A", m, 1, 10)
        self.assertEqual([v["id"] for v in self.e.pending_resolution()], [m])

    def test_resolve_needs_real_source(self):
        m = self.mk(); self.close()
        for bad in ("", "no link", "ftp://x.com/a", "https://", "https://dexscreener.com/solana/abc", "https://pump.fun/coin/x", "javascript:alert(1)"):
            with self.assertRaises(PredictError, msg=bad): self.e.resolve(m, 1, bad, 1)
        with self.assertRaises(PredictError): self.e.resolve(m, 9, "https://example.org/x", 1)

    def test_daily_topup(self):
        m = self.mk(); self.e.predict(2, "A", m, 1, 300)
        with self.assertRaises(PredictError): self.e.claim_daily(3, "B")                 # at cap (1000): not needed, day not burned
        self.assertEqual(self.e.claim_daily(2, "A")["added"], 100)                       # 700 -> 800
        with self.assertRaises(PredictError): self.e.claim_daily(2, "A")                 # once a day
        self.t[0] += 3600                                                                # same PT day
        with self.assertRaises(PredictError): self.e.claim_daily(2, "A")
        self.t[0] = int(datetime.datetime(2026, 12, 3, 0, 5, tzinfo=E.PT).timestamp())   # after midnight Pacific
        self.assertEqual(self.e.claim_daily(2, "A")["balance"], 900)
        self.t[0] += 86400
        self.assertEqual(self.e.claim_daily(2, "A")["added"], 100)
        self.t[0] += 86400
        with self.assertRaises(PredictError): self.e.claim_daily(2, "A")                 # 1000 reached
        self.assertEqual(self.e.audit(), [])

    def test_topup_clamped_to_cap(self):
        m = self.mk(); self.e.predict(2, "A", m, 1, 50)
        self.assertEqual(self.e.claim_daily(2, "A")["added"], 50)                        # 950 -> 1000 only

    def test_daily_midnight_pacific_not_utc(self):
        self.t[0] = int(datetime.datetime(2026, 12, 2, 23, 30, tzinfo=E.PT).timestamp())
        m = self.mk(hours=4); self.e.predict(2, "A", m, 1, 300); self.e.claim_daily(2, "A")
        with self.assertRaises(PredictError): self.e.claim_daily(2, "A")
        self.t[0] += 45 * 60                                                             # 00:15 PT next day: new Pacific day, so allowed again
        self.assertEqual(self.e.claim_daily(2, "A")["added"], 100)

    def test_parse_pt_dst(self):
        a = parse_pt("2026-12-05 18:00"); b = parse_pt("2026-12-05 6:00 pm"); self.assertEqual(a, b)
        for s in ("2026-12-05 18:00", "2027-07-04 12:00"):                                       # round-trips in the group's zone, whatever its offset rules are
            d = datetime.datetime.fromtimestamp(parse_pt(s), E.PT); self.assertEqual(d.strftime("%Y-%m-%d %H:%M"), s)
        self.assertIn("6:00 PM PT", E.fmt_pt(a))
        self.assertEqual(parse_pt("2026-12-05 12 am"), parse_pt("2026-12-05 00:00"))
        for bad in ("tomorrow", "2026-13-01 10:00", "2026-12-05 13 pm", "12/05/2026 10:00", "2026-02-30 10:00"):
            with self.assertRaises(PredictError, msg=bad): parse_pt(bad)

    def test_market_validation(self):
        c = lambda q, o=("Yes", "No"), h=2: self.e.create_market(1, q, list(o), self.t[0] + h * 3600)
        for q in ("Short?", "x" * 201, "Will $CCAT hit a new high this week?", "Will https://x.com/a go viral soon?", "Will I wager more on the Canucks?",
                  "Is 0x447f08A966317Af142832259EcF3D1dc6324cdFd going up?", "Is EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH safe?", "Win a giveaway this Friday evening?"):
            with self.assertRaises(PredictError, msg=q): c(q)
        with self.assertRaises(PredictError): c("Will it rain in Vancouver on Friday?", ("Yes",))
        with self.assertRaises(PredictError): c("Will it rain in Vancouver on Friday?", ("Yes", "yes"))
        with self.assertRaises(PredictError): c("Will it rain in Vancouver on Friday?", tuple("abcdefg"))
        with self.assertRaises(PredictError): c("Will it rain in Vancouver on Friday?", ("Yes", "x" * 41))
        with self.assertRaises(PredictError): c("Will it rain in Vancouver on Friday?", h=0)
        with self.assertRaises(PredictError): c("Will it rain in Vancouver on Friday?", h=24 * 31)
        c("Will it rain in Vancouver on Friday?")

    def test_market_caps(self):
        for i in range(10): self.e.create_market(1, f"Will event number {i} happen today?", ["Yes", "No"], self.t[0] + 7200) if i < 5 else None
        with self.assertRaises(PredictError): self.e.create_market(1, "Will event number 6 happen today?", ["Yes", "No"], self.t[0] + 7200)   # 5 per admin per day
        self.e.create_market(2, "Will event number 7 happen today?", ["Yes", "No"], self.t[0] + 7200)

class TestIntegrity(Base):
    def test_ledger_and_events_append_only(self):
        self.e.mypoints(2, "A"); m = self.mk(); self.e.predict(2, "A", m, 1, 20)
        for sql in ("UPDATE ledger SET delta=999", "DELETE FROM ledger", "UPDATE events SET kind='x'", "DELETE FROM events"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql): self.e.db.execute(sql)

    def test_audit_catches_tampering(self):
        self.e.mypoints(2, "A"); self.e.db.execute("UPDATE users SET balance=balance+5 WHERE uid=2")
        self.assertTrue(self.e.audit())

    def test_jsonl_log_mirrors_events_and_is_append_only(self):
        m = self.mk(); self.e.predict(2, "A", m, 1, 20); self.e.predict(3, "B", m, 2, 20); self.close(); self.e.resolve(m, 1, "https://example.org/x", 1)
        lines = [json.loads(l) for l in open(self.e.jsonl)]
        kinds = [l["kind"] for l in lines]
        self.assertEqual(kinds.count("prediction"), 2); self.assertIn("market_resolved", kinds); self.assertIn("user_joined", kinds)
        self.assertEqual(len(lines), self.e.db.execute("select count(*) from events").fetchone()[0])
        n = len(lines); self.e.mypoints(77, "N"); self.assertGreater(len(open(self.e.jsonl).readlines()), n)

    def test_failed_action_changes_nothing(self):
        m = self.mk(); self.e.predict(2, "A", m, 1, 100)
        before = self.e.db.execute("select count(*) from ledger").fetchone()[0]
        with self.assertRaises(PredictError): self.e.predict(2, "A", m, 2, 10)
        self.assertEqual(self.e.db.execute("select count(*) from ledger").fetchone()[0], before)

    def test_persists_across_reopen(self):
        m = self.mk(); self.e.predict(2, "A", m, 1, 100)
        e2 = Engine(self.tmp, clock=lambda: self.t[0])
        self.assertEqual(e2.mypoints(2)["balance"], 900); self.assertEqual(e2.market(m)["pool"], 100)

    def test_concurrent_predictions_stay_consistent(self):
        m = self.mk(); errs = []
        def go(uid):
            try:
                for _ in range(5): self.e.predict(uid, f"u{uid}", m, 1 + uid % 2, 20)
            except Exception as ex: errs.append(ex)
        th = [threading.Thread(target=go, args=(u,)) for u in range(10, 30)]
        [t.start() for t in th]; [t.join() for t in th]
        self.assertEqual(errs, []); self.assertEqual(self.e.market(m)["pool"], 20 * 5 * 20); self.assertEqual(self.e.audit(), [])

    def test_leaderboard_ranks_net_not_topups(self):
        m1 = self.mk(); self.e.predict(2, "Winner", m1, 1, 200); self.e.predict(3, "Loser", m1, 2, 200); self.e.predict(4, "Mid", m1, 1, 100)
        self.close(); self.e.resolve(m1, 1, "https://example.org/x", 1)
        self.t[0] += 86400; self.e.claim_daily(3, "Loser")                                  # a top-up must not lift the loser
        lb = self.e.leaderboard()
        self.assertEqual([r["name"] for r in lb], ["Winner", "Mid", "Loser"])
        self.assertEqual((lb[0]["net"], lb[1]["net"], lb[2]["net"]), (133, 67, -200))        # pool 500: Winner 200/300*500=333, Mid 167
        self.e.mypoints(9, "NoBets"); self.assertEqual(len(self.e.leaderboard()), 3)       # unsettled members are not listed

    def test_clean_name(self):
        self.assertEqual(E.clean_name("Bob https://scam.io"), "Bob")
        self.assertEqual(E.clean_name("@admin_support"), "admin_support")
        self.assertNotIn("0x", E.clean_name("0x447f08A966317Af142832259EcF3D1dc6324cdFd"))
        self.assertEqual(E.clean_name(""), "Member"); self.assertEqual(E.clean_name("x" * 99), "x" * 24)

class FakeB:
    def __init__(self): self.sent = []; self.logs = []
    def is_privileged(self, m): return m["from"]["id"] == 1
    def msg_thread(self, m): return m.get("_thread")
    def send(self, text, why, reply_to=None, thread=None): self.sent.append((why, reply_to, thread, text)); return {"ok": True}
    def log(self, *a, **k): self.logs.append((a, k))

class TestHook(Base):
    def setUp(self):
        super().setUp(); self.e.cfg.update(mode="public", user_cooldown_seconds=0)
        hook.ENGINE_FACTORY = lambda: self.e; hook._eng["obj"] = None; hook._cool.clear(); hook.HOT_RELOAD = False; self.B = FakeB(); self.n = 0
    def tearDown(self):
        hook._eng["obj"] = None; hook.HOT_RELOAD = True; hook.ENGINE_FACTORY = lambda: E.Engine(cfg=E.load_config()); super().tearDown()
    def say(self, uid, text, thread=None, name="Pat"):
        self.n += 1; self.B.sent.clear()
        cmd, _, rest = text[1:].partition(" ")
        handled = hook.on_command(self.B, {"message_id": self.n, "from": {"id": uid, "first_name": name}, "_thread": thread}, cmd, rest.strip())
        return handled, (self.B.sent[-1][3] if self.B.sent else None)
    def new(self):
        when = datetime.datetime.fromtimestamp(self.t[0] + 7200, E.PT).strftime("%Y-%m-%d %H:%M")
        return self.say(1, f"/newmarket {when} | Will the Canucks win on Saturday night? | Yes | No | Overtime")

    def test_handles(self):
        for c in hook.COMMANDS: self.assertTrue(hook.handles(c))
        for c in ("points", "leaderboard", "paper", "check", "help", "learn", "start"): self.assertFalse(hook.handles(c), c)   # never shadow existing commands

    def test_mode_off_ignores_everything(self):
        self.e.cfg["mode"] = "off"
        self.assertEqual(self.say(1, "/markets"), (False, None)); self.assertEqual(self.say(2, "/mypoints"), (False, None))
        self.assertEqual(self.e.db.execute("select count(*) from users").fetchone()[0], 0)

    def test_mode_admins_only(self):
        self.e.cfg["mode"] = "admins"
        self.assertEqual(self.say(2, "/mypoints"), (False, None)); self.assertTrue(self.say(1, "/mypoints")[0])

    def test_full_flow(self):
        h, txt = self.new(); self.assertTrue(h); self.assertIn("Market #1", txt); self.assertIn("3. Overtime", txt)
        self.assertIn("Play points only", txt); self.assertIn(" PT", txt)
        _, t = self.say(2, "/predict 1 1 100"); self.assertIn("100 pts", t); self.assertIn("900 free", t)
        _, t = self.say(3, "/predict #1 2 50"); self.assertIn("50 pts", t)
        _, t = self.say(2, "/mypoints"); self.assertIn("900 free points, 100 in open", t)
        _, t = self.say(2, "/market 1"); self.assertIn("pool 150", t)
        self.close()
        _, t = self.say(2, "/resolve 1 1 https://example.org/r"); self.assertIsNone(t)          # members can't resolve (silent)
        _, t = self.say(1, "/resolve 1 1 https://example.org/r"); self.assertIn("resolved", t); self.assertIn("https://example.org/r", t); self.assertIn("Pat +50", t)
        _, t = self.say(2, "/predictors"); self.assertIn("All-time (never resets)", t); self.assertIn("1. Pat: +50 (1/1 right)", t)
        self.assertEqual(self.e.audit(), [])

    def test_member_cannot_use_admin_commands(self):
        for c in ("/newmarket 2026-12-30 10:00 | A question that is long? | A | B", "/closemarket 1", "/voidmarket 1 because", "/resolve 1 1 https://a.org/x"):
            self.assertEqual(self.say(2, c), (True, None))
        self.assertEqual(self.e.db.execute("select count(*) from markets").fetchone()[0], 0)

    def test_errors_are_friendly(self):
        self.new()
        for c, frag in (("/predict 1", "Usage"), ("/predict 1 1 abc", "whole number"), ("/predict 9 1 50", "No market #9"), ("/predict 1 7 50", "1 to 3"),
                        ("/predict 1 1 5", "Minimum"), ("/market", "Usage"), ("/dailypoints", "No top-up needed")):
            self.assertIn(frag, self.say(2, c)[1], c)
        self.assertIn("Close time", self.say(1, "/newmarket soon | Will the Canucks win on Saturday? | Yes | No")[1])
        self.assertIn("Usage", self.say(1, "/newmarket 2026-12-30 10:00 | only one field")[1])

    def test_no_money_words_in_any_reply(self):
        self.new(); self.say(2, "/predict 1 1 100")
        outs = [self.say(2, c)[1] for c in ("/predicthelp", "/markets", "/market 1", "/mypoints", "/predictors", "/dailypoints")] + [self.say(1, "/predicthelp")[1]]
        for o in outs: self.assertFalse(re.search(r"(?i)\$\d|\busd\b|\bsol\b|\bwallet\b|\bwager|\bbet\b|\bcash out\b|\bwin(ning)? \$", o or ""), o)
        self.assertIn("Play points only", self.say(2, "/markets")[1])

    def test_thread_gating(self):
        self.e.cfg["thread_id"] = 55
        h, t = self.say(2, "/markets", thread=None); self.assertTrue(h); self.assertEqual(self.B.sent[-1][0], "command:/markets:redirect")
        self.say(2, "/markets", thread=None); self.assertEqual(len(self.B.sent), 0)         # redirect notice is rate limited
        self.assertIn("No open markets", self.say(2, "/markets", thread=55)[1]); self.assertEqual(self.B.sent[-1][2], 55)

    def test_user_cooldown(self):
        self.e.cfg["user_cooldown_seconds"] = 60
        self.assertIsNotNone(self.say(2, "/markets")[1]); self.assertIsNone(self.say(2, "/markets")[1])
        self.assertIsNotNone(self.say(1, "/markets")[1])                                    # admins exempt

    def test_replies_go_to_the_asking_message_and_topic(self):
        self.say(2, "/markets", thread=None); why, rid, th, _ = self.B.sent[-1]
        self.assertEqual((why, rid), ("command:/markets", self.n))

    def test_mode_hot_reload_from_config_file(self):
        cfgp = os.path.join(self.tmp, "config.json"); json.dump({"mode": "off"}, open(cfgp, "w"))
        old = (hook.CFG_PATH, E.load_config, hook.HOT_RELOAD)
        hook.CFG_PATH = cfgp; hook.HOT_RELOAD = True; hook._cfg_mtime["m"] = None
        E.load_config = lambda path=None: dict(E.DEFAULTS, **json.load(open(cfgp)))
        try:
            self.assertEqual(self.say(2, "/markets"), (False, None))
            json.dump({"mode": "public", "user_cooldown_seconds": 0}, open(cfgp, "w")); os.utime(cfgp, (1, 1))
            self.assertTrue(self.say(2, "/markets")[0])
            json.dump({"mode": "off"}, open(cfgp, "w")); os.utime(cfgp, (2, 2))
            self.assertFalse(self.say(2, "/markets")[0])
        finally:
            hook.CFG_PATH, E.load_config, hook.HOT_RELOAD = old; hook._cfg_mtime["m"] = None

    def test_default_config_is_off(self):
        self.assertEqual(E.DEFAULTS["mode"], "off")
        p = os.path.join(E.HERE, "config.json")
        if os.path.exists(p): self.assertIn(json.load(open(p)).get("mode", "off"), ("off", "admins", "public"))

class TestSafety(unittest.TestCase):
    def test_source_never_touches_token_or_network_or_wallets(self):
        d = os.path.dirname(E.__file__)
        for f in ("engine.py", "hook.py", "cli.py"):
            with open(os.path.join(d, f)) as fh: s = fh.read()
            code = re.sub(r'""".*?"""', "", s, flags=re.S)
            self.assertNotIn("TELEGRAM_BOT_TOKEN", code, f); self.assertNotIn("TOKEN", code.replace("tokens", ""), f)
            self.assertFalse(re.search(r"\b(requests|urllib|socket|http\.client|solana|web3|subprocess)\b", re.sub(r"#.*", "", re.sub(r'"[^"\n]*"', '""', code))), f)

class TestRealBotIntegration(unittest.TestCase):
    """The hook against the real bot module (DRY_RUN, temp logs, Telegram calls stubbed): signature and send path match."""
    def test_with_real_bot_module(self):
        tmp = tempfile.mkdtemp()
        try:
            import bot
        except Exception as ex:
            self.skipTest(f"bot module not importable here: {ex}")
        for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH"):
            setattr(bot, k, os.path.join(tmp, os.path.basename(getattr(bot, k))))
        calls = []
        bot.api = lambda m, **p: (calls.append((m, p)) or {"ok": True, "result": [{"user": {"id": 1}}]})
        bot._admins.update(ids={1}, at=1e18)
        eng = Engine(os.path.join(tmp, "d"), cfg={"mode": "public", "user_cooldown_seconds": 0})
        hook.ENGINE_FACTORY = lambda: eng; hook._eng["obj"] = None; hook._cool.clear(); hook.HOT_RELOAD = False
        try:
            msg = {"message_id": 5, "from": {"id": 2, "first_name": "Pat"}, "chat": {"id": bot.CHAT_ID}, "text": "/mypoints"}
            self.assertTrue(hook.on_command(bot, msg, "mypoints", ""))
            self.assertTrue(bot.DRY_RUN)
            self.assertEqual(calls, [])                                   # dry run: nothing reached Telegram
            self.assertIn("WOULD_sendMessage", open(bot.LOG_PATH).read())
            self.assertIn("1,000 free points", open(bot.LOG_PATH).read())
        finally:
            hook._eng["obj"] = None; hook.HOT_RELOAD = True; hook.ENGINE_FACTORY = lambda: E.Engine(cfg=E.load_config()); eng.close(); shutil.rmtree(tmp, ignore_errors=True)

if __name__ == "__main__":
    unittest.main()


class TestTwoBoards(Base):
    def _resolve_at(self, m, opt, t):
        self.t[0] = t
        return self.e.resolve(m, opt, "https://example.org/r", 1)

    def test_week_bounds_monday_pacific(self):
        wed = int(datetime.datetime(2026, 12, 2, 10, 0, tzinfo=E.PT).timestamp())
        s, e = E.week_bounds(wed)
        self.assertEqual(datetime.datetime.fromtimestamp(s, E.PT).strftime("%a %Y-%m-%d %H:%M"), "Mon 2026-11-30 00:00")
        self.assertEqual(datetime.datetime.fromtimestamp(e, E.PT).strftime("%a %Y-%m-%d %H:%M"), "Mon 2026-12-07 00:00")
        sun_late = int(datetime.datetime(2026, 12, 6, 23, 59, tzinfo=E.PT).timestamp())
        self.assertEqual(E.week_bounds(sun_late)[0], s)
        s4, e4 = E.four_week_bounds(wed)
        self.assertEqual(datetime.datetime.fromtimestamp(s4, E.PT).strftime("%Y-%m-%d"), "2026-11-30")
        self.assertEqual(datetime.datetime.fromtimestamp(e4, E.PT).strftime("%Y-%m-%d"), "2026-12-28")

    def test_weekly_resets_alltime_does_not(self):
        wk1 = int(datetime.datetime(2026, 12, 2, 10, 0, tzinfo=E.PT).timestamp())
        self.t[0] = wk1
        m = self.e.create_market(1, "Will it rain in Vancouver on Friday?", ["Yes", "No"], wk1 + 3600)
        self.e.predict(2, "Ana", m, 1, 200); self.e.predict(3, "Ben", m, 2, 200)
        self._resolve_at(m, 1, wk1 + 3700)
        wk2 = int(datetime.datetime(2026, 12, 9, 10, 0, tzinfo=E.PT).timestamp())
        self.t[0] = wk2
        self.assertEqual(self.e.weekly_board()["rows"], [])                       # new week: weekly board is empty
        self.assertEqual([r["name"] for r in self.e.weekly_board(weeks_back=1)["rows"]], ["Ana", "Ben"])
        self.assertEqual([r["name"] for r in self.e.alltime_board()], ["Ana", "Ben"])  # all-time keeps last week

    def test_weekly_tie_goes_to_earliest_prediction(self):
        t = int(datetime.datetime(2026, 12, 2, 10, 0, tzinfo=E.PT).timestamp()); self.t[0] = t
        m = self.e.create_market(1, "Will it rain in Vancouver on Friday?", ["Yes", "No"], t + 7200)
        self.e.predict(5, "Late", m, 1, 100); self.t[0] = t - 60
        self.e.predict(6, "Early", m, 1, 100); self.e.predict(7, "Other", m, 2, 200)
        self._resolve_at(m, 1, t + 7300)
        self.assertEqual([r["name"] for r in self.e.weekly_board()["rows"]][:2], ["Early", "Late"])

    def test_badges(self):
        self.assertEqual(E.badge_for(99), ""); self.assertEqual(E.badge_for(100), "🥉")
        self.assertEqual(E.badge_for(500), "🥈"); self.assertEqual(E.badge_for(1500), "🥇")
        self.assertEqual(E.next_badge(120), (500, "🥈")); self.assertIsNone(E.next_badge(1000))

class TestBoardCommands(TestHook):
    def test_commands_registered(self):
        self.assertTrue(hook.handles("predictweek")); self.assertTrue(hook.handles("predictall"))
        self.assertFalse(hook.handles("leaderboard"))

    def test_boards_text(self):
        self.new(); self.say(2, "/predict 1 1 100"); self.say(3, "/predict 1 2 100", name="Kim")
        _, t = self.say(2, "/predictweek"); self.assertIn("No settled predictions yet this week", t)
        self.close(); self.say(1, "/resolve 1 1 https://example.org/r")
        _, t = self.say(2, "/predictweek"); self.assertIn("This week", t); self.assertIn("+100", t); self.assertNotIn("All-time", t)
        _, t = self.say(2, "/predictall"); self.assertIn("All-time", t); self.assertNotIn("This week (", t)
        _, t = self.say(2, "/mypoints"); self.assertIn("This week: +100", t); self.assertIn("All-time: +100 🥉 (#1, next badge 🥈 at 500)", t)

for _n in [n for n in dir(TestBoardCommands) if n.startswith("test_") and n not in ("test_commands_registered", "test_boards_text")]:
    setattr(TestBoardCommands, _n, None)      # don't re-run the inherited hook tests
