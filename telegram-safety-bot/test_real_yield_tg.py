#!/usr/bin/env python3
"""Real Yield Check (/realyield) tests. Offline fixtures, dry-run, temp state, no network."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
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
import urllib.request  # noqa: E402
urllib.request.urlopen = _blocked
import bot  # noqa: E402
import atexit  # noqa: E402
import shutil  # noqa: E402
import real_yield_tg as R  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="real_yield_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

R.SYNC = True


def pool(pid, project, symbol, chain="Solana", tvl=10e6, apy=5.0, base=5.0, rew=None, m30=5.0, stable=True,
         outlier=False, meta=None, il="no"):
    return {"pool": pid, "project": project, "symbol": symbol, "chain": chain, "tvlUsd": tvl, "apy": apy,
            "apyBase": base, "apyReward": rew, "apyMean30d": m30, "stablecoin": stable, "outlier": outlier,
            "poolMeta": meta, "ilRisk": il, "exposure": "single"}


P1 = "d783c8df-e2ed-44b4-8317-161ccc1b5f06"
ROWS = [
    pool(P1, "jupiter-lend", "USDC", tvl=414e6, apy=3.67, base=3.67, m30=3.8, meta="Earn"),
    pool("faed8c7d-7c11-50b9-a531-85666f952226", "kamino-lend", "PYUSD", tvl=104e6, apy=7.86, base=3.68, rew=4.18, m30=8.1),
    pool("11111111-1111-5111-8111-111111111111", "tiny-farm", "USDC", tvl=200e3, apy=120.0, base=10.0, rew=110.0, m30=30.0,
         outlier=True),
    pool("22222222-2222-5222-8222-222222222222", "missing-base", "USDT", tvl=5e6, apy=6.0, base=None, rew=None, m30=None),
    pool("33333333-3333-5333-8333-333333333333", "no-apy", "DAI", tvl=None, apy=None, base=None, rew=None, m30=None,
         outlier=None),
    pool("44444444-4444-5444-8444-444444444444", "eth-lend", "USDC", chain="Ethereum", tvl=900e6, apy=4.0, base=4.0),
    pool("55555555-5555-5555-8555-555555555555", "dotted.name", "EVIL.COM", tvl=50e6, apy=9.0, base=9.0),
    pool("66666666-6666-5666-8666-666666666666", "sol-dex", "SOL-BONK", tvl=3e6, apy=20.0, base=20.0, stable=False),
]
CALLS = []
FAIL = set()


def fake_fetch(url):
    CALLS.append(url)
    if "fail" in FAIL:
        raise OSError("down")
    if "empty" in FAIL:
        return {"status": "success", "data": []}
    if "bad" in FAIL:
        return {"status": "error"}
    return {"status": "success", "data": [dict(r) for r in ROWS]}


class Base(unittest.TestCase):
    def setUp(self):
        R.FETCH_FN = fake_fetch
        R.clear_cache()
        R.COOL.clear()
        CALLS.clear()
        FAIL.clear()


class Unit(Base):
    def test_default_lists_large_solana_stablecoin_pools(self):
        t = R.answer("")
        self.assertIn("largest Solana stablecoin pools", t)
        self.assertIn("jupiter-lend", t)
        self.assertNotIn("eth-lend", t)
        self.assertNotIn("SOL-BONK", t)
        for label in ("Total APY: 3.67%", "Base APY (from the pool): 3.67%", "Reward APY (paid in tokens): 0.00%",
                      "TVL: $414.00M", "30-day average APY: 3.80%"):
            self.assertIn(label, t)

    def test_reward_split_and_flags(self):
        t = R.answer("kamino")
        self.assertIn("Total APY: 7.86%", t)
        self.assertIn("Base APY (from the pool): 3.68%", t)
        self.assertIn("Reward APY (paid in tokens): 4.18%", t)
        self.assertIn("half or more of this yield is token rewards", t)
        t = R.answer("tiny-farm")
        self.assertIn("small pool", t)
        self.assertIn("outlier", t)
        self.assertIn("very high advertised yield", t)
        self.assertIn("well above its 30-day average", t)

    def test_missing_fields_are_unknown_never_safe(self):
        t = R.answer("missing-base")
        self.assertIn("Base APY (from the pool): unknown", t)
        self.assertIn("Reward APY (paid in tokens): unknown", t)
        self.assertIn("30-day average APY: unknown", t)
        t = R.answer("no-apy")
        self.assertIn("Total APY: unknown", t)
        self.assertIn("TVL: unknown", t)
        self.assertIn("pool size unknown", t)
        self.assertIn("unusual-yield check unknown", t)
        self.assertNotIn("safe", t.lower().replace("not a sign a pool is safe", ""))

    def test_reward_none_means_zero_only_when_total_equals_base(self):
        self.assertEqual(R.reward_of({"apyReward": None, "apy": 3.0, "apyBase": 3.0}), 0.0)
        self.assertIsNone(R.reward_of({"apyReward": None, "apy": 3.0, "apyBase": None}))
        self.assertIsNone(R.reward_of({"apyReward": None, "apy": 5.0, "apyBase": 3.0}))
        self.assertEqual(R.pct(None), "unknown")
        self.assertEqual(R.money(None), "unknown")
        self.assertIsNone(R._num(float("nan")))
        self.assertIsNone(R._num(True))

    def test_pool_id_lookup(self):
        t = R.answer(P1)
        self.assertIn("jupiter-lend", t)
        self.assertIn("couldn't find that pool id", R.answer("99999999-9999-5999-8999-999999999999"))

    def test_search_prefers_symbol_matches(self):
        t = R.answer("jupiter lend usdc")
        self.assertIn("USDC", t)
        t = R.answer("ethereum")
        self.assertIn("eth-lend", t)
        self.assertNotIn("jupiter-lend", t)

    def test_unknown_search_and_links_not_echoed(self):
        t = R.answer("zzzznotreal")
        self.assertIn("couldn't find", t)
        self.assertIn("does not mean it is safe", t)
        for bad in ("https://evil.com/claim", "evil.com", "t.me/somegroup", "<b>x</b>"):
            t = R.answer(bad)
            self.assertNotIn("evil.com", t)
            self.assertNotIn("somegroup", t)
            self.assertNotIn("<b>", t)

    def test_dotted_pool_names_cannot_become_links(self):
        t = R.answer("dotted")
        self.assertNotIn("evil.com", t.lower())
        self.assertNotIn("dotted.name", t.lower())
        self.assertEqual(bot.extract_urls({"text": t}), [])

    def test_fetch_failures_say_unknown(self):
        for f in ("fail", "empty", "bad"):
            R.clear_cache()
            FAIL.clear()
            FAIL.add(f)
            t = R.answer("")
            self.assertIn("unknown", t, f)
            self.assertIn("couldn't check", t, f)

    def test_cache_one_download_and_failure_cached(self):
        R.answer("")
        R.answer("usdc")
        R.answer("kamino")
        self.assertEqual(len(CALLS), 1)
        R.clear_cache()
        CALLS.clear()
        FAIL.add("fail")
        R.answer("")
        R.answer("")
        R.answer("usdc")
        self.assertEqual(len(CALLS), 1, "failures should be cached briefly")

    def test_slim_drops_unused_fields(self):
        rows = R._slim({"status": "success", "data": [dict(ROWS[0], predictions={"x": 1}, underlyingTokens=["a"])]})
        self.assertNotIn("predictions", rows[0])
        self.assertNotIn("underlyingTokens", rows[0])

    def test_only_defillama_yields_no_helius(self):
        self.assertEqual(R.YIELDS_URL, "https://yields.llama.fi/pools")
        with open(R.__file__, encoding="utf-8") as fh:
            src = fh.read().lower()
        self.assertNotIn("helius", src.replace("no helius", ""))

    def test_mode_default_off_and_live_mode_valid(self):
        # Mike switched real_yield to public on Dec 29 2026 after Kepler #2 approved it.
        self.assertEqual(R.DEFAULTS["mode"], "off")
        self.assertIn(R.mode(), ("admins", "public"))

    def test_no_moderation_exemption_ever(self):
        for m in ("off", "admins", "public"):
            with mock.patch.object(R, "mode", return_value=m):
                for rest in ("", " usdc", " jupiter lend", " " + P1, " connect your wallet to claim"):
                    self.assertFalse(R.mod_input_ok(rest), (m, rest))
        self.assertFalse(R.MOD_EXEMPT)


_uid = [970000]


def send_msg(text, private=False, privileged=False, entities=None):
    _uid[0] += 1
    uid = _uid[0]
    acts, sent = [], []
    m = {"message_id": uid, "from": {"id": uid, "first_name": "t"},
         "chat": {"id": uid if private else bot.CHAT_ID, "type": "private" if private else "supergroup"},
         "text": text, "date": int(time.time())}
    if entities is not None:
        m["entities"] = entities
    elif text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api")) or {"ok": True, "result": {}}):
        bot.process({}, {"update_id": uid, "message": m})
    return acts, sent


SCAM_PHRASES = ["connect your wallet to claim", "dm me for support", "free airdrop claim now",
                "validate your wallet", "join my group"]
LINKS = ["https://claim-free-airdrop.example/connect", "https://t.me/someothergroup", "https://discord.com/invite/abcdef",
         "evil.com", "claim airdrop at evil.com", "usdc evil.com", "https://evil%2ecom/claim", "\u0441costcocat%2ecom/claim",
         "crypto.com", "https://defillama.com/yields?next=https://evil.com"]
DUMMY_SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"


def _moderated(acts):
    return sorted(a[0] for a in acts if a[0] in ("deleteMessage", "banChatMember"))


class Integration(Base):
    def test_admin_group_command_answers(self):
        acts, sent = send_msg("/realyield", privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("largest Solana stablecoin pools" in t for _, t in sent), sent)
        acts, sent = send_msg("/realyield kamino", privileged=True)
        self.assertTrue(any("kamino-lend" in t for _, t in sent), sent)

    def test_admin_dm_command_answers(self):
        acts, sent = send_msg("/realyield usdc", private=True, privileged=True)
        self.assertTrue(any("Real Yield Check" in t for _, t in sent), sent)

    def test_non_admin_gets_no_report_in_admins_mode(self):
        with mock.patch.object(R, "mode", return_value="admins"):
            for text in ("/realyield", "/realyield usdc"):
                acts, sent = send_msg(text)
                self.assertFalse(any("Total APY" in t for _, t in sent), (text, sent))

    def test_off_mode_ignored(self):
        with mock.patch.object(R, "mode", return_value="off"):
            acts, sent = send_msg("/realyield", privileged=True)
            self.assertFalse(any("Total APY" in t for _, t in sent), sent)

    def test_command_never_shields_scam_phrases_or_links(self):
        for mode in ("admins", "public"):
            with mock.patch.object(R, "mode", return_value=mode):
                for inp in SCAM_PHRASES + LINKS + ["usdc"]:
                    inp = inp.encode().decode("unicode_escape") if "\\u" in inp else inp
                    alone, _ = send_msg(inp)
                    acts, sent = send_msg("/realyield " + inp)
                    self.assertEqual(_moderated(acts), _moderated(alone), (mode, inp, acts, alone))
                    if inp in SCAM_PHRASES:
                        self.assertIn("banChatMember", _moderated(alone), inp)
                        self.assertIn("banChatMember", _moderated(acts), (mode, inp, acts))

    def test_hidden_text_link_after_command_moderated(self):
        text = "/realyield claim here"
        acts, _ = send_msg(text, entities=[{"type": "bot_command", "offset": 0, "length": 10},
                                           {"type": "text_link", "offset": 11, "length": 10,
                                            "url": "https://claim-free-airdrop.example/connect"}])
        self.assertIn("deleteMessage", [a[0] for a in acts])

    def test_pasted_secret_deleted_not_echoed(self):
        for priv in (True, False):
            for private in (True, False):
                acts, sent = send_msg("/realyield " + DUMMY_SEED, private=private, privileged=priv)
                # Dry-run deletions are logged as WOULD_deleteMessage (dm_secret_paste or real_yield_secret_paste).
                with open(bot.LOG_PATH, encoding="utf-8") as fh:
                    logged = fh.read()
                self.assertIn('"message_id": %d' % _uid[0], logged, (priv, private))
                self.assertIn("WOULD_deleteMessage", logged[-3000:], (priv, private))
                # KEP-591: in the group, Group Scam Guard deletes a seed/key paste first (admins too) and warns
                # the poster by private DM (gsg_seed_notice_dm); no STOP reply is posted in the group. DMs keep STOP.
                if private:
                    self.assertTrue(any("STOP" in t for _, t in sent), (priv, private, sent))
                else:
                    self.assertTrue(any(a[0] == "deleteMessage" and "gsg_seed" in str(a[1]) for a in acts), (priv, private, acts))
                    self.assertTrue(any(a[0] == "sendMessage" and "gsg_seed_notice" in str(a[1]) for a in acts), (priv, private, acts))
                    self.assertFalse(any("abandon" in repr(a) for a in acts), (priv, private, acts))
                self.assertFalse(any("abandon" in t for _, t in sent), sent)
        acts, sent = send_msg("/realyield 0x" + "a" * 64, privileged=True)
        self.assertFalse(any("a" * 64 in t for _, t in sent), sent)

    def test_fetch_failure_in_group_says_unknown(self):
        FAIL.add("fail")
        acts, sent = send_msg("/realyield", privileged=True)
        self.assertTrue(any("unknown" in t and "couldn't check" in t for _, t in sent), sent)

    def test_menu_button_in_trading_category_hidden_in_group_while_admins(self):
      with mock.patch.object(R, "mode", return_value="admins"):
          import free_tools_menu as F
          flat = [b.get("callback_data") for row in F.menu_buttons()["inline_keyboard"] for b in row]
          self.assertIn("realyield:open", flat)
          group = [b.get("callback_data") for _c, _l, btns in F.grouped({"private": False, "admin": True}) for b in btns]
          self.assertNotIn("realyield:open", group)
          member = [b.get("callback_data") for _c, _l, btns in F.grouped({"private": True, "admin": False}) for b in btns]
          self.assertNotIn("realyield:open", member)
          admin = {c: [b.get("callback_data") for b in btns] for c, _l, btns in F.grouped({"private": True, "admin": True})}
          self.assertIn("realyield:open", admin.get("trade", []))

    def test_button_opens_default_list_for_admin_dm(self):
      with mock.patch.object(R, "mode", return_value="admins"):
          import guided_tools
          self.assertIn("real_yield_tg", guided_tools.TOOL_MODULES)
          self.assertTrue(R.RUN_ON_OPEN)
          acts, sent = send_msg("/start realyield", private=True, privileged=True)
          self.assertTrue(any("largest Solana stablecoin pools" in t for _, t in sent), sent)
          acts, sent = send_msg("/start realyield", private=True, privileged=False)
          self.assertFalse(any("Total APY" in t for _, t in sent), sent)



class ReviewFixes(Base):
    """Kepler #2 Real Yield review, Dec 29 2026: L2, L3, L4, L5."""

    def test_l2_long_reply_drops_whole_pools_and_keeps_footer(self):
        items = []
        for i in range(40):
            items.append(dict(ROWS[0], pool="p%d" % i, project="project-%d-" % i + "x" * 70, symbol="SYM" + "y" * 70,
                              poolMeta="m" * 80, outlier=True, ilRisk="yes"))
        t = R.render_list("Real Yield Check", items, 0)
        self.assertLessEqual(R._u16(t), 4000)
        self.assertIn("left out so this reply fits", t)
        self.assertIn(R.FOOTER, t)
        self.assertTrue(t.endswith(R.NFA))
        self.assertNotIn("\n...\n", t)
        # every pool block that is shown is complete
        shown = [l for l in t.splitlines() if l[:1].isdigit() and ". " in l[:4]]
        self.assertEqual(t.count("30-day average APY"), len(shown))

    def test_l2_short_reply_unchanged(self):
        t = R.answer("")
        self.assertNotIn("left out", t)
        self.assertIn(R.FOOTER, t)

    def test_l3_mentions_and_url_syntax_neutralized(self):
        self.assertNotIn("@", R._clean("WSOL-@DOGE"))
        self.assertNotIn("@", R._clean("@some_scam_user"))
        for bad in ("https://evil%2ecom/claim", "evil%2ecom", "www.evil.com", "http://x", "t.me/scamgroup"):
            self.assertEqual(R._clean(bad), "unknown", bad)
        self.assertEqual(R._clean("jupiter-lend"), "jupiter-lend")
        row = dict(ROWS[0], project="@some_scam_user", poolMeta="https://evil%2ecom/claim")
        lines = "\n".join(R.pool_lines(row, 1))
        self.assertNotIn("@", lines)
        self.assertNotIn("evil", lines)

    def test_l4_redirect_offsite_refused_before_following(self):
        import urllib.error
        h = R._NoOffsiteRedirect()
        for bad in ("https://evil.example/pools", "http://yields.llama.fi/pools", "https://yields.llama.fi.evil.example/x"):
            with self.assertRaises(urllib.error.HTTPError, msg=bad):
                h.redirect_request(urllib.request.Request(R.YIELDS_URL), None, 302, "Found", {}, bad)
        ok = h.redirect_request(urllib.request.Request(R.YIELDS_URL), None, 302, "Found", {},
                                "https://yields.llama.fi/pools2")
        self.assertIsNotNone(ok)

    def test_l4_overall_deadline_and_chunked_read(self):
        import io

        class Slow(io.BytesIO):
            headers = {}

            def geturl(self):
                return R.YIELDS_URL

            def read1(self, n):
                time.sleep(0.02)
                return super().read(n)

        class Opener:
            def open(self, req, timeout=None):
                return Slow(b'{"status":"success","data":[]}' + b" " * 1000)

        with mock.patch.object(R, "FETCH_FN", None), mock.patch.object(R, "_OPENER", Opener()), mock.patch.object(R, "FETCH_DEADLINE", 0.05), \
                mock.patch.object(R, "CHUNK", 10):
            with self.assertRaises(TimeoutError):
                R._fetch(R.YIELDS_URL)

        class Fast(Slow):
            def read1(self, n):
                return io.BytesIO.read(self, n)
        with mock.patch.object(R, "FETCH_FN", None), mock.patch.object(R, "_OPENER", type("O", (), {"open": lambda self, req, timeout=None: Fast(b'{"a": 1}')})()):
            self.assertEqual(R._fetch(R.YIELDS_URL), {"a": 1})

    def test_l5_bad_config_numbers_fall_back_to_defaults(self):
        import json as _json
        path = os.path.join(_TEST_DIR, "cfg_l5.json")
        for bad in ("abc", None, -5, float("nan"), float("inf"), True, 10 ** 9, [1]):
            with open(path, "w", encoding="utf-8") as fh:
                _json.dump({"real_yield": {"mode": "admins", "user_cooldown_seconds": bad, "cache_seconds": bad}}, fh)
            with mock.patch.object(R, "CFG_PATH", path):
                c = R.cfg()
                self.assertEqual(c["user_cooldown_seconds"], R.DEFAULTS["user_cooldown_seconds"], bad)
                self.assertEqual(c["cache_seconds"], R.DEFAULTS["cache_seconds"], bad)
        with open(path, "w", encoding="utf-8") as fh:
            _json.dump({"real_yield": {"mode": "admins", "user_cooldown_seconds": 15, "cache_seconds": 600}}, fh)
        with mock.patch.object(R, "CFG_PATH", path):
            c = R.cfg()
            self.assertEqual(c["user_cooldown_seconds"], 15.0)
            self.assertEqual(c["cache_seconds"], 600.0)

    def test_l5_public_run_with_bad_cooldown_does_not_raise(self):
        import json as _json
        path = os.path.join(_TEST_DIR, "cfg_l5b.json")
        with open(path, "w", encoding="utf-8") as fh:
            _json.dump({"real_yield": {"mode": "public", "user_cooldown_seconds": "abc"}}, fh)
        with mock.patch.object(R, "CFG_PATH", path):
            msg = {"message_id": 1, "from": {"id": 12345}, "chat": {"id": bot.CHAT_ID, "type": "supergroup"}, "text": "/realyield"}
            with mock.patch.object(R, "_work"):
                self.assertTrue(R.run(bot, msg, "", False))

if __name__ == "__main__":
    unittest.main(verbosity=2)
