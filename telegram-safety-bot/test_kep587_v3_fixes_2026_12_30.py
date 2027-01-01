#!/usr/bin/env python3
"""KEP-587 v3: Kepler #2 fix check notes (2 Mediums, Lows). Offline, dry-run, temp state."""
import test_kep587_fixes_2026_12_30 as H  # noqa: F401  (sets up offline env)
import unittest
from unittest import mock

send_msg, texts, deleted, ForcePublic = H.send_msg, H.texts, H.deleted, H.ForcePublic
SEED = H.SEED
import lost_deposit_tg as LD  # noqa: E402
import approval_help_tg as AH  # noqa: E402
import remote_access_tg as RA  # noqa: E402
import sim_swap_tg as SS  # noqa: E402
import clipboard_swap_tg as CS  # noqa: E402
import fake_app_tg as FA  # noqa: E402
import romance_scam_tg as RS  # noqa: E402
import bip39_ratio  # noqa: E402

DC, AB, PL, BA, SL = H.DC, H.AB, H.PL, H.BA, H.SL
SM, MH = H.SM, H.MH
for _m in (LD, AH, RA, SS, CS, FA, RS):
    if hasattr(_m, "SYNC"):
        _m.SYNC = True

LONG_Q = "Hello I sent some money yesterday and it has not arrived in my account yet, what should I do?"
EIGHT = [(LD, "lostdeposit"), (AH, "approvalhelp"), (RA, "remoteaccess"), (DC, "depositcheck"),
         (AB, "averagebuy"), (PL, "profitloss"), (BA, "buyamount"), (SL, "slippagecalc")]
FOUR = [(SS, "simswap"), (CS, "clipboard"), (FA, "fakeapp"), (RS, "romancescam")]


def reset_group(mod):
    mod.COOL.clear()
    mod._GROUP_HITS.clear()


class M1LongQuestion(unittest.TestCase):
    def test_normal_long_question_not_secret(self):
        for mod, _c in EIGHT + FOUR:
            self.assertFalse(mod._pasted_secret(LONG_Q), mod.__name__)
            self.assertFalse(mod._pasted_secret("is it safe to connect my wallet to a site that promises free tokens "
                                                "if I just sign a message for them today"), mod.__name__)

    def test_real_seeds_still_secret(self):
        for mod, _c in EIGHT + FOUR:
            self.assertTrue(mod._pasted_secret(SEED), mod.__name__)
            self.assertTrue(mod._pasted_secret("here it is " + SEED + " please help"), mod.__name__)
            typo = SEED.replace("abandon abandon abandon about", "abandon abandon abandon aboot")
            self.assertTrue(mod._pasted_secret(typo), mod.__name__)

    def test_no_wordcount_fallback_left(self):
        for mod, _c in EIGHT + FOUR:
            src = open(mod.__file__, encoding="utf-8").read()
            self.assertNotIn("GB.is_secret(", src, mod.__name__)
            self.assertNotIn("len(s.split()) >= 12", src, mod.__name__)

    def test_wordlist_loads_without_pscan_import(self):
        with mock.patch.dict("sys.modules", {"pscan": None, "pscan.bip39_english": None}):
            old, tried = bip39_ratio._WORDS, bip39_ratio._TRIED
            bip39_ratio._WORDS, bip39_ratio._TRIED = None, False
            try:
                self.assertEqual(len(bip39_ratio.bip39_words()), 2048)
                self.assertTrue(bip39_ratio.bip39_ratio_secret(SEED))
                self.assertFalse(bip39_ratio.bip39_ratio_secret(LONG_Q))
            finally:
                bip39_ratio._WORDS, bip39_ratio._TRIED = old, tried

    def test_long_question_answered_in_dm(self):
        for mod, cmd in EIGHT + FOUR:
            if hasattr(mod, "COOL"):
                mod.COOL.clear()
            with ForcePublic(mod):
                acts, sent, logs, _ = send_msg("/" + cmd + " " + LONG_Q, private=True, privileged=False)
            self.assertTrue(sent, (cmd, sent))
            self.assertNotIn("STOP", texts(sent), (cmd, sent))

    def test_seed_deleted_in_dm(self):
        for mod, cmd in EIGHT + FOUR:
            if hasattr(mod, "COOL"):
                mod.COOL.clear()
            with ForcePublic(mod):
                acts, sent, logs, _ = send_msg("/" + cmd + " " + SEED, private=True, privileged=False)
            self.assertTrue(deleted(acts, logs), (cmd, acts, logs))
            self.assertIn("STOP", texts(sent), (cmd, sent))
            self.assertNotIn("abandon abandon", texts(sent), cmd)


class M2GroupRedirectCooldown(unittest.TestCase):
    def _run(self, mod, cmd, n, same_user):
        reset_group(mod)
        replies, deletes = 0, 0
        with ForcePublic(mod):
            for i in range(n):
                uid = 7700 if same_user else 7800 + i
                acts, sent, logs, _ = send_msg("/" + cmd, private=False, privileged=False, user_id=uid)
                replies += sum(1 for _, t in sent if "ONLY in a private chat" in t)
                deletes += 1 if deleted(acts, logs) else 0
        return replies, deletes

    def test_same_user_repeat_limited(self):
        for mod, cmd in ((SM, "scammsg"), (MH, "myholdings")):
            replies, deletes = self._run(mod, cmd, 5, True)
            self.assertEqual(replies, 1, cmd)
            self.assertEqual(deletes, 5, cmd)

    def test_many_users_group_limited(self):
        for mod, cmd in ((SM, "scammsg"), (MH, "myholdings")):
            replies, deletes = self._run(mod, cmd, 6, False)
            self.assertEqual(replies, mod.GROUP_REDIRECT_LIMIT, cmd)
            self.assertEqual(deletes, 6, cmd)

    def test_first_use_still_gets_button(self):
        for mod, cmd in ((SM, "scammsg"), (MH, "myholdings")):
            replies, _d = self._run(mod, cmd, 1, True)
            self.assertEqual(replies, 1, cmd)


# ---------------------------------------------------------------- Lows
import json  # noqa: E402
import os  # noqa: E402
from decimal import Decimal  # noqa: E402
import dm_secret_guard  # noqa: E402
import chain_tvl_tg as CT  # noqa: E402
import stable_chains_tg as SC  # noqa: E402


class Lows(unittest.TestCase):
    def setUp(self):
        SM.COOL.clear()
        SM._GROUP_HITS.clear()
        MH.COOL.clear()
        MH._GROUP_HITS.clear()

    def test_l1_delete_returns_bool(self):
        import guided_base as GB
        import inspect
        self.assertIn("return True", inspect.getsource(GB.delete))

    def test_l1_myholdings_delete_failed_tells_member(self):
        import guided_base as GB
        with ForcePublic(MH), mock.patch.object(GB, "delete", return_value=False):
            _a, sent, logs, _m = send_msg("/myholdings add btc 1", private=False, privileged=False)
        self.assertIn("please delete it yourself", texts(sent), sent)
        self.assertTrue(any(a == "my_holdings_group_delete_failed" for a, _ in logs), logs)

    def test_l1_scammsg_delete_failed_retries_and_alerts_admins_no_ban(self):
        import guided_base as GB
        calls = []
        alerted = []
        with ForcePublic(SM), mock.patch.object(GB, "delete", side_effect=lambda *a, **k: calls.append(1) or False), \
                mock.patch.object(SM, "_alert_admins_delete_failed", side_effect=lambda *a: alerted.append(1)):
            acts, sent, logs, _m = send_msg("/scammsg " + H.LONG_SCAM, private=False, privileged=False)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(alerted), 1)
        self.assertFalse(any(a == "banChatMember" for a, _ in acts), acts)

    def test_l2_forwarded_group_scammsg_not_banned(self):
        with ForcePublic(SM):
            H._uid[0] += 1
            uid = H._uid[0]
            acts, sent = [], []
            m = {"message_id": uid, "from": {"id": uid, "first_name": "t"},
                 "chat": {"id": H.bot.CHAT_ID, "type": "supergroup"},
                 "text": "/scammsg " + H.LONG_SCAM, "date": int(H.time.time()),
                 "forward_origin": {"type": "user", "sender_user": {"id": 5, "first_name": "x"}, "date": 1},
                 "entities": [{"type": "bot_command", "offset": 0, "length": 8}]}
            with mock.patch.object(H.bot, "is_privileged", return_value=False), \
                    mock.patch.object(H.bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
                    mock.patch.object(H.bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why)) or {"ok": True}), \
                    mock.patch.object(H.bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api")) or {"ok": True, "result": {}}):
                H.bot.process({}, {"update_id": uid, "message": m})
        self.assertFalse(any(a == "banChatMember" for a, _ in acts), (acts, sent))

    def test_l2_hidden_link_forward_still_moderated_path(self):
        import guided_tools as GT
        m = {"text": "/scammsg hello", "forward_origin": {"type": "user"},
             "entities": [{"type": "bot_command", "offset": 0, "length": 8},
                          {"type": "text_link", "offset": 9, "length": 2, "url": "https://x.example"}]}
        self.assertFalse(GT.moderation_exempt(H.bot, m))

    def test_l3_negation(self):
        for t in ("Don't hesitate send your seed phrase", "do not wait send your seed phrase",
                  "Why don't you send your seed phrase", "Please send your seed phrase so we can restore the wallet",
                  "never share your seed phrase, but please send your seed phrase to us"):
            self.assertIn("Asks for a seed phrase", SM.answer(t), t)
        for t in ("I am not asking for your seed phrase, just saying hi", "Never share your seed phrase with anyone",
                  "We will never ask for your seed phrase", "Don't send your seed phrase to anyone"):
            self.assertNotIn("Asks for a seed phrase", SM.answer(t), t)

    def test_l4_plain_decimals(self):
        self.assertIn("Average buy price: $4.3333333\n", AB.answer("2 3 4 5"))
        for mod in (AB, PL, BA, SL):
            self.assertNotIn("e", mod._plain(Decimal(4) / Decimal(3)), mod.__name__)
            self.assertIn("e", mod._plain(Decimal("1e-15")), mod.__name__)

    def test_l5_long_amount_saved_exactly(self):
        # KEP-553: set this test's own holdings store path, so another test module that reassigns
        # my_holdings_tg.STORE_PATH at import time cannot point these tests at its temp file.
        MH.STORE_PATH = os.path.join(H._BW, "my_holdings.json")
        amt = "123456789012345.123456789012345678"
        MH.apply_command(8181, "add btc " + amt)
        data = json.load(open(MH.STORE_PATH))
        saved = [r["amount"] for r in data["8181"]]
        self.assertEqual(saved, [amt])

    def test_l6_size_uses_saved_format(self):
        data = {str(i): [{"id": "bitcoin", "amount": "1.5", "symbol": "BTC", "name": "bitcoin"}] * 15 for i in range(20)}
        self.assertEqual(MH._serialize(data), json.dumps(data, indent=2, sort_keys=True) + "\n")
        self.assertGreater(len(MH._serialize(data)), len(json.dumps(data)))

    def test_l6_shrink_allowed_when_over_limit(self):
        big = {str(i): [{"id": "bitcoin", "amount": "1", "symbol": "BTC", "name": "bitcoin"}] for i in range(5)}
        MH._save_store(big)
        size = os.path.getsize(MH.STORE_PATH)
        with mock.patch.object(MH, "MAX_STORE_BYTES", size - 1):
            MH._update_user(0, lambda rows: ([], "cleared"))
            with self.assertRaises(MH.StoreFull):
                MH._update_user(99, lambda rows: ([{"id": "ethereum", "amount": "2", "symbol": "ETH", "name": "e"}] * 3, "x"))
        self.assertNotIn("0", json.load(open(MH.STORE_PATH)))

    def test_l7_corrupt_copies_bounded(self):
        import glob
        for f in glob.glob(MH.STORE_PATH + ".corrupt-*"):
            os.remove(f)
        with open(MH.STORE_PATH, "w") as f:
            f.write("{not json")
        for _ in range(4):
            with self.assertRaises(MH.StoreError):
                MH._user_rows(1)
        copies = glob.glob(MH.STORE_PATH + ".corrupt-*")
        self.assertEqual(len(copies), 1, copies)
        for i in range(5):
            with open(MH.STORE_PATH, "w") as f:
                f.write("{not json %d" % i)
            with self.assertRaises(MH.StoreError):
                MH._user_rows(1)
        self.assertLessEqual(len(glob.glob(MH.STORE_PATH + ".corrupt-*")), MH.MAX_CORRUPT_COPIES)
        os.remove(MH.STORE_PATH)

    def test_l8_price_cache_and_global_limit(self):
        import importlib
        fresh = importlib.import_module("my_holdings_tg")
        ns = dict(vars(fresh))
        # the shared harness replaces MH.fetch_prices with a stub; pull the real one out of a fresh module copy
        import importlib.util
        spec = importlib.util.spec_from_file_location("my_holdings_real_for_test", fresh.__file__)
        real = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(real)
        fn = real.fetch_prices
        ns = vars(real)
        real.clear_caches()
        calls = []

        def fake(url):
            calls.append(url)
            if "search" in url:
                return {"coins": [{"id": "zzunknowncoin", "symbol": "zzunknowncoin", "name": "zzunknowncoin", "market_cap_rank": 30}]}
            return {"bitcoin": {"usd": 48000}}
        with mock.patch.dict(ns, {"_get_json": fake}), mock.patch.object(real, "_get_json", side_effect=fake):
            self.assertEqual(fn(["bitcoin"]), {"bitcoin": Decimal("48000")})
            fn(["bitcoin"])
            self.assertEqual(len(calls), 1, calls)
            ns["resolve_coin"]("zzunknowncoin")
            ns["resolve_coin"]("zzunknowncoin")
            self.assertEqual(len(calls), 2, calls)
            real.clear_caches()
            calls.clear()
            for i in range(real.GLOBAL_REQUESTS_PER_MINUTE + 5):
                fn(["coin-%d" % i])
            self.assertEqual(len(calls), real.GLOBAL_REQUESTS_PER_MINUTE, len(calls))
        real.clear_caches()

    def test_l9_fallback_without_detectors(self):
        with mock.patch.dict("sys.modules", {"pscan": None, "pscan.inputs": None, "samedev": None,
                                             "samedev.secret_guard": None}):
            self.assertFalse(dm_secret_guard._strict_secret(
                "You will need to verify your account before you can receive your gift"))
            self.assertTrue(dm_secret_guard._strict_secret(SEED))

    def test_unnamed_chains(self):
        r = CT.parse_chains([{"tvl": 5, "name": "Ethereum"}, {"tvl": 3}, {"tvl": 2},
                             {"tvl": 1, "name": "Unnamed chain"}, {"tvl": 4, "name": "Solana"}])
        names = [n for n, _ in r["rows"]]
        self.assertEqual(len(names), len(set(names)), names)
        d = [{"name": "Ethereum", "totalCirculatingUSD": {"peggedUSD": 5}}, {"totalCirculatingUSD": {"peggedUSD": 3}},
             {"totalCirculatingUSD": {"peggedUSD": 2}}, {"name": "Unnamed chain", "totalCirculatingUSD": {"peggedUSD": 1}},
             {"name": "Solana", "totalCirculatingUSD": {"peggedUSD": 4}}]
        names = [n for n, _ in SC.parse_chains(d)["rows"]]
        self.assertEqual(len(names), len(set(names)), names)

    def test_guard_failed_delete_message(self):
        src = open(os.path.join(H.HERE, "group_scam_guard_tg.py")).read()
        self.assertIn("could not delete it. Please delete it yourself now", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
