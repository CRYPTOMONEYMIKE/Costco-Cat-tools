#!/usr/bin/env python3
"""P6-M1: http(s) links written with Unicode dots (U+FF0E, U+3002, U+FF61) are detected and moderated like ASCII links,
while ordinary messages, allowlisted links and official explorer links after guided commands are not banned.
Through bot.process() as a non-admin group member, dry-run, temp state, no network."""
import os
import tempfile
_BW_OWN_DIR = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW_OWN_DIR, "bw.sqlite")
import sys
import time
import unittest
from unittest import mock

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
import requests  # noqa: E402


def _blocked(*a, **k):
    raise RuntimeError("network blocked in test")


requests.sessions.Session.request = _blocked
import bot  # noqa: E402
import freeze_check_tg  # noqa: E402
freeze_check_tg.SYNC = True
import atexit  # noqa: E402
import shutil  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="unicode_dot_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW_OWN_DIR, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))

# P7-L2: a moderation case can award/write points; keep that out of the live points.json.
import features  # noqa: E402
if not hasattr(features, "POINTS_PATH"):
    raise SystemExit("test setup: features.POINTS_PATH is missing, refusing to run against live files")
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

DOTS = ["\uff0e", "\u3002", "\uff61"]
A = "0x30241bd4cb4233130d8db694507d9c5c1e5a2b50"
TX = "0x" + "b" * 64
_uid = [940000]


def run(text, entities=None):
    _uid[0] += 1
    uid = _uid[0]
    acts, sent = [], []
    m = {"message_id": uid, "from": {"id": uid, "first_name": "t"}, "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "text": text, "date": int(time.time())}
    if entities is not None:
        m["entities"] = entities
    elif text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    with mock.patch.object(bot, "is_privileged", return_value=False), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append(meth) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append(meth) or {"ok": True, "result": {}}):
        bot.process({}, {"update_id": uid, "message": m})
    return acts, sent


class UnicodeDots(unittest.TestCase):
    def assertModerated(self, text, **kw):
        acts, _ = run(text, **kw)
        self.assertIn("deleteMessage", acts, text)

    def assertUntouched(self, text, **kw):
        acts, _ = run(text, **kw)
        self.assertNotIn("deleteMessage", acts, text)
        self.assertNotIn("banChatMember", acts, text)

    def test_unicode_dot_scam_links_moderated(self):
        for d in DOTS:
            self.assertModerated("https://evil" + d + "com/claim")
            self.assertModerated("http://evil" + d + "com/claim")
            self.assertModerated("check https://evil" + d + "com/claim now")
            self.assertModerated("HTTPS://EVIL" + d.upper() + "COM/claim")
        self.assertModerated("https://evil.com/claim")

    def test_unicode_dot_entity_and_button(self):
        t = "https://evil\uff0ecom/claim"
        n = len(t.encode("utf-16-le")) // 2
        self.assertModerated(t, entities=[{"type": "url", "offset": 0, "length": n}])
        acts, _ = run("claim here", entities=[{"type": "text_link", "offset": 0, "length": 5, "url": "https://evil\u3002com/claim"}])
        self.assertIn("deleteMessage", acts)

    def test_normal_messages_untouched(self):
        for t in ["gm everyone, see you at 5", "gm\u3002 see you at 5", "price is 1.5 now, up 2\uff0e0 percent",
                  "v1\uff0e2 released", "hello\uff61 world", "https://costcocat.com is our site",
                  "https://t.me/costcopussycat", "www.costcocat.com", "x.com/early4lph4"]:
            self.assertUntouched(t)
        for d in DOTS:
            self.assertUntouched("https://costcocat" + d + "com")
            self.assertUntouched("costcocat" + d + "com")

    def test_freeze_explorer_links_with_unicode_dots_not_banned(self):
        import freeze_check_tg
        if freeze_check_tg.mode() != "public":
            self.skipTest("freeze_check not public")
        for cmd in ("/freeze", "/freezecheck"):
            for d in ["."] + DOTS:
                for link in ("https://etherscan" + d + "io/tx/" + TX, "https://basescan" + d + "org/tx/" + TX,
                             "https://etherscan" + d + "io/address/" + A):
                    acts, sent = run(cmd + " " + link)
                    self.assertNotIn("banChatMember", acts, cmd + " " + link)
                    self.assertNotIn("deleteMessage", acts, cmd + " " + link)
                    self.assertFalse(any("STOP" in t for _, t in sent), cmd + " " + link)

    def test_freeze_lookalikes_and_extra_text_still_moderated(self):
        for t in ("/freeze https://etherscan\uff0eio/tx/" + TX + " hi",
                  "/freeze http://etherscan\uff0eio/tx/" + TX,
                  "/freeze https://etherscan\uff0eio.evil.com/tx/" + TX,
                  "/freeze https://ethersc\u0430n\uff0eio/tx/" + TX,
                  "check https://etherscan\uff0eio/address/" + A):
            self.assertModerated(t)

    def test_solana_explorer_links_with_unicode_dots_not_banned(self):
        for cmd in ("/walletage", "/whofunded", "/apecheck", "/holderrank", "/myrank"):
            for link in ("https://solscan\uff0eio/tx/abc123", "https://explorer\u3002solana\u3002com/tx/abc123"):
                acts, _ = run(cmd + " " + link)
                self.assertNotIn("banChatMember", acts, cmd + " " + link)
                self.assertNotIn("deleteMessage", acts, cmd + " " + link)


class Pass8(unittest.TestCase):
    def test_bare_unicode_dot_links_moderated(self):
        for d in DOTS:
            for t in ("evil" + d + "com/claim", "www" + d + "evil" + d + "com/claim", "see evil" + d + "com/claim now"):
                acts, _ = run(t)
                self.assertIn("deleteMessage", acts, t)

    def test_percent_encoded_dots_moderated(self):
        for t in ("https://evil%2ecom/claim", "https://evil%2Ecom/claim", "https://evil%2ecom%2fclaim", "evil%2ecom/claim"):
            acts, _ = run(t)
            self.assertIn("deleteMessage", acts, t)

    def test_normal_text_with_unicode_dots_untouched(self):
        for t in ("gm\u3002 everyone", "v1\uff0e2 released", "Mr\uff0eSmith said hi", "3\uff0e5 sol", "costcocat\uff0ecom",
                  "https://costcocat%2ecom", "https://costcocat.com/a%2eb"):
            t = t.encode().decode("unicode_escape") if "\\u" in t else t
            acts, _ = run(t)
            self.assertNotIn("deleteMessage", acts, t)
            self.assertNotIn("banChatMember", acts, t)

    def test_df_l3_encoded_own_domain_allowed(self):
        for t in ("https://costcocat%2Ecom/a%2eb", "https://costcocat%2ecom:443/x",
                  "https://evil.com@costcocat%2ecom/x", "https://costcocat%2ecom/x"):
            acts, _ = run(t)
            self.assertNotIn("deleteMessage", acts, t)
            self.assertNotIn("banChatMember", acts, t)

    def test_df_l3_encoded_other_domains_still_moderated(self):
        for t in ("evil%2ecom/claim", "sub.evil%2ecom/claim", "evil%2ecom:443/claim", "evil%2ecom?claim=1",
                  "https://evil.com/x costcocat%2ecom.evil%2ecom/claim"):
            acts, _ = run(t)
            self.assertIn("deleteMessage", acts, t)

    def test_df2_l1_bare_encoded_hosts_after_prefix_moderated(self):
        # DF2-L1: a letter, digit, "_", ":", "/", "@" or "%XX" right before a bare encoded host must not hide it.
        for t in ("_evil%2ecom/claim", "link:evil%2ecom/claim", "go here:evil%2ecom/claim", "x:evil%2ecom/claim",
                  "https:evil%2ecom/claim", "https:/evil%2ecom/claim", "@evil%2ecom/claim", "%20evil%2ecom/claim",
                  "word_t%2eme/+abc", "a_evil%E3%80%82com/x", "\u0430irdrop%2ecom/claim", "\u0434evil%2ecom/claim"):
            t = t.encode().decode("unicode_escape") if "\\u" in t else t
            acts, _ = run(t)
            self.assertIn("deleteMessage", acts, t)

    def test_df2_l1_own_encoded_domain_still_allowed(self):
        for t in ("https://costcocat%2Ecom/x", "https://costcocat%2ecom/", "https://costcocat%2ecom:443/x",
                  "https://costcocat%2Ecom/a%2eb", "https://evil.com@costcocat%2ecom/x"):
            acts, _ = run(t)
            self.assertNotIn("deleteMessage", acts, t)
            self.assertNotIn("banChatMember", acts, t)
        acts, _ = run("https://evil%2ecom\\@costcocat.com/x")
        self.assertIn("banChatMember", acts)

    def test_non_ascii_letter_before_bare_encoded_own_domain_moderated(self):
        # Older gap: a non-ASCII letter right before or inside a bare encoded costcocat host was dropped, so the
        # allowlisted costcocat.com was left and the lookalike stayed up.
        for t in ("сcostcocat%2ecom/claim", "écostcocat%2ecom/claim", "ｃostcocat%2ecom/claim",
                  "ссcostcocat%2ecom/claim", "costcocatс%2ecom/claim", "costcoсcat%2ecom/claim",
                  "sub.сcostcocat%2ecom/x", "сcostcocat%2ecom:443/x", "сcostcocat%2ecom?x=1",
                  "сcostcocat%E3%80%82com/claim", "https://сcostcocat%2ecom/claim",
                  "сcostcocat%2ecom/claim /realyield"):
            acts, _ = run(t)
            self.assertIn("deleteMessage", acts, t)

    def test_non_ascii_fix_keeps_real_own_domain_allowed(self):
        for t in ("costcocat%2ecom/claim", "https://costcocat%2Ecom/x", "https://costcocat%2ecom:443/x",
                  "www.costcocat%2ecom/x", "costcocat%2ecom/a%2eb", "https://evil.com@costcocat%2ecom/x"):
            acts, _ = run(t)
            self.assertNotIn("deleteMessage", acts, t)
            self.assertNotIn("banChatMember", acts, t)
        for t in ("_evil%2ecom/claim", "%20evil%2ecom/claim", "link:evil%2ecom/claim", "дevil%2ecom/claim"):
            acts, _ = run(t)
            self.assertIn("deleteMessage", acts, t)

    def test_unloaded_guided_tool_removes_without_ban(self):
        import guided_tools
        guided_tools._mods.pop("ape_check_tg", None)
        guided_tools._failed["ape_check_tg"] = time.monotonic() + 1e6
        real = guided_tools.importlib.import_module

        def fake(name, *a, **k):
            if name == "ape_check_tg":
                raise ImportError("simulated")
            return real(name, *a, **k)
        try:
            with mock.patch.object(guided_tools.importlib, "import_module", side_effect=fake):
                for t in ("/apecheck https://solscan\uff0eio/tx/abc123",
                          "/apecheck https://solscan.io/account/" + "HyK6iUXzRqyFmDn9pX2FAiAgHmEDndSjrnVd3jDD98ad"):
                    acts, sent = run(t)
                    self.assertIn("deleteMessage", acts, t)
                    self.assertNotIn("banChatMember", acts, t)
                    self.assertIn("sendMessage", acts, t)   # "temporarily unavailable" reply
        finally:
            guided_tools._failed.pop("ape_check_tg", None)
            guided_tools._mods.pop("ape_check_tg", None)

    def test_points_path_is_temporary(self):
        import features
        self.assertTrue(features.POINTS_PATH.startswith(_TEST_DIR), features.POINTS_PATH)



class RealYieldReviewFixes(unittest.TestCase):
    """Kepler #2 Real Yield review, Dec 29 2026: M1, M2, L1."""

    def assertModerated(self, text):
        acts, _ = run(text)
        self.assertIn("deleteMessage", acts, text)

    def assertUntouched(self, text):
        acts, _ = run(text)
        self.assertNotIn("deleteMessage", acts, text)
        self.assertNotIn("banChatMember", acts, text)

    def test_m1_plain_dot_lookalike_hosts_moderated(self):
        for t in ("\u0441costcocat.com/claim", "\u0441costcocat.com", "costco\u0441cat.com/claim",
                  "\u0441costcocat\uff0ecom/claim", "\u0441costcocat\u3002com", "see \u0441costcocat.com now",
                  "\u0441costcocat.com.", "(сcostcocat.com/claim)", "costcocat\u0441.com/claim"):
            self.assertModerated(t)

    def test_m1_plain_hosts_unchanged(self):
        for t in ("costcocat.com/claim", "costcocat.com", "www.costcocat.com", "https://costcocat.com",
                  "https://www.costcocat.com/tools", "gm everyone", "\u043f\u0440\u0438\u0432\u0435\u0442 \u0432\u0441\u0435\u043c",
                  "gm\u3002 everyone", "t.me/costcopussycat"):
            self.assertUntouched(t)
        self.assertModerated("evil.com/claim")
        self.assertModerated("caf\u00e9.com")

    def test_m2_invisible_between_lookalike_prefix_and_name_moderated(self):
        for inv in ("\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad", "\u200e", "\u034f"):
            self.assertModerated("\u0441" + inv + "costcocat%2ecom/claim")
            self.assertModerated("\u0441" + inv + "costcocat.com/claim")
        self.assertModerated("\u0441\u200bcostcocat\uff0ecom/claim")

    def test_m2_single_leading_invisible_before_legit_link_stays_up(self):
        # Answer (a): a single invisible character right before a legitimate link needs no block.
        for inv in ("\u200b", "\u200c", "\u200d", "\u2060", "\ufeff"):
            self.assertUntouched(inv + "costcocat%2ecom/claim")
            self.assertUntouched(inv + "costcocat.com/claim")
        self.assertUntouched("costcocat%2ecom/claim\u200b")
        self.assertModerated("\u200bevil%2ecom/claim")

    def test_l1_combining_mark_in_label_moderated(self):
        for t in ("costcocat\u0301%2ecom/claim", "costcocat\u0301.com/claim", "costcocat\u0301\uff0ecom/claim"):
            self.assertModerated(t)

    def test_b_unicode_subdomain_label_follows_allowlist(self):
        # Answer (b): a non-ASCII letter as its own subdomain label is a subdomain of costcocat.com; no fix needed.
        for t in ("\u0441.costcocat%2ecom/claim", "\u0441%2ecostcocat%2ecom/claim", "\u0441.costcocat.com/claim",
                  "sub.costcocat%2ecom/claim"):
            self.assertUntouched(t)


class FullStopReviewFix(unittest.TestCase):
    """Kepler #2 round 2, L1: Japanese/Chinese full stops are not link dots unless used like a link."""

    def test_cjk_sentence_full_stop_untouched(self):
        for t in ("\u3042\u308a\u304c\u3068\u3046\u3002me too", "\u3042\u308a\u304c\u3068\u3046\u3002co",
                  "\u3042\u308a\u304c\u3068\u3046\uff61me", "\u4f60\u597d\u3002io"):
            acts, _ = run(t)
            self.assertNotIn("deleteMessage", acts, t)
            self.assertNotIn("banChatMember", acts, t)

    def test_full_stop_lookalike_links_still_moderated(self):
        for t in ("\u0441costcocat\u3002com/claim", "\u0441costcocat\u3002com", "\u0441costcocat\uff61com",
                  "\u0441costcocat\uff61com/claim", "evil\u3002com", "caf\u00e9\u3002com",
                  "\u3042\u308a\u304c\u3068\u3046\u3002com/claim", "\u3042\u308a\u304c\u3068\u3046\u3002co/x"):
            acts, _ = run(t)
            self.assertIn("deleteMessage", acts, t)

class IsItDownReviewFixes(unittest.TestCase):
    """Kepler #2 Is It Down review, Dec 29 2026: M1, L1, L2. L3 (pure Japanese IDN hosts) is the accepted trade-off."""

    def assertModerated(self, text):
        acts, _ = run(text)
        self.assertIn("deleteMessage", acts, text)

    def assertUntouched(self, text):
        acts, _ = run(text)
        self.assertNotIn("deleteMessage", acts, text)
        self.assertNotIn("banChatMember", acts, text)

    def test_m1_non_latin_letter_labels_before_full_stop_moderated(self):
        for t in ("\U0001d41c\U0001d428\U0001d42c\U0001d42d\U0001d41c\U0001d428\U0001d41c\U0001d41a\U0001d42d\u3002com",
                  "\u0261\u0251\u0261\u3002com", "\u0585\u0585\u0585\u3002com", "\u13a0\uab71\u3002com",
                  "\U0001d41c\U0001d428\U0001d42c\U0001d42d\U0001d41c\U0001d428\U0001d41c\U0001d41a\U0001d42d\uff61com"):
            self.assertModerated(t)

    def test_l1_fullwidth_latin_hosts_moderated(self):
        for t in ("\uff43\uff4f\uff53\uff54\uff43\uff4f\uff43\uff41\uff54\u3002\uff43\uff4f\uff4d",
                  "\uff43\uff4f\uff53\uff54\uff43\uff4f\uff43\uff41\uff54\u3002\uff43\uff4f\uff4d/claim",
                  "\uff23\uff2f\uff33\uff34\uff23\uff2f\uff23\uff21\uff34\u3002\uff23\uff2f\uff2d",
                  "\uff43\uff4f\uff53\uff54\uff43\uff4f\uff43\uff41\uff54\uff0e\uff43\uff4f\uff4d",
                  "visit \uff47\uff4f\uff4f\uff47\uff4c\uff45\u3002\uff43\uff4f\uff4d now"):
            self.assertModerated(t)
        # the official host with only a fullwidth dot stays allowlisted, and ordinary fullwidth text stays up
        for t in ("costcocat\uff0ecom", "costcocat.com", "\uff11\uff12\u3002\uff13\uff14",
                  "\u30d0\u30fc\u30b8\u30e7\u30f3\uff11\uff0e\uff12", "\uff26\uff29\uff2c\uff25\uff0e\uff34\uff38\uff34"):
            self.assertUntouched(t)

    def test_l2_cjk_sentence_before_question_or_colon_untouched(self):
        for t in ("\u4f60\u597d\u3002io?", "\u308f\u304b\u3063\u305f\u3002me: ok", "\u4f60\u597d\u3002io? ",
                  "\u3042\u308a\u304c\u3068\u3046\u3002me too", "\u3042\u308a\u304c\u3068\u3046\u3002co",
                  "\u3042\u308a\u304c\u3068\u3046\uff61me", "\u4f60\u597d\u3002io"):
            self.assertUntouched(t)
        # a real query or port after the host is still link-like
        self.assertModerated("\u4f60\u597d\u3002io?x=1")
        self.assertModerated("\u0441costcocat\u3002com?x=1")
        self.assertModerated("\u0441costcocat\u3002com:443")

    def test_earlier_lookalike_cases_still_moderated(self):
        for t in ("\u0441costcocat\u3002com/claim", "\u0441costcocat\u3002com", "\u0441costcocat\uff61com",
                  "evil\u3002com", "caf\u00e9\u3002com", "\u3042\u308a\u304c\u3068\u3046\u3002com/claim",
                  "\u3042\u308a\u304c\u3068\u3046\u3002co/x", "\u0441costcocat.com/claim", "\u0441costcocat%2ecom/claim"):
            self.assertModerated(t)


class Round2ReviewFixes(unittest.TestCase):
    """Kepler #2 Is It Down round 2, Dec 29 2026: M1, L1, L2, L3, L4, plus our own bypass variants."""

    def assertModerated(self, text):
        acts, _ = run(text)
        self.assertIn("deleteMessage", acts, text)

    def assertUntouched(self, text):
        acts, _ = run(text)
        self.assertNotIn("deleteMessage", acts, text)
        self.assertNotIn("banChatMember", acts, text)

    def test_m1_ascii_host_elsewhere_does_not_hide_fullwidth_host(self):
        for t in ("ｃｏｃａｔ。ｃｏｍ/claim costcocat.com",
                  "ｅｖｉｌ。ｃｏｍ/claim costcocat.com/evil.com",
                  # own variants: no path, query string, uppercase, math bold, zero-width, encoded dot, fullwidth dot
                  "ｅｖｉｌ。ｃｏｍ costcocat.com",
                  "ｅｖｉｌ。ｃｏｍ/claim https://costcocat.com/?next=evil.com",
                  "ＣＯＣＡＴ。ＣＯＭ costcocat.com",
                  "𝐞𝐯𝐢𝐥。𝐜𝐨𝐦/claim costcocat.com",
                  "ｅｖｉｌ。ｃｏｍ/claim\u200b costcocat.com",
                  "ｅｖｉｌ%2eｃｏｍ/claim costcocat.com",
                  "ｅｖｉｌ．ｃｏｍ costcocat.com/evil.com",
                  "costcocat.com ｃｏｃａｔ。ｃｏｍ"):
            self.assertModerated(t)
        # the official link on its own, and with a fullwidth dot, still stays up
        for t in ("costcocat.com", "costcocat．com", "https://costcocat.com/tools"):
            self.assertUntouched(t)

    def test_l1_cjk_glued_to_fullwidth_host_moderated(self):
        for t in ("ありがとうｅｖｉｌ。ｃｏｍ/claim",
                  "ありがとうｅｖｉｌ．ｃｏｍ",
                  "你好ｅｖｉｌ。ｃｏｍ/claim",
                  "ｱﾘｶﾞﾄｳｅｖｉｌ。ｃｏｍ/claim",
                  "ありがとう𝐞𝐯𝐢𝐥.𝐜𝐨𝐦/claim",
                  "ありがとうｅｖｉｌ%2eｃｏｍ/claim",
                  "ありがとうevil.com/claim"):
            self.assertModerated(t)

    def test_l2_halfwidth_kana_and_jamo_sentences_untouched(self):
        for t in ("ｱﾘｶﾞﾄｳ｡me", "ｵｹ｡co", "ㅋㅋㅋ。me",
                  "ﾌﾟﾛｼｪﾝ｡me", "ㅎㅎ。co", "ￇￇ。me"):
            self.assertUntouched(t)

    def test_l3_digit_only_labels_moderated(self):
        for t in ("𝟭𝟮𝟯。com", "①②③。com", "123。com",
                  "１２３。com", "¹²³。com", "①②③｡com",
                  "𝟭𝟮𝟯。com/claim", "ー。com", "々。com"):
            self.assertModerated(t)
        self.assertUntouched("１２。３４")

    def test_l4_question_marks_after_cjk_sentence_untouched(self):
        for t in ("ありがとう。io?!", "你好。io??", "ありがとう。io?！",
                  "ありがとう。io?。", "你好。io?", "わかった。me: ok"):
            self.assertUntouched(t)
        for t in ("ありがとう。io?x", "ありがとう。io#top",
                  "ありがとう。io?=1", "你好。io?x=1"):
            self.assertModerated(t)


class AfterSaleReviewFixes(unittest.TestCase):
    """Kepler #2 after-sale review, Dec 29 2026: link filter M1, L1, L2, L3, plus own variants."""

    def assertModerated(self, text):
        acts, _ = run(text)
        self.assertIn("deleteMessage", acts, text)

    def assertUntouched(self, text):
        acts, _ = run(text)
        self.assertNotIn("deleteMessage", acts, text)
        self.assertNotIn("banChatMember", acts, text)

    def test_m1_invisible_before_dot_moderated(self):
        for inv in ("\u200b", "\u2060", "\u200c", "\ufeff", "\u00ad"):
            self.assertModerated("evil" + inv + "\u3002com/claim")
            self.assertModerated("evil" + inv + "\u3002com")
            self.assertModerated("evil" + inv + ".com/claim")
            self.assertModerated("evil." + inv + "com")
        self.assertModerated("evil\u200b\uff0ecom/claim")
        self.assertModerated("evil\u200b\uff61com/claim")
        for t in ("costcocat\u200b.com", "\u200bcostcocat.com", "costcocat.com\u200b", "gm\u200b everyone"):
            self.assertUntouched(t)

    def test_l1_query_and_fragment_after_cjk_host_moderated(self):
        for t in ("\u3042\u308a\u304c\u3068\u3046\u3002io#\u65e5\u672c\u8a9e", "\u3042\u308a\u304c\u3068\u3046\u3002io?\u65e5\u672c\u8a9e",
                  "\u3042\u308a\u304c\u3068\u3046\u3002io?_x", "\u3042\u308a\u304c\u3068\u3046\u3002io#%61",
                  "\u3042\u308a\u304c\u3068\u3046\u3002io?%61", "\u4f60\u597d\u3002io#\u4e2d\u6587"):
            self.assertModerated(t)
        for t in ("\u3042\u308a\u304c\u3068\u3046\u3002io?!", "\u4f60\u597d\u3002io??", "\u3042\u308a\u304c\u3068\u3046\u3002io?\uff01",
                  "\u3042\u308a\u304c\u3068\u3046\u3002io?\u3002", "\u4f60\u597d\u3002io?"):
            self.assertUntouched(t)

    def test_l2_fullwidth_official_host_flagged_even_beside_plain_one(self):
        for t in ("\uff43\uff4f\uff53\uff54\uff43\uff4f\uff43\uff41\uff54\u3002\uff43\uff4f\uff4d costcocat.com",
                  "costcocat.com \uff43\uff4f\uff53\uff54\uff43\uff4f\uff43\uff41\uff54\uff0e\uff43\uff4f\uff4d",
                  "https://costcocat.com \uff23\uff2f\uff33\uff34\uff23\uff2f\uff23\uff21\uff34\u3002\uff23\uff2f\uff2d"):
            self.assertModerated(t)
        for t in ("costcocat.com", "costcocat\uff0ecom", "costcocat.com \uff11\uff12\uff13", "costcocat.com costcocat.com"):
            self.assertUntouched(t)

    def test_l3_many_dots_linear_time(self):
        import time as _t
        t0 = _t.perf_counter()
        bot.extract_urls({"text": "\u3042\u3002" * 2048})
        self.assertLess(_t.perf_counter() - t0, 0.5)


class BtcQuantumLinkReviewFixes(unittest.TestCase):
    """Kepler #2 review btc-quantum-after-sale-fixes-2026-12-29: M1, L1, L2, plus combined tricks."""

    def assertModerated(self, text):
        acts, _ = run(text)
        self.assertIn("deleteMessage", acts, repr(text))

    def assertUntouched(self, text):
        acts, _ = run(text)
        self.assertNotIn("deleteMessage", acts, repr(text))
        self.assertNotIn("banChatMember", acts, repr(text))

    def test_m1_invisible_unicode_dot_with_percent_or_non_english(self):
        Z, W = "\u200b", "\u2060"
        for t in ("evil" + Z + "\u3002com 50%", "50% evil" + W + "\u3002com", "evil" + Z + "\u3002com/claim%20me",
                  "\u4f60\u597d evil" + Z + "\u3002com", "evil" + Z + "%2ecom/claim", "evil" + Z + "%2ecom",
                  "\u4f60\u597d evil" + Z + "%2ecom/claim 50%", "evil" + Z + "%EF%BC%8Ecom",
                  "evil" + Z + "%E3%80%82com 50%", "evil" + Z + "\u3002com%2fclaim"):
            self.assertModerated(t)

    def test_combined_percent_fullwidth_and_encoded_unicode_dots(self):
        fw = lambda s: "".join(chr(ord(c) + 0xFEE0) if c.isalnum() else c for c in s)
        for t in ("evil%2ecom", "evil%2ecom 50%", "evil%EF%BC%8Ecom", "evil%E3%80%82com", fw("evil") + "%2ecom",
                  fw("evil") + "%2ecom 50%", "\u4f60\u597d " + fw("evil") + "\u200b%2ecom", fw("evil") + "\uff0ecom",
                  "evil\u00ad.com", "evil\u034f.com", "evil\u200b.\u200bcom", "https://evil\u200b\uff0ecom"):
            self.assertModerated(t)

    def test_encoded_non_links_and_official_encoded_links_stay_up(self):
        for t in ("50%2e5", "v1%2e2 release", "file%2etxt", "image%2epng", "3%2e14", "50% off",
                  "costcocat%2ecom", "costcocat%2ecom/claim", "t%2eme/costcopussycat", "x%2ecom/costcopussycat",
                  "www%2ecostcocat%2ecom", "\u0441%2ecostcocat%2ecom/claim", "costcocat\u200b\uff0ecom 50%",
                  "\u3042\u308a\u304c\u3068\u3046\u3002me too 50%"):
            self.assertUntouched(t)

    def test_l1_official_links_with_compatibility_path_or_query_stay_up(self):
        for t in ("costcocat.com/\u2460", "\uff21 costcocat.com/\uff11", "costcocat.com/?x=\uff21",
                  "\u2460 https://costcocat.com/tools?x=\uff21"):
            self.assertUntouched(t)
        self.assertModerated("\uff43\uff4f\uff53\uff54\uff43\uff4f\uff43\uff41\uff54\uff0ecom costcocat.com")

    def test_leading_dot_host_still_moderated(self):
        self.assertModerated(".evil.com")
        self.assertIn("evil.com", bot.extract_urls({"text": ".evil.com"}))

    def test_l2_long_dotted_runs_are_linear(self):
        import time as _t
        for s in ("a\u3002" * 4096, "a." * 4096, "a\u3002" * 8192):
            t0 = _t.perf_counter()
            bot.extract_urls({"text": s})
            self.assertLess(_t.perf_counter() - t0, 0.5, repr(s[:4]))


class Round2LinkFixes(unittest.TestCase):
    """Kepler #2 round 2 review: L1, L2, L3."""

    def assertModerated(self, text):
        acts, _ = run(text)
        self.assertIn("deleteMessage", acts, repr(text))

    def assertUntouched(self, text):
        acts, _ = run(text)
        self.assertNotIn("deleteMessage", acts, repr(text))
        self.assertNotIn("banChatMember", acts, repr(text))

    def test_r2_l1_explicit_links_after_dot_or_hyphen(self):
        for t in ("-https://evil.zzz/claim", "Link-https://192.0.2.1/claim", "foo.https://192.0.2.1/claim",
                  "foo.https://evil.zzz/claim", "-https://evil.com/claim", "foo.https://evil.com/claim"):
            self.assertModerated(t)
        self.assertModerated(".evil.com")

    def test_r2_l2_encoded_dot_inside_official_path_stays_up(self):
        for t in ("costcocat.com/?q=file%2ecom", "https://costcocat.com/download/report%2ecom",
                  "https://costcocat.com/#hello%2epro", "https://t.me/costcopussycat?text=hello%2eme"):
            self.assertUntouched(t)
        self.assertModerated("costcocat.com/?q=evil%2ecom evil%2ecom")
        self.assertModerated("evil%2ecom")

    def test_r2_l3_official_link_with_nested_official_url(self):
        for t in ("https://costcocat.com/?next=https://costcocat.com/\u2460", "costcocat.com/r?u=https://costcocat.com&x=\u2460"):
            self.assertUntouched(t)
        self.assertModerated("costcocat.com/r?u=https://evil.com&x=\u2460")
        self.assertModerated("\uff43\uff4f\uff53\uff54\uff43\uff4f\uff43\uff41\uff54\u3002\uff43\uff4f\uff4d costcocat.com")


class StablecoinReviewLinkFix(unittest.TestCase):
    """Kepler #2 Stablecoin Supply Watch review: L1."""

    def test_l1_fullwidth_official_beside_nested_official_moderated(self):
        fw = "".join(chr(ord(c) + 0xFEE0) for c in "costcocat")
        www = "".join(chr(ord(c) + 0xFEE0) for c in "www")
        dot = "\uff0e"
        ideo = "\u3002"
        com = "".join(chr(ord(c) + 0xFEE0) for c in "com")
        for t in ("costcocat.com/?next=https://costcocat.com/\u2460 " + fw + ideo + com,
                  "costcocat.com/?next=https://costcocat.com/\u2460 " + www + dot + fw + ideo + com,
                  "costcocat.com/r?u=https://costcocat.com&x=\u2460 " + fw + dot + com):
            acts, _ = run(t)
            self.assertIn("deleteMessage", acts, repr(t))
        for t in ("https://costcocat.com/?next=https://costcocat.com/\u2460", "costcocat.com/r?u=https://costcocat.com&x=\u2460"):
            acts, _ = run(t)
            self.assertNotIn("deleteMessage", acts, repr(t))


if __name__ == "__main__":
    unittest.main(verbosity=2)
