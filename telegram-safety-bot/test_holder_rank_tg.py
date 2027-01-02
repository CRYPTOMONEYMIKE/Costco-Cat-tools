#!/usr/bin/env python3
"""Holder Rank Flex Card tests. Offline (holder list is faked)."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"

os.environ.setdefault("BAG_WATCH_DB", os.path.join(tempfile.mkdtemp(prefix="bwtest_"), "bw.sqlite"))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import holder_rank_tg as H  # noqa: E402
import dm_waiting  # noqa: E402

# P8-L6: a moderation case can write points; keep that out of the live points.json.
import features as _features_for_points  # noqa: E402
if not hasattr(_features_for_points, "POINTS_PATH"):
    raise SystemExit("test setup: features.POINTS_PATH is missing, refusing to run against live files")
_features_for_points.POINTS_PATH = os.path.join(tempfile.mkdtemp(prefix="points_test_"), "points.json")


H.SYNC = True
CFG = dict(H.DEFAULTS, mode="public")
H.cfg = lambda: dict(CFG)
W = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
SEED = " ".join(["abandon"] * 11 + ["about"])


def acct(owner, amount, mint=H.CCAT_MINT):
    return {"account": {"data": {"parsed": {"info": {"mint": mint, "owner": owner,
                                                     "tokenAmount": {"amount": str(amount), "decimals": 6}}}}}}


def others(n=5):
    return [acct("Holder%038d" % i, (100 - i) * 10**6) for i in range(n)]


class FakeBot:
    DRY_RUN = True
    CHAT_ID = -1000000000000

    def __init__(self):
        self.sent, self.photos, self.logs, self.acts = [], [], [], []

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why})
        return {"ok": True}

    def send_photos(self, images, why, caption=None, thread=None, reply_to=None, chat_id=None):
        assert all(os.path.exists(p) for p in images)
        self.photos.append({"images": list(images), "caption": caption, "size": os.path.getsize(images[0])})
        return {"ok": True}

    def act(self, method, why, **kw):
        self.acts.append((method, why))
        return {"ok": True}

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def is_privileged(self, msg):
        return False

    def msg_thread(self, msg):
        return None


def dm(uid, text):
    return {"message_id": 5, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}, "text": text}


class T(unittest.TestCase):
    def setUp(self):
        CFG["mode"] = "public"
        H.COOL.clear()
        H._cache.update(at=0.0, owners=None)
        H.HOLDERS_FN = lambda: others() + [acct(W, 50 * 10**6), acct(W, 5 * 10**6)]
        H.OWNER_INFO_FN = lambda owners: {o: None for o in owners}
        dm_waiting.clear(77)

    def test_rank_groups_owner_accounts(self):
        b = FakeBot()
        H.run(b, dm(77, W), W, True)
        txt = "\n".join(x["text"] for x in b.sent)
        self.assertIn("Rank #6 of 6", txt)
        self.assertEqual(len(b.photos), 1)
        self.assertGreater(b.photos[0]["size"], 5000)
        self.assertFalse(os.path.exists(b.photos[0]["images"][0]))   # temp card removed

    def test_rank_math(self):
        owners = H.rank_table(others() + [acct(W, 99_500_000)])
        self.assertEqual(H.rank_of(W, owners)[0], 2)
        tie = H.rank_table([acct("A", 10), acct("B", 10), acct("C", 5)])
        self.assertEqual(H.rank_of("B", tie)[0], 1)

    def test_not_a_holder(self):
        b = FakeBot()
        H.run(b, dm(77, W), "9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin", True)
        self.assertIn("no holder rank", b.sent[-1]["text"])
        self.assertEqual(b.photos, [])

    def test_rpc_failure_is_not_a_rank(self):
        def boom():
            raise RuntimeError("rpc down")
        H.HOLDERS_FN = boom
        b = FakeBot()
        H.run(b, dm(77, W), W, True)
        self.assertIn("couldn't read", b.sent[-1]["text"])
        self.assertNotIn("Rank #", b.sent[-1]["text"])
        self.assertEqual(b.photos, [])

    def test_malformed_data_is_not_a_rank(self):
        H.HOLDERS_FN = lambda: [{"account": {}}]
        b = FakeBot()
        H.run(b, dm(77, W), W, True)
        self.assertIn("couldn't read", b.sent[-1]["text"])
        self.assertEqual(b.photos, [])

    def test_secret_refused_before_cooldown_and_deleted(self):
        b = FakeBot()
        H.COOL.hit("u:77", 20)
        called = []
        H.HOLDERS_FN = lambda: called.append(1) or []
        H.run(b, dm(77, SEED), SEED, True)
        self.assertIn("STOP", b.sent[-1]["text"])
        self.assertTrue(any(a[0] == "deleteMessage" or "delete" in a[1] for a in b.acts) or
                        any("secret" in a for a, _ in b.logs))
        self.assertEqual(called, [])
        self.assertNotIn("abandon", " ".join(x["text"] for x in b.sent))

    def test_off_mode(self):
        CFG["mode"] = "off"
        b = FakeBot()
        self.assertFalse(H.run(b, dm(77, W), W, True))
        self.assertEqual(b.sent, [])

    def test_invalid_input(self):
        b = FakeBot()
        H.run(b, dm(78, "hello"), "hello", True)
        self.assertIn("doesn't look like", b.sent[-1]["text"])

    def test_menu_button_registered_and_grouped(self):
        import guided_tools
        import free_tools_menu
        self.assertIn("holder_rank_tg", guided_tools.TOOL_MODULES)
        keys = [free_tools_menu._button_key(b) for _, _, btns in free_tools_menu.grouped() for b in btns]
        self.assertIn("holderrank", keys)
        wallet = [btns for cid, _, btns in free_tools_menu.grouped() if cid == "wallet"][0]
        self.assertIn("holderrank", [free_tools_menu._button_key(b) for b in wallet])

    def test_log_redaction(self):
        self.assertIn("redacted", H.redact_for_log("/holderrank " + SEED))



class ReviewFixes(unittest.TestCase):
    def setUp(self):
        CFG["mode"] = "public"
        H.COOL.clear()
        H._cache.update(at=0.0, owners=None, accounts=None, stale_age=None)
        H.OWNER_INFO_FN = lambda owners: {o: "11111111111111111111111111111111" for o in owners}
        dm_waiting.clear(77)

    def tearDown(self):
        H.OWNER_INFO_FN = None
        H.HOLDERS_FN = None

    def test_pool_locker_burn_and_program_owned_not_counted(self):
        pool = dict(acct("FhVo3mqL8PW5pH5U2CN4XE33DokiyZnUwuGpH2hmHLuM", 800 * 10**6),
                    pubkey="2P5LsCZpEUGxyMWb5iNvF9fq9rusJvYbsCEtXzLpGpqo")
        burn = acct("11111111111111111111111111111111", 6 * 10**6)
        prog = acct("ProgramOwned1111111111111111111111111111111", 7 * 10**6)
        H.OWNER_INFO_FN = lambda owners: {o: ("SomeProgram111111111111111111111111111111111" if o.startswith("ProgramOwned")
                                             else "11111111111111111111111111111111") for o in owners}
        owners = H.rank_table(others() + [acct(W, 50 * 10**6), pool, burn, prog],
                              H.OWNER_INFO_FN([]))
        full = {o: ("SomeProgram111111111111111111111111111111111" if o.startswith("ProgramOwned") else None)
                for o in H.rank_table(others() + [acct(W, 50 * 10**6), prog])}
        owners = H.rank_table(others() + [acct(W, 50 * 10**6), pool, burn, prog], full)
        self.assertEqual(len(owners), 6)
        self.assertNotIn("FhVo3mqL8PW5pH5U2CN4XE33DokiyZnUwuGpH2hmHLuM", owners)
        self.assertEqual(H.rank_of(W, owners)[0], 6)

    def test_stale_snapshot_used_with_age_and_expires(self):
        H.HOLDERS_FN = lambda: others() + [acct(W, 50 * 10**6)]
        owners, stale = H.holders()
        self.assertIsNone(stale)
        H._cache["at"] = __import__("time").time() - 600   # older than ttl, inside 30 min

        def boom():
            raise RuntimeError("rpc down")
        H.HOLDERS_FN = boom
        owners2, stale2 = H.holders()
        self.assertEqual(owners2, owners)
        self.assertGreater(stale2, 500)
        b = FakeBot()
        H.run(b, dm(77, W), W, True)
        self.assertIn("min ago", "\n".join(x["text"] for x in b.sent))
        H._cache["at"] = __import__("time").time() - 2000   # older than 30 min
        H.COOL.clear()
        b = FakeBot()
        H.run(b, dm(77, W), W, True)
        self.assertIn("couldn't read", b.sent[-1]["text"])

    def test_token_account_maps_to_owner(self):
        a = dict(acct(W, 50 * 10**6), pubkey="5jTQBPMD5aG1QcomXpxaPzRAUpJKyZr4CBJw1M36LXs4")
        H.HOLDERS_FN = lambda: others() + [a]
        b = FakeBot()
        H.run(b, dm(77, "5jTQBPMD5aG1QcomXpxaPzRAUpJKyZr4CBJw1M36LXs4"), "5jTQBPMD5aG1QcomXpxaPzRAUpJKyZr4CBJw1M36LXs4", True)
        txt = "\n".join(x["text"] for x in b.sent)
        self.assertIn("token account", txt)
        self.assertIn("Rank #", txt)

    def test_card_says_basis(self):
        b = FakeBot()
        H.HOLDERS_FN = lambda: others() + [acct(W, 50 * 10**6)]
        H.run(b, dm(77, W), W, True)
        self.assertIn("not counted", "\n".join(x["text"] for x in b.sent))
        self.assertIn("holder wallets", "\n".join(x["text"] for x in b.sent))


class ThroughBot(unittest.TestCase):
    def setUp(self):
        # keep dry-run test traffic out of the live recent.jsonl / mod_state.json
        import bot
        self._saved = {}
        td = tempfile.mkdtemp(prefix="hr_bot_")
        for name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH"):
            if hasattr(bot, name):
                self._saved[name] = getattr(bot, name)
                setattr(bot, name, os.path.join(td, os.path.basename(getattr(bot, name))))

    def tearDown(self):
        import bot
        for name, v in self._saved.items():
            setattr(bot, name, v)

    def test_bad_dm_paste_keeps_prompt_open(self):
        import bot
        H0 = sys.modules["holder_rank_tg"]
        sent = []
        uid = 616161
        with mock.patch.object(H0, "mode", return_value="public"), mock.patch.object(H0, "SYNC", True), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append(t_) or {"ok": True}), \
                mock.patch.object(bot, "act", return_value={"ok": True}):
            dm_waiting.set_waiting(uid, "holderrank", 600)
            bot.process({}, {"update_id": 31, "message": dm(uid, "hello there")})
            self.assertEqual(dm_waiting.current(uid), "holderrank")
            H0.COOL.clear()
            bot.process({}, {"update_id": 32, "message": dm(uid, "still not an address")})
        self.assertEqual(dm_waiting.current(uid), "holderrank")
        self.assertEqual(sum("doesn't look like" in s for s in sent), 2)
        dm_waiting.clear(uid)

    def test_group_holderrank_moderation_and_negative_control(self):
        import bot
        H0 = sys.modules["holder_rank_tg"]
        scams = ["https://claim-free-airdrop.example/connect", "join https://t.me/+AbCdEfGhIjK"]
        with mock.patch.object(H0, "mode", return_value="public"):
            for scam in scams:
                self.assertIsNotNone(bot.classify(msg_g(scam))[0])
                self.assertIsNotNone(bot.classify(msg_g("/holderrank " + scam))[0], scam)
            self.assertTrue(bot.guided_tools.moderation_exempt(bot, msg_g("/holderrank " + W)))
        acts, sent = [], []
        m = msg_g("/holderrank " + W)
        with mock.patch.object(H0, "mode", return_value="public"), mock.patch.object(H0, "SYNC", True), \
                mock.patch.object(H0, "holders", return_value=({W: 5, "Other": 9}, None)), \
                mock.patch.object(bot, "is_privileged", return_value=False), \
                mock.patch.object(bot, "act", side_effect=lambda meth, why, **kw: acts.append(meth) or {"ok": True}), \
                mock.patch.object(bot, "api", side_effect=lambda meth, *a, **kw: acts.append(meth) or {"ok": True, "result": {}}), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append(why) or {"ok": True}), \
                mock.patch.object(bot, "send_photos", side_effect=lambda *a, **k: {"ok": True}):
            H0.COOL.clear()
            bot.process({}, {"update_id": 41, "message": m})
        self.assertEqual([a for a in acts if a in ("banChatMember", "restrictChatMember", "deleteMessage")], [])
        self.assertIn("command:/holderrank", sent)
        # negative control: the same scam link without the exempt single address is deleted/moderated
        acts.clear()
        bad = msg_g("/holderrank https://claim-free-airdrop.example/connect")
        with mock.patch.object(H0, "mode", return_value="public"), \
                mock.patch.object(bot, "is_privileged", return_value=False), \
                mock.patch.object(bot, "act", side_effect=lambda meth, why, **kw: acts.append(meth) or {"ok": True}), \
                mock.patch.object(bot, "api", side_effect=lambda meth, *a, **kw: acts.append(meth) or {"ok": True, "result": {}}), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: {"ok": True}):
            bot.process({}, {"update_id": 42, "message": bad})
        self.assertTrue(any(a in ("deleteMessage", "banChatMember", "restrictChatMember") for a in acts), acts)


def msg_g(text):
    return {"message_id": 3, "from": {"id": 434343, "first_name": "g"}, "chat": {"id": __import__("bot").CHAT_ID, "type": "supergroup"},
            "text": text, "date": int(__import__("time").time()),
            "entities": [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]}


class Pass3Review(unittest.TestCase):
    def setUp(self):
        CFG["mode"] = "public"
        H.COOL.clear()
        H._cache.update(at=0.0, owners=None, accounts=None, stale_age=None)

    def tearDown(self):
        H.OWNER_INFO_FN = None
        H.HOLDERS_FN = None

    def test_failed_owner_lookup_uses_last_good_and_never_saves_unverified(self):
        prog = acct("ProgramOwned1111111111111111111111111111111", 900 * 10**12)
        H.OWNER_INFO_FN = lambda owners: {o: None for o in owners}
        H.HOLDERS_FN = lambda: others() + [acct(W, 50 * 10**6)]
        good, _ = H.holders()
        H._cache["at"] = __import__("time").time() - 600

        def boom(owners):
            raise RuntimeError("owner lookup down")
        H.OWNER_INFO_FN = boom
        H.HOLDERS_FN = lambda: others() + [acct(W, 50 * 10**6), prog]
        owners, stale = H.holders()
        self.assertEqual(owners, good)
        self.assertIsNotNone(stale)
        self.assertEqual(H._cache["owners"], good)
        self.assertNotIn("ProgramOwned1111111111111111111111111111111", H._cache["owners"])

    def test_failed_owner_lookup_without_snapshot_is_could_not_check(self):
        def boom(owners):
            raise RuntimeError("down")
        H.OWNER_INFO_FN = boom
        H.HOLDERS_FN = lambda: others() + [acct(W, 50 * 10**6)]
        b = FakeBot()
        H.run(b, dm(77, W), W, True)
        self.assertIn("couldn't read", b.sent[-1]["text"])
        self.assertIsNone(H._cache["owners"])

    def test_stale_age_measured_after_failed_fetch(self):
        H.OWNER_INFO_FN = lambda owners: {o: None for o in owners}
        H.HOLDERS_FN = lambda: others() + [acct(W, 50 * 10**6)]
        H.holders()
        clock = [__import__("time").time()]
        real = H.time.time
        H._cache["at"] = clock[0] - 1700

        def slow():
            clock[0] += 150
            raise RuntimeError("slow fail")
        H.HOLDERS_FN = slow
        H.time.time = lambda: clock[0]
        try:
            with self.assertRaises(Exception):
                H.holders()
        finally:
            H.time.time = real


class Pass5Lows(unittest.TestCase):
    def test_malformed_owner_record_is_a_failed_lookup(self):
        # P4-N5: {} or {"owner": null} is not "account does not exist"
        import io
        owners = ["OwnA", "OwnB"]
        for bad in ({}, {"owner": None}, {"owner": ""}):
            reply = json.dumps({"result": {"value": [{"owner": "11111111111111111111111111111111"}, bad]}}).encode()

            class R(io.BytesIO):
                def __enter__(self):
                    return self
                def __exit__(self, *a):
                    return False
            with mock.patch.object(H.urllib.request, "urlopen", side_effect=lambda *a, **k: R(reply)):
                with self.assertRaises(Exception):
                    H._owner_programs(owners)
        ok = json.dumps({"result": {"value": [None, {"owner": "11111111111111111111111111111111"}]}}).encode()

        class R2(io.BytesIO):
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
        with mock.patch.object(H.urllib.request, "urlopen", side_effect=lambda *a, **k: R2(ok)):
            self.assertEqual(H._owner_programs(owners), {"OwnA": None, "OwnB": "11111111111111111111111111111111"})

if __name__ == "__main__":
    unittest.main(verbosity=2)
