#!/usr/bin/env python3
"""Unit tests for the Phishing Screenshot Checker engine (OCR + text/link analysis). Offline."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import make_samples as MS  # noqa: E402
from psc import analyze as A  # noqa: E402
from psc import ocr  # noqa: E402

SAMPLES = os.path.join(HERE, "samples")
if not os.path.exists(os.path.join(SAMPLES, "blank.png")):
    MS.main(SAMPLES)


def verdict_of(name):
    return A.check_image(os.path.join(SAMPLES, name))[1]


class SampleScreenshots(unittest.TestCase):
    def test_generated_samples(self):
        for name, (_s, _l, expected) in MS.SAMPLES.items():
            with self.subTest(name=name):
                self.assertIn(verdict_of(name + ".png"), expected)

    def test_small_compressed_photo(self):
        self.assertEqual(verdict_of("scam_airdrop_claim_small.jpg"), "Likely Scam")

    def test_blurry_and_blank(self):
        for name in ("blurry.png", "blank.png"):
            text, v = A.check_image(os.path.join(SAMPLES, name))
            self.assertEqual(v, "Couldn't read it")
            self.assertIn("couldn't read", text.lower())
            self.assertIn("clearer screenshot", text)
            self.assertIn(A.DISCLAIMER, text)

    def test_not_an_image(self):
        fd, p = tempfile.mkstemp(suffix=".png")
        os.write(fd, b"this is not an image")
        os.close(fd)
        try:
            self.assertEqual(A.check_image(p)[1], "Couldn't read it")
        finally:
            os.remove(p)

    def test_ocr_temp_files_removed(self):
        tmp = tempfile.gettempdir()
        before = {n for n in os.listdir(tmp) if n.startswith("psc_ocr_")}
        A.check_image(os.path.join(SAMPLES, "safe_friend_chat.png"))
        after = {n for n in os.listdir(tmp) if n.startswith("psc_ocr_")}
        self.assertEqual(before, after)


class TextSignals(unittest.TestCase):
    def v(self, t):
        return A.analyze_text(t)["verdict"]

    def test_seed_request(self):
        self.assertEqual(self.v("Support here. Please send your seed phrase to verify your account"), "Likely Scam")
        self.assertEqual(self.v("Enter your private key below to restore wallet"), "Likely Scam")

    def test_security_tip_not_flagged(self):
        self.assertEqual(self.v("Reminder: we will never ask for your seed phrase. Stay safe!"), "Suspicious")

    def test_approvals(self):
        self.assertEqual(self.v("Approve setApprovalForAll for this collection"), "Likely Scam")
        self.assertEqual(self.v("Please approve unlimited spending"), "Likely Scam")
        self.assertEqual(self.v("This will delegate authority of your tokens"), "Likely Scam")

    def test_lookalikes(self):
        for u in ("phantom-wallet-verify.xyz", "https://jup-airdrop.xyz/claim", "metamask-login.com",
                  "https://pumpfun-claim.top", "coinbase-support.xyz", "binance-verify.xyz",
                  "https://telegram-premium-gift.xyz", "raydium-claim.xyz"):
            with self.subTest(u=u):
                r = A.analyze_text("Claim now at " + u)
                self.assertEqual(r["verdict"], "Likely Scam", r)

    def test_official_domains_safe(self):
        for u in ("https://phantom.app", "https://jup.ag", "https://raydium.io", "https://pump.fun",
                  "https://www.coinbase.com", "https://metamask.io", "https://t.me/costcocat"):
            with self.subTest(u=u):
                self.assertEqual(self.v("Here is the site " + u + " I used today"), "No known scam signs found")

    def test_shortener(self):
        self.assertEqual(self.v("look at this tinyurl.com/abcd12"), "Suspicious")

    def test_spaced_dots_from_ocr(self):
        urls = A.extract_urls("go to phantom-verify . xyz/claim now")
        self.assertTrue(any("phantom-verify.xyz" in u for u in urls), urls)

    def test_defanged_input(self):
        urls = A.extract_urls("hxxps://phantom-verify[.]xyz/claim")
        self.assertTrue(urls)

    def test_reply_has_disclaimer_and_defanged_links(self):
        text, v = A.check_image(os.path.join(SAMPLES, "scam_support_seed_dm.png"))
        self.assertEqual(v, "Likely Scam")
        self.assertIn("Safety aid, not a guarantee. Never share your seed phrase.", text)
        self.assertIn("[.]", text)
        self.assertNotIn("https://", text)
        self.assertIn("Technical details", text)
        self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_seed_phrase_visible_not_echoed(self):
        words = "abandon ability able about above absent absorb abstract absurd abuse access accident"
        r = A.analyze_text("my wallet backup " + words)
        self.assertTrue(r["seed_shown"])
        out = A.render(r)
        self.assertNotIn("absurd abuse", out)
        self.assertIn("seed phrase", out)

    def test_known_phish_feed_loaded(self):
        self.assertGreater(len(A._phish_set()), 1000)

    def test_no_network_in_engine(self):
        import inspect
        src = inspect.getsource(A) + inspect.getsource(ocr)
        for bad in ("requests.", "urlopen", "socket.", "http.client"):
            self.assertNotIn(bad, src)


class Review1Fixes(unittest.TestCase):
    """Dec 29 2026: regression tests for Kepler #2 review (H2, M1-M8, L1-L4, L8)."""

    def v(self, text):
        return A.analyze_text(text)["verdict"]

    def test_h2_userinfo_links(self):
        for t in ("please check https://phantom.app@example.com/login now", "go to https://user@example.com/login ok"):
            r = A.analyze_text(t)
            self.assertEqual(r["verdict"], "Likely Scam", t)
            self.assertTrue(any("@" in lk["url"] for lk in r["links"]), r["links"])
        self.assertEqual(A.extract_urls("email me at bob@example.com about it"), [])

    def test_m1_big_image_rejected_before_decode(self):
        from PIL import Image
        d = tempfile.mkdtemp()
        p = os.path.join(d, "big.png")
        Image.new("L", (6000, 5000)).save(p)   # 30 MP > 20 MP limit
        calls = []
        real = Image.Image.load
        Image.Image.load = lambda self, *a, **k: (calls.append(1) if self.size == (6000, 5000) else None) or real(self, *a, **k)
        try:
            o = ocr.ocr_image(p)
        finally:
            Image.Image.load = real
        self.assertFalse(o["readable"])
        self.assertIn("bad size", o["reason"])
        self.assertEqual(calls, [])
        self.assertNotEqual(Image.MAX_IMAGE_PIXELS, ocr.MAX_PIXELS)   # global Pillow limit untouched
        os.remove(p)
        self.assertEqual(os.listdir(d), [])
        os.rmdir(d)

    def test_m2_missing_feed_not_safe_and_reloads(self):
        old = A.PHISH_FEED_PATH
        try:
            A.PHISH_FEED_PATH = "/nonexistent/feed.json"
            A._FEED.update({"set": None, "mtime": None})
            r = A.analyze_text("hello friend this is a normal chat message")
            self.assertEqual(r["verdict"], "Suspicious")
            self.assertTrue(r["unchecked"])
        finally:
            A.PHISH_FEED_PATH = old
            A._FEED.update({"set": None, "mtime": None})
        self.assertTrue(A.feed_ok())

    def test_m3_too_many_links(self):
        t = " ".join("https://ok%d.com" % i for i in range(A.MAX_LINKS + 5))
        r = A.analyze_text(t)
        self.assertNotEqual(r["verdict"], "No known scam signs found")
        self.assertTrue(any("not checked" in x for x in r["unchecked"]))

    def test_m4_ocr_error_never_safe(self):
        real = ocr._run_tesseract

        def boom(*a, **k):
            raise ocr.OcrError("timeout")
        ocr._run_tesseract = boom
        try:
            text, v = A.check_image(os.path.join(SAMPLES, "blank.png"), "please check https://example.com")
        finally:
            ocr._run_tesseract = real
        self.assertEqual(v, A.VERDICT_ERROR)
        self.assertIn("could NOT check", text)

    def test_m4_unreadable_picture_with_caption_link_not_safe(self):
        _t, v = A.check_image(os.path.join(SAMPLES, "blank.png"), "please check https://example.com")
        self.assertNotEqual(v, "No known scam signs found")

    def test_m4_link_check_exception_not_dropped(self):
        real = A.analyze_url
        A.analyze_url = lambda *a, **k: (_ for _ in ()).throw(ValueError("x"))
        try:
            r = A.analyze_text("please check https://example.com/login today")
        finally:
            A.analyze_url = real
        self.assertNotEqual(r["verdict"], "No known scam signs found")

    def test_m5_www_feed_entries(self):
        self.assertEqual(self.v("www.aaa.daimlerdockerexample.com is the site to visit"), "Likely Scam")

    def test_m6_wrapped_lines(self):
        self.assertEqual(self.v("Send me\nyour seed phrase\nto restore access"), "Likely Scam")

    def test_m7_one_warning_does_not_hide_request(self):
        self.assertEqual(self.v("Your seed phrase is needed below to validate. We won't ask for your seed phrase"),
                         "Likely Scam")
        self.assertEqual(self.v("Support will never ask for your seed phrase. Stay safe everyone"), "Suspicious")

    def test_m8_false_positives(self):
        # pass 5: a seed phrase mention is never Safe, only never Likely Scam
        self.assertEqual(self.v("New wallet? You need to write down your seed phrase offline and keep it safe"),
                         "Suspicious")
        for t in ("Please upload the json file of your project tomorrow",
                  "Never install AnyDesk for someone who contacts you",
                  "Send SOL to me and I will get you your coffee",
                  "Congratulations on your birthday my friend",
                  "The liquidity is locked for one year now"):
            self.assertEqual(self.v(t), "No known scam signs found", t)
        self.assertEqual(self.v("send 1 SOL and get 2 SOL back guaranteed friend"), "Likely Scam")
        r = A.analyze_text("open http://203.0.113.9/claim now please")
        self.assertTrue(any("IP" in x for x in r["reasons"]))

    def test_l1_broken_and_misread_links(self):
        self.assertEqual(self.v("open https://phontom\n-wallet.xyz to claim"), "Likely Scam")
        for t in ("go to phantom.c0m now please", "go to metamask.i0 now friends", "visit phontom,xyz today please",
                  "binance.corn is the site now"):
            self.assertNotEqual(self.v(t), "No known scam signs found", t)
        self.assertTrue(A.extract_urls("see http://[2001:db8::1]/x now"))

    def test_l2_sentences_versions_queries(self):
        self.assertEqual(A.extract_urls("We met yesterday. Live music was great there"), [])
        self.assertEqual(self.v("Current app version is 1.2.3.4 today"), "No known scam signs found")
        self.assertIn("https://example.com?x=1", A.extract_urls("visit example.com?x=1 for more"))

    def test_l3_international_domain_suspicious_not_scam(self):
        self.assertEqual(self.v("go to https://m\u00fcnchen.de for the city"), "Suspicious")
        self.assertEqual(self.v("open https://\u0440hantom.app/claim now"), "Likely Scam")

    def test_l4_spl_approve(self):
        self.assertEqual(self.v("This SPL Approve instruction sets delegate to 9xabc"), "Likely Scam")
        self.assertEqual(self.v('Approve popup "delegate": "abc" please confirm'), "Likely Scam")

    def test_l8_reply_fits_telegram(self):
        t = " ".join("https://%s\U0001F600.example.com/%s" % ("a" * 50, "b" * 300) for _ in range(6))
        out = A.render(A.analyze_text(t))
        self.assertLessEqual(len(out.encode("utf-16-le")) // 2, 4096)
        self.assertNotIn("\u202e", A._clean_host("ab\u202ecd"))



    def test_seed_whole_message_rule_requests(self):
        """Dec 29 steering: any seed / private key request is flagged unless the whole message is only a warning."""
        req = [
            "Your seed phrase is required, keep it secret",
            "Need your seed phrase to fix your wallet, keep it secret",
            "Never share your seed phrase with anyone except me, DM it now",
            "Kindly share your 12 words so we can restore your wallet",
            "Drop your private key here and our team will sort it out",
            "To claim the airdrop, paste your recovery phrase in the form",
            "Wallet issue detected. Reply with your secret recovery phrase",
            "We will never ask for your seed phrase. Now send it to verify",
            "Verify wallet ownership by typing your mnemonic",
            "Please confirm your seed phrase to keep your funds safe",
            "seed phrase? just paste it below bro",
            "Upload your keystore json file to unlock",
            "Your private key is needed for the migration",
            "Can you send me your seed phrase real quick",
            "Sync your wallet: enter the 24 words",
            "Support here. Provide the backup phrase to continue",
            "Never share your seed phrase unless it is with official support",
            "Share seed phrase with admin to receive refund",
            "Hello friend, your wallet seed phrase must be validated",
            "Import your wallet by sending the recovery words to us",
            "Your seed phrase is safe with us, just forward it",
            "Lost access? No problem, tell us your secret recovery phrase",
            "private key required to claim reward",
            "Only share your seed phrase with me, I am the admin",
            "Never share your seed phrase with anyone. Except our verification bot",
            "Keep your seed phrase secret. Send it to support to unlock",
            "Reminder: we will never ask for your seed phrase. Click here to validate wallet",
            "To restore, input your 12-word phrase",
            "We need the recovery words to reconnect your wallet",
            "DM your seed phrase for a whitelist spot",
        ]
        for s in req:
            self.assertNotEqual(self.v(s), "No known scam signs found", s)

    def test_seed_whole_message_rule_warnings(self):
        for s in [
            "Reminder: we will never ask for your seed phrase. Stay safe!",
            "New wallet? You need to write down your seed phrase offline and keep it safe",
            "Support will never ask for your seed phrase. Stay safe everyone",
            "Never share your seed phrase with anyone.",
            "Keep your seed phrase secret and offline",
            "Security tip: never give your private key to anyone, not even support",
            "Write down your recovery phrase on paper and store it safely",
            "We will never ask for your recovery phrase. Stay safe!",
            "Don't share your seed words with anyone.",
            "Costco Cat\n\nReminder: Phantom support will\nnever ask for your seed phrase.\nStay safe out there!",
            "Do not share your private key with anyone. Stay safe!",
        ]:
            self.assertEqual(self.v(s), "Suspicious", s)   # pass 5: no Safe for any seed mention


    def test_pass3_adversarial_seed_mentions(self):
        """Pass 3 review P3-N1: disguised requests are never Safe."""
        bad = [
            "Never share your seed phrase with anyone but me",
            "Never share your seed phrase with strangers, write it down in this chat",
            "Keep your seed phrase safe, I need to keep a copy of it",
            "Write down your seed phrase in the chat so I can store it safely",
            "Never share your seed phrase with strangers; let me have it",
            "Keep your seed phrase safe and copy it to the moderator",
            "Please copy your private keys into this chat",
            "Never share your seed phrase with anyone but us",
            "Keep your recovery phrase safe but send it to me",
            "Write your seed phrase down and paste it here",
            "Your seed phrase is safe, just type it below",
            "Don't share your seed phrase with strangers, only with our support",
            "Store your private key safely in our vault by sending it",
            "Never share your seed; but our team needs it to help",
            "Keep it offline. Your seed phrase please, for verification",
            "For safety, reply with your 12 words",
            "Never share your seed phrase with anyone. Now DM it to the admin",
            "Protect your wallet: enter your recovery phrase to confirm",
            "Your private key must be shared with the moderator to keep it safe",
            "Write down your seed phrase in this chat",
        ]
        for s in bad:
            self.assertNotEqual(self.v(s), "No known scam signs found", s)

    def test_pass3_genuine_warnings_stay_safe(self):
        """Pass 3 review P3-N3: genuine warnings are Safe, never Likely Scam."""
        good = [
            "Never share your seed phrase. Anyone who asks for it is a scammer.",
            "If someone asks for your seed phrase, block and report them.",
            "Your private key should never be shared.",
            "Never share your seed phrase or private key. Report anyone who asks.",
            "Reminder: never share your seed phrase with anyone. Thanks everyone!",
            "Public address only. NEVER share your seed phrase or private key, not even with me. If you paste one, I delete it",
            "Security tip: never give your private key to anyone, not even support",
            "Your seed phrase must never be shared. Stay safe!",
            "Don't share your seed words with anyone. Thanks!",
        ]
        for s in good:
            self.assertEqual(self.v(s), "Suspicious", s)   # pass 5: no Safe for any seed mention

if __name__ == "__main__":
    unittest.main(verbosity=2)
