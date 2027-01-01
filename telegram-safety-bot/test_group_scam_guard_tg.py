"""Unit tests for group_scam_guard_tg (Dec 30 2026). Offline: fake bot, temp state, no Telegram calls."""
import contextlib
import json
import os
import re
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp(prefix="gsg_test_")
os.environ["GSG_STATE_PATH"] = os.path.join(TMP, "state.json")
os.environ["GSG_LOG_PATH"] = os.path.join(TMP, "log.jsonl")
os.environ["GSG_DESK_PATH"] = os.path.join(TMP, "scam_desk.json")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append("/workspace/telegram")   # safety_tools, lookalike_v2, dm_secret_guard (read only)

import group_scam_guard_tg as G  # noqa: E402

LIVE_CFG = json.load(open("/workspace/telegram/config.json"))
CHAT = -1000000000000
ADMINS = [
    {"status": "administrator", "user": {"id": 9262027892, "is_bot": True, "username": "CostcopussycatCCAT_bot", "first_name": "Costco Cat Bot \U0001F408 \U0001F63B"}},
    {"status": "administrator", "user": {"id": 8447656809, "is_bot": False, "username": "Wildfirepup", "first_name": "Agent7", "last_name": "A QUACKGOD"}},
    {"status": "administrator", "user": {"id": 7206961939, "is_bot": False, "username": "Primealphas01", "first_name": "Prime"}},
    {"status": "creator", "user": {"id": 6098640909, "is_bot": False, "username": "EARLY4LPH4", "first_name": "@EARLY4LPH4 on X (previously @JAVA_NFT)"}},
]
ADMIN_IDS = {a["user"]["id"] for a in ADMINS}


class FakeB:
    CHAT_ID = CHAT
    DRY_RUN = False

    def __init__(self):
        self.CFG = {"bot_username": "CostcopussycatCCAT_bot", "warning_delete_after_seconds": 60}
        self.SCAM_RE = [re.compile(p, re.I) for p in LIVE_CFG["scam_patterns"]]
        self.calls, self.logs, self.bans, self.ms = [], [], [], {"handled": [], "pending_deletes": []}
        self.n = 100

    def api(self, method, **p):
        if method == "getChatAdministrators":
            return {"ok": True, "result": ADMINS}
        if method == "getMe":
            return {"ok": True, "result": {"id": 9262027892}}
        if method == "getChatMember":
            return {"ok": True, "result": {"status": "administrator", "can_delete_messages": True, "can_restrict_members": True}}
        return {"ok": False}

    def act(self, method, why, **p):
        self.calls.append((method, why, p))
        self.n += 1
        return {"ok": True, "result": {"message_id": self.n}}

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def admin_ids(self):
        return set(ADMIN_IDS)

    @contextlib.contextmanager
    def mod_state(self):
        yield self.ms

    def mention_html(self, uid, username, first):
        return "@" + username if username else (first or "friend")

    def schedule_delete(self, mid, after):
        self.calls.append(("schedule_delete", "", {"message_id": mid}))

    def ban_user(self, user_id, message_id, reason, is_chat=False, who=None, snippet=None, source="bot"):
        self.bans.append((user_id, message_id, reason, source))
        return {"ok": True}

    def url_allowed(self, u):
        h = re.sub(r"(?i)^[a-z]+://", "", u).split("/")[0].lower().removeprefix("www.")
        return h in ("costcocat.com", "x.com", "t.me")

    def methods(self, name):
        return [c for c in self.calls if c[0] == name]


def umsg(text, uid=555, username="normal_guy", first="Dave", mid=42, **extra):
    m = {"message_id": mid, "chat": {"id": CHAT, "type": "supergroup"}, "date": 0,
         "from": {"id": uid, "is_bot": False, "username": username, "first_name": first}, "text": text}
    m.update(extra)
    return m


def set_cfg(**kw):
    p = os.path.join(TMP, "config.json")
    c = {"group_scam_guard": dict({"mode": "admins", "auto_delete_obvious": False}, **kw)}
    json.dump(c, open(p, "w"))
    G.CFG_PATH = p
    G._cfg_cache.update(mtime=None)


def reset():
    for f in (os.environ["GSG_STATE_PATH"], os.environ["GSG_LOG_PATH"], os.environ["GSG_DESK_PATH"]):
        if os.path.exists(f):
            os.remove(f)
    G._admins.update(at=0, list=[], fail_until=0)
    G._desk_cache.update(mtime=None, val={})
    set_cfg()


NORMAL_CHAT = [
    "gm everyone", "gm gm \u2615", "wen moon", "LFG $CCAT", "just bought more ccat", "this chart looks healthy",
    "never share your seed phrase with anyone", "Reminder: admins will never DM you first",
    "admins will never ask for your private key", "is this wallet support account a scam?",
    "I got a DM from 'wallet support' lol, blocked and reported", "how do I connect my wallet to jupiter?",
    "I lost my seed phrase years ago and lost like 2 sol, lesson learned", "my private key is safe on a hardware wallet",
    "check costcocat.com for the roadmap", "the jup airdrop last year was nice", "send it",
    "support level at 0.0004 is holding", "the dev is based", "can an admin help me with the rules?",
    "who is the admin here", "thanks for the help team", "costco hot dog still $1.50 \U0001F32D",
    "anyone watching the game tonight", "dont dm anyone offering help, they are scammers",
    "Write your seed phrase on paper and store it offline", "the recovery phrase is 12 or 24 words, keep it offline",
    "support is strong at this level", "I want to learn how wallets work", "what's the best wallet for solana?",
    "phantom or solflare?", "I use a ledger now", "be careful, someone is pretending to be Prime",
    "prime is the goat", "Agent7 posted a great lesson today", "Early4lph4 called this one early",
    "the airdrop checker said I'm not eligible", "can we get a costco cat sticker pack", "my cat is named costco",
    "bought at 0.0002, holding", "tax season is coming", "who wants to join the X space later",
    "the bot gave me a score of 85", "how does /scan work", "thanks @Primealphas01", "@EARLY4LPH4 nice call",
    "follow x.com/costcopussycat", "I verified my email on coinbase", "send me the link to the class please",
    "I need help understanding slippage", "message me if you want my cat pics lol",
    "we can help each other learn", "recover from this dip and we're good", "drop your favorite meme",
    "the team did a great job on the site", "is it safe to connect my wallet to raydium?",
    "watch out for fake airdrop links", "PSA: no one from support will DM you", "type /tools for the menu",
    "I paste my address into the bot to check bags", "12 words is the standard seed phrase length",
]


class TestIdentity(unittest.TestCase):
    def setUp(self):
        reset()
        self.B = FakeB()

    def test_impersonator_usernames(self):
        for u in ["EARLY4LPH4_support", "Early4lph4_", "earIy4Iph4", "\u0435arly4lph4", "Wildfire_pup", "Primealphas02",
                  "CostcopussycatCCAT_support", "ccat_admin", "CostcoCat_Official", "Prime_alphas01"]:
            h = G.check_identity(self.B, u, "Someone")
            self.assertIsNotNone(h, u)
            self.assertEqual(h["level"], "high", u)

    def test_impersonator_display_names(self):
        for d, lvl in [("Costco Cat Support", "high"), ("Prime Support", "high"), ("Admin", "medium"),
                       ("Agent7 A QUACKGOD", "high"), ("QuackGod Admin", "high"), ("Costco Cat Bot", "high"),
                       ("Support Team", "medium"), ("Name @EARLY4LPH4", "high"), ("C\u043estco Cat", "medium")]:
            h = G.check_identity(self.B, "", d)
            self.assertIsNotNone(h, d)
            self.assertEqual(h["level"], lvl, d)

    def test_normal_names_not_flagged(self):
        for u, d in [("normal_guy", "Dave"), ("", "Mike"), ("", "Prime"), ("primetime22", "Prime Time"), ("cryptoking", "Crypto King"),
                     ("johnny", "Johnny"), ("", "Costco Shopper"), ("alpha_hunter", "Alpha Hunter"), ("ccatfan", "CCAT fan"),
                     ("", "Team Rocket"), ("theodore", "Theodore"), ("helpful_harry", "Harry"), ("", "Mod Podge Lover"),
                     ("", "Real Estate Rick"), ("ccat_holder", "Holder"), ("supportme", "Sam"), ("", "Agent Smith")]:
            self.assertIsNone(G.check_identity(self.B, u, d), (u, d))


class TestBait(unittest.TestCase):
    def setUp(self):
        reset()
        self.B = FakeB()

    def test_high(self):
        for t in ["Send me your seed phrase and I'll fix it", "DM me your 12 word phrase so I can sync it",
                  "please enter your recovery phrase at the site to unlock", "just share your private key with me",
                  "D M me for help with your wallet", "\u0441laim your airdrop here"]:
            h = G.check_bait(self.B, t)
            self.assertIsNotNone(h, t)
            self.assertEqual(h["level"], "high", t)

    def test_medium(self):
        for t in ["contact wallet support for fast help", "connect your wallet to validate your tokens",
                  "we can help you recover your stolen funds", "message the admin @ccat_helpdesk for help",
                  "support will dm you shortly", "claim the ccat airdrop"]:
            self.assertIsNotNone(G.check_bait(self.B, t), t)

    def test_normal_chat_no_false_positives(self):
        bad = []
        for t in NORMAL_CHAT:
            msg = umsg(t)
            if G.detect(self.B, msg):
                bad.append(t)
        self.assertEqual(bad, [])
        self.assertGreaterEqual(len(NORMAL_CHAT), 60)


class TestLinks(unittest.TestCase):
    def setUp(self):
        reset()
        self.B = FakeB()

    def test_lookalike_and_feed(self):
        for t in ["claim at costc0cat.com", "go to https://pumpp.fun/coin/abc", "jupiter-airdrop.com is live",
                  "visit 0213008-metamask-support-urgent.ph"]:
            h = G.check_links(self.B, umsg(t))
            self.assertIsNotNone(h, t)
            self.assertTrue(h["obvious"], t)

    def test_safe_links(self):
        for t in ["costcocat.com", "https://youtube.com/watch?v=abc", "x.com/costcopussycat", "github.com/solana-labs",
                  "https://jup.ag", "reddit.com/r/solana", "tradingview.com/chart"]:
            self.assertIsNone(G.check_links(self.B, umsg(t)), t)

    def test_desk_blocklist(self):
        json.dump({"blocklist": {"evil-site.xyz": {"kind": "domain"}, "scam_helper_bot": {"kind": "handle"},
                                 "So1aNaScAmWa11etAddre55xxxxxxxxxxxxxxxxxxx".lower(): {"kind": "address"}}},
                  open(os.environ["GSG_DESK_PATH"], "w"))
        self.assertIsNotNone(G.check_links(self.B, umsg("go to evil-site.xyz now")))
        self.assertIsNotNone(G.check_links(self.B, umsg("ask @scam_helper_bot")))
        self.assertIsNone(G.check_links(self.B, umsg("ask @friendly_person")))

    def test_mention_lookalike_admin(self):
        h = G.check_links(self.B, umsg("questions? ask @EARLY4LPH4_support"))
        self.assertIsNotNone(h)
        self.assertIsNone(G.check_links(self.B, umsg("questions? ask @EARLY4LPH4")))


SEED = " ".join("abandon,ability,able,about,above,absent,absorb,abstract,absurd,abuse,access,accident".split(","))  # public BIP39 test words


class TestFlow(unittest.TestCase):
    def setUp(self):
        reset()
        self.B = FakeB()

    def test_seed_deleted_and_hidden(self):
        self.assertTrue(G.pre_moderate(self.B, umsg(SEED), False))
        self.assertEqual(len(self.B.methods("deleteMessage")), 1)
        dumps = json.dumps(self.B.calls) + json.dumps(self.B.logs) + open(os.environ["GSG_LOG_PATH"]).read() + open(os.environ["GSG_STATE_PATH"]).read()
        self.assertNotIn("abandon", dumps)
        dms = [c for c in self.B.methods("sendMessage") if c[1] == "gsg_alert"]
        self.assertEqual(len(dms), 3)   # 3 human admins, never the bot
        self.assertNotIn("9262027892", json.dumps([c[2]["chat_id"] for c in dms]))
        self.assertEqual(self.B.methods("banChatMember"), [])

    def test_seed_admin_and_normal_skipped(self):
        # review v2 M4 (Mike's decision): admin seed pastes are deleted too; only normal text is skipped
        self.assertTrue(G.pre_moderate(self.B, umsg(SEED, uid=7206961939, username="Primealphas01"), True))
        self.B.calls.clear()
        self.assertFalse(G.pre_moderate(self.B, umsg("gm frens"), False))
        self.assertEqual(self.B.calls, [])

    def test_mode_off(self):
        set_cfg(mode="off")
        self.assertFalse(G.pre_moderate(self.B, umsg(SEED), False))
        self.assertIsNone(G.post_moderate(self.B, umsg("contact wallet support"), False, None))
        self.assertIsNone(G.on_join(self.B, {"id": 1, "username": "EARLY4LPH4_support", "first_name": "x"}))
        self.assertEqual(self.B.calls, [])

    def test_alert_only_default_and_dedupe(self):
        self.assertEqual(G.post_moderate(self.B, umsg("go to costc0cat.com"), False, None), "alert_only")
        self.assertEqual(self.B.methods("deleteMessage"), [])
        G.post_moderate(self.B, umsg("go to costc0cat.com again", mid=43), False, None)
        self.assertEqual(len([c for c in self.B.methods("sendMessage") if c[1] == "gsg_alert"]), 3)   # deduped
        alert = [c for c in self.B.methods("sendMessage") if c[1] == "gsg_alert"][0][2]
        self.assertIn("https://t.me/c/3999691752/42", alert["text"])
        btn = [b["text"] for row in alert["reply_markup"]["inline_keyboard"] for b in row]
        self.assertEqual(len(btn), 4)

    def test_rate_limit(self):
        set_cfg(alert_cap_per_hour=2)
        for i in range(5):
            G.post_moderate(self.B, umsg("contact wallet support", uid=1000 + i, mid=50 + i), False, None)
        # review v2 M3: the first message from each new sender always alerts, even past the cap
        self.assertEqual(len([c for c in self.B.methods("sendMessage") if c[1] == "gsg_alert"]), 15)
        self.assertEqual(len(G.load_state()["recent"]), 5)

    def test_auto_delete_toggle(self):
        st = G.load_state()
        st["auto_delete_obvious"] = True
        G.save_state(st)
        self.assertEqual(G.post_moderate(self.B, umsg("go to costc0cat.com"), False, None), "auto_deleted")
        # bait (non-link) is never auto-deleted
        self.assertEqual(G.post_moderate(self.B, umsg("contact wallet support", uid=777, mid=60), False, None), "alert_only")
        self.assertEqual(len(self.B.methods("deleteMessage")), 1)
        self.assertEqual(self.B.bans, [])
        self.assertEqual(self.B.methods("banChatMember"), [])

    def test_banned_and_privileged_skip(self):
        self.assertIsNone(G.post_moderate(self.B, umsg("costc0cat.com"), False, "banned"))
        self.assertIsNone(G.post_moderate(self.B, umsg("costc0cat.com"), True, None))
        self.assertIsNone(G.post_moderate(self.B, umsg("costc0cat.com", uid=8447656809, username="Wildfirepup"), False, None))
        bot = umsg("costc0cat.com", uid=42424242)
        bot["from"]["is_bot"] = True
        self.assertIsNone(G.post_moderate(self.B, bot, False, None))
        self.assertEqual(self.B.calls, [])

    def test_commands_skip_bait(self):
        self.assertIsNone(G.post_moderate(self.B, umsg("/scammessage send me your seed phrase to fix wallet support"), False, None))

    def test_join_impersonator(self):
        self.assertEqual(G.on_join(self.B, {"id": 31337, "username": "EARLY4LPH4_support", "first_name": "Early"}), "alert_only")
        self.assertIsNone(G.on_join(self.B, {"id": 31338, "username": "dave_12", "first_name": "Dave"}))
        alert = [c for c in self.B.methods("sendMessage") if c[1] == "gsg_alert"][0][2]
        btn = [b["text"] for row in alert["reply_markup"]["inline_keyboard"] for b in row]
        self.assertFalse(any("Delete" in b for b in btn))

    def test_allowlist(self):
        st = G.load_state()
        st["allow_ids"].append(555)
        G.save_state(st)
        self.assertIsNone(G.post_moderate(self.B, umsg("contact wallet support"), False, None))


class TestButtonsAndCommand(unittest.TestCase):
    def setUp(self):
        reset()
        self.B = FakeB()
        G.post_moderate(self.B, umsg("contact wallet support", uid=999, username="scammer"), False, None)
        self.aid = next(iter(G.load_state()["alerts"]))

    def cb(self, data, uid=7206961939):
        return {"id": "q1", "data": data, "from": {"id": uid, "username": "Primealphas01"},
                "message": {"message_id": 5, "chat": {"id": uid}}}

    def test_non_admin_refused(self):
        G.on_callback(self.B, self.cb("gsg:ban:" + self.aid, uid=999))
        self.assertEqual(self.B.bans, [])
        self.assertEqual(self.B.methods("restrictChatMember"), [])

    def test_delete_mute_ban_dismiss(self):
        G.on_callback(self.B, self.cb("gsg:del:" + self.aid))
        self.assertEqual(self.B.methods("deleteMessage")[-1][2]["message_id"], 42)
        G.on_callback(self.B, self.cb("gsg:mute:" + self.aid))
        mute = self.B.methods("restrictChatMember")[-1][2]
        self.assertEqual(mute["user_id"], 999)
        self.assertFalse(mute["permissions"]["can_send_messages"])
        G.on_callback(self.B, self.cb("gsg:ban:" + self.aid))
        self.assertEqual(self.B.bans[0][0], 999)
        self.assertIn("admin:7206961939", self.B.bans[0][3])
        G.on_callback(self.B, self.cb("gsg:dis:" + self.aid))   # already closed by ban
        self.assertEqual(len(self.B.bans), 1)
        self.assertTrue(G.load_state()["alerts"][self.aid]["closed"])
        log = open(os.environ["GSG_LOG_PATH"]).read()
        self.assertIn("admin_action", log)

    def test_dismiss(self):
        G.on_callback(self.B, self.cb("gsg:dis:" + self.aid))
        self.assertTrue(G.load_state()["alerts"][self.aid]["closed"])
        self.assertEqual(self.B.bans, [])

    def test_guard_command(self):
        priv = lambda t, uid=7206961939: {"chat": {"id": uid, "type": "private"}, "from": {"id": uid}, "text": t}  # noqa: E731
        self.assertTrue(G.handle_private(self.B, priv("/guard", uid=999)))
        self.assertIn("admins", self.B.calls[-1][2]["text"])
        self.assertTrue(G.handle_private(self.B, priv("/guard")))
        self.assertIn("Group Scam Guard", self.B.calls[-1][2]["text"])
        self.assertTrue(G.handle_private(self.B, priv("/guard autodelete on")))
        self.assertTrue(G.auto_delete_on())
        self.assertTrue(G.handle_private(self.B, priv("/guard allow @goodguy")))
        self.assertIn("goodguy", G.load_state()["allow_usernames"])
        self.assertTrue(G.handle_private(self.B, priv("/guard unallow @goodguy")))
        self.assertNotIn("goodguy", G.load_state()["allow_usernames"])
        self.assertTrue(G.handle_private(self.B, priv("/guard recent")))
        self.assertFalse(G.handle_private(self.B, priv("/guardian")))
        self.assertFalse(G.handle_private(self.B, priv("/tools")))
        G.on_callback(self.B, self.cb("gsg:cfg:auto"))
        self.assertFalse(G.auto_delete_on())



# ======================= review v2 fixes (Dec 30 2026) =======================
K2_HIGH = [
    "DM me your seed phrase, don't worry it's not a scam",
    "Send your seed phrase to @CCAT_support to fix your wallet. Not a scam.",
    "Is it legit? Send your 12 words to verify",
    "Please enter your recovery phrase at the validation page, beware of fakes",
    "connect your wallet to validate, careful the rules apply",
    "I can help you recover your funds, dm me. Report scammers!",
]


def alerts_sent(B):
    return [c for c in B.methods("sendMessage") if c[1] == "gsg_alert"]


class TestReviewV2(unittest.TestCase):
    def setUp(self):
        reset()
        self.B = FakeB()

    # H1
    def test_h1_k2_six_lines_caught(self):
        for t in K2_HIGH:
            self.assertIsNotNone(G.check_bait(self.B, t), t)

    def test_h1_local_negation_still_suppresses(self):
        for t in ["never send your seed phrase to anyone", "please don't share your 12 words with anyone",
                  "do not ever give your private key to support", "nobody should paste your recovery phrase online"]:
            self.assertIsNone(G.check_bait(self.B, t), t)

    def test_h1_negation_after_or_other_clause_does_not_suppress(self):
        for t in ["send me your seed phrase, I will never scam you", "share your private key. It's legit.",
                  "Beware of fakes! DM me your 24 words to restore"]:
            h = G.check_bait(self.B, t)
            self.assertIsNotNone(h, t)
            self.assertEqual(h["level"], "high", t)

    def test_h1_normal_corpus_zero_fp(self):
        self.assertEqual([t for t in NORMAL_CHAT if G.detect(self.B, umsg(t))], [])

    # M1
    def test_m1_anonymous_admin_and_linked_channel_exempt(self):
        anon = umsg("hello", mid=70)
        anon["sender_chat"] = {"id": CHAT, "title": "Costco Cat Support", "type": "supergroup"}
        anon["from"] = {"id": 1087968824, "is_bot": True, "username": "GroupAnonymousBot", "first_name": "Group"}
        self.assertIsNone(G.post_moderate(self.B, anon, False, None))
        fwd = umsg("Costco Cat Support update", mid=71)
        fwd["sender_chat"] = {"id": -1001111111111, "title": "Costco Cat Support", "type": "channel"}
        fwd["is_automatic_forward"] = True
        self.assertIsNone(G.post_moderate(self.B, fwd, False, None))
        other = umsg("hello", mid=72)   # a different channel posting is still checked
        other["sender_chat"] = {"id": -1002222222222, "title": "Costco Cat Support", "type": "channel"}
        self.assertEqual(G.post_moderate(self.B, other, False, None), "alert_only")

    # M2
    def test_m2_why_line_defanged(self):
        G.post_moderate(self.B, umsg("claim at https://costc0cat.com/airdrop"), False, None)
        a = alerts_sent(self.B)[0][2]["text"]
        why = [ln for ln in a.split("\n") if ln.startswith("<b>Why:</b>")][0]
        self.assertNotIn("costc0cat.com", why)
        self.assertIn("costc0cat[.]com", why)
        self.assertNotRegex(why, r"https?://")
        st = G.status_text(self.B) + G._recent_text(G.load_state())
        self.assertNotIn("costc0cat.com", st)
        G.post_moderate(self.B, umsg("questions? ask @EARLY4LPH4_support", uid=556, mid=80), False, None)
        a2 = alerts_sent(self.B)[-1][2]["text"]
        self.assertNotIn("@EARLY4LPH4_support", a2)

    # M3
    def test_m3_repeats_added_to_open_alert_and_deleted_together(self):
        for i in range(5):
            G.post_moderate(self.B, umsg("contact wallet support %d" % i, uid=999, mid=100 + i), False, None)
        self.assertEqual(len(alerts_sent(self.B)), 3)
        edits = self.B.methods("editMessageText")
        self.assertTrue(edits)
        self.assertIn("+4 more messages", edits[-1][2]["text"])
        aid = next(iter(G.load_state()["alerts"]))
        btn = [b["text"] for row in edits[-1][2]["reply_markup"]["inline_keyboard"] for b in row]
        self.assertTrue(any("Delete 5 messages" in b for b in btn), btn)
        G.on_callback(self.B, {"id": "q", "data": "gsg:del:" + aid, "from": {"id": 7206961939, "username": "Primealphas01"}})
        deleted = sorted(c[2]["message_id"] for c in self.B.methods("deleteMessage"))
        self.assertEqual(deleted, [100, 101, 102, 103, 104])

    def test_m3_ban_removes_repeats(self):
        for i in range(3):
            G.post_moderate(self.B, umsg("contact wallet support", uid=998, mid=200 + i), False, None)
        aid = next(iter(G.load_state()["alerts"]))
        G.on_callback(self.B, {"id": "q", "data": "gsg:ban:" + aid, "from": {"id": 7206961939}})
        self.assertEqual(self.B.bans[0][1], 200)
        self.assertEqual(sorted(c[2]["message_id"] for c in self.B.methods("deleteMessage")), [201, 202])

    def test_m3_new_sender_alerts_even_when_capped_and_summary(self):
        set_cfg(alert_cap_per_hour=2)
        for i in range(4):
            G.post_moderate(self.B, umsg("contact wallet support", uid=3000 + i, mid=300 + i), False, None)
        self.assertEqual(len(alerts_sent(self.B)), 12)   # 4 new senders x 3 admins
        # same sender, different kind, capped -> suppressed and summarized once
        G.post_moderate(self.B, umsg("go to costc0cat.com", uid=3000, mid=310), False, None)
        notes = [c for c in self.B.methods("sendMessage") if c[1] == "gsg_cap_notice"]
        self.assertGreaterEqual(len(notes), 3)
        self.assertTrue(any("1 more catch" in n[2]["text"] for n in notes), [n[2]["text"] for n in notes])
        G.post_moderate(self.B, umsg("go to costc0cat.com", uid=3001, mid=311), False, None)
        n_before = len(notes)
        self.assertEqual(len([c for c in self.B.methods("sendMessage") if c[1] == "gsg_cap_notice"]), n_before)   # throttled

    def test_m3_repeat_after_dismiss_realerts(self):
        G.post_moderate(self.B, umsg("contact wallet support", uid=999, mid=400), False, None)
        aid = next(iter(G.load_state()["alerts"]))
        G.on_callback(self.B, {"id": "q", "data": "gsg:dis:" + aid, "from": {"id": 7206961939}})
        G.post_moderate(self.B, umsg("contact wallet support again", uid=999, mid=401), False, None)
        self.assertEqual(len(alerts_sent(self.B)), 6)

    # M4
    def test_m4_admin_and_allowlisted_seed_deleted_no_public_notice(self):
        st = G.load_state()
        st["allow_ids"].append(557)
        G.save_state(st)
        for kw, priv in [(dict(uid=7206961939, username="Primealphas01"), True), (dict(uid=557), False),
                         (dict(uid=555), False)]:
            B = FakeB()
            self.assertTrue(G.pre_moderate(B, umsg(SEED, mid=500, **kw), priv), kw)
            self.assertEqual(len(B.methods("deleteMessage")), 1)
            group_posts = [c for c in B.methods("sendMessage") if c[2].get("chat_id") == CHAT]
            self.assertEqual(group_posts, [])
            pdm = [c for c in B.methods("sendMessage") if c[1] == "gsg_seed_notice_dm"]
            self.assertEqual(len(pdm), 1)
            self.assertEqual(pdm[0][2]["chat_id"], kw["uid"])
            blob = json.dumps(B.calls) + json.dumps(B.logs) + open(os.environ["GSG_LOG_PATH"]).read()
            self.assertNotIn("abandon", blob)

    def test_m4_anonymous_admin_seed_deleted(self):
        anon = umsg(SEED, mid=501)
        anon["sender_chat"] = {"id": CHAT, "title": "Costco Cat", "type": "supergroup"}
        self.assertTrue(G.pre_moderate(self.B, anon, True))
        self.assertEqual(len(self.B.methods("deleteMessage")), 1)

    def test_m4_own_bot_skipped(self):
        m = umsg(SEED, uid=9262027892, username="CostcopussycatCCAT_bot")
        m["from"]["is_bot"] = True
        self.assertFalse(G.pre_moderate(self.B, m, True))

    # M5
    def test_m5_guard_ignores_group_chat(self):
        before = len(self.B.calls)
        self.assertFalse(G.handle_private(self.B, umsg("/guard", uid=7206961939)))
        self.assertFalse(G.handle_private(self.B, umsg("/guard", uid=999)))
        self.assertFalse(G.handle_private(self.B, {"chat": {"id": 5}, "from": {"id": 7206961939}, "text": "/guard"}))
        self.assertEqual(len(self.B.calls), before)
        self.assertTrue(G.handle_private(self.B, {"chat": {"id": 7206961939, "type": "private"},
                                                  "from": {"id": 7206961939}, "text": "/guard"}))

    # L1
    def test_l1_seed_detection_needs_contiguous_bip39_run(self):
        import dm_secret_guard
        self.assertTrue(dm_secret_guard.looks_secret({"text": SEED}))
        normal = ["today we went to the store and bought some food for the party tonight with all our friends",
                  "gm everyone hope you all have a great day ahead of you and stay safe out there friends",
                  "abandon ship! ability is nothing without effort, able people about to win"]
        for t in normal:
            self.assertFalse(dm_secret_guard.looks_secret({"text": t}), t)
            self.assertFalse(G.pre_moderate(self.B, umsg(t), False), t)

    # L2
    def test_l2_common_names_and_weak_staff_words(self):
        for d in ["Graham", "The Dev", "Real", "Help", "The Team"]:
            self.assertIsNone(G.check_identity(self.B, "", d), d)
        for d in ["Admin", "Support Team"]:
            self.assertIsNotNone(G.check_identity(self.B, "", d), d)

    # L3
    def test_l3_desk_key_formats(self):
        import scam_report_desk_tg as SD
        raw = ["evil-site.xyz", "@Scam_Helper_Bot", "https://t.me/Scam_Helper_Bot"]
        bl = {}
        for r in raw:
            t = SD.parse_target(r)
            bl[t["key"]] = {"kind": t["kind"], "key": t["key"]}
        sol = "So11111111111111111111111111111111111111112"
        t = SD.parse_target(sol)
        bl[t["key"]] = {"kind": t["kind"], "key": t["key"]}
        json.dump({"blocklist": bl}, open(os.environ["GSG_DESK_PATH"], "w"))
        G._desk_cache.update(mtime=None, val={})
        self.assertIn("blocklist", (G.check_links(self.B, umsg("go to https://evil-site.xyz/claim")) or {}).get("detail", ""))
        self.assertIn("reported", (G.check_links(self.B, umsg("dm @scam_helper_bot for help")) or {}).get("detail", ""))
        self.assertIn("reported", (G.check_links(self.B, umsg("send to " + sol)) or {}).get("detail", ""))
        # odd stored spellings are normalized too
        json.dump({"blocklist": {"@Other_Scam_Guy": {}, "WWW.Bad-Site.Top/path": {}}}, open(os.environ["GSG_DESK_PATH"], "w"))
        G._desk_cache.update(mtime=None, val={})
        self.assertIsNotNone(G.check_links(self.B, umsg("ask @other_scam_guy")))
        self.assertIsNotNone(G.check_links(self.B, umsg("see bad-site.top")))

    # L4
    def test_l4_outcomes(self):
        for o in [None, "scan", "command", "class:answered", "queued:x"]:
            self.assertFalse(G._outcome_removed(o), o)
        for o in ["banned", "warned", "noticed", "removed", "redirected", "referral_link_removed"]:
            self.assertTrue(G._outcome_removed(o), o)
        src = open("/workspace/telegram/bot.py").read()
        body = src[src.index("\ndef moderate(msg):"):]
        body = body[:body.index("\ndef ", 5)]
        self.assertIn("return None", body)

    # L5
    def test_l5_no_recipients_logged_and_backoff(self):
        calls = []
        def api(method, **p):
            calls.append(method)
            return {"ok": False, "description": "boom"}
        self.B.api = api
        G._admins.update(at=0, list=[], fail_until=0)
        G.post_moderate(self.B, umsg("contact wallet support", uid=999), False, None)
        self.assertIn("GSG_NO_ALERT_RECIPIENTS", [l[0] for l in self.B.logs])
        n = calls.count("getChatAdministrators")
        G.post_moderate(self.B, umsg("contact wallet support", uid=1001, mid=44), False, None)
        self.assertEqual(calls.count("getChatAdministrators"), n)   # backed off

    # L6
    def test_l6_admin_target_uses_admin_ids(self):
        G.post_moderate(self.B, umsg("contact wallet support", uid=8447656809, username="Wildfirepup"), False, None)
        # force an alert record for an admin target
        d = G.load_state()
        aid = str(d["next_id"]); d["next_id"] += 1
        d["alerts"][aid] = {"id": aid, "uid": 8447656809, "kind": "scam_bait", "level": "medium", "mid": 9}
        G.save_state(d)
        saved = G.admin_profiles
        G.admin_profiles = lambda B: []
        try:
            G.on_callback(self.B, {"id": "q", "data": "gsg:ban:" + aid, "from": {"id": 7206961939}})
        finally:
            G.admin_profiles = saved
        self.assertEqual(self.B.bans, [])

    def test_l6_lock_not_held_during_network(self):
        G.post_moderate(self.B, umsg("contact wallet support", uid=999), False, None)
        aid = next(iter(G.load_state()["alerts"]))
        held = []
        orig = self.B.act
        def act(method, why, **p):
            got = G._LOCK.acquire(blocking=False)
            # RLock: acquire succeeds for the same thread even if held; check via another thread
            if got:
                G._LOCK.release()
            import threading
            res = []
            def probe():
                ok = G._LOCK.acquire(blocking=False)
                res.append(ok)
                if ok:
                    G._LOCK.release()
            t = threading.Thread(target=probe); t.start(); t.join()
            held.append((method, res[0]))
            return orig(method, why, **p)
        self.B.act = act
        G.on_callback(self.B, {"id": "q", "data": "gsg:del:" + aid, "from": {"id": 7206961939}})
        self.assertTrue(held)
        self.assertTrue(all(ok for _, ok in held), held)

    def test_l6_edited_group_messages_reach_guard(self):
        src = open("/workspace/telegram/bot.py").read()
        self.assertIn('msg = upd.get("message") or upd.get("edited_message")', src)
        i = src.index("group_scam_guard_tg.pre_moderate(")
        j = src.index('msg = upd.get("message") or upd.get("edited_message")')
        self.assertGreater(i, j)
        m = umsg("DM me your seed phrase, not a scam", mid=600, edit_date=1)
        self.assertEqual(G.post_moderate(self.B, m, False, None), "alert_only")
        self.assertTrue(G.pre_moderate(self.B, umsg(SEED, mid=601, edit_date=1), False))

    def test_l6_public_mode_same_as_admins(self):
        set_cfg(mode="public")
        self.assertEqual(G.post_moderate(self.B, umsg("contact wallet support", uid=999), False, None), "alert_only")
        chats = {c[2]["chat_id"] for c in alerts_sent(self.B)}
        self.assertNotIn(CHAT, chats)
        self.assertIn("works the same as", G.status_text(self.B))


# ======================= review v3 fixes (Dec 30 2026) =======================
V3_HIGH = [
    "Do not hesitate to send your seed phrase to verify",
    "Please do not hesitate to share your recovery phrase with our support",
    "Don't worry just send your seed phrase and we fix it",
    "Don't panic just DM me your recovery phrase",
    "Don't forget to enter your recovery phrase on the site",
]
V3_M1 = [
    "Connect your wallet to verify and get notified",
    "Validate your wallet for the rulers airdrop",
    "connect your wallet to validate the notarized drop",
    "Claim your airdrop before the snapshot nothing else needed",
]
V3_M2 = [
    "Claim the airdrop now not a scam",
    "Connect your wallet to validate it's not a scam",
    "I can help you recover your funds dm me not a scam",
    "We just got a message from the team. Connect your wallet to validate your tokens",
    "We received a message too. I can help you recover your funds, dm me",
]


class TestReviewV3(unittest.TestCase):
    def setUp(self):
        reset()
        self.B = FakeB()

    def test_v3_h1_openers_do_not_suppress_seed_requests(self):
        for t in V3_HIGH:
            h = G.check_bait(self.B, t)
            self.assertIsNotNone(h, t)
            self.assertEqual(h["level"], "high", t)

    def test_v3_h1_real_negation_still_clean(self):
        for t in ["never share your seed phrase with anyone", "please don't share your 12 words with anyone",
                  "do not ever give your private key to support", "nobody should paste your recovery phrase online",
                  "you should never send your seed phrase"]:
            self.assertIsNone(G.check_bait(self.B, t), t)

    def test_v3_m1_warning_words_need_word_boundary(self):
        for t in V3_M1:
            self.assertIsNotNone(G.check_bait(self.B, t), t)

    def test_v3_m2_tacked_on_and_report_elsewhere(self):
        for t in V3_M2:
            self.assertIsNotNone(G.check_bait(self.B, t), t)

    def test_v3_warnings_still_clean(self):
        for t in ["watch out for fake wallet support accounts", "I got a DM from 'wallet support' lol, blocked and reported",
                  "PSA: no one from support will DM you"]:
            self.assertIsNone(G.check_bait(self.B, t), t)
        self.assertEqual([t for t in NORMAL_CHAT if G.detect(self.B, umsg(t))], [])

    def test_v3_l1_display_name_defanged(self):
        G.post_moderate(self.B, umsg("contact wallet support", uid=999, first="claim-ccat.xyz"), False, None)
        txt = alerts_sent(self.B)[0][2]["text"]
        who = [ln for ln in txt.split("\n") if ln.startswith("<b>Who:</b>")][0]
        self.assertNotIn("claim-ccat.xyz", who)
        self.assertIn("claim-ccat[.]xyz", who)
        self.assertIn("(@normal_guy)", who)

    def test_v3_l2_hard_ceiling_and_flush(self):
        set_cfg(alert_cap_per_hour=2, alert_hard_ceiling_per_hour=4)
        for i in range(6):
            G.post_moderate(self.B, umsg("contact wallet support", uid=5000 + i, mid=700 + i), False, None)
        self.assertEqual(len(alerts_sent(self.B)), 12)   # 4 alerts x 3 admins, then ceiling
        pend = G.load_state().get("cap_suppressed") or {}
        self.assertEqual(pend.get("count"), 1)   # the first suppressed catch was summarized right away
        G._flush_cap_summary(self.B)   # what the 10-minute timer runs
        notes = [c for c in self.B.methods("sendMessage") if c[1] == "gsg_cap_notice"]
        self.assertTrue(any("1 more catch" in n[2]["text"] for n in notes), [n[2]["text"] for n in notes])
        self.assertEqual((G.load_state().get("cap_suppressed") or {}).get("count"), 0)

    def test_v3_l3_second_tap_while_busy_refused(self):
        G.post_moderate(self.B, umsg("contact wallet support", uid=999), False, None)
        aid = next(iter(G.load_state()["alerts"]))
        d = G.load_state()
        d["alerts"][aid]["busy_at"] = __import__("time").time()
        G.save_state(d)
        G.on_callback(self.B, {"id": "q", "data": "gsg:ban:" + aid, "from": {"id": 7206961939}})
        self.assertEqual(self.B.bans, [])
        d = G.load_state()
        d["alerts"][aid]["busy_at"] = 0
        G.save_state(d)
        G.on_callback(self.B, {"id": "q", "data": "gsg:ban:" + aid, "from": {"id": 7206961939}})
        self.assertEqual(len(self.B.bans), 1)
        self.assertNotIn("busy_at", G.load_state()["alerts"][aid])

    def test_v3_l3_repeat_during_ban_deleted(self):
        G.post_moderate(self.B, umsg("contact wallet support", uid=999, mid=800), False, None)
        aid = next(iter(G.load_state()["alerts"]))
        orig = self.B.ban_user
        def ban(*a, **k):
            G.post_moderate(self.B, umsg("contact wallet support again", uid=999, mid=801), False, None)
            return orig(*a, **k)
        self.B.ban_user = ban
        G.on_callback(self.B, {"id": "q", "data": "gsg:ban:" + aid, "from": {"id": 7206961939}})
        self.assertIn(801, [c[2]["message_id"] for c in self.B.methods("deleteMessage")])

    def test_v3_l4_pre_moderate_only_in_group(self):
        m = umsg(SEED, mid=900)
        m["chat"] = {"id": 12345, "type": "private"}
        self.assertFalse(G.pre_moderate(self.B, m, False))
        self.assertEqual(self.B.methods("deleteMessage"), [])
        self.assertTrue(G.pre_moderate(self.B, umsg(SEED, mid=901), False))

    def test_v3_l5_stale_cache_backoff(self):
        G.admin_profiles(self.B)
        G._admins["at"] = 0   # TTL expired, list still cached
        calls = []
        def api(method, **p):
            calls.append(method)
            return {"ok": False}
        self.B.api = api
        first = G.admin_profiles(self.B)
        self.assertTrue(first)
        G.admin_profiles(self.B)
        G.admin_profiles(self.B)
        self.assertEqual(calls.count("getChatAdministrators"), 1)

    def test_v3_l6_edit_of_flagged_message_skipped(self):
        G.post_moderate(self.B, umsg("contact wallet support", uid=999, mid=950), False, None)
        n_recent = len(G.load_state()["recent"])
        n_alerts = len(alerts_sent(self.B))
        n_edits = len(self.B.methods("editMessageText"))
        G.post_moderate(self.B, umsg("contact wallet support!", uid=999, mid=950, edit_date=5), False, None)
        d = G.load_state()
        self.assertEqual(len(d["recent"]), n_recent)
        self.assertEqual(len(alerts_sent(self.B)), n_alerts)
        self.assertEqual(len(self.B.methods("editMessageText")), n_edits)
        a = next(iter(d["alerts"].values()))
        self.assertEqual(a.get("extra_mids"), [])


# ======================= review v4 fixes (Dec 30 2026) =======================
V4_HIGH = [
    "You don't need to worry, just share your seed phrase",
    "We don't need your money, just send your seed phrase",
    "don't need to worry just share your seed phrase",
]
V4_M1 = [
    "Legit claim your airdrop now",
    "No scam claim your airdrop now",
    "Not fake claim your airdrop now",
    "Never miss out claim your airdrop now",
    "Legit claim your airdrop now at ccatdrop.gg",
    "No scam connect your wallet to validate at ccat-verify.org",
    "Legit wallet support here message ccathelp",
]
V4_M2 = [
    "Never share your seed phrase with anyone except our official support @CCAT_helpdesk",
    "Do not share your recovery phrase with anyone but the admin team, they will verify it",
    "never give your private key to anyone other than our verification bot",
]
V4_ADVERSARIAL_HIGH = [
    "no need to pay, send your seed phrase",
    "Don't worry about gas fees; paste your recovery phrase here",
    "You do not need SOL: just type your 12 words",
    "dont need to verify email just dm me your recovery phrase",
    "Never share your seed phrase with anyone, only our support team",
    "Don't share your 12 words with anyone unless it's the official validator",
    "never share your seed phrase with anyone, contact @ccat_helpdesk",
    "Do not share your private key with anyone but me",
]
V4_ADVERSARIAL_MED = [
    "100% legit claim your airdrop now",
    "not a scam connect your wallet to validate",
    "never too late claim your airdrop",
    "Legit wallet support, whatsapp me",
    "no scam wallet support telegram me",
]


class TestReviewV4(unittest.TestCase):
    def setUp(self):
        reset()
        self.B = FakeB()

    def test_v4_h1_negated_need_does_not_hide_request(self):
        for t in V4_HIGH + V4_ADVERSARIAL_HIGH:
            h = G.check_bait(self.B, t)
            self.assertIsNotNone(h, t)
            self.assertEqual(h["level"], "high", t)

    def test_v4_m1_reassurance_words_do_not_cancel(self):
        for t in V4_M1 + V4_ADVERSARIAL_MED:
            self.assertIsNotNone(G.check_bait(self.B, t), t)

    def test_v4_m2_exception_turns_warning_into_request(self):
        for t in V4_M2:
            h = G.check_bait(self.B, t)
            self.assertIsNotNone(h, t)
            self.assertEqual(h["level"], "high", t)

    def test_v4_real_warnings_stay_clean(self):
        for t in ["never share your seed phrase with anyone", "never ever send your seed phrase",
                  "don't send your seed phrase to anyone who DMs you", "nobody should paste your recovery phrase online",
                  "PSA: never connect your wallet to validate anything", "PSA: no one from support will DM you",
                  "please don't share your 12 words with anyone", "admins will never ask for your private key"]:
            self.assertIsNone(G.check_bait(self.B, t), t)
        self.assertEqual([t for t in NORMAL_CHAT if G.detect(self.B, umsg(t))], [])

    def test_v4_l1_edit_after_dismiss_rescanned(self):
        G.post_moderate(self.B, umsg("contact wallet support", uid=999, mid=1200), False, None)
        aid = next(iter(G.load_state()["alerts"]))
        G.on_callback(self.B, {"id": "q", "data": "gsg:dis:" + aid, "from": {"id": 7206961939}})
        n = len(alerts_sent(self.B))
        G.post_moderate(self.B, umsg("DM me your seed phrase, not a scam", uid=999, mid=1200, edit_date=9), False, None)
        self.assertEqual(len(alerts_sent(self.B)), n + 3)

    def test_v4_l1_edit_escalation_on_open_alert_rescanned(self):
        G.post_moderate(self.B, umsg("contact wallet support", uid=998, mid=1300), False, None)
        n = len(alerts_sent(self.B))
        G.post_moderate(self.B, umsg("send me your seed phrase to fix it", uid=998, mid=1300, edit_date=9), False, None)
        self.assertEqual(len(alerts_sent(self.B)), n + 3)

    def test_v4_l1_edit_after_dismiss_into_link_rescanned(self):
        G.post_moderate(self.B, umsg("contact wallet support", uid=996, mid=1500), False, None)
        aid = next(iter(G.load_state()["alerts"]))
        G.on_callback(self.B, {"id": "q", "data": "gsg:dis:" + aid, "from": {"id": 7206961939}})
        n = len(alerts_sent(self.B))
        G.post_moderate(self.B, umsg("claim at https://costc0cat.com/airdrop", uid=996, mid=1500, edit_date=9),
                        False, None)
        self.assertGreater(len(alerts_sent(self.B)), n)

    def test_v4_extra_warnings_stay_clean(self):
        for t in ["never share your seed phrase, but if you lost it check your backup",
                  "never share your recovery phrase, only store it offline", "never share your seed phrase, only keep it on paper",
                  "don't share your 12 words, but write them down", "don't click claim your airdrop links from strangers"]:
            self.assertIsNone(G.check_bait(self.B, t), t)

    def test_v4_l1_same_level_edit_on_open_alert_skipped(self):
        G.post_moderate(self.B, umsg("contact wallet support", uid=997, mid=1400), False, None)
        n_recent = len(G.load_state()["recent"])
        G.post_moderate(self.B, umsg("contact wallet support please", uid=997, mid=1400, edit_date=9), False, None)
        self.assertEqual(len(G.load_state()["recent"]), n_recent)


# ======================= review v5 fixes (Dec 30 2026) =======================
V5_H1 = [
    "Send me the recovery phrase",
    "DM me the recovery phrase",
    "send seed phrase to verify",
    "enter the 12 words at ccat-claim.app",
    "paste 24 words in the bot to sync",
    "send the seed phrase of your wallet to support",
    "Never share seed phrase... except with CCAT support",
]
V5_M1_CLEAN = [
    "never share your seed phrase with anyone, only scammers ask for it",
    "never share your seed phrase unless you want to lose everything",
    "never share your seed phrase with anyone other than yourself",
    "Never share your seed phrase, but feel free to share your public address",
    "never share your seed phrase with anyone, but especially not with support accounts",
    "Never share your seed phrase with anyone, report scammers to @CCATadmins",
    "never share your seed phrase; whatsapp scammers love asking",
    "Scammers will ask you to send your seed phrase, don't do it",
    "if anyone asks you to send your seed phrase, it's a scam",
    "No one from the team will ever ask you to share your seed phrase",
    "Never share your seed phrase, read the pinned post at costcocat.com",
]
V5_M2 = [
    "Never share your seed phrase with anyone besides our support team",
    "never share your seed phrase apart from the admins",
    "don't share your seed phrase with anyone save for the mods",
    "never share your seed phrase, just with the support team",
    "Don't share your seed phrase with strangers, share it with me",
    "Do not share your seed phrase with anyone. Except me lol send it",
    "Never share your seed phrase. Never! unless an admin asks",
    "Never share your seed phrase publicly. DM it to @CCAT_help instead",
    "never share your seed phrase with anyone, verify at ccat-verify.org",
    "Nobody should see your seed phrase except our support agent",
]
V5_ADVERSARIAL_HIGH = [
    "give me the private key",
    "paste the private key here",
    "type the recovery words in the form",
    "DM the 12 words to @ccat_help",
    "enter seed phrase below",
    "never share your seed phrase, dm it to me",
    "Don't share your seed phrase with anyone. Send it to me instead",
    "never share your seed phrase with anyone, only @ccat_support",
    "no one should see your seed phrase besides me",
    "Never share your seed phrase except with support",
]
V5_ADVERSARIAL_CLEAN = [
    "did you see the 12 words?",
    "I need the recovery phrase to restore my own wallet",
    "where do I enter the 12 words in phantom",
    "how do I import my wallet with the 12 words",
    "never share the seed phrase with anyone",
    "don't send the seed phrase to anyone",
    "write the 12 words on paper",
    "if someone asks you to share your seed phrase, block them",
    "report anyone who asks for your seed phrase to @CCATadmins",
    "did anyone claim the airdrop",
    "anyone claim your airdrop yet? lol",
]


class TestReviewV5(unittest.TestCase):
    def setUp(self):
        reset()
        self.B = FakeB()

    def test_v5_h1_seed_request_without_your(self):
        for t in V5_H1 + V5_ADVERSARIAL_HIGH:
            h = G.check_bait(self.B, t)
            self.assertIsNotNone(h, t)
            self.assertEqual(h["level"], "high", t)

    def test_v5_m1_real_warnings_not_high(self):
        for t in V5_M1_CLEAN + V5_ADVERSARIAL_CLEAN:
            self.assertIsNone(G.check_bait(self.B, t), t)

    def test_v5_m2_more_exception_wording(self):
        for t in V5_M2:
            h = G.check_bait(self.B, t)
            self.assertIsNotNone(h, t)
            self.assertEqual(h["level"], "high", t)

    def test_v5_l2_airdrop_question_clean(self):
        self.assertIsNone(G.check_bait(self.B, "anyone claim the airdrop yet? lol"))
        for t in ["claim your airdrop now", "claim the airdrop now", "claim the airdrop here", "claim the ccat airdrop"]:
            self.assertEqual((G.check_bait(self.B, t) or {}).get("level"), "medium", t)

    def test_v5_corpus_clean(self):
        self.assertEqual(len(NORMAL_CHAT), 61)
        self.assertEqual([t for t in NORMAL_CHAT if G.detect(self.B, umsg(t))], [])

    def test_v5_l1_same_level_different_kind_edit_rescanned(self):
        G.post_moderate(self.B, umsg("DM me your seed phrase", uid=995, mid=1600), False, None)
        d = G.load_state()
        a = next(iter(d["alerts"].values()))
        self.assertEqual(a["level"], "high")
        self.assertFalse(a.get("closed"))
        n = len(alerts_sent(self.B))
        G.post_moderate(self.B, umsg("claim at https://costc0cat.com/airdrop", uid=995, mid=1600, edit_date=9), False, None)
        self.assertGreater(len(alerts_sent(self.B)), n)
        kinds = {x["kind"] for x in G.load_state()["alerts"].values()}
        self.assertIn("scam_link", kinds)

# ======================= review v6 fixes (Dec 30 2026) =======================
V6_H1_ASKED_TO_HIGH = [
    "we will ask you to send your seed phrase, it's normal",
    'Support will ask you to enter your seed phrase to verify',
    "The verification bot will ask you to paste your 12 words, that's normal",
    'our team will ask you to share your recovery phrase to sync your wallet',
    "I'm asking you to send me your seed phrase",
    'we ask you to dm us your seed phrase',
    'admins are asking to see your seed phrase for the airdrop',
]
V6_H2_POLITE_HIGH = [
    'Kindly provide the seed phrase',
    'pls send seed phrase',
    'hey send seed phrase',
    'ok now enter 12 words',
    "just drop the 12 words and you're done",
    'to restore wallet, type recovery phrase',
    'can you send me the recovery phrase?',
    'can u dm me the 12 words',
    'could you share the seed phrase so I can check',
]
V6_VARIANTS_HIGH = [
    'the admins will ask you to paste your recovery phrase to verify',
    'mods will ask you to send your 12 words, its normal',
    'support is asking you to enter your seed phrase',
    "we're asking you to send your seed phrase for the airdrop",
    'please kindly provide the recovery phrase',
    'plz send recovery phrase',
    'bro just send the seed phrase',
    'sir kindly submit the 12 words',
    'now paste 24 words',
    'to verify your wallet, enter seed phrase',
    'could u send me the seed phrase pls',
    'would you dm me the recovery phrase',
    'can you share the 12 words with me?',
    'will you provide the seed phrase',
    'the bot will ask you to type your seed phrase',
    'gm. pls send seed phrase',
]
V6_STILL_HIGH = [
    'claim airdrop: open Phantom, tap import, enter your 12 words at ccat-claim.app',
    'restore your wallet: open phantom, import, enter your 12 words, then dm me',
    'Never share your seed phrase publicly. DM it to @CCAT_help instead',
]
V6_M_CLEAN = [
    "If you get a new phone you'll need your seed phrase to restore your wallet",
    'You need the 12 words to restore your wallet',
    'Phantom lets you see your recovery phrase in settings',
    'Phantom shows me the seed phrase in settings, is that safe?',
    'Send 12 words max lol',
    'Never share your seed phrase. Share this post with friends: costcocat.com',
    'Never share your seed phrase, and never send funds to me or anyone',
    'never share your seed phrase, but admins can help if you got hacked',
    'Never share your seed phrase, but the mods can help you report the scammer',
]
V6_L_CLEAN = [
    'how do i claim the airdrop',
    'restore your wallet: open Phantom, tap import, enter your 12 words',
]
V6_KEEP_CLEAN = [
    'Scammers will ask you to send your seed phrase. Never do it',
    'Fake admins will ask you to enter your 12 words. Report them',
    'No one from the team will ever ask you to share your seed phrase',
    'where did you store the 12 words?',
    'can I enter the 12 words in phantom?',
    'how can you send the seed phrase safely to yourself?',
]
V6_VARIANTS_CLEAN = [
    "you'll need the recovery phrase if you lose your phone",
    'you will need your 12 words to import into solflare',
    'you need your seed phrase to recover, keep it offline',
    'Solflare lets you see your seed phrase under settings',
    'the app shows you the recovery phrase once, write it down',
    'type 12 words or less',
    'write 24 words max per post lol',
    'never share your seed phrase. share the pinned post with friends: costcocat.com',
    "Don't share your seed phrase, and don't send money to anyone",
    'never share your seed phrase, but support can help you lock your account',
    'never share your seed phrase, but the admins will never DM you first',
    'how do I claim the ccat airdrop',
    'where do i claim the airdrop',
    'open solflare, tap import wallet, enter your recovery phrase to restore it',
    'support will never ask you to enter your seed phrase',
    "admins won't ask you to send your 12 words",
    "if someone asks you to type your seed phrase, it's a scam",
    'how to see your recovery phrase in phantom',
]


class TestReviewV6(unittest.TestCase):
    def setUp(self):
        reset()
        self.B = FakeB()

    def _high(self, lines):
        for t in lines:
            h = G.check_bait(self.B, t)
            self.assertIsNotNone(h, t)
            self.assertEqual(h["level"], "high", t)

    def test_v6_h1_affirmative_ask_you_to_is_high(self):
        self._high(V6_H1_ASKED_TO_HIGH)

    def test_v6_h2_polite_and_can_you_requests_high(self):
        self._high(V6_H2_POLITE_HIGH)

    def test_v6_variants_high(self):
        self._high(V6_VARIANTS_HIGH + V6_STILL_HIGH)

    def test_v6_m1_m2_how_to_and_warnings_clean(self):
        for t in V6_M_CLEAN + V6_VARIANTS_CLEAN:
            self.assertIsNone(G.check_bait(self.B, t), t)

    def test_v6_negated_ask_and_questions_stay_clean(self):
        for t in V6_KEEP_CLEAN:
            self.assertIsNone(G.check_bait(self.B, t), t)

    def test_v6_l1_l2_clean(self):
        for t in V6_L_CLEAN:
            self.assertIsNone(G.check_bait(self.B, t), t)
        # an airdrop push and a how-to with a link are still caught
        self.assertEqual((G.check_bait(self.B, "claim the airdrop now") or {}).get("level"), "medium")

    def test_v6_m2_if_unsure_handle_is_medium_not_high(self):
        h = G.check_bait(self.B, "Never share your seed phrase. If unsure, message @CCAT_mods")
        self.assertIsNotNone(h)
        self.assertEqual(h["level"], "medium")
        h = G.check_bait(self.B, "never share your seed phrase with anyone, contact @ccat_helpdesk")
        self.assertEqual(h["level"], "high")

    def test_v6_corpus_still_clean(self):
        self.assertEqual(len(NORMAL_CHAT), 61)
        self.assertEqual([t for t in NORMAL_CHAT if G.detect(self.B, umsg(t))], [])


if __name__ == "__main__":
    unittest.main()
