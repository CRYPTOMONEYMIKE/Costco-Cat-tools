#!/usr/bin/env python3
"""Bitcoin Public Key Exposure (/btcquantum) tests. Offline fixtures, dry-run, temp state, no network."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import sys
import time
import json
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
import urllib.error  # noqa: E402
urllib.request.urlopen = _blocked
import bot  # noqa: E402
import atexit  # noqa: E402
import shutil  # noqa: E402
import btc_quantum_tg as Q  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="btc_quantum_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

Q.SYNC = True
P2PKH = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"
P2SH = "3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy"
WPKH = "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"
TR = "bc1p5d7rjq7g6rdk2yhzks9smlaqtedr4dekq08ge8ztwac72sfr9rusxg3297"
CALLS = []
STATS = {}
TXS = {}
FAIL = set()


def tid(label):
    import hashlib
    return hashlib.sha256(str(label).encode()).hexdigest()


def stats(funded=1, spent=0, tx=1, fin=1000, sout=0, m=0):
    return {"chain_stats": {"funded_txo_count": funded, "spent_txo_count": spent, "tx_count": tx,
                            "funded_txo_sum": fin, "spent_txo_sum": sout},
            "mempool_stats": {"funded_txo_count": m, "spent_txo_count": 0, "tx_count": m}}


def tx(txid, spends=None, confirmed=True):
    vin = [{"prevout": {"scriptpubkey_address": spends, "scriptpubkey_type": "p2pkh"}}] if spends else [{"prevout": {"scriptpubkey_address": "1other", "scriptpubkey_type": "p2pkh"}}]
    return {"txid": tid(txid), "vin": vin, "vout": [], "status": {"confirmed": confirmed}}


def fake_fetch(url):
    CALLS.append(url)
    if "fail" in FAIL:
        raise OSError("down")
    path = url.split("/api/address/", 1)[1]
    if "/txs" in path:
        addr, _, rest = path.partition("/txs")
        pages = TXS.get(addr, {"": []})
        return pages.get(rest, [])
    info = STATS[path]
    if isinstance(info, dict) and "address" not in info:
        info = dict(info, address=path)
    return info


class Base(unittest.TestCase):
    def setUp(self):
        Q.FETCH_FN = fake_fetch
        Q.clear_cache()
        Q.COOL.clear()
        CALLS.clear()
        FAIL.clear()
        STATS.clear()
        TXS.clear()
        for a in (P2PKH, P2SH, WPKH, TR):
            STATS[a] = stats()
            TXS[a] = {"": [tx("a1")]}


class Unit(Base):
    def test_address_types(self):
        self.assertEqual(Q.address_type(P2PKH), "p2pkh")
        self.assertEqual(Q.address_type(P2SH), "p2sh")
        self.assertEqual(Q.address_type(WPKH), "p2wpkh")
        self.assertEqual(Q.address_type(TR), "p2tr")
        self.assertEqual(Q.address_type(WPKH.upper().replace("BC1", "BC1")), "p2wpkh")
        for bad in ("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNb", "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t5",
                    "hello", "0x52908400098527886E0F7030069857D2E4169EE7", WPKH[:20] + WPKH[20:].upper()):
            self.assertIsNone(Q.address_type(bad), bad)

    def test_taproot_exposed(self):
        t = Q.answer(TR)
        self.assertIn("Exposed: anyone who has this Taproot address can read its output key", t)

    def test_spent_exposed(self):
        STATS[WPKH] = stats(funded=3, spent=2, tx=5)
        t = Q.answer(WPKH)
        self.assertIn("Exposed: this address has spent before (2 spent outputs)", t)

    def test_never_spent_not_exposed(self):
        t = Q.answer(P2PKH)
        self.assertIn("We found no spend from this address. This checks only this address.", t)
        self.assertNotIn("still hidden", t)

    def test_unused(self):
        STATS[P2PKH] = stats(funded=0, spent=0, tx=0, fin=0)
        self.assertIn("No transactions found for this address", Q.answer(P2PKH))

    def test_mempool_spend_found(self):
        TXS[P2PKH] = {"": [tx("m1", spends=P2PKH, confirmed=False)]}
        self.assertIn("recent transaction spends", Q.answer(P2PKH))

    def test_mempool_activity_unknown(self):
        STATS[P2PKH] = stats(m=1)
        self.assertIn("unconfirmed activity", Q.answer(P2PKH))

    def test_long_history_partial(self):
        STATS[P2PKH] = stats(funded=500, spent=0, tx=500)
        first = [tx("t%d" % i) for i in range(50)]
        page2 = [tx("u%d" % i) for i in range(25)]
        page3 = [tx("v%d" % i) for i in range(25)]
        TXS[P2PKH] = {"": first, "/chain/" + tid("t49"): page2, "/chain/" + tid("u24"): page3}
        t = Q.answer(P2PKH)
        self.assertIn("Partial result", t)
        self.assertIn("unknown", t)
        self.assertLessEqual(len(CALLS), 1 + Q.MAX_TX_PAGES)

    def test_failure_unknown(self):
        FAIL.add("fail")
        t = Q.answer(P2PKH)
        self.assertEqual(t, Q.UNKNOWN)
        self.assertNotIn("Not exposed", t)

    def test_missing_stats_unknown(self):
        STATS[P2PKH] = {"chain_stats": {"funded_txo_count": "x"}}
        t = Q.answer(P2PKH)
        self.assertEqual(t, Q.UNKNOWN)
        self.assertNotIn("Not exposed", t)

    def test_invalid_not_echoed(self):
        t = Q.answer("<b>evil</b>")
        self.assertNotIn("evil", t)
        self.assertEqual(CALLS, [])

    def test_wif_treated_as_secret(self):
        self.assertTrue(Q._pasted_secret("KwDiBf89QgGbjEhKnhXJuH7LrciVrZi3qYjgd9M7rFU73sVHnoWn"))
        self.assertTrue(Q._pasted_secret("xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi"))
        self.assertFalse(Q._pasted_secret(P2PKH))

    def test_redirect_and_url_checks(self):
        for bad in ("https://mempool.space:8443/x", "https://u:p@mempool.space/x", "http://mempool.space/x", "https://evil.example/"):
            self.assertFalse(Q._ok_url(bad), bad)
        self.assertTrue(Q._ok_url("https://mempool.space/api/address/x"))

    def test_bad_config_falls_back(self):
        path = os.path.join(_TEST_DIR, "cfg.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('{"btc_quantum": {"mode": "admins", "cache_seconds": NaN, "user_cooldown_seconds": -4}}')
        with mock.patch.object(Q, "CFG_PATH", path):
            c = Q.cfg()
            self.assertEqual(c["cache_seconds"], 600.0)
            self.assertEqual(c["user_cooldown_seconds"], 10.0)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"btc_quantum": {"mode": "weird"}}, fh)
        with mock.patch.object(Q, "CFG_PATH", path):
            self.assertEqual(Q.mode(), "off")

    def test_live_mode_public_and_never_exempt(self):
        self.assertEqual(Q.mode(), "public")
        self.assertFalse(Q.MOD_EXEMPT)
        for rest in ("", " " + P2PKH, " dm me for support"):
            self.assertFalse(Q.mod_input_ok(rest))
        with open(Q.__file__, encoding="utf-8") as fh:
            self.assertNotIn("helius", fh.read().lower().replace("no helius", ""))


_uid = [995000]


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


SCAM_PHRASES = ["connect your wallet to claim", "dm me for support", "free airdrop claim now", "validate your wallet"]
LINKS = ["https://claim-free-airdrop.example/connect", "https://t.me/someothergroup", "evil.com", "https://evil%2ecom/claim",
         "\u0441costcocat%2ecom/claim", "\u0441costcocat.com/claim"]
DUMMY_SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"


def _moderated(acts):
    return sorted(a[0] for a in acts if a[0] in ("deleteMessage", "banChatMember"))


class Integration(Base):
    def test_admin_command_answers(self):
        acts, sent = send_msg("/btcquantum " + TR, privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("Bitcoin Public Key Exposure" in t and "Taproot" in t for _, t in sent), sent)

    def test_non_admin_gets_answer_in_public_mode(self):
        acts, sent = send_msg("/btcquantum " + TR)
        self.assertTrue(any("Address type" in t for _, t in sent), sent)

    def test_non_admin_gets_nothing_in_admins_mode(self):
        with mock.patch.object(Q, "mode", return_value="admins"):
            acts, sent = send_msg("/btcquantum " + TR)
        self.assertFalse(any("Address type" in t for _, t in sent), sent)
        self.assertEqual(CALLS, [])

    def test_command_never_shields_scam_phrases_or_links(self):
        for mode in ("admins", "public"):
            with mock.patch.object(Q, "mode", return_value=mode):
                for inp in SCAM_PHRASES + LINKS:
                    alone, _ = send_msg(inp)
                    acts, sent = send_msg("/btcquantum " + inp)
                    self.assertEqual(_moderated(acts), _moderated(alone), (mode, inp, acts, alone))
                    if inp in SCAM_PHRASES:
                        self.assertIn("banChatMember", _moderated(acts), (mode, inp))

    def test_hidden_text_link_moderated(self):
        acts, _ = send_msg("/btcquantum claim here", entities=[
            {"type": "bot_command", "offset": 0, "length": 11},
            {"type": "text_link", "offset": 12, "length": 10, "url": "https://claim-free-airdrop.example/connect"}])
        self.assertIn("deleteMessage", [a[0] for a in acts])

    def test_pasted_secret_deleted_not_echoed(self):
        for priv in (True, False):
            for private in (True, False):
                acts, sent = send_msg("/btcquantum " + DUMMY_SEED, private=private, privileged=priv)
                with open(bot.LOG_PATH, encoding="utf-8") as fh:
                    logged = fh.read()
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

    def test_menu_button_visible_to_members_when_public(self):
        import free_tools_menu as F
        self.assertEqual(Q.mode(), "public")
        for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False},
                  {"private": True, "admin": True}):
            cats = {c: [b.get("callback_data") for b in btns] for c, _l, btns in F.grouped(v)}
            self.assertIn("btcquantum:open", cats.get("wallet", []), v)

    def test_menu_button_admins_only(self):
        import free_tools_menu as F
        with mock.patch.object(Q, "mode", return_value="admins"):
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
                self.assertNotIn("btcquantum:open", [b.get("callback_data") for _c, _l, btns in F.grouped(v) for b in btns], v)
        cats = {c: [b.get("callback_data") for b in btns] for c, _l, btns in F.grouped({"private": True, "admin": True})}
        self.assertIn("btcquantum:open", cats.get("wallet", []), cats.keys())

    def test_after_sale_public_button_visible_to_members(self):
        import free_tools_menu as F
        import after_sale_tg
        self.assertEqual(after_sale_tg.mode(), "public")
        for v in ({"private": False, "admin": False}, {"private": True, "admin": False}):
            cats = {c: [b.get("callback_data") for b in btns] for c, _l, btns in F.grouped(v)}
            self.assertIn("aftersale:open", cats.get("trade", []), v)


class ReviewFixes(Base):
    """Kepler #2 review btc-quantum-after-sale-fixes-2026-12-29: M2, L3-L8."""

    def _unknown(self, t):
        self.assertEqual(t, Q.UNKNOWN, t)
        self.assertNotIn("no spend", t)

    def test_m2_missing_or_malformed_mempool_stats_unknown(self):
        base = stats()
        for ms in (None, "x", [], {}, {"funded_txo_count": 0}, {"funded_txo_count": 0, "spent_txo_count": "1", "tx_count": 0},
                   {"funded_txo_count": 0, "spent_txo_count": -1, "tx_count": 0},
                   {"funded_txo_count": True, "spent_txo_count": 0, "tx_count": 0},
                   {"funded_txo_count": 0, "spent_txo_count": 0, "tx_count": "0"}):
            Q.clear_cache()
            s = dict(base)
            if ms is None:
                s.pop("mempool_stats")
            else:
                s["mempool_stats"] = ms
            STATS[P2PKH] = s
            self._unknown(Q.answer(P2PKH))

    def test_m2_malformed_or_inconsistent_chain_stats_unknown(self):
        for cs in ({"funded_txo_count": 1, "spent_txo_count": "0", "tx_count": 1, "funded_txo_sum": 5, "spent_txo_sum": 0},
                   {"funded_txo_count": 1, "spent_txo_count": 0, "tx_count": 1, "funded_txo_sum": 5},
                   {"funded_txo_count": 1, "spent_txo_count": 2, "tx_count": 3, "funded_txo_sum": 5, "spent_txo_sum": 0},
                   {"funded_txo_count": 1, "spent_txo_count": 0, "tx_count": 1, "funded_txo_sum": 5, "spent_txo_sum": 9},
                   {"funded_txo_count": 1, "spent_txo_count": 0, "tx_count": 0, "funded_txo_sum": 5, "spent_txo_sum": 0},
                   {"funded_txo_count": 1.0, "spent_txo_count": 0, "tx_count": 1, "funded_txo_sum": 5, "spent_txo_sum": 0}):
            Q.clear_cache()
            STATS[P2PKH] = {"chain_stats": cs, "mempool_stats": {"funded_txo_count": 0, "spent_txo_count": 0, "tx_count": 0}}
            self._unknown(Q.answer(P2PKH))

    def test_m2_response_for_other_address_unknown(self):
        STATS[P2PKH] = dict(stats(), address=WPKH)
        self._unknown(Q.answer(P2PKH))
        Q.clear_cache()
        s = stats()
        STATS[P2PKH] = s
        def no_addr(url):
            d = fake_fetch(url)
            if isinstance(d, dict):
                d = dict(d)
                d.pop("address", None)
            return d
        Q.FETCH_FN = no_addr
        self._unknown(Q.answer(P2PKH))

    def test_m2_bad_tx_rows_unknown(self):
        good = tx("a1")
        bad_rows = [
            [{"txid": tid("a1"), "status": {"confirmed": True}}],                 # no vin
            [{"vin": good["vin"], "status": {"confirmed": True}}],                 # no txid
            [dict(good, txid="a1")],                                                  # malformed txid
            [dict(good, status={})],                                                 # no confirmed flag
            [dict(good, status={"confirmed": "yes"})],
            [dict(good, vin=[])],
            [dict(good, vin=[{"prevout": None}])],                                   # null prevout, not coinbase
            [dict(good, vin=[{"is_coinbase": False, "prevout": None}])],
            [dict(good, vin=[{"txid": "x"}])],                                       # prevout missing
            [dict(good, vin=[{"prevout": "x"}])],
            [dict(good, vin=[{"prevout": {"scriptpubkey_address": P2PKH}}])],       # prevout without type
            ["not a dict"],
            {"rows": []},
        ]
        for rows in bad_rows:
            Q.clear_cache()
            TXS[P2PKH] = {"": rows}
            self._unknown(Q.answer(P2PKH))

    def test_m2_coinbase_null_prevout_ok(self):
        cb = {"txid": tid("cb"), "vin": [{"is_coinbase": True, "prevout": None}], "vout": [], "status": {"confirmed": True}}
        TXS[P2PKH] = {"": [cb]}
        self.assertIn("We found no spend from this address", Q.answer(P2PKH))

    def test_l3_negative_wording_is_careful(self):
        t = Q.answer(P2PKH)
        self.assertIn("We found no spend from this address. This checks only this address. The same key could still be "
                      "visible if it was used in another way.", t)
        self.assertNotIn("Not exposed yet", t)
        self.assertNotIn("still hidden", t)
        self.assertIn("Public key = the public half", t)

    def test_l4_script_and_taproot_wording(self):
        STATS[P2SH] = stats(funded=3, spent=2, tx=4)
        t = Q.answer(P2SH)
        self.assertIn("so the script behind it is now public. Scripts usually show public keys, so treat this address "
                      "as exposed.", t)
        t = Q.answer(TR)
        self.assertIn("Anyone who has this Taproot address can read its output key".lower(), t.lower())

    def test_l5_failed_txs_download_is_unknown_not_partial(self):
        def f(url):
            if "/txs" in url:
                raise OSError("down")
            return fake_fetch(url)
        Q.FETCH_FN = f
        t = Q.answer(P2PKH)
        self._unknown(t)
        self.assertNotIn("too much history", t)

    def test_l6_cache_age_and_confirmed_balance(self):
        t = Q.answer(P2PKH)
        self.assertIn("This result can be up to 10 minutes old.", t)
        self.assertIn("Confirmed balance: 0.00001000 BTC", t)
        Q.clear_cache()
        Q.answer(P2PKH)
        hit = Q._cache["addr:" + P2PKH]
        self.assertLessEqual(hit[2], Q.NEGATIVE_TTL)
        STATS[WPKH] = stats(funded=3, spent=2, tx=5)
        Q.answer(WPKH)
        self.assertGreater(Q._cache["addr:" + WPKH][2], Q.NEGATIVE_TTL)

    def test_l7_invalid_response_not_cached_long(self):
        STATS[P2PKH] = {"chain_stats": {"funded_txo_count": "x"}}
        self._unknown(Q.answer(P2PKH))
        self.assertNotIn("addr:" + P2PKH, Q._cache)
        self.assertIn("addr:" + P2PKH, Q._fail)
        n = len(CALLS)
        self._unknown(Q.answer(P2PKH))
        self.assertEqual(len(CALLS), n)          # 60 s failure cache, no refetch
        Q._fail["addr:" + P2PKH] -= Q.FAIL_TTL + 1
        STATS[P2PKH] = stats()
        self.assertIn("We found no spend", Q.answer(P2PKH))

    def test_l7_prune_runs_on_failed_requests(self):
        Q._fail["old"] = time.time() - Q.FAIL_TTL - 5
        FAIL.add("fail")
        self._unknown(Q.answer(P2PKH))
        self.assertNotIn("old", Q._fail)

    def test_l8_single_deadline_for_whole_check(self):
        seen = []
        real = Q._remaining
        def rem():
            v = real()
            seen.append(v)
            return v
        Q._remaining = rem
        try:
            STATS[P2PKH] = stats(funded=500, spent=0, tx=500)
            TXS[P2PKH] = {"": [tx("t%d" % i) for i in range(50)]}
            Q.answer(P2PKH)
        finally:
            Q._remaining = real
        self.assertIsNone(getattr(Q._deadline, "at", None))
        self.assertTrue(all(v <= Q.CHECK_DEADLINE for v in seen))

    def test_mempool_spend_counts_as_exposed(self):
        s = stats()
        s["mempool_stats"] = {"funded_txo_count": 1, "spent_txo_count": 1, "tx_count": 1}
        STATS[P2PKH] = s
        self.assertIn("Exposed", Q.answer(P2PKH))


class Round2Fixes(Base):
    """Kepler #2 round 2 review: L4, L5, L6."""

    def test_r2_l4_prevout_address_must_be_string_for_standard_types(self):
        for typ in ("p2pkh", "p2sh", "v0_p2wpkh", "v0_p2wsh", "v1_p2tr"):
            for bad in ("missing", None, ["x"], 5):
                Q.clear_cache()
                prev = {"scriptpubkey_type": typ}
                if bad != "missing":
                    prev["scriptpubkey_address"] = bad
                TXS[P2PKH] = {"": [{"txid": tid("a1"), "vin": [{"prevout": prev}], "vout": [], "status": {"confirmed": True}}]}
                self.assertEqual(Q.answer(P2PKH), Q.UNKNOWN, (typ, bad))
        Q.clear_cache()
        TXS[P2PKH] = {"": [{"txid": tid("a1"), "vin": [{"prevout": {"scriptpubkey_type": "p2pk"}}], "vout": [],
                           "status": {"confirmed": True}}]}
        self.assertIn("We found no spend", Q.answer(P2PKH))

    def test_r2_l4_address_match_is_exact_for_base58(self):
        STATS[P2PKH] = dict(stats(), address=P2PKH.upper())
        self.assertEqual(Q.answer(P2PKH), Q.UNKNOWN)
        Q.clear_cache()
        STATS[WPKH] = dict(stats(), address=WPKH[:10] + WPKH[10:].upper())
        self.assertEqual(Q.answer(WPKH), Q.UNKNOWN)
        Q.clear_cache()
        STATS[WPKH] = dict(stats(), address=WPKH.upper())
        self.assertIn("We found no spend", Q.answer(WPKH))

    def test_r2_l4_txid_trailing_newline_rejected(self):
        TXS[P2PKH] = {"": [dict(tx("a1"), txid=tid("a1") + "\n")]}
        self.assertEqual(Q.answer(P2PKH), Q.UNKNOWN)

    def test_r2_l4_nonzero_sum_with_no_outputs_unknown(self):
        STATS[P2PKH] = stats(funded=0, spent=0, tx=0, fin=1000)
        self.assertEqual(Q.answer(P2PKH), Q.UNKNOWN)
        Q.clear_cache()
        STATS[P2PKH] = stats(funded=2, spent=0, tx=2, fin=1000, sout=5)
        self.assertEqual(Q.answer(P2PKH), Q.UNKNOWN)

    def test_r2_l5_lock_wait_limited_by_deadline(self):
        key = "addr:" + P2PKH
        lk = Q._key_locks.setdefault(key, __import__("threading").Lock())
        lk.acquire()
        Q._deadline.at = time.monotonic() + 0.2
        t0 = time.monotonic()
        try:
            with self.assertRaises(TimeoutError):
                Q._cached(key, "https://mempool.space/api/address/" + P2PKH)
        finally:
            Q._deadline.at = None
            lk.release()
        self.assertLess(time.monotonic() - t0, 0.5)
        self.assertFalse(lk.locked())
        self.assertIn("We found no spend", Q.answer(P2PKH))

    def test_r2_l5_redirect_uses_remaining_time(self):
        import urllib.request
        h = Q._SameHostRedirect()
        req = urllib.request.Request("https://mempool.space/api/address/x")
        Q._deadline.at = time.monotonic() + 3
        try:
            new = h.redirect_request(req, None, 302, "found", {}, "https://mempool.space/api/address/y")
            self.assertLessEqual(new.timeout, 3.0)
            Q._deadline.at = time.monotonic() - 1
            with self.assertRaises(TimeoutError):
                h.redirect_request(req, None, 302, "found", {}, "https://mempool.space/api/address/y")
        finally:
            Q._deadline.at = None

    def test_r2_l6_short_or_repeated_history_is_unknown(self):
        STATS[P2PKH] = stats(funded=3, spent=0, tx=3)
        TXS[P2PKH] = {"": [tx("a1")]}
        t = Q.answer(P2PKH)
        self.assertEqual(t, Q.UNKNOWN)
        self.assertNotIn("too much history", t)
        Q.clear_cache()
        STATS[P2PKH] = stats(funded=500, spent=0, tx=500)
        first = [tx("t%d" % i) for i in range(50)]
        TXS[P2PKH] = {"": first, "/chain/" + tid("t49"): first[:25]}
        t = Q.answer(P2PKH)
        self.assertEqual(t, Q.UNKNOWN)
        self.assertNotIn("too much history", t)


class RedirectFlowFix(Base):
    """Kepler #2 Stablecoin Supply Watch review L2, through urllib's real redirect flow."""

    def test_l2_redirect_flow_uses_remaining_time(self):
        import email.message
        clock = [1000.0]
        calls = []

        class Resp:
            def __init__(self, status, headers, body=b""):
                self.status = self.code = status
                self.headers = headers
                self._body = body
                self.reason = self.msg = "x"
            def read(self, n=-1):
                b, self._body = self._body, b""
                return b
            def read1(self, n=-1):
                return self.read(n)
            def close(self):
                pass
            def info(self):
                return self.headers
            def geturl(self):
                return "https://mempool.space/api/address/x"
            def getcode(self):
                return self.status
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_open(self, req):
            calls.append(req.timeout)
            if len(calls) == 1:
                clock[0] += 12.0
                h = email.message.Message()
                h["location"] = "https://mempool.space/api/address/y"
                return self.parent.error("https", req, Resp(302, h), 302, "found", h)
            return Resp(200, email.message.Message(), b"{}")

        Q.FETCH_FN = None
        try:
            with mock.patch.object(urllib.request.HTTPSHandler, "https_open", fake_open), \
                    mock.patch.object(Q.time, "monotonic", side_effect=lambda: clock[0]):
                Q._deadline.at = clock[0] + 20.0
                try:
                    Q._fetch("https://mempool.space/api/address/x")
                finally:
                    Q._deadline.at = None
        finally:
            Q.FETCH_FN = fake_fetch
        self.assertEqual(len(calls), 2, calls)
        self.assertLessEqual(calls[1], 8.0, calls)


if __name__ == "__main__":
    unittest.main(verbosity=2)
