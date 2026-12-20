import json, os, tempfile, time, unittest
import referral
from predict_bot import verify_referrals as V

DAY = 86400
R_WALLET, N_WALLET = "RefWalletFAKE1111111111111111111111111111111", "NewWalletFAKE111111111111111111111111111111"

class StubB:
    CHAT_ID = -100123
    def __init__(self): self.sent, self.acts, self.logs, self.deletes = [], [], [], []
    def act(self, method, why, **p):
        self.acts.append((method, why, p))
        if method == "createChatInviteLink":
            return {"ok": True, "result": {"invite_link": f"https://t.me/+FAKE{p['name'].replace('-', '')}", "name": p["name"]}}
        return {"ok": True, "result": {}}
    def send(self, text, why, reply_to=None, thread=None, chat_id=None):
        self.sent.append((why, text)); return {"ok": True, "result": {"message_id": 777}}
    def log(self, action, **kw): self.logs.append((action, kw))
    def schedule_delete(self, mid, after): self.deletes.append((mid, after))

class FakeChain:
    def __init__(self, ref_bal, events, now_bal, complete=True, funding=False):
        self.ref_bal, self.events, self.now_bal, self.complete, self.funding = ref_bal, events, now_bal, complete, funding
    def balance_now(self, w): return self.ref_bal
    def history(self, w, since, now): return [(t, d) for t, d in self.events if t >= since], self.now_bal, self.complete
    def funding_links(self, a, b, since): return [{"kind": "SOL"}] if self.funding else []

class BotSide(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        referral.DATA_PATH = os.path.join(self.tmp, "referrals.json"); referral.CFG_PATH = os.path.join(self.tmp, "cfg.json")
        referral.ACTIONS = os.path.join(self.tmp, "actions.log"); open(referral.ACTIONS, "w").close()
        referral._cool.clear()
        json.dump({"mode": "on", "launched_at": time.time() - 100, "hold_days": 14}, open(referral.CFG_PATH, "w"))
        self.B = StubB()
    def cmd(self, uid, text="/mylink"):
        return referral.on_command(self.B, {"message_id": 5, "from": {"id": uid, "username": "alice"}}, text.strip("/"), "")
    def join(self, joiner, link_name, url):
        return referral.on_join(self.B, {"date": int(time.time()), "invite_link": {"name": link_name, "invite_link": url},
                                         "new_chat_member": {"user": {"id": joiner, "first_name": "Bob"}}})
    def test_mode_off_ignores(self):
        json.dump({"mode": "off"}, open(referral.CFG_PATH, "w"))
        self.assertFalse(self.cmd(11)); self.assertEqual(self.B.sent, [])
    def test_link_and_credit_join(self):
        self.assertTrue(self.cmd(11)); url = referral.load()["links"]["11"]["url"]
        self.assertIn("t.me/+", url); self.assertIn(url, self.B.sent[-1][1]); self.assertEqual(self.B.deletes[-1][1], 180)
        self.assertEqual(self.join(22, "ref-11", url), "recorded")
        j = referral.load()["joins"]["22"]; self.assertEqual(j["referrer"], 11)
        self.assertEqual(self.join(22, "ref-11", url), "already_recorded")           # first join only
        self.assertEqual(self.join(11, "ref-11", url), "self_referral")              # self referral rejected
        self.assertEqual(self.join(33, "ref-99", "https://t.me/+x"), "unknown_link")
        self.assertIsNone(self.join(44, "some-other-link", "https://t.me/+y"))       # normal invite: not ours
        self.cmd(11)                                                                   # cooldown: second /mylink inside 60 s makes no new link
        self.assertEqual(len([a for a in self.B.acts if a[0] == "createChatInviteLink"]), 1)
    def test_returning_member_not_creditable(self):
        self.cmd(11); url = referral.load()["links"]["11"]["url"]
        open(referral.ACTIONS, "w").write(json.dumps({"ts": time.strftime("%Y-%m-%d %H:%M:%S MST", time.localtime(time.time() - 5 * DAY)), "action": "new_member", "user_id": 55}) + "\n")
        self.assertEqual(self.join(55, "ref-11", url), "returning_member")
    def test_own_link_detection(self):
        self.cmd(11); url = referral.load()["links"]["11"]["url"]
        self.assertTrue(referral.is_own_link("join here " + url)); self.assertFalse(referral.is_own_link("https://t.me/+someoneElse"))

class ChainSide(unittest.TestCase):
    cfg = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "referral_config.json")))
    def wallets(self, proof="ok"):
        return {"11": {"wallet": R_WALLET, "proof": proof}, "22": {"wallet": N_WALLET, "proof": proof}}
    def run_one(self, chain, now_off, wallets=None, join_ts=None, joins=None):
        now = 1_800_000_000; jt = join_ts or now - now_off
        cfg = json.loads(json.dumps(self.cfg)); cfg["launched_at"] = jt - DAY
        joins = joins or {"22": {"referrer": 11, "ts": jt}}
        reps, plan, deferred, snap = V.run(now=now, chain=chain, cfg=cfg, data_d={"joins": joins}, wallets=wallets or self.wallets(), issued=[], write=False)
        return reps, plan, deferred, snap, jt
    def test_fake_referral_is_credited_after_14_day_hold(self):
        now = 1_800_000_000; jt = now - 16 * DAY
        chain = FakeChain(2_000_000, [(jt + DAY, 1_500_000)], 1_500_000)         # buys 1.5M one day after joining, still holds
        reps, plan, _, snap, _ = self.run_one(chain, 16 * DAY)
        self.assertEqual(reps[0]["status"], "CREDITED", reps[0])
        self.assertEqual(reps[0]["bal_at_join"], 0); self.assertAlmostEqual(reps[0]["held_days"], 15, places=1)
        self.assertEqual([(p["referrer"], p["reward"]) for p in plan], [("11", "title")])
        self.assertEqual(snap["retained_holders"], 1)
    def test_pending_before_14_days(self):
        now = 1_800_000_000; jt = now - 10 * DAY
        reps, plan, *_ = self.run_one(FakeChain(2_000_000, [(jt + DAY, 1_500_000)], 1_500_000), 10 * DAY)
        self.assertEqual(reps[0]["status"], "PENDING"); self.assertEqual(plan, [])
    def test_dip_resets_clock(self):
        now = 1_800_000_000; jt = now - 20 * DAY
        ev = [(jt + DAY, 1_500_000), (jt + 8 * DAY, -1_000_000), (jt + 9 * DAY, 1_000_000)]   # dips to 500k on day 8, back on day 9
        reps, *_ = self.run_one(FakeChain(2_000_000, ev, 1_500_000), 20 * DAY)
        self.assertEqual(reps[0]["status"], "PENDING"); self.assertAlmostEqual(reps[0]["held_days"], 11, places=1)
    def test_old_holder_is_rejected(self):
        now = 1_800_000_000; jt = now - 20 * DAY
        reps, *_ = self.run_one(FakeChain(2_000_000, [], 3_000_000), 20 * DAY)            # held 3M the whole time = not new
        self.assertEqual(reps[0]["status"], "REJECTED")
    def test_referrer_under_minimum_rejected(self):
        now = 1_800_000_000; jt = now - 20 * DAY
        reps, *_ = self.run_one(FakeChain(500_000, [(jt + DAY, 1_500_000)], 1_500_000), 20 * DAY)
        self.assertEqual(reps[0]["status"], "REJECTED")
    def test_funding_link_flagged_and_no_proof_pending(self):
        now = 1_800_000_000; jt = now - 20 * DAY
        reps, *_ = self.run_one(FakeChain(2_000_000, [(jt + DAY, 1_500_000)], 1_500_000, funding=True), 20 * DAY)
        self.assertEqual(reps[0]["status"], "FLAGGED")
        reps, *_ = self.run_one(FakeChain(2_000_000, [(jt + DAY, 1_500_000)], 1_500_000), 20 * DAY, wallets=self.wallets("pending"))
        self.assertEqual(reps[0]["status"], "PENDING")
    def test_cap_of_five_per_month_and_budget(self):
        now = 1_800_000_000; jt = now - 20 * DAY
        wallets = {"11": {"wallet": R_WALLET, "proof": "ok"}}; joins = {}
        for i in range(7):
            wallets[str(100 + i)] = {"wallet": f"W{i}FAKE" + "1" * 30, "proof": "ok"}; joins[str(100 + i)] = {"referrer": 11, "ts": jt + i * 60}
        reps, plan, deferred, snap, _ = self.run_one(FakeChain(2_000_000, [(jt + DAY, 1_500_000)], 1_500_000), 20 * DAY, wallets=wallets, joins=joins)
        st = [r["status"] for r in reps]
        self.assertEqual(st.count("CREDITED"), 5); self.assertEqual(st.count("OVER_CAP"), 2)
        self.assertIn(("11", "nft"), [(p["referrer"], p["reward"]) for p in plan])
        self.assertIn(("11", "rare_nft"), [(p["referrer"], p["reward"]) for p in plan])
    def test_budget_defers_fourth_nft_and_direct_only(self):
        now = 1_800_000_000; jt = now - 20 * DAY
        wallets = {}; joins = {}
        for ref in range(1, 6):                                                     # 5 referrers each with 5 credited = 5 NFT claims, cap is 3
            wallets[str(ref)] = {"wallet": f"R{ref}FAKE" + "1" * 30, "proof": "ok"}
            for i in range(5):
                u = str(1000 + ref * 10 + i); wallets[u] = {"wallet": f"N{u}FAKE" + "1" * 28, "proof": "ok"}; joins[u] = {"referrer": ref, "ts": jt + i}
        reps, plan, deferred, snap, _ = self.run_one(FakeChain(2_000_000, [(jt + 5, 1_500_000)], 1_500_000), 20 * DAY, wallets=wallets, joins=joins)
        self.assertEqual(len([p for p in plan if p["reward"] == "nft"]), 3); self.assertEqual(len([d for d in deferred if d["reward"] == "nft"]), 2)
        self.assertTrue(all(r["referrer"] in {"1", "2", "3", "4", "5"} for r in reps))   # referrers are the link owners only, no chain credit
    def test_review_rule(self):
        cfg = json.loads(json.dumps(self.cfg)); la = 1_800_000_000
        cfg["launched_at"] = la; base = {"nft_equiv_issued": 0, "rewards_issued": {"nft": 0, "rare_nft": 0}, "retained_holders": 0, "link_joins": 5,
                                         "cost_per_retained_usd": None, "nft_equiv_per_retained": None}
        self.assertEqual(V.review(cfg, base, la + 5 * DAY)[0], "TOO EARLY")
        self.assertEqual(V.review(cfg, base, la + 15 * DAY)[0], "ADJUST")
        self.assertEqual(V.review(cfg, dict(base, link_joins=1), la + 15 * DAY)[0], "STOP")
        self.assertEqual(V.review(cfg, dict(base, retained_holders=2), la + 15 * DAY)[0], "KEEP")
        self.assertEqual(V.review(cfg, base, la + 31 * DAY)[0], "STOP")
        self.assertEqual(V.review(cfg, dict(base, retained_holders=4, cost_per_retained_usd=25.0), la + 31 * DAY)[0], "STOP")

if __name__ == "__main__":
    unittest.main(verbosity=2)
