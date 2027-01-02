#!/usr/bin/env python3
"""DeFi Protocol Health (/protocolhealth) tests. Offline fixtures, dry-run, temp state."""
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
import bot  # noqa: E402
import atexit  # noqa: E402
import shutil  # noqa: E402
import defi_health_tg as D  # noqa: E402
import dm_secret_guard  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="defi_health_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))

# P7-L2: a moderation case can award/write points; keep that out of the live points.json.
import features  # noqa: E402
if not hasattr(features, "POINTS_PATH"):
    raise SystemExit("test setup: features.POINTS_PATH is missing, refusing to run against live files")
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

NOW = time.time()
DAY = 86400
A_TOKEN = "0x7fc66500c84a76ad7e9c93437bfc5ac33e2ddae9"
SOL = "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4"


def series(latest, d7, d30):
    pts = []
    for i in range(40, -1, -1):
        v = latest
        if i >= 30:
            v = d30
        elif i >= 7:
            v = d7
        pts.append({"date": NOW - i * DAY, "totalLiquidityUSD": v})
    return pts


PROTOCOLS = [
    {"name": "Aave V3", "slug": "aave-v3", "id": "1599", "parentProtocol": "parent#aave", "tvl": 12.6e9, "category": "Lending",
     "address": A_TOKEN, "chains": ["Ethereum", "Base"]},
    {"name": "Aave V2", "slug": "aave-v2", "id": "111", "parentProtocol": "parent#aave", "tvl": 7e7, "category": "Lending",
     "address": A_TOKEN, "chains": ["Ethereum"]},
    {"name": "Sky Lending", "slug": "sky-lending", "id": "118", "parentProtocol": "parent#maker", "tvl": 4.4e9, "category": "CDP",
     "address": "0x" + "5" * 40, "chains": ["Ethereum"]},
    {"name": "SkyLink", "slug": "skylink", "id": "9580", "parentProtocol": "parent#maker", "tvl": None, "category": "Bridge",
     "address": "", "chains": []},
    {"name": "Sky RWA", "slug": "sky-rwa", "id": "3665", "parentProtocol": "parent#maker", "tvl": 7e7, "category": "RWA",
     "address": "", "chains": ["Ethereum"]},
    {"name": "Skycore", "slug": "skycore", "id": "9000", "tvl": 2e5, "category": "Other", "chains": ["Base"]},
    {"name": "Kamino Lend", "slug": "kamino-lend", "id": "200", "parentProtocol": "parent#kamino-finance", "tvl": 8.5e8,
     "category": "Lending", "address": "solana:KMNo3nJsBXfcpJTVhZcXLW7RmTwTt4GVFE7suUBo9sS", "chains": ["Solana"]},
    {"name": "Kamino Liquidity", "slug": "kamino-liquidity", "id": "201", "parentProtocol": "parent#kamino-finance", "tvl": 5e7,
     "category": "Liquidity Manager", "chains": ["Solana"]},
]
HACKS = [
    {"date": 1773273600, "name": "Aave V3", "defillamaId": "1599", "parentProtocolId": "parent#aave", "amount": 862000,
     "returnedFunds": 862000, "classification": "Oracle Manipulation"},
    {"date": 1724803200, "name": "Aave", "defillamaId": "1", "amount": 56000, "classification": "Access Control"},
]
FEES = {"protocols": [
    {"name": "Aave V3", "slug": "aave-v3", "defillamaId": "1599", "parentProtocol": "parent#aave", "total24h": 100, "total7d": 700, "total30d": 3000},
    {"name": "Aave V2", "slug": "aave-v2", "defillamaId": "111", "parentProtocol": "parent#aave", "total24h": 10, "total7d": 70, "total30d": 300},
]}
DETAILS = {
    "aave": {"name": "Aave", "otherProtocols": ["Aave V3", "Aave V2"], "tvl": series(1000, 800, 1250),
             "currentChainTvls": {"Ethereum": 900, "Base": 100, "Ethereum-borrowed": 500, "borrowed": 500,
                                  "Ethereum-staking": 50, "staking": 50}},
    "aave-v3": {"name": "Aave V3", "tvl": series(900, 900, 900), "currentChainTvls": {"Ethereum": 900}},
    "sky-lending": {"name": "Sky Lending", "tvl": series(500, 500, 400), "currentChainTvls": {"Ethereum": 500}},
    "kamino-lend": {"name": "Kamino Lend", "tvl": series(300, 300, 300), "currentChainTvls": {"Solana": 300, "Solana-borrowed": 100}},
}
FAIL = set()


def fake_fetch(url):
    for f in FAIL:
        if f in url:
            raise OSError("down")
    if url.endswith("/protocols"):
        return PROTOCOLS
    if url.endswith("/hacks"):
        return HACKS
    if "/overview/fees" in url:
        return FEES
    slug = url.rsplit("/", 1)[1]
    if slug in DETAILS:
        return DETAILS[slug]
    raise OSError("404")


class Base(unittest.TestCase):
    def setUp(self):
        D.FETCH_FN = fake_fetch
        D.SYNC = True
        D._cache.clear()
        D._fail.clear()
        FAIL.clear()
        self.mode = mock.patch.object(D, "mode", return_value="public")
        self.mode.start()

    def tearDown(self):
        self.mode.stop()
        FAIL.clear()


class Answers(Base):
    def test_parent_by_name(self):
        t = D.answer("aave")
        self.assertIn("DeFi Protocol Health: Aave", t)
        self.assertIn("Money held (TVL): $1.0K", t)
        self.assertIn("Borrowed from it: $500", t)
        self.assertIn("Staked in it: $50", t)
        self.assertIn("7-day change: \u2B06\uFE0F +25.0%", t)
        self.assertIn("30-day change: \u2B07\uFE0F -20.0%", t)
        self.assertIn("Fees: $110 last 24h", t)
        self.assertIn("Recorded hacks: 2", t)

    def test_defillama_link_child(self):
        t = D.answer("https://defillama.com/protocol/aave-v3")
        self.assertIn("DeFi Protocol Health: Aave V3", t)
        self.assertIn("Recorded hacks: 1", t)

    def test_sky_brand(self):
        self.assertIn("DeFi Protocol Health: Sky\n", D.answer("sky"))
        self.assertIn("DeFi Protocol Health: Sky\n", D.answer("maker"))

    def test_parent_detail_fallback_to_child(self):
        t = D.answer("kamino")
        self.assertIn("DeFi Protocol Health: Kamino", t)
        self.assertIn("Money held (TVL): $300", t)

    def test_token_address_maps_to_parent(self):
        self.assertIn("DeFi Protocol Health: Aave\n", D.answer(A_TOKEN))

    def test_unknown_address_and_name(self):
        self.assertIn("couldn't match that address", D.answer(SOL))
        t = D.answer("zzzznotreal")
        self.assertIn("couldn't find", t)
        self.assertIn("does not mean it is safe", t)

    def test_protocols_down_says_couldnt_check(self):
        FAIL.add("/protocols")
        t = D.answer("aave")
        self.assertIn("couldn't check", t)
        self.assertIn("unknown", t)

    def test_detail_down_uses_list_tvl_and_couldnt_check_changes(self):
        FAIL.add("/protocol/")
        t = D.answer("aave")
        self.assertIn("Money held (TVL): $12.67B", t)
        self.assertIn("7-day change: couldn't check", t)
        self.assertIn("30-day change: couldn't check", t)

    def test_fees_and_hacks_down(self):
        FAIL.update({"/overview/fees", "/hacks"})
        t = D.answer("aave")
        self.assertIn("Fees: couldn't check", t)
        self.assertIn("Recorded hacks: couldn't check", t)

    def test_bad_numbers(self):
        self.assertEqual(D.money(None), "couldn't check")
        self.assertIsNone(D._num(float("nan")))
        self.assertIsNone(D._num(True))
        self.assertEqual(D.change_line([], 7, NOW), "couldn't check")


_uid = [960000]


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

NORMAL = ["aave", "Aave V3", "jupiter lend", "ether.fi", "sky", "pump.fun", "https://defillama.com/protocol/aave",
          "defillama.com/protocol/aave", "https://defillama\uff0ecom/protocol/aave", A_TOKEN, SOL,
          "https://solscan.io/account/" + SOL, "https://etherscan.io/address/" + A_TOKEN]


class Handler(Base):
    def test_admin_group_command_answers(self):
        acts, sent = send_msg("/protocolhealth aave", privileged=True)
        self.assertEqual(acts, [])
        self.assertTrue(any("DeFi Protocol Health: Aave" in t for _, t in sent), sent)

    def test_member_inputs_get_normal_moderation_while_admins_only(self):
        # DF-H1: while defi_health is not public, non-admin /defihealth and /protocolhealth get no exemption.
        with mock.patch.object(D, "mode", return_value="admins"):
            for inp in NORMAL + SCAM_PHRASES + ["crypto.com", "cex.io", "aave pump.fun"]:
                alone, _ = send_msg(inp)
                for cmd in ("/protocolhealth", "/defihealth"):
                    acts, sent = send_msg(cmd + " " + inp)
                    self.assertEqual(sorted(a[0] for a in acts), sorted(a[0] for a in alone), (cmd, inp, acts, alone))
                    self.assertFalse(any("DeFi Protocol Health:" in t for _, t in sent), "member got admins-only answer")

    def test_member_normal_inputs_answered_when_public(self):
        for inp in NORMAL:
            acts, sent = send_msg("/protocolhealth " + inp)
            bad = [a for a in acts if a[0] in ("deleteMessage", "banChatMember")]
            self.assertEqual(bad, [], inp)

    def test_other_links_get_normal_moderation(self):
        # DH-H1: the pass 8 "remove without ban" path is gone. Other links after the command get the same
        # moderation as the link alone: drainers and other-group links are banned, other links are warned.
        for link in ("https://aave.com", "https://claim-free-airdrop.example/connect", "https://t.me/+AbCdEfGh",
                     "https://evil．com/claim", "evil．com/claim", "https://evil%2ecom/claim", "evil%2ecom/claim"):
            acts, _ = send_msg("/protocolhealth " + link)
            alone, _ = send_msg(link)
            self.assertTrue(any(a[0] == "deleteMessage" for a in acts), (link, acts))
            self.assertEqual(sorted(a[0] for a in acts), sorted(a[0] for a in alone), (link, acts, alone))
            self.assertFalse(any(w == "protocolhealth:other_link" for _, w in acts), (link, acts))

    def test_dh_h1_bare_domains_and_review_examples(self):
        cases = ["/defihealth https://claim-free-airdrop.example/connect", "/defihealth https://t.me/someothergroup",
                 "/defihealth https://discord.com/invite/abcdef", "/defihealth https://t.me/+AbCdEfGh",
                 "/defihealth claim airdrop at evil.com", "/defihealth aave evil.com second.com", "/defihealth evil.com",
                 "/protocolhealth evil.com", "/protocolhealth discord.gg", "/protocolhealth aave evil.com",
                 "/protocolhealth claim airdrop at evil.com", "/protocolhealth aave evil.com second.com",
                 "/defihealth aave.com", "/defihealth evil．com"]
        for text in cases:
            acts, sent = send_msg(text)
            self.assertTrue(any(a[0] == "deleteMessage" for a in acts), (text, acts))
            self.assertFalse(any(w == "protocolhealth:other_link" for _, w in acts), (text, acts))
        for text in ("/defihealth https://claim-free-airdrop.example/connect", "/defihealth https://t.me/someothergroup",
                     "/defihealth https://discord.com/invite/abcdef", "/protocolhealth discord.gg"):
            acts, _ = send_msg(text)
            self.assertTrue(any(a[0] == "banChatMember" for a in acts), (text, acts))
        for text in NORMAL + ["/protocolhealth https://defillama%2ecom/protocol/aave"]:
            text = text if text.startswith("/") else "/protocolhealth " + text
            acts, _ = send_msg(text)
            self.assertFalse(any(a[0] in ("deleteMessage", "banChatMember") for a in acts), (text, acts))

    def test_df_h1_scam_phrases_banned_with_and_without_command(self):
        for mode in ("admins", "public"):
            with mock.patch.object(D, "mode", return_value=mode):
                for phrase in SCAM_PHRASES:
                    alone, _ = send_msg(phrase)
                    self.assertTrue(any(a[0] == "banChatMember" for a in alone), (mode, phrase, alone))
                    for cmd in ("/protocolhealth", "/defihealth"):
                        acts, _ = send_msg(cmd + " " + phrase)
                        self.assertTrue(any(a[0] == "banChatMember" for a in acts), (mode, cmd, phrase, acts))

    def test_df_h1_two_items_not_exempt_when_public(self):
        for text in ("/defihealth aave pump.fun", "/protocolhealth aave pump.fun"):
            acts, _ = send_msg(text)
            self.assertTrue(any(a[0] == "deleteMessage" for a in acts), (text, acts))
        for text in ("/defihealth aave https", "/defihealth aave 0x30241bd4", "/defihealth not a protocol"):
            self.assertFalse(D.mod_input_ok(text.split(" ", 1)[1]), text)

    def test_df_l1_links_with_query_or_fragment_not_exempt(self):
        links = ["https://defillama.com/protocol/aave?next=https://evil.com/claim",
                 "https://defillama.com/protocol/aave#https://evil.com",
                 "https://etherscan.io/address/" + A_TOKEN + "?next=evil.com"]
        for mode in ("admins", "public"):
            with mock.patch.object(D, "mode", return_value=mode):
                for link in links:
                    self.assertFalse(D.mod_input_ok(link), (mode, link))
                    acts, _ = send_msg("/defihealth " + link)
                    alone, _ = send_msg(link)
                    self.assertTrue(any(a[0] == "deleteMessage" for a in acts), (mode, link, acts))
                    self.assertEqual(sorted(a[0] for a in acts), sorted(a[0] for a in alone), (mode, link))

    def test_df_l2_dotted_domains_moderated_while_admins_only(self):
        with mock.patch.object(D, "mode", return_value="admins"):
            for name in ("crypto.com", "cex.io", "chain.link"):
                alone, _ = send_msg(name)
                for cmd in ("/protocolhealth", "/defihealth"):
                    acts, _ = send_msg(cmd + " " + name)
                    self.assertEqual(sorted(a[0] for a in acts), sorted(a[0] for a in alone), (cmd, name))
                    self.assertTrue(any(a[0] == "deleteMessage" for a in acts), (cmd, name, acts))

    def test_public_exemption_only_exact_known_inputs(self):
        for inp in ("aave", "Aave V3", "jupiter lend", "ether.fi", "sky", "pump.fun",
                    "https://defillama.com/protocol/aave", "defillama.com/protocol/aave/", A_TOKEN, SOL,
                    "https://etherscan.io/address/" + A_TOKEN, "https://solscan.io/account/" + SOL):
            self.assertTrue(D.mod_input_ok(inp), inp)
        for inp in SCAM_PHRASES + ["aave pump.fun", "evil.com", "https://aave.com", "aave/", ""]:
            self.assertFalse(D.mod_input_ok(inp), inp)
        with mock.patch.object(D, "mode", return_value="off"):
            self.assertFalse(D.mod_input_ok("aave"))

    def test_df2_l2_dotted_names_not_exempt_when_public(self):
        for name in ("crypto.com", "cex.io", "chain.link", "boobs.finance"):
            self.assertFalse(D.mod_input_ok(name), name)
            alone, _ = send_msg(name)
            self.assertTrue(any(a[0] == "deleteMessage" for a in alone), (name, alone))
            for cmd in ("/protocolhealth", "/defihealth"):
                acts, _ = send_msg(cmd + " " + name)
                self.assertEqual(sorted(a[0] for a in acts), sorted(a[0] for a in alone), (cmd, name, acts, alone))
        for brand in ("ether.fi", "pump.fun", "li.fi"):
            self.assertTrue(D.mod_input_ok(brand), brand)
            acts, _ = send_msg("/defihealth " + brand)
            self.assertFalse(any(a[0] in ("deleteMessage", "banChatMember") for a in acts), (brand, acts))

    def test_df2_l2_defillama_slug_with_dot_not_exempt_when_public(self):
        link = "https://defillama.com/protocol/evil.com"
        self.assertFalse(D.mod_input_ok(link))
        acts, _ = send_msg("/defihealth " + link)
        alone, _ = send_msg(link)
        self.assertTrue(any(a[0] == "deleteMessage" for a in acts), acts)
        self.assertEqual(sorted(a[0] for a in acts), sorted(a[0] for a in alone))
        self.assertTrue(D.mod_input_ok("https://defillama.com/protocol/aave-v3"))

    def test_extra_text_and_other_links_still_moderated(self):
        for text in ("/protocolhealth https://etherscan.io/address/" + A_TOKEN + " https://scam.example/claim",
                     "/protocolhealth aave https://solscan.io/account/" + SOL):
            acts, _ = send_msg(text)
            self.assertTrue(any(a[0] == "deleteMessage" for a in acts), text)

    def test_dm_inputs_not_flagged_as_secrets(self):
        for inp in NORMAL + ["https://defillama.com/protocol/kamino"]:
            m = {"text": "/protocolhealth " + inp, "chat": {"id": 5, "type": "private"}, "from": {"id": 5}}
            self.assertFalse(dm_secret_guard.looks_secret(m), inp)
            m = {"text": inp, "chat": {"id": 5, "type": "private"}, "from": {"id": 5}}
            self.assertFalse(dm_secret_guard.looks_secret(m), inp)
        seed = " ".join(["abandon"] * 11 + ["about"])
        self.assertTrue(dm_secret_guard.looks_secret({"text": seed, "chat": {"id": 5, "type": "private"}, "from": {"id": 5}}))

    def test_menu_button_hidden_from_non_admins_while_admins_only(self):
        # DH-L4: shown to an admin in a private chat only; hidden from non-admins and in the shared group menu.
        import free_tools_menu as F
        def found(viewer):
            return [label for _c, label, btns in F.grouped(viewer) for b in btns if b.get("callback_data") == "protocolhealth:open"]
        with mock.patch.object(D, "mode", return_value="admins"):
            self.assertEqual(found({"private": True, "admin": True}), ["📈 Trading, Fees & Prices"])
            self.assertEqual(found({"private": True, "admin": False}), [])
            self.assertEqual(found({"private": False, "admin": True}), [])
            self.assertEqual(found(None) if F.grouped.__defaults__ else found({"private": False, "admin": False}), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
