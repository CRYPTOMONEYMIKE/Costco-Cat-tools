#!/usr/bin/env python3
"""KEP-587: Kepler #2 review fixes for batch 1 (/scammsg, /beforesend, /coinvalue, /pricechange),
/myholdings, and the fix-check on batches 2-3 + 9 market tools. Offline, dry-run, temp state."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
os.environ["MY_HOLDINGS_PATH"] = os.path.join(_BW, "my_holdings.json")
import sys
import threading
import time
import unittest
from decimal import Decimal
from unittest import mock

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
import requests  # noqa: E402
requests.sessions.Session.request = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("network blocked"))
import urllib.request  # noqa: E402
urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("network blocked"))
import bot  # noqa: E402
import atexit  # noqa: E402
import shutil  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="kep587_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

import scam_message_tg as SM  # noqa: E402
import before_send_tg as BS  # noqa: E402
import coin_value_tg as CV  # noqa: E402
import price_change_tg as PC  # noqa: E402
import my_holdings_tg as MH  # noqa: E402
import deposit_check_tg as DC  # noqa: E402
import average_buy_tg as AB  # noqa: E402
import profit_loss_tg as PL  # noqa: E402
import buy_amount_tg as BA  # noqa: E402
import slippage_check_tg as SL  # noqa: E402
import chain_tvl_tg as CT  # noqa: E402
import stable_chains_tg as SC  # noqa: E402

for _m in (SM, BS, CV, PC, MH, DC, AB, PL, BA, SL):
    _m.SYNC = True
MH.STORE_PATH = os.environ["MY_HOLDINGS_PATH"]
MH.fetch_prices = lambda ids: {i: Decimal("48000") for i in ids if i == "bitcoin"} | {i: Decimal("1500") for i in ids if i == "ethereum"}

SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
LONG_SCAM = ("Hello this is wallet support team, your account will be suspended within 24 hours unless you "
             "validate your wallet at https://walletfix.xyz")
_uid = [993000]


def send_msg(text, private=False, privileged=False, user_id=None):
    _uid[0] += 1
    uid = user_id or _uid[0]
    acts, sent, logs, markups = [], [], [], []
    m = {"message_id": _uid[0], "from": {"id": uid, "first_name": "t"},
         "chat": {"id": uid if private else bot.CHAT_ID, "type": "private" if private else "supergroup"},
         "text": text, "date": int(time.time())}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    real_log = bot.log

    def _log(action, **kw):
        logs.append((action, kw))
        return real_log(action, **kw)

    def _send(t_, why, **k):
        sent.append((why, t_))
        markups.append(k.get("reply_markup"))
        return {"ok": True}
    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=_send), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api")) or {"ok": True, "result": {}}), \
            mock.patch.object(bot, "log", side_effect=_log):
        bot.process({}, {"update_id": _uid[0], "message": m})
    return acts, sent, logs, markups


def deleted(acts, logs):
    return any(a == "deleteMessage" for a, _ in acts) or any(a == "WOULD_deleteMessage" for a, _ in logs)


def texts(sent):
    return "\n".join(t for _, t in sent)


class ForcePublic:
    """Temporarily force a tool's mode (public by default) without touching config.json."""
    def __init__(self, *mods, mode="public"):
        self.mods, self.mode, self.patches = mods, mode, []

    def __enter__(self):
        for m in self.mods:
            p = mock.patch.object(m, "mode", return_value=self.mode)
            p.start()
            self.patches.append(p)
        return self

    def __exit__(self, *a):
        for p in self.patches:
            p.stop()


# ---------------------------------------------------------------- batch 1: /scammsg
class ScamMsg(unittest.TestCase):
    def setUp(self):
        SM.COOL.clear()
        SM._GROUP_HITS.clear()  # v3 M2 group redirect limit

    def test_high1_long_scam_message_is_checked_not_stopped(self):
        self.assertGreaterEqual(len(LONG_SCAM.split()), 20)
        self.assertFalse(SM._pasted_secret(LONG_SCAM))
        t = SM.answer(LONG_SCAM)
        self.assertIn("Warning signs found", t)
        for private in (True,):
            acts, sent, logs, _ = send_msg("/scammsg " + LONG_SCAM, private=private, privileged=True)
            self.assertIn("Warning signs found", texts(sent))
            self.assertNotIn("STOP", texts(sent))
            self.assertFalse(deleted(acts, logs))

    def test_high1_long_plain_message_not_secret(self):
        s = "hey there how are you doing today my friend I saw your post and wanted to say hello to you"
        self.assertGreaterEqual(len(s.split()), 12)
        self.assertFalse(SM._pasted_secret(s))

    def test_high1_real_seeds_and_keys_still_refused(self):
        self.assertTrue(SM._pasted_secret(SEED))
        self.assertTrue(SM._pasted_secret("my seed is " + SEED + " ok thanks"))
        self.assertTrue(SM._pasted_secret("abandon ability able about above absent absorb abstract absurd abuse access accident"))
        acts, sent, logs, _ = send_msg("/scammsg " + SEED, private=True, privileged=True)
        self.assertIn("STOP", texts(sent))
        self.assertTrue(deleted(acts, logs))
        self.assertNotIn("abandon", texts(sent))

    def test_high1_no_gb_is_secret_or_wordcount_fallback(self):
        for mod in (SM, BS, CV, PC):
            src = open(mod.__file__, encoding="utf-8").read()
            self.assertNotIn("GB.is_secret(", src, mod.__name__)
            self.assertNotIn("len(s.split()) >= 12", src, mod.__name__)
        long_text = "please send the amount and the price for each of the buys that you made today and yesterday too"
        for mod in (BS, CV, PC):
            self.assertFalse(mod._pasted_secret(long_text), mod.__name__)
            self.assertTrue(mod._pasted_secret(SEED), mod.__name__)

    def test_high2_group_gets_private_button_only_public_non_admin(self):
        with ForcePublic(SM):
            for text in ("/scammsg Validate your wallet to claim your airdrop", "/scammsg " + LONG_SCAM,
                         "/scammsg hello friend"):
                acts, sent, logs, markups = send_msg(text, private=False, privileged=False)
                self.assertFalse(any(a == "banChatMember" for a, _ in acts), (text, acts))
                self.assertNotIn("Warning signs found", texts(sent), text)
                self.assertIn("ONLY in a private chat", texts(sent), (text, sent))
                urls = [b.get("url", "") for mk in markups if mk for row in mk.get("inline_keyboard", []) for b in row]
                self.assertTrue(any("start=scammsg" in u for u in urls), (text, markups))
                self.assertTrue(deleted(acts, logs), (text, acts, logs))

    def test_high2_group_admin_also_redirected(self):
        acts, sent, logs, markups = send_msg("/scammsg " + LONG_SCAM, private=False, privileged=True)
        self.assertIn("ONLY in a private chat", texts(sent))
        self.assertNotIn("Warning signs found", texts(sent))

    def test_high2_dm_still_checks(self):
        acts, sent, logs, _ = send_msg("/scammsg " + LONG_SCAM, private=True, privileged=True)
        self.assertIn("Warning signs found", texts(sent))

    def test_high2_usage_plain_words(self):
        self.assertIn("Use this ONLY in a private chat with the bot. Pasting scam wording in the group can get you removed.",
                      SM.USAGE)

    def test_low_links_tme_and_more_tlds(self):
        t = SM.answer("dm me on t.me/fakesupport or visit wallet-connect.site")
        self.assertIn("Contains a link", t)
        for s in ("go to claim-bonus.online now", "check rewards.gg today", "open wallet.pro/verify", "see bit.ly/abc"):
            self.assertIn("Contains a link", SM.answer(s), s)
        self.assertNotIn("Contains a link", SM.answer("Thanks for the update, see you tomorrow"))

    def test_low_negated_seed_request(self):
        self.assertNotIn("Asks for a seed phrase", SM.answer("I am not asking for your seed phrase, just saying hi"))
        self.assertIn("Asks for a seed phrase", SM.answer("Please send your seed phrase so we can restore the wallet"))
        self.assertIn("Asks for a seed phrase", SM.answer("Do not worry, send your seed phrase to verify"))


# ---------------------------------------------------------------- batch 1: /beforesend
class BeforeSend(unittest.TestCase):
    def test_low_first_known_word(self):
        self.assertIn("Before sending crypto", BS.answer("before i send"))
        self.assertIn("connecting a wallet", BS.answer("about to connect wallet"))
        self.assertIn("Please use one of these", BS.answer("hello there"))


# ---------------------------------------------------------------- batch 1: /coinvalue, /pricechange
class CoinValue(unittest.TestCase):
    def test_medium_decimal_commas(self):
        t = CV.answer("1,500,000 0,00042")
        self.assertIn("Value: $630.00", t)
        self.assertIn("Token amount: 0.00042", CV.answer("0,00042 1500"))
        self.assertIn("Value: $630.00", CV.answer("1,500,000 0.00042"))
        self.assertIn("couldn't read", CV.answer("1,2,3 4"))
        self.assertIn("0,5", CV.answer("1,,2 3"))

    def test_medium_tiny_prices_significant_digits(self):
        t = CV.answer("1500000 0.0000000012")
        self.assertIn("Price of one token: $0.0000000012", t)
        self.assertIn("Value: $0.0018", t)
        self.assertNotIn("$0.00\n", t)
        t = CV.answer("1 0.000000000000001")
        self.assertNotIn("$0\n", t)
        self.assertIn("$0.000000000000001", t)

    def test_low_swapped_hint(self):
        self.assertIn("look swapped", CV.answer("0.00042 1500000"))
        self.assertIn("Amount first, then price per token.", CV.answer("1500000 0.00042"))


class PriceChange(unittest.TestCase):
    def test_medium_decimal_commas(self):
        t = PC.answer("0,002 0,0015")
        self.assertIn("-25.0% (down)", t)
        self.assertNotIn("+650", t)
        self.assertIn("couldn't read", PC.answer("1,2,3 4"))

    def test_low_tiny_move(self):
        t = PC.answer("1 1.00001")
        self.assertIn("+0.001% (up)", t)
        self.assertNotIn("+0.0%", t)
        self.assertIn("$1.00001", t)

    def test_low_later_zero(self):
        t = PC.answer("1 0")
        self.assertIn("-100.0% (down)", t)
        self.assertIn("At $0 it cannot recover by percent.", t)

    def test_low_tiny_price_not_zero(self):
        t = PC.answer("1 0.0000000000005")
        self.assertIn("Later price: $0.0000000000005", t)

    def test_low_huge_recovery_readable(self):
        t = PC.answer("100 0.0000001")
        self.assertIn("99,999,999,900%", t)
        self.assertIn("1,000,000,000x", t)

    def test_normal_drop_unchanged(self):
        self.assertIn("rise about 100.0%", PC.answer("2 1"))


# ---------------------------------------------------------------- /myholdings
class MyHoldings(unittest.TestCase):
    def setUp(self):
        MH.COOL.clear()
        MH._GROUP_HITS.clear()  # v3 M2 group redirect limit
        for f in os.listdir(_BW):
            if f.startswith("my_holdings"):
                os.remove(os.path.join(_BW, f))

    def test_high_group_private_only(self):
        MH.apply_command(4242, "add btc 0.5")
        for rest in ("", " add btc 1", " remove btc", " clear"):
            MH.COOL.clear(); MH._GROUP_HITS.clear()  # v3 M2: each redirect is checked on its own (repeat replies are now limited)
            acts, sent, logs, markups = send_msg("/myholdings" + rest, private=False, privileged=True, user_id=4242)
            body = texts(sent)
            self.assertNotIn("0.5", body, rest)
            self.assertNotIn("Total live value", body, rest)
            self.assertNotIn("Saved", body, rest)
            self.assertIn("ONLY in a private chat", body, (rest, sent))
            urls = [b.get("url", "") for mk in markups if mk for row in mk.get("inline_keyboard", []) for b in row]
            self.assertTrue(any("start=myholdings" in u for u in urls), (rest, markups))
            self.assertTrue(deleted(acts, logs), (rest, acts, logs))
        self.assertIn("0.5", MH.apply_command(4242, ""))   # nothing changed from the group

    def test_high_group_public_non_admin(self):
        MH.apply_command(4343, "add btc 0.75")
        with ForcePublic(MH):
            acts, sent, logs, markups = send_msg("/myholdings", private=False, privileged=False, user_id=4343)
        self.assertNotIn("0.75", texts(sent))
        self.assertIn("ONLY in a private chat", texts(sent))

    def test_dm_still_shows(self):
        MH.apply_command(4444, "add btc 0.5")
        acts, sent, logs, _ = send_msg("/myholdings", private=True, privileged=True, user_id=4444)
        self.assertIn("Total live value", texts(sent))

    def test_m1_corrupt_store_blocks_writes(self):
        # KEP-553: set this test's own holdings store path, so another test module that reassigns
        # my_holdings_tg.STORE_PATH at import time cannot point these tests at its temp file.
        MH.STORE_PATH = os.path.join(_BW, "my_holdings.json")
        MH.apply_command(1, "add btc 1")
        MH.apply_command(2, "add eth 2")
        with open(MH.STORE_PATH, "a") as f:
            f.write("junk")
        before = open(MH.STORE_PATH).read()
        with self.assertRaises(MH.StoreError):
            MH.apply_command(3, "add btc 3")
        self.assertEqual(open(MH.STORE_PATH).read(), before)
        self.assertTrue(any(f.startswith("my_holdings.json.corrupt-") for f in os.listdir(_BW)))
        acts, sent, logs, _ = send_msg("/myholdings add btc 1", private=True, privileged=True, user_id=3)
        self.assertIn("nothing was changed", texts(sent))

    def test_m1_missing_file_is_empty(self):
        # KEP-553: set this test's own holdings store path, so another test module that reassigns
        # my_holdings_tg.STORE_PATH at import time cannot point these tests at its temp file.
        MH.STORE_PATH = os.path.join(_BW, "my_holdings.json")
        self.assertEqual(MH._load_store(), {})

    def test_m1_saved_file_mode_0600(self):
        # KEP-553: set this test's own holdings store path, so another test module that reassigns
        # my_holdings_tg.STORE_PATH at import time cannot point these tests at its temp file.
        MH.STORE_PATH = os.path.join(_BW, "my_holdings.json")
        MH.apply_command(1, "add btc 1")
        self.assertEqual(os.stat(MH.STORE_PATH).st_mode & 0o777, 0o600)

    def test_m2_amount_limits(self):
        self.assertIsNone(MH._parse_amount("0." + "0" * 3000 + "1"))
        self.assertIsNone(MH._parse_amount("1." + "1" * 19))
        self.assertIsNotNone(MH._parse_amount("1." + "1" * 18))
        self.assertIn("amount", MH.apply_command(5, "add btc 0." + "0" * 3000 + "1").lower())

    def test_m2_user_cap(self):
        # KEP-553: set this test's own holdings store path, so another test module that reassigns
        # my_holdings_tg.STORE_PATH at import time cannot point these tests at its temp file.
        MH.STORE_PATH = os.path.join(_BW, "my_holdings.json")
        with mock.patch.object(MH, "MAX_USERS", 1):
            MH.apply_command(10, "add btc 1")
            with self.assertRaises(MH.StoreFull):
                MH.apply_command(11, "add btc 1")
            MH.apply_command(10, "add eth 1")   # existing user still fine

    def test_l1_comma_help_matches_rules(self):
        self.assertEqual(MH._parse_amount("1,5"), Decimal("1.5"))
        self.assertEqual(MH._parse_amount("1,500"), Decimal("1500"))
        self.assertIn("decimal comma", MH.COMMA_HELP)
        self.assertIn("exactly 3 digits is read as thousands", MH.COMMA_HELP)

    def test_l2_concurrent_adds_same_user(self):
        orig = MH.resolve_coin

        def slow(name):
            time.sleep(0.2)
            return orig(name)
        with mock.patch.object(MH, "resolve_coin", side_effect=slow):
            ts = [threading.Thread(target=MH.apply_command, args=(77, "add btc 1")),
                  threading.Thread(target=MH.apply_command, args=(77, "add eth 2"))]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
        ids = sorted(r["id"] for r in MH._user_rows(77))
        self.assertEqual(ids, ["bitcoin", "ethereum"])

    def test_l3_remove_matches_saved_without_network(self):
        MH._set_user_rows(88, [{"id": "pepe", "symbol": "PEPE", "name": "Pepe", "amount": "5"}])
        with mock.patch.object(MH, "resolve_coin", side_effect=AssertionError("network should not be needed")):
            self.assertIn("Removed", MH.apply_command(88, "remove pepe"))
        self.assertEqual(MH._user_rows(88), [])

    def test_l4_ccat_note(self):
        self.assertIn("isn't on CoinGecko yet", MH.apply_command(9, "add ccat 10"))

    def test_l5_leading_trailing_dot_and_help(self):
        self.assertEqual(MH._parse_amount(".5"), Decimal("0.5"))
        self.assertEqual(MH._parse_amount("5."), Decimal("5"))
        self.assertIn("saved until you send /myholdings clear", MH.USAGE)
        self.assertIn("ONLY in a private chat", MH.USAGE)


# ---------------------------------------------------------------- fix-check: /depositcheck
class DepositCheck(unittest.TestCase):
    def test_m1_eip55(self):
        for a in ("0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed", "0xfB6916095ca1df60bB79Ce92cE3Ea74c37c5d359",
                  "0xdbF03B407c01E7cD3CBea99509d93f8DDDC8C6FB", "0xD1220A0cf47c7B9Be7A2E6BA89F429762e7b9aDb"):
            self.assertIn("EVM", DC.answer(a), a)
        self.assertNotIn("EVM", DC.answer("0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAeD"))
        self.assertIn("EVM", DC.answer("0x" + "ab" * 20))
        self.assertIn("EVM", DC.answer("0x" + "AB" * 20))

    def test_m1_keccak_vectors(self):
        self.assertEqual(DC._keccak256(b"").hex(),
                         "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470")
        self.assertEqual(DC._keccak256(b"abc").hex(),
                         "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45")

    def test_m2_solana_starts(self):
        for a in ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "11111111111111111111111111111111"):
            self.assertIn("Solana", DC.answer(a), a)
        import hashlib
        b58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

        def enc(raw):
            n = int.from_bytes(raw, "big")
            s = ""
            while n:
                n, r = divmod(n, 58)
                s = b58[r] + s
            return "1" * (len(raw) - len(raw.lstrip(b"\x00"))) + s
        found = set()
        for i in range(400):
            a = enc(hashlib.sha256(b"kep587-%d" % i).digest())
            if 32 <= len(a) <= 44 and a[0] in "T13r":
                r = DC._shape(a)
                if a[0] in "13" and r and "Bitcoin" in r[0]:
                    continue
                if a[0] == "T" and r and "Tron" in r[0]:
                    continue
                if a[0] == "r" and r and "XRP" in r[0]:
                    continue
                found.add(a[0])
                self.assertTrue(r and "Solana" in r[0], (a, r))
        self.assertTrue(found)


# ---------------------------------------------------------------- fix-check lows
class FixCheckLows(unittest.TestCase):
    def test_l1_comma_docs(self):
        for m in (AB, PL, BA, SL):
            self.assertIn("decimal comma", m.COMMA_HELP, m.__name__)
            self.assertIn("1,234 means 1234", m.COMMA_HELP, m.__name__)
            self.assertIn("Number format", m.USAGE, m.__name__)

    def test_l4_large_values_readable(self):
        for m in (AB, PL, BA, SL):
            t = m._plain(Decimal("9.99999999999000000000000001e26"))
            self.assertLessEqual(len(t), 12, (m.__name__, t))
            self.assertEqual(m._plain(Decimal("630")), "630")
            self.assertEqual(m._plain(Decimal("0.00042")), "0.00042")

    def test_l5_l6_chain_names(self):
        d = [{"name": "Ethereum", "tvl": 5e10}, {"name": "Ethereum:", "tvl": 1e9}, {"name": "Solana", "tvl": 8e9},
             {"name": "", "tvl": 2e9}]
        r = CT.parse_chains(d)
        names = [n for n, _ in r["rows"]]
        self.assertIn("Ethereum (2)", names)
        self.assertIn("Unnamed chain", names)
        self.assertEqual(r["skipped"], 0)

    def test_l5_l6_l7_stable_chains(self):
        d = [{"name": "Ethereum", "totalCirculatingUSD": {"peggedUSD": 5e10}},
             {"name": "Ethereum:", "totalCirculatingUSD": {"peggedUSD": 1e9}},
             {"name": "Solana", "totalCirculatingUSD": {"peggedUSD": 8e9}},
             {"name": None, "totalCirculatingUSD": {"peggedUSD": 2e9}},
             {"name": "Tron", "totalCirculatingUSD": "bad"},
             {"name": "BSC"}]
        r = SC.parse_chains(d)
        names = [n for n, _ in r["rows"]]
        self.assertIn("Ethereum (2)", names)
        self.assertIn("Unnamed chain", names)
        self.assertEqual(r["skipped"], 1)


TOOLS_L3 = [(DC, "depositcheck", "deposit_check"), (AB, "averagebuy", "average_buy"),
            (PL, "profitloss", "profit_loss"), (BA, "buyamount", "buy_amount")]


class L3CooldownAndAccess(unittest.TestCase):
    def test_public_cooldown_non_admin(self):
        for mod, cmd, _ in TOOLS_L3:
            mod.COOL.clear()
            with ForcePublic(mod):
                arg = {"depositcheck": " xrp", "averagebuy": " 100 0.002 50 0.001", "profitloss": " 1 2 3",
                       "buyamount": " 100 2 3"}[cmd]
                _a, s1, _l, _m = send_msg("/" + cmd + arg, private=True, privileged=False, user_id=5500)
                _a, s2, _l, _m = send_msg("/" + cmd + arg, private=True, privileged=False, user_id=5500)
            self.assertTrue(s1, cmd)
            self.assertIn("One moment", texts(s2), (cmd, s2))

    def test_pending_reply_after_access_change(self):
        import dm_waiting
        for mod, cmd, _ in TOOLS_L3:
            mod.COOL.clear()
            uid = 5600 + TOOLS_L3.index((mod, cmd, _))
            with ForcePublic(mod):
                send_msg("/" + cmd, private=True, privileged=False, user_id=uid)
                self.assertEqual(dm_waiting.current(uid), mod.KEY, cmd)
            with ForcePublic(mod, mode="admins"):
                _a, s2, _l, _m = send_msg("xrp" if cmd == "depositcheck" else "1 2", private=True,
                                          privileged=False, user_id=uid)
            body = texts(s2)
            # Fix check v3: compare against each tool's actual result title.
            for title in ("Deposit Network Check", "Average Buy Price", "Profit or Loss Check", "Buy Amount Check"):
                self.assertNotIn(title, body, (cmd, s2))
            self.assertIsNone(dm_waiting.current(uid), cmd)


if __name__ == "__main__":
    unittest.main(verbosity=2)
