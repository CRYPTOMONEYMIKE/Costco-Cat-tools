#!/usr/bin/env python3
"""Cat Caption Contest (/caption) tests. Offline, dry-run, temp state file, no network.

Unit tests use a fake bot object; Integration tests go through guided_tools (DM prompt routing, /cancel, menu button)
and the real bot.process() with Telegram calls mocked."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import json  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from unittest import mock  # noqa: E402

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if os.path.isdir("/workspace/telegram") and "/workspace/telegram" not in sys.path:
    sys.path.append("/workspace/telegram")
import requests  # noqa: E402


def _blocked(*a, **k):
    raise RuntimeError("network blocked in test")


requests.sessions.Session.request = _blocked
import urllib.request  # noqa: E402
urllib.request.urlopen = _blocked
import atexit  # noqa: E402
import shutil  # noqa: E402

import caption_contest_tg as C  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="captions_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
C.STATE_PATH = os.path.join(_TEST_DIR, "caption_contest.json")
C.TAP_GAP_SECONDS = 0.0
SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
PRIVKEY = "4Z7cXSyeFR8wNGMVXUE1TwtKn5D5Vu7FzEv69dokLv7KrQk7h6pu4LF8ZRR9yQBhc7uSM6RTTZtU1fmaxiNrxXrs"
_uid = [930000000]


def new_uid():
    _uid[0] += 1
    return _uid[0]


def noon(y, m, d):
    tz = C.TZ or timezone.utc
    return datetime(y, m, d, 12, 0, tzinfo=tz).timestamp()


class FakeB:
    def __init__(self, admin=True, admins=None, edit_res=None):
        self.admin = admin
        self.admins = admins
        self.acts, self.sent, self.logs = [], [], []
        self.CHAT_ID = -100
        self.edit_res = edit_res

    def act(self, method, why, **p):
        self.acts.append((method, why, p))
        if method == "editMessageText" and self.edit_res is not None:
            return self.edit_res
        return {"ok": True, "result": {"message_id": 5}}

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why, "chat_id": chat_id, "markup": reply_markup})
        return {"ok": True, "result": {"message_id": 6}}

    def msg_thread(self, msg):
        return None

    def is_privileged(self, msg):
        if self.admins is not None:
            return (msg.get("from") or {}).get("id") in self.admins
        return self.admin

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def screens(self):
        return [a[2]["text"] for a in self.acts if a[0] == "editMessageText"]

    def toasts(self):
        return [a[2].get("text") for a in self.acts if a[0] == "answerCallbackQuery"]

    def all_text(self):
        return "\n".join(self.screens() + [s["text"] for s in self.sent] + [str(t) for t in self.toasts()])


def cb(uid, data, private=True):
    return {"id": "c%d" % uid, "from": {"id": uid, "first_name": "Alice", "username": "alice_real"}, "data": data,
            "message": {"message_id": 77, "chat": {"id": uid if private else -100, "type": "private" if private else "supergroup"}}}


def msg(uid, text, private=True):
    return {"message_id": 500 + uid % 1000, "from": {"id": uid, "first_name": "Alice", "username": "alice_real"},
            "chat": {"id": uid if private else -100, "type": "private" if private else "supergroup"}, "text": text}


class Base(unittest.TestCase):
    MODE = "admins"
    APPROVAL = True

    def setUp(self):
        conf = dict(C.DEFAULTS, mode=self.MODE, require_approval=self.APPROVAL, entry_cooldown_seconds=0)
        self.p = mock.patch.object(C, "cfg", return_value=conf)
        self.p.start()
        self.clock = [noon(2026, 12, 30)]
        self.t = mock.patch.object(C, "_now", side_effect=lambda: self.clock[0])
        self.t.start()
        C._cool.clear()
        C._board_last["t"] = None
        C._group_btn_last["t"] = None
        C._member_cache.clear()
        C._enter_week.clear()
        C._last_tap.clear()
        if os.path.exists(C.STATE_PATH):
            os.remove(C.STATE_PATH)

    def tearDown(self):
        self.p.stop()
        self.t.stop()

    def enter(self, B, uid, text):
        return C.run(B, msg(uid, text), text, True)

    def entry(self, uid):
        w = C._week(C.snapshot(), C.week_key())
        return C.own_entry(w, uid)

    def approve_all(self, B):
        w = C._week(C.snapshot(), C.week_key())
        for eid, e in list(w["entries"].items()):
            if e["status"] == "pending":
                C.on_callback(B, cb(1, "cap:ok:%s:%s" % (eid, C.text_hash(e["text"]))))


class Checks(unittest.TestCase):
    def ok(self, s):
        cap, why = C.check_caption(s)
        self.assertIsNotNone(cap, (s, why))
        return cap

    def bad(self, s):
        cap, why = C.check_caption(s)
        self.assertIsNone(cap, s)
        self.assertTrue(why)
        return why

    def test_good_captions(self):
        for s in ("When the samples lady says one per person", "Me guarding the last rotisserie chicken like it's $CCAT",
                  "Costco Pussy Cat has entered the chat", "48 rolls fit if you believe", "$1.50 forever, grape soda too",
                  "Scraping the bottom of the cart", "That claims to be fresh?"):
            self.ok(s)

    def test_cleaning(self):
        self.assertEqual(self.ok("  hi\n\nthere\u200b  cat "), "hi there cat")

    def test_length(self):
        self.bad("hi")
        self.bad("x" * 121)
        self.ok("x" * 120)
        self.bad("y" * 5000)

    def test_links_mentions_addresses_phones(self):
        for s in ("check https://evil.xyz now", "go to costcocat-airdrop.com", "visit www.x.io", "join t.me/fakegroup",
                  "ask @fake_admin lol", "buy EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH today",
                  "send to 0x1234567890abcdef1234", "call 604 555 1234 now"):
            self.bad(s)

    def test_promo_and_secret_words(self):
        for s in ("dm me for a giveaway", "presale live, 100x", "send sol and get double", "type your seed phrase here",
                  "claim your prize cat"):
            self.bad(s)

    def test_swearing(self):
        for s in ("what the fuck cat", "this is sh1t", "b1tch please"):
            self.bad(s)


class Rules(Base):
    def test_enter_pending_then_approved(self):
        B, uid = FakeB(), new_uid()
        self.enter(B, uid, "Cart full of churros")
        eid, e = self.entry(uid)
        self.assertEqual((e["status"], e["text"]), ("pending", "Cart full of churros"))
        self.assertIn("admin will check", B.sent[-1]["text"])
        self.approve_all(B)
        self.assertEqual(self.entry(uid)[1]["status"], "approved")

    def test_one_entry_per_week_and_edit_until_voted(self):
        B, a, v = FakeB(), new_uid(), new_uid()
        self.enter(B, a, "First try caption")
        self.enter(B, a, "Second better caption")
        w = C._week(C.snapshot(), C.week_key())
        self.assertEqual(len(w["entries"]), 1)
        eid, e = self.entry(a)
        self.assertEqual(e["text"], "Second better caption")
        self.approve_all(B)
        C.on_callback(B, cb(v, "cap:pick:" + eid))
        self.enter(B, a, "Third caption attempt")
        self.assertEqual(self.entry(a)[1]["text"], "Second better caption")
        self.assertIn("locked", B.sent[-1]["text"])

    def test_bad_caption_reprompts_and_is_not_saved(self):
        B, uid = FakeB(), new_uid()
        with mock.patch.object(C, "_wait_for_caption", return_value=True) as w:
            self.enter(B, uid, "see https://scam.io")
        self.assertTrue(w.called)
        self.assertIsNone(self.entry(uid)[0])
        self.assertIn("No links", B.sent[-1]["text"])

    def test_no_approval_mode_is_live_at_once(self):
        with mock.patch.object(C, "cfg", return_value=dict(C.DEFAULTS, mode="admins", require_approval=False)):
            B, uid = FakeB(), new_uid()
            self.enter(B, uid, "Instant caption here")
            self.assertEqual(self.entry(uid)[1]["status"], "approved")

    def test_voting_rules(self):
        B, a, b, v = FakeB(), new_uid(), new_uid(), new_uid()
        self.enter(B, a, "Caption from A here")
        self.enter(B, b, "Caption from B here")
        self.approve_all(B)
        ea, eb = self.entry(a)[0], self.entry(b)[0]
        C.on_callback(B, cb(a, "cap:pick:" + ea))
        self.assertIn("You can't vote for your own caption.", B.toasts())
        C.on_callback(B, cb(v, "cap:pick:" + ea))
        C.on_callback(B, cb(v, "cap:pick:" + ea))
        self.assertIn("That's already your vote.", B.toasts())
        C.on_callback(B, cb(v, "cap:pick:" + eb))
        self.assertIn("\u2705 Vote moved!", B.toasts())
        w = C._week(C.snapshot(), C.week_key())
        self.assertEqual(C.tally(w), {ea: 0, eb: 1})
        C.on_callback(B, cb(v, "cap:pick:deadbeef"))
        self.assertIn("That caption isn't in the contest anymore.", B.toasts())

    def test_cannot_vote_for_pending_or_rejected(self):
        B, a, v = FakeB(), new_uid(), new_uid()
        self.enter(B, a, "Waiting caption here")
        ea = self.entry(a)[0]
        C.on_callback(B, cb(v, "cap:pick:" + ea))
        self.assertIn("That caption isn't in the contest anymore.", B.toasts())
        C.on_callback(B, cb(1, "cap:no:%s:%s" % (ea, C.text_hash(self.entry(a)[1]["text"]))))
        self.assertEqual(self.entry(a)[1]["status"], "rejected")
        C.on_callback(B, cb(v, "cap:pick:" + ea))
        self.assertEqual(C.tally(C._week(C.snapshot(), C.week_key())), {})

    def test_non_admin_cannot_review(self):
        B = FakeB(admins={1})
        a = new_uid()
        with mock.patch.object(C, "cfg", return_value=dict(C.DEFAULTS, mode="public")), \
                mock.patch.object(C, "is_group_member", return_value=True):   # v2 M4: public mode needs group membership
            self.enter(B, a, "Member caption here")
            ea = self.entry(a)[0]
            ea = ea or "abcdef12"
            C.on_callback(B, cb(a, "cap:ok:%s:%s" % (ea, "00000000")))
            self.assertIn("Only admins can review captions.", B.toasts())
            self.assertEqual(self.entry(a)[1]["status"], "pending")
            C.on_callback(B, cb(a, "cap:review"))
            C.run(B, msg(a, "/captionreview"), "", True)
            self.assertIn("for admins", B.sent[-1]["text"])
            C.run(B, msg(a, "/captionprompt Hacked prompt"), "Hacked prompt", True)
            self.assertNotIn("Hacked", json.dumps(C.snapshot()))

    def test_delete_entry_removes_votes(self):
        B, a, v = FakeB(), new_uid(), new_uid()
        self.enter(B, a, "Delete me caption")
        self.approve_all(B)
        ea = self.entry(a)[0]
        C.on_callback(B, cb(v, "cap:pick:" + ea))
        C.on_callback(B, cb(a, "cap:delete"))
        C.on_callback(B, cb(a, "cap:deleteyes"))
        w = C._week(C.snapshot(), C.week_key())
        self.assertEqual((w["entries"], w["votes"]), ({}, {}))

    def test_standings_order_and_tie(self):
        B = FakeB()
        a, b, c = new_uid(), new_uid(), new_uid()
        for u, txt in ((a, "Alpha caption here"), (b, "Bravo caption here"), (c, "Charlie caption here")):
            self.enter(B, u, txt)
            self.clock[0] += 60
        self.approve_all(B)
        ea, eb, ec = self.entry(a)[0], self.entry(b)[0], self.entry(c)[0]
        for _ in range(3):
            C.on_callback(B, cb(new_uid(), "cap:pick:" + eb))
        C.on_callback(B, cb(new_uid(), "cap:pick:" + ec))
        C.on_callback(B, cb(new_uid(), "cap:pick:" + ea))
        rows = C.standings(C._week(C.snapshot(), C.week_key()))
        self.assertEqual([r[0] for r in rows], [eb, ea, ec])   # tie goes to the earlier entry

    def test_week_rollover_and_last_winner(self):
        B, a, v = FakeB(), new_uid(), new_uid()
        self.enter(B, a, "Last week winner")
        self.approve_all(B)
        C.on_callback(B, cb(v, "cap:pick:" + self.entry(a)[0]))
        self.clock[0] = noon(2027, 1, 5)
        self.assertIsNone(self.entry(a)[0])
        text = C.board_text(C.snapshot(), group=True)
        self.assertIn("Last week winner", text)
        self.assertNotIn(str(a), text)
        admin_text = C.board_text(C.snapshot(), admin=True)
        self.assertIn("user id %d" % a, admin_text)

    def test_old_weeks_trimmed(self):
        B = FakeB()
        for i in range(9):
            self.clock[0] = noon(2026, 11, 2) + i * 7 * 86400
            self.enter(B, new_uid(), "Week caption %s" % "abcdefghi"[i])
        self.assertLessEqual(len(C.snapshot()["weeks"]), C.WEEKS_KEPT)

    def test_prompt_rotation_and_admin_override(self):
        self.assertIn(C.default_prompt("2026-W53"), C.PROMPTS)
        B, adm = FakeB(), new_uid()
        C.run(B, msg(adm, "/captionprompt Costco Cat meets a giant teddy bear"), "Costco Cat meets a giant teddy bear", True)
        self.assertEqual(C.prompt_for(C.snapshot(), C.week_key()), "Costco Cat meets a giant teddy bear")
        C.run(B, msg(adm, "/captionprompt https://bad.io"), "https://bad.io", True)
        self.assertIn("No links", B.sent[-1]["text"])
        C.run(B, msg(adm, "/captionprompt reset"), "reset", True)
        self.assertEqual(C.prompt_for(C.snapshot(), C.week_key()), C.default_prompt(C.week_key()))

    def test_state_file_private_no_names(self):
        B, a = FakeB(), new_uid()
        self.enter(B, a, "Privacy check caption")
        with open(C.STATE_PATH, encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn("Alice", raw)
        self.assertNotIn("alice_real", raw)
        self.assertEqual(os.stat(C.STATE_PATH).st_mode & 0o777, 0o600)

    def test_corrupt_and_garbage_state(self):
        with open(C.STATE_PATH, "w") as f:
            f.write("{nope")
        self.assertEqual(C.snapshot()["weeks"], {})
        bad = {"weeks": {C.week_key(): {"entries": {"zz": 1, "abcdef12": {"uid": "x"}, "12345678": {"uid": 5, "text": "ok", "status": "approved"}},
                                        "votes": {"9": "nothere", "8": "12345678"}}}, "prompts": []}
        with open(C.STATE_PATH, "w") as f:
            json.dump(bad, f)
        w = C._week(C.snapshot(), C.week_key())
        self.assertEqual(list(w["entries"]), ["12345678"])
        self.assertEqual(w["votes"], {"8": "12345678"})

    def test_entry_cooldown(self):
        with mock.patch.object(C, "cfg", return_value=dict(C.DEFAULTS, mode="admins", entry_cooldown_seconds=30)):
            B, a = FakeB(), new_uid()
            self.enter(B, a, "First caption ok")
            self.enter(B, a, "Second too fast")
            self.assertIn("Slow down", B.sent[-1]["text"])
            self.assertEqual(self.entry(a)[1]["text"], "First caption ok")

    def test_concurrent_votes_record_once_each(self):
        B, a = FakeB(), new_uid()
        self.enter(B, a, "Concurrency caption")
        self.approve_all(B)
        ea = self.entry(a)[0]
        voters = [new_uid() for _ in range(12)]
        ths = [threading.Thread(target=C.on_callback, args=(FakeB(), cb(v, "cap:pick:" + ea))) for v in voters]
        [t.start() for t in ths]
        [t.join() for t in ths]
        self.assertEqual(C.tally(C._week(C.snapshot(), C.week_key()))[ea], 12)


class Screens(Base):
    def test_home_and_vote_paging(self):
        B = FakeB()
        for i in range(12):
            self.enter(B, new_uid(), "Paging caption number %s" % "abcdefghijkl"[i])
        self.approve_all(B)
        v = new_uid()
        C.on_callback(B, cb(v, "cap:vote:0"))
        s0 = B.screens()[-1]
        self.assertIn("Page 1 of 3", s0)
        C.on_callback(B, cb(v, "cap:vote:2"))
        self.assertIn("Page 3 of 3", B.screens()[-1])
        C.on_callback(B, cb(v, "cap:vote:999"))
        self.assertIn("Page 3 of 3", B.screens()[-1])
        C.run(B, msg(v, "/caption"), "", True)
        self.assertIn("This week's scene", B.sent[-1]["text"])

    def test_own_caption_not_in_vote_list(self):
        B, a = FakeB(), new_uid()
        self.enter(B, a, "My very own caption")
        self.approve_all(B)
        C.on_callback(B, cb(a, "cap:vote:0"))
        self.assertNotIn("My very own caption", B.screens()[-1])

    def test_vote_order_differs_by_voter(self):
        eids = ["%08x" % i for i in range(10)]
        orders = {tuple(C.voter_order("2026-W53", u, eids, "v1")) for u in range(20)}
        self.assertGreater(len(orders), 1)

    def test_bad_callbacks(self):
        B, uid = FakeB(), new_uid()
        for data in ("cap:pick:XYZ", "cap:vote:-1", "cap:ok:123", "cap:nope", "cap:" + "a" * 80):
            C.on_callback(B, cb(uid, data))
        self.assertEqual(B.screens(), [])
        self.assertTrue(all("expired" in str(t) for t in B.toasts()))

    def test_fast_double_tap_edits_once(self):
        B, uid = FakeB(), new_uid()
        with mock.patch.object(C, "TAP_GAP_SECONDS", 5.0):
            C.on_callback(B, cb(uid, "cap:how"))
            C.on_callback(B, cb(uid, "cap:how"))
        self.assertEqual(len(B.screens()), 1)

    def test_edit_gone_vs_429(self):
        B = FakeB(edit_res={"ok": False, "description": "Bad Request: message to edit not found"})
        C.on_callback(B, cb(new_uid(), "cap:how"))
        self.assertEqual(len(B.sent), 1)
        B2 = FakeB(edit_res={"ok": False, "description": "Too Many Requests: retry after 3"})
        C.on_callback(B2, cb(new_uid(), "cap:how"))
        self.assertEqual(B2.sent, [])

    def test_group_callback_redirects(self):
        B = FakeB()
        C.on_callback(B, cb(new_uid(), "cap:home", private=False))
        self.assertTrue(B.acts[-1][2]["url"].endswith("start=captions"))


class Access(Base):
    def test_admins_only(self):
        B, uid = FakeB(admin=False), new_uid()
        self.assertFalse(C.run(B, msg(uid, "/caption"), "", True))
        self.assertFalse(C.run(B, msg(uid, "a caption"), "a caption", True))
        C.on_callback(B, cb(uid, "cap:home"))
        self.assertIn("switched off", str(B.toasts()))
        self.assertEqual(B.sent, [])

    def test_off(self):
        with mock.patch.object(C, "cfg", return_value={"mode": "off"}):
            self.assertFalse(C.handles("caption"))
        with mock.patch.object(C, "cfg", return_value={"mode": "weird"}):
            self.assertEqual(C.mode(), "off")


class Group(Base):
    def test_group_caption_one_button_with_cooldown(self):
        B, uid = FakeB(), new_uid()
        C.run(B, msg(uid, "/caption", private=False), "", False)
        C.run(B, msg(uid, "/caption", private=False), "", False)
        self.assertEqual(len(B.sent), 1)
        self.assertTrue(B.sent[0]["markup"]["inline_keyboard"][0][0]["url"].endswith("start=captions"))

    def test_group_text_after_command_is_never_an_entry(self):
        B, uid = FakeB(), new_uid()
        C.run(B, msg(uid, "/caption Group typed caption", private=False), "Group typed caption", False)
        self.assertIsNone(self.entry(uid)[0])

    def test_group_board_rate_limited(self):
        B = FakeB()
        a = new_uid()
        C.run(B, msg(a, "/captionboard", private=False), "", False)
        C.run(B, msg(a, "/captionboard", private=False), "", False)
        for _ in range(10):
            C.run(B, msg(new_uid(), "/captionboard", private=False), "", False)
        self.assertEqual(len(B.sent), 1)

    def test_group_board_only_approved_and_no_personal_data(self):
        B = FakeB()
        a, b = new_uid(), new_uid()
        self.enter(B, a, "Approved funny line")
        self.approve_all(B)
        self.enter(B, b, "Still pending line")
        G = FakeB()
        C.run(G, msg(new_uid(), "/captionboard", private=False), "", False)
        text = G.sent[0]["text"]
        self.assertIn("Approved funny line", text)
        self.assertNotIn("Still pending line", text)
        for bad in ("Alice", "alice_real", str(a), str(b), "user id"):
            self.assertNotIn(bad, text)

    def test_admin_commands_in_group_do_nothing_admin(self):
        B, uid = FakeB(), new_uid()
        C.run(B, msg(uid, "/captionprompt New scene text", private=False), "New scene text", False)
        self.assertNotIn("New scene", json.dumps(C.snapshot()))


class Secrets(Base):
    def check(self, private, payload, as_entry=False):
        B, uid = FakeB(), new_uid()
        text = payload if as_entry else "/caption " + payload
        self.assertTrue(C.run(B, msg(uid, text, private=private), payload, private))
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts) or any(lg[0] == "WOULD_deleteMessage" for lg in B.logs))
        self.assertIn("STOP", B.all_text())
        self.assertNotIn(payload, B.all_text())
        self.assertNotIn(payload[:20], json.dumps(B.logs))
        if os.path.exists(C.STATE_PATH):
            with open(C.STATE_PATH, encoding="utf-8") as f:
                self.assertNotIn(payload[:20], f.read())

    def test_seed_as_command_and_as_entry(self):
        self.check(False, SEED)
        self.check(True, SEED)
        self.check(True, SEED, as_entry=True)

    def test_private_key(self):
        self.check(True, PRIVKEY, as_entry=True)
        self.check(False, PRIVKEY)

    def test_redact(self):
        self.assertEqual(C.redact_for_log("/caption " + SEED), "/caption [input not logged]")
        self.assertEqual(C.redact_for_log("/captionprompt@CostcopussycatCCAT_bot x"), "/captionprompt [input not logged]")
        self.assertIsNone(C.redact_for_log("/caption"))
        self.assertFalse(C.mod_input_ok("x"))
        self.assertTrue(C._pasted_secret(SEED))


class Integration(Base):
    @classmethod
    def setUpClass(cls):
        import guided_tools
        if "caption_contest_tg" not in guided_tools.TOOL_MODULES:
            raise unittest.SkipTest("not registered in guided_tools yet")
        cls.G = guided_tools

    def test_registered(self):
        G = self.G
        for c in ("caption", "captions", "catcaptions", "captionboard", "captionprompt", "captionreview"):
            self.assertTrue(G.handles(c), c)
        self.assertTrue(G.owns_callback("cap:home") and G.owns_callback("captions:open"))
        self.assertIn("caption_contest_tg", G.KNOWN_COMMANDS)

    def test_enter_flow_through_router(self):
        G = self.G
        B, uid = FakeB(), new_uid()
        self.assertTrue(G.handle_private(B, msg(uid, "/start captions")))
        self.assertIn("This week's scene", B.sent[-1]["text"])
        C.on_callback(B, cb(uid, "cap:enter"))
        self.assertIn("Send your caption", B.screens()[-1])
        self.assertTrue(G.handle_private(B, msg(uid, "Routed caption works")))
        self.assertEqual(self.entry(uid)[1]["text"], "Routed caption works")
        self.assertFalse(G.handle_private(B, msg(uid, "a second message is not taken")))

    def test_bad_entry_reprompts_through_router(self):
        G = self.G
        B, uid = FakeB(), new_uid()
        C.on_callback(B, cb(uid, "cap:enter"))
        G.handle_private(B, msg(uid, "visit scam.xyz"))
        self.assertIn("No links", B.sent[-1]["text"])
        self.assertTrue(G.handle_private(B, msg(uid, "Second try is clean")))
        self.assertEqual(self.entry(uid)[1]["text"], "Second try is clean")

    def test_cancel_drops_prompt(self):
        G = self.G
        B, uid = FakeB(), new_uid()
        C.on_callback(B, cb(uid, "cap:enter"))
        G.handle_private(B, msg(uid, "/cancel"))
        self.assertFalse(G.handle_private(B, msg(uid, "after cancel text")))
        self.assertIsNone(self.entry(uid)[0])

    def test_menu_button(self):
        B, uid = FakeB(), new_uid()
        self.G.on_menu_callback(B, cb(uid, "captions:open"))
        self.assertTrue(any(a[2].get("url", "").endswith("start=captions") for a in B.acts if a[0] == "answerCallbackQuery"))

    def test_group_router_and_non_admin_secret(self):
        B, uid = FakeB(), new_uid()
        self.assertTrue(self.G.on_command(B, {}, msg(uid, "/caption", private=False), "caption", ""))
        B2 = FakeB(admin=False)
        self.assertFalse(self.G.on_command(B2, {}, msg(new_uid(), "/caption", private=False), "caption", ""))
        B3 = FakeB(admin=False)
        self.assertTrue(self.G.on_command(B3, {}, msg(new_uid(), "/caption " + SEED, private=False), "caption", SEED))
        self.assertNotIn(SEED, B3.all_text())

    def test_bot_process_dm(self):
        import bot
        for name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
            if not hasattr(bot, name):
                raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % name)
            setattr(bot, name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, name))))
        import features
        features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")
        uid = new_uid()
        sent, acts = [], []
        m = {"message_id": uid, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"},
             "text": "/caption", "date": int(time.time()), "entities": [{"type": "bot_command", "offset": 0, "length": 8}]}
        with mock.patch.object(bot, "is_privileged", return_value=True), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_, k)) or {"ok": True}), \
                mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why, k)) or {"ok": True}), \
                mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api", k)) or {"ok": True, "result": {}}):
            bot.process({}, {"update_id": uid, "message": m})
            self.assertTrue(any("This week's scene" in t for _w, t, _k in sent), sent)
            bot.process({}, {"update_id": uid + 1, "callback_query": cb(uid, "cap:enter")})
            m2 = dict(m, message_id=uid + 2, text="Bot process caption", entities=[])
            bot.process({}, {"update_id": uid + 2, "message": m2})
        self.assertEqual(self.entry(uid)[1]["text"], "Bot process caption")

    def test_menu_category(self):
        import free_tools_menu as M
        self.assertIn("captions", [k for _cid, _l, keys in M.CATEGORIES for k in keys])


# ======================= Kepler #2 v1 review fixes (v2) =======================
def buttons(markup):
    return [b["callback_data"] for row in (markup or {}).get("inline_keyboard", []) for b in row]


def review_buttons(B_or_screen):
    _t, kb = B_or_screen
    return buttons(kb)


class MemberB(FakeB):
    """Fake bot that answers getChatMember."""
    def __init__(self, status="member", ok=True, admin=True, admins=None, admins_list=None, **kw):
        super().__init__(admin=admin, admins=admins, **kw)
        self.status, self.ok, self.member_calls = status, ok, 0
        self.admins_list = admins_list
        self.CHAT_ID = -100123

    def api(self, method, **p):
        if method == "getChatMember":
            self.member_calls += 1
            if not self.ok:
                return {"ok": False, "description": "network"}
            return {"ok": True, "result": {"status": self.status, "is_member": self.status not in ("left", "kicked")}}
        return {"ok": True, "result": {}}

    def admin_ids(self):
        return set(self.admins_list or [])


class ReviewFixes(Base):
    def approve_btn(self, uid=None):
        _t, kb = C.review_screen(C.snapshot())
        return [b for b in buttons(kb) if b.startswith("cap:ok:")][0]

    # H1
    def test_h1_stale_approve_after_edit_is_refused(self):
        B, a = FakeB(), new_uid()
        self.enter(B, a, "Harmless caption here")
        old = self.approve_btn()
        self.enter(B, a, "Totally different text admin never saw")
        C.on_callback(B, cb(1, old))
        self.assertEqual(self.entry(a)[1]["status"], "pending")
        self.assertEqual(self.entry(a)[1]["text"], "Totally different text admin never saw")
        self.assertTrue(any("Caption changed" in str(x) for x in B.toasts()), B.toasts())
        # the reloaded screen shows the new text with a fresh button that works
        self.assertIn("Totally different text admin never saw", B.screens()[-1])
        C.on_callback(B, cb(1, self.approve_btn()))
        self.assertEqual(self.entry(a)[1]["status"], "approved")

    def test_h1_stale_reject_after_edit_is_refused(self):
        B, a = FakeB(), new_uid()
        self.enter(B, a, "Harmless caption here")
        _t, kb = C.review_screen(C.snapshot())
        old = [b for b in buttons(kb) if b.startswith("cap:no:")][0]
        self.enter(B, a, "Changed caption text")
        C.on_callback(B, cb(1, old))
        self.assertEqual(self.entry(a)[1]["status"], "pending")

    def test_h1_old_format_button_without_hash_is_expired(self):
        B, a = FakeB(), new_uid()
        self.enter(B, a, "Harmless caption here")
        eid = self.entry(a)[0]
        C.on_callback(B, cb(1, "cap:ok:" + eid))
        self.assertIn("That button has expired. Type /caption.", B.toasts())
        self.assertEqual(self.entry(a)[1]["status"], "pending")

    def test_h1_buttons_carry_text_hash_and_same_text_resubmit_keeps_it(self):
        B, a = FakeB(), new_uid()
        self.enter(B, a, "Harmless caption here")
        btn = self.approve_btn()
        self.assertTrue(btn.endswith(C.text_hash("Harmless caption here")))
        self.enter(B, a, "Harmless caption here")
        self.assertEqual(self.approve_btn(), btn)
        C.on_callback(B, cb(1, btn))
        self.assertEqual(self.entry(a)[1]["status"], "approved")

    def test_h1_edit_of_approved_goes_back_to_pending_with_new_hash(self):
        B, a = FakeB(), new_uid()
        self.enter(B, a, "Harmless caption here")
        C.on_callback(B, cb(1, self.approve_btn()))
        self.enter(B, a, "Edited after approval")
        e = self.entry(a)[1]
        self.assertEqual(e["status"], "pending")
        self.assertEqual(e["rev"], 2)

    # M1
    def test_m1_admin_can_remove_approved_caption_and_votes(self):
        B, a, v = FakeB(), new_uid(), new_uid()
        self.enter(B, a, "Approved caption here")
        self.approve_all(B)
        eid, e = self.entry(a)
        C.on_callback(B, cb(v, "cap:pick:" + eid))
        C.on_callback(B, cb(1, "cap:approved:0"))
        self.assertIn("Approved caption here", B.screens()[-1])
        rm = [b for b in buttons(B.acts[-1][2]["reply_markup"]) if b.startswith("cap:rm:")][0]
        self.assertTrue(rm.endswith(C.text_hash(e["text"])))
        C.on_callback(B, cb(1, rm))
        w = C._week(C.snapshot(), C.week_key())
        self.assertEqual(w["entries"][eid]["status"], "rejected")
        self.assertEqual(C.tally(w), {})
        self.assertNotIn(str(v), w["votes"])
        self.assertNotIn("Approved caption here", C.board_text(C.snapshot(), group=True))
        C.on_callback(B, cb(new_uid(), "cap:pick:" + eid))
        self.assertIn("That caption isn't in the contest anymore.", B.toasts())
        # author and voter were told
        told = [s["chat_id"] for s in B.sent if s["why"] == "private:caption:notice"]
        self.assertIn(a, told)
        self.assertIn(v, told)

    def test_m1_remove_with_stale_hash_refused_and_non_admin_refused(self):
        B, a = FakeB(), new_uid()
        self.enter(B, a, "Approved caption here")
        self.approve_all(B)
        eid = self.entry(a)[0]
        C.on_callback(B, cb(1, "cap:rm:%s:%s" % (eid, C.text_hash("something else"))))
        self.assertEqual(self.entry(a)[1]["status"], "approved")
        B.admin = False
        with mock.patch.object(C, "cfg", return_value=dict(C.DEFAULTS, mode="public")), \
                mock.patch.object(C, "is_group_member", return_value=True):
            C.on_callback(B, cb(a, "cap:rm:%s:%s" % (eid, C.text_hash("Approved caption here"))))
        self.assertIn("Only admins can remove captions.", B.toasts())
        self.assertEqual(self.entry(a)[1]["status"], "approved")

    def test_m1_clear_last_weeks_winner(self):
        B, a, v = FakeB(), new_uid(), new_uid()
        self.enter(B, a, "Last week winner")
        self.approve_all(B)
        C.on_callback(B, cb(v, "cap:pick:" + self.entry(a)[0]))
        self.clock[0] = noon(2027, 1, 5)
        self.assertIn("Last week winner", C.board_text(C.snapshot(), group=True))
        C.run(B, msg(1, "/captionreview"), "", True)
        self.assertIn("cap:clearwin", buttons(B.sent[-1]["markup"]))
        C.on_callback(B, cb(1, "cap:clearwin"))
        C.on_callback(B, cb(1, "cap:clearwinyes"))
        self.assertNotIn("Last week winner", C.board_text(C.snapshot(), group=True))

    def test_m1_captionreview_approved_arg(self):
        B, a = FakeB(), new_uid()
        self.enter(B, a, "Approved caption here")
        self.approve_all(B)
        C.run(B, msg(1, "/captionreview approved"), "approved", True)
        self.assertIn("Approved captions this week: 1", B.sent[-1]["text"])

    # M2
    def test_m2_filter_gaps_blocked(self):
        A = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
        for s in ("visit scam\u3002com now", "visit scam\uff0ecom now", "visit scam\uff61com now",
                  "join t\u0435legram t.m\u0435/scamgroup", "costco cat dot com", "costco cat [dot] com",
                  " ".join(A[i:i + 4] for i in range(0, len(A), 4)), "deadbeef" * 5, "fvck", "fck this",
                  "you absolute asshole", "slut cat", "bastard", "twat", "wanker", "what an ass"):
            self.assertIsNone(C.check_caption(s)[0], s)

    # M3
    def test_m3_false_positives_allowed(self):
        for s in ("$CCAT at 0.00001234 and still holding", "Flame retardant fur", "No sniggering at the samples",
                  "Reading Dickens in aisle 5", "Last chicken.So sad", "N" + "o" * 40 + "...", "Don't niggle",
                  "class act", "badass cat", "Dickinson"):
            self.assertIsNotNone(C.check_caption(s)[0], s)
        for s in ("call 604 555 1234", "call 604.555.1234", "visit example.so", "retard", "dick move"):
            self.assertIsNone(C.check_caption(s)[0], s)

    # L1
    def test_l1_group_wide_cooldown(self):
        B = FakeB()
        for _ in range(5):
            C.run(B, msg(new_uid(), "/caption", private=False), "", False)
        self.assertEqual(len(B.sent), 1)
        self.clock[0] += 1
        C._cool.clear()
        with mock.patch.object(C.time, "monotonic", return_value=time.monotonic() + 61):
            C.run(B, msg(new_uid(), "/caption", private=False), "", False)
        self.assertEqual(len(B.sent), 2)

    # L2
    def test_l2_pending_expires_at_rollover_and_author_is_told(self):
        B, a = FakeB(), new_uid()
        self.enter(B, a, "Pending at rollover")
        self.clock[0] = noon(2027, 1, 5)
        C.run(B, msg(a, "/caption"), "", True)
        weeks = C.snapshot()["weeks"]
        old = [e for w in weeks.values() for e in w["entries"].values() if e["uid"] == a][0]
        self.assertEqual(old["status"], "rejected")
        self.assertTrue(old.get("expired"))
        self.assertTrue(any("still waiting for review" in s["text"] for s in B.sent), B.sent)

    def test_l2_rejected_author_gets_dm(self):
        B, a = FakeB(), new_uid()
        self.enter(B, a, "Will be rejected")
        eid, e = self.entry(a)
        C.on_callback(B, cb(1, "cap:no:%s:%s" % (eid, C.text_hash(e["text"]))))
        self.assertTrue(any(s["chat_id"] == a and "wasn't approved" in s["text"] for s in B.sent), B.sent)

    # L3
    def test_l3_caption_typed_after_week_change_refused(self):
        B, a = FakeB(), new_uid()
        C.on_callback(B, cb(a, "cap:enter"))
        self.clock[0] = noon(2027, 1, 5)
        self.enter(B, a, "Typed across midnight")
        self.assertIsNone(self.entry(a)[0])
        self.assertIn("new contest week", B.sent[-1]["text"])
        C.on_callback(B, cb(a, "cap:enter"))
        self.enter(B, a, "Typed in the new week")
        self.assertEqual(self.entry(a)[1]["text"], "Typed in the new week")

    def test_l3_reprompt_after_bad_caption_keeps_original_week(self):
        B, a = FakeB(), new_uid()
        C.on_callback(B, cb(a, "cap:enter"))
        with mock.patch.object(C, "_wait_for_caption", wraps=C._wait_for_caption):
            self.enter(B, a, "see https://scam.io")
        self.clock[0] = noon(2027, 1, 5)
        self.enter(B, a, "Second try clean")
        self.assertIsNone(self.entry(a)[0])

    # L4
    def test_l4_rotation_never_repeats_back_to_back(self):
        seq = [(2026, w) for w in range(40, 54)] + [(2027, w) for w in range(1, 14)]
        idx = [C.PROMPTS.index(C.default_prompt("%d-W%02d" % yw)) for yw in seq]
        for x, y in zip(idx, idx[1:], strict=False):
            self.assertNotEqual(x, y)
        self.assertEqual(len(set(idx[:12])), 12)

    # L5
    def test_l5_nicknames_unique_within_week(self):
        B = FakeB()
        with mock.patch.object(C.secrets, "randbelow", side_effect=[7, 7, 7, 8, 9]):
            for i in range(3):
                self.enter(B, new_uid(), "Nickname caption %d" % i)
        w = C._week(C.snapshot(), C.week_key())
        nicks = [C.nickname(e["nick"]) for e in w["entries"].values()]
        self.assertEqual(len(set(nicks)), 3)

    # L6
    def test_l6_no_self_approval_when_several_admins(self):
        B = MemberB(admins_list=[1, 2, 3])
        self.enter(B, 1, "Admin own caption")
        eid, e = self.entry(1)
        C.on_callback(B, cb(1, "cap:ok:%s:%s" % (eid, C.text_hash(e["text"]))))
        self.assertEqual(self.entry(1)[1]["status"], "pending")
        self.assertIn("Another admin needs to approve your own caption.", B.toasts())
        C.on_callback(B, cb(2, "cap:ok:%s:%s" % (eid, C.text_hash(e["text"]))))
        self.assertEqual(self.entry(1)[1]["status"], "approved")
        B1 = MemberB(admins_list=[1])
        self.enter(B1, 1, "Only admin caption")
        eid, e = self.entry(1)
        C.on_callback(B1, cb(1, "cap:ok:%s:%s" % (eid, C.text_hash(e["text"]))))
        self.assertEqual(self.entry(1)[1]["status"], "approved")

    # L7
    def test_l7_voter_told_when_voted_caption_deleted(self):
        B, a, v = FakeB(), new_uid(), new_uid()
        self.enter(B, a, "Delete me caption")
        self.approve_all(B)
        C.on_callback(B, cb(v, "cap:pick:" + self.entry(a)[0]))
        C.on_callback(B, cb(a, "cap:deleteyes"))
        C.run(B, msg(v, "/caption"), "", True)
        self.assertTrue(any("your vote is gone" in s["text"] for s in B.sent if s["chat_id"] == v), B.sent)
        C.run(B, msg(v, "/caption"), "", True)
        self.assertEqual(sum("your vote is gone" in s["text"] for s in B.sent), 1)

    # L8
    def test_l8_dst_fallback(self):
        from datetime import timezone as tz
        self.assertEqual(C._pacific_offset_hours(datetime(2026, 1, 15, 12, tzinfo=tz.utc).timestamp()), 8)
        self.assertEqual(C._pacific_offset_hours(datetime(2026, 7, 15, 12, tzinfo=tz.utc).timestamp()), 7)
        self.assertEqual(C._pacific_offset_hours(datetime(2026, 3, 8, 9, 59, tzinfo=tz.utc).timestamp()), 8)
        self.assertEqual(C._pacific_offset_hours(datetime(2026, 3, 8, 10, 1, tzinfo=tz.utc).timestamp()), 7)
        self.assertEqual(C._pacific_offset_hours(datetime(2026, 11, 1, 9, 1, tzinfo=tz.utc).timestamp()), 8)
        with mock.patch.object(C, "TZ", None):
            self.assertEqual(C.today(datetime(2026, 7, 15, 6, 30, tzinfo=tz.utc).timestamp()).day, 14)
        # L8b: rejecting a pending entry never touches votes (dead code removed)
        B, a = FakeB(), new_uid()
        self.enter(B, a, "Pending caption here")
        eid, e = self.entry(a)
        C.on_callback(B, cb(1, "cap:no:%s:%s" % (eid, C.text_hash(e["text"]))))
        self.assertEqual(self.entry(a)[1]["status"], "rejected")


class Membership(Base):
    MODE = "public"

    def test_m4_non_member_cannot_enter_or_vote(self):
        B, a = MemberB(status="left", admin=False), new_uid()
        C.run(B, msg(a, "/caption"), "", True)
        self.assertIn("members of the Costco Cat group", B.sent[-1]["text"])
        self.enter(B, a, "Outsider caption here")
        self.assertIsNone(self.entry(a)[0])
        C.on_callback(B, cb(a, "cap:enter"))
        self.assertIn("members of the Costco Cat group", str(B.toasts()[-1]))

    def test_m4_kicked_refused_member_and_restricted_member_allowed(self):
        for status, ok in (("kicked", False), ("member", True), ("administrator", True), ("creator", True),
                           ("restricted", True)):
            B, a = MemberB(status=status, admin=False), new_uid()
            self.enter(B, a, "Member caption here")
            self.assertEqual(self.entry(a)[0] is not None, ok, status)

    def test_m4_result_cached(self):
        B, a = MemberB(status="member", admin=False), new_uid()
        C.run(B, msg(a, "/caption"), "", True)
        C.run(B, msg(a, "/caption"), "", True)
        C.on_callback(B, cb(a, "cap:how"))
        self.assertEqual(B.member_calls, 1)

    def test_m4_check_failure_fails_closed(self):
        B, a = MemberB(ok=False, admin=False), new_uid()
        self.enter(B, a, "Member caption here")
        self.assertIsNone(self.entry(a)[0])
        self.assertIn("couldn't check", B.sent[-1]["text"])

    def test_m4_admin_bypasses_and_admins_mode_never_checks(self):
        B = MemberB(status="left", admin=True)
        C.run(B, msg(new_uid(), "/caption"), "", True)
        self.assertEqual(B.member_calls, 0)
        with mock.patch.object(C, "cfg", return_value=dict(C.DEFAULTS, mode="admins")):
            B2 = MemberB(status="left", admin=True)
            C.run(B2, msg(new_uid(), "/caption"), "", True)
            self.assertEqual(B2.member_calls, 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
