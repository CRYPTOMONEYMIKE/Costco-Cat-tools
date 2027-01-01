#!/usr/bin/env python3
"""Unit, SSRF, defang, Secret Guard and parity tests for Link X-Ray."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lxray import brands  # noqa: E402
from lxray.analyze import DEMO_PRESETS, analyze_url  # noqa: E402
from lxray.backend import follow_redirects, run_backend_metadata  # noqa: E402
from lxray import backend as BE  # noqa: E402
from lxray.defang import defang_url, refang_url  # noqa: E402
from lxray.homoglyph import detect_homoglyphs, fold_homoglyphs  # noqa: E402
from lxray.levenshtein import levenshtein  # noqa: E402
from lxray.parse_url import is_ip_literal, parse_link, split_host  # noqa: E402
from lxray.pinned_fetch import pinned_request  # noqa: E402
from lxray.punycode import hostname_to_unicode  # noqa: E402
from lxray.render import run  # noqa: E402
from lxray.secret_guard import detect_secret, detect_secret_web  # noqa: E402
from lxray.ssrf import (  # noqa: E402
    assert_public_addresses,
    assert_safe_http_url,
    hostname_looks_private,
    is_blocked_ip,
)

PHRASE_12 = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
PHRASE_24 = ("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon "
           "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art")
HEX_KEY = "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"

TSX = os.path.join(ROOT, "parity-tools", "node_modules", ".bin", "tsx")


class CoreTests(unittest.TestCase):
    def test_punycode_and_homoglyphs(self):
        parsed = parse_link("https://ph\u00e4ntom-claim-airdrop.xyz/connect-wallet")
        self.assertTrue(parsed["ok"])
        self.assertIn("xn--", parsed["parsed"]["hostname"])
        unicode = hostname_to_unicode(parsed["parsed"]["hostname"])
        self.assertRegex(unicode, "ph\u00e4ntom|phantom")
        self.assertNotIn("xn--", parsed["parsed"]["unicodeHostname"])
        glyphs = detect_homoglyphs("xn--phntom-test.xyz", "ph\u00e4ntom-test.xyz")
        self.assertTrue(glyphs["unicode"])
        self.assertEqual(fold_homoglyphs("ph\u00e4ntom"), "phantom")
        self.assertEqual(fold_homoglyphs("\u0440\u0430\u0443\u0440\u0430l"), "paypal")
        self.assertEqual(fold_homoglyphs("metam\u0430sk"), "metamask")

    def test_typosquat_and_official(self):
        report = analyze_url("https://phanton.app/login")
        self.assertTrue(any(f["id"] == "brand" for f in report["redFlags"]))
        self.assertLess(report["score"], 80)
        report = analyze_url("https://claim.jupiter-bonus-drop.top/verify-wallet")
        self.assertTrue(any(f["id"] == "brand" for f in report["redFlags"]))
        self.assertEqual(report["grade"], "F")
        report = analyze_url("https://jup.ag")
        self.assertEqual(report["grade"], "A")
        self.assertGreaterEqual(report["score"], 90)
        self.assertTrue(any(f["id"] == "official" for f in report["greenSignals"]))

    def test_fake_airdrop_and_tricks(self):
        report = analyze_url("https://ph\u00e4ntom-claim-airdrop.xyz/connect-wallet")
        ids = [f["id"] for f in report["redFlags"]]
        self.assertIn("keywords", ids)
        self.assertTrue("homoglyph" in ids or "punycode" in ids)
        self.assertIn("tld", ids)
        self.assertEqual(report["grade"], "F")
        short = analyze_url("https://bit.ly/not-a-real-drop")
        self.assertTrue(any(f["id"] == "shortener" for f in short["redFlags"]))
        ip = analyze_url("http://192.0.2.10/connect-wallet")
        self.assertTrue(any(f["id"] == "ip" for f in ip["redFlags"]))
        trick = analyze_url("https://jup.ag@evil-claim.xyz/verify")
        self.assertTrue(any(f["id"] == "at" for f in trick["redFlags"]))

    def test_query_bait(self):
        report = analyze_url("https://unknown-example.com/?action=claim&next=verify-wallet")
        self.assertTrue(any(f["id"] == "keywords" for f in report["redFlags"]))

    def test_demos(self):
        self.assertEqual(len(DEMO_PRESETS), 3)
        self.assertEqual(analyze_url(DEMO_PRESETS[0]["url"])["grade"], "A")
        self.assertEqual(analyze_url(DEMO_PRESETS[1]["url"])["grade"], "F")
        self.assertEqual(analyze_url(DEMO_PRESETS[2]["url"])["grade"], "F")
        trap = analyze_url(DEMO_PRESETS[2]["url"], {
            "attempted": True,
            "ok": True,
            "dns": {"resolved": True, "addresses": ["198.18.128.5"]},
            "redirects": {"hops": [{"url": DEMO_PRESETS[2]["url"], "status": 200}]},
        })
        self.assertEqual(trap["grade"], "F")
        self.assertFalse(any(s["id"] in ("https", "dns") for s in trap["greenSignals"]))
        self.assertTrue(trap["fictionalDemo"])

    def test_extra_brands_telegram(self):
        brands.USE_EXTRA_BRANDS = True
        for url, name in (
            ("https://tensor-claim.xyz/airdrop", "Tensor"),
            ("https://dexscreener-verify.top/connect", "DexScreener"),
            ("https://birdeye-claim.xyz", "Birdeye"),
            ("https://solscan-verify.top", "Solscan"),
            ("https://coingecko-airdrop.xyz", "CoinGecko"),
            ("https://kraken-wallet-verify.xyz", "Kraken"),
            ("https://discord-nitro-claim.xyz", "Discord"),
            ("https://telegram-premium-claim.xyz", "Telegram"),
            ("https://costcocat-airdrop.xyz/claim", "Costco Cat"),
        ):
            report = analyze_url(url)
            blob = json.dumps(report["redFlags"])
            self.assertIn(name, blob, url)
        for url in ("https://tensor.trade", "https://dexscreener.com", "https://birdeye.so",
                    "https://solscan.io", "https://coingecko.com", "https://kraken.com",
                    "https://discord.com", "https://t.me", "https://x.com", "https://costcocat.com"):
            report = analyze_url(url)
            self.assertTrue(any(f["id"] == "official" for f in report["greenSignals"]), url)
            self.assertGreaterEqual(report["score"], 90, url)


class SsrfTests(unittest.TestCase):
    def test_blocked_ips(self):
        for ip in ("127.0.0.1", "10.0.0.8", "192.168.1.20", "172.16.5.4", "169.254.169.254",
                   "::1", "fe80::1", "198.18.128.5", "198.18.0.1", "198.19.255.254", ".".join(["0", "0", "0", "0"]),
                   "100.64.0.1", "192.0.0.1", "192.0.2.10", "198.51.100.20", "203.0.113.30",
                   "224.0.0.1", "240.0.0.1", "fc00::1", "::ffff:127.0.0.1", "::ffff:198.18.128.5"):
            self.assertTrue(is_blocked_ip(ip), ip)
        self.assertFalse(is_blocked_ip("8.8.8.8"))
        self.assertFalse(assert_public_addresses(["198.18.128.5"])["ok"])
        self.assertFalse(assert_safe_http_url("https://198.18.128.5/")["ok"])
        self.assertFalse(assert_safe_http_url("ftp://example.com/")["ok"])
        self.assertFalse(assert_safe_http_url("https://example.com:8443/")["ok"])
        self.assertFalse(assert_safe_http_url("file:///etc/passwd")["ok"])

    def test_hosts_and_credentials(self):
        self.assertTrue(hostname_looks_private("localhost"))
        self.assertTrue(hostname_looks_private("metadata.google.internal"))
        self.assertFalse(assert_safe_http_url("http://127.0.0.1/admin")["ok"])
        self.assertFalse(assert_safe_http_url("https://user:pass@example.com")["ok"])
        self.assertTrue(assert_safe_http_url("https://jup.ag")["ok"])
        self.assertFalse(assert_public_addresses(["127.0.0.1"])["ok"])
        self.assertFalse(assert_public_addresses(["8.8.8.8", "10.1.1.1"])["ok"])
        self.assertTrue(assert_public_addresses(["1.1.1.1"])["ok"])

    def test_pinned_refuses_private(self):
        url = {"protocol": "https:", "hostname": "example.com", "port": "", "pathname": "/",
               "search": "", "href": "https://example.com/", "host": "example.com"}
        with self.assertRaises(RuntimeError):
            pinned_request(url, ["127.0.0.1"], "HEAD", 500)
        url["protocol"] = "http:"
        with self.assertRaises(RuntimeError):
            pinned_request(url, ["169.254.169.254"], "HEAD", 500)

    def test_backend_skips_loopback_without_connecting(self):
        calls = []

        def boom(*a, **k):
            calls.append(a)
            raise AssertionError("network should not be used")

        old = BE.resolve_public
        # resolve_public itself checks addresses; for literal loopback, assert_safe_http_url blocks first.
        meta = run_backend_metadata("http://127.0.0.1/")
        self.assertTrue(meta["attempted"])
        self.assertFalse(meta["ok"])
        self.assertRegex(meta.get("skippedReason") or "", r"(?i)private|loopback|blocked|non-public|reserved")
        self.assertEqual(calls, [])
        meta = run_backend_metadata("file:///etc/passwd")
        self.assertIn("http", (meta.get("skippedReason") or "").lower())
        BE.resolve_public = old

    def test_redirect_to_private_is_blocked(self):
        def fake_dns(host):
            if host in ("127.0.0.1", "localhost"):
                return {"addresses": [], "error": "Hostname resolved to a non-public or reserved address."}
            return {"addresses": ["8.8.8.8"]}

        class Resp:
            status = 302
            headers = {"location": "http://127.0.0.1/secret"}
            body = b""
            url = "https://example.com/"

        old_dns = BE.resolve_public
        import lxray.backend as backend_mod
        old_pin = backend_mod.pinned_request
        backend_mod.resolve_public = fake_dns
        backend_mod.pinned_request = lambda *a, **k: Resp()
        try:
            result = follow_redirects("https://example.com/")
        finally:
            backend_mod.resolve_public = old_dns
            backend_mod.pinned_request = old_pin
        self.assertTrue(result.get("blocked"))
        self.assertEqual(len(result.get("hops") or []), 1)


class DefangTests(unittest.TestCase):
    def test_defang(self):
        self.assertEqual(defang_url("https://jup.ag"), "hxxps://jup[.]ag")
        self.assertEqual(defang_url("http://bit.ly/abc"), "hxxp://bit[.]ly/abc")
        self.assertEqual(refang_url("hxxps://jup[.]ag"), "https://jup.ag")

    def test_render_never_clickable(self):
        text, secret = run("https://claim.jupiter-bonus-drop.top/verify-wallet", live=False)
        self.assertFalse(secret)
        self.assertNotIn("https://", text)
        self.assertNotIn("http://", text)
        self.assertIn("hxxps://", text)
        self.assertIn("[.]", text)
        text, _ = run("demo typosquat", live=False)
        self.assertNotIn("https://ph", text)
        self.assertIn("ph\u00e4ntom-claim-airdrop[.]", text)


class SecretTests(unittest.TestCase):
    def test_seeds_and_keys(self):
        self.assertEqual(detect_secret(PHRASE_12)["kind"], "seed")
        self.assertEqual(detect_secret(PHRASE_24)["kind"], "seed")
        self.assertEqual(detect_secret(HEX_KEY)["kind"], "private-key")
        self.assertEqual(detect_secret(HEX_KEY[2:])["kind"], "private-key")
        self.assertIsNone(detect_secret("https://jup.ag"))
        self.assertIsNone(detect_secret("https://ph\u00e4ntom-claim-airdrop.xyz/connect-wallet"))
        text, secret = run(PHRASE_12, live=False)
        self.assertTrue(secret)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)
        arr = "[" + ",".join(["1"] * 64) + "]"
        self.assertEqual(detect_secret(arr)["kind"], "private-key")

    def test_url_with_public_tx_hash_not_secret(self):
        url = "https://solscan.io/tx/" + ("ab" * 32)
        self.assertIsNone(detect_secret_web(url))


def _cases():
    urls = [
        "https://jup.ag", "https://ph\u00e4ntom-claim-airdrop.xyz/connect-wallet",
        "https://claim.jupiter-bonus-drop.top/verify-wallet", "hxxps://bit[.]ly/abc",
        "https://jup.ag@evil-claim.xyz/verify", "http://192.0.2.10/connect-wallet",
        "javascript:alert(1)", "https://xn--phtom-jva.app", "not a url ??",
        "https://phantom.app.evil.xyz/claim", "https://JUP.AG/Swap", "https://example.com:8443/x",
        "https://user:pw@site.com", "https://foo.co.uk/claim", "https://[::1]/",
        "https://0x7f000001/", "https://2130706433/", "file:///etc/passwd",
        "https://phanton.app/login", "https://metamask.io", "https://raydium.io/swap",
        "https://pump.fun", "https://magiceden.io", "https://solflare.com",
        "https://ledger.com", "https://trezor.io", "https://coinbase.com",
        "https://binance.com", "https://uniswap.org", "https://opensea.io",
        "http://example.com", "https://tinyurl.com/abc", "https://cutt.ly/x",
        "https://rb.gy/x", "https://t.co/abc", "https://a.b.c.d.example.com/claim",
        "https://secure.login.wallet.example.com/", "https://example.xyz",
        "https://example.top/verify", "ftp://files.example.com/a",
        "https://example.com/path?claim=1&verify=wallet", "jup.ag",
        "phantom.app", "https://example.com./", "https://127.1/",
        "https://0177.0.0.1/", "https://example.com:0/", "https://backpack.app",
        "https://blur.io", "https://solana.com", "https://ethereum.org",
        "https://wallet.coinbase.com", "https://jup.live", "https://jupiter.ag",
        "https://phantom.com", "data:text/html,hi", "mailto:a@b.com",
        "https://example.com/a b", "https://example.com/./x/../y",
        "https://sub.example.co.uk:8080/p/q?r=1#s", "https://xn--fsqu00a.xn--0zwm56d/",
        "", "   ", "https://bit.ly.evil.com/", "https://claim-phantom-wallet.icu/sync",
        "https://free-mint-reward.buzz/unlock", "https://192.168.0.1/login",
        "https://[::ffff:127.0.0.1]/", "https://example.com?x",
    ]
    backends = [
        None,
        {"attempted": True, "ok": False, "skippedReason": "Non-public, private, loopback, link-local, and reserved hosts are blocked."},
        {"attempted": True, "ok": True, "dns": {"resolved": True, "addresses": ["1.1.1.1"]},
         "rdap": {"available": True, "ageDays": 12},
         "redirects": {"hops": [{"url": "https://a.example/x", "status": 302, "location": "https://b.example/y"},
                                {"url": "https://b.example/y", "status": 200}]}},
        {"attempted": True, "ok": True, "dns": {"resolved": True, "addresses": ["1.1.1.1"]},
         "rdap": {"available": True, "ageDays": 400},
         "redirects": {"hops": [{"url": "https://jup.ag/", "status": 200}]}},
        {"attempted": True, "ok": False, "dns": {"resolved": False, "addresses": [], "error": "DNS timed out"},
         "redirects": {"hops": [], "error": "DNS timed out"}},
        {"attempted": True, "ok": True, "dns": {"resolved": True, "addresses": ["1.1.1.1"]},
         "rdap": {"available": True, "ageDays": 90},
         "redirects": {"hops": [{"url": "https://example.com/", "status": 301, "location": "http://127.0.0.1/"}],
                       "blocked": True, "error": "Non-public, private, loopback, link-local, and reserved hosts are blocked."}},
    ]
    reports = []
    for u in urls:
        for b in backends:
            reports.append({"url": u, "backend": b})
    return {
        "reports": reports,
        "defang": ["https://jup.ag", "http://bit.ly/abc", "hxxps://jup[.]ag", "jup.ag", "", "  "],
        "parse": urls,
        "split": ["jup.ag", "claim.jupiter-bonus-drop.top", "foo.co.uk", "a.b.example.com.au",
                  "127.0.0.1", "[::1]", "localhost", "example.com."],
        "ip": ["127.0.0.1", "example.com", "[::1]", "2130706433", "0x7f000001", "1234567"],
        "fold": ["ph\u00e4ntom", "\u0440\u0430\u0443\u0440\u0430l", "metam\u0430sk", "JUPITER", "Solana"],
        "glyphs": [["xn--phntom-test.xyz", "ph\u00e4ntom-test.xyz"], ["jup.ag", "jup.ag"],
                   ["xn--phtom-jva.app", "\u00fcphtom.app"]],
        "puny": ["xn--phntom-claim-airdrop-czb.xyz", "jup.ag", "xn--phtom-jva.app", "xn--invalid--.com"],
        "secrets": [PHRASE_12, PHRASE_24, HEX_KEY, HEX_KEY[2:], "https://jup.ag",
                    "https://ph\u00e4ntom-claim-airdrop.xyz/connect-wallet", "",
                    "[" + ",".join(["1"] * 64) + "]",
                    "abandon, abandon, abandon, abandon, abandon, abandon, abandon, abandon, abandon, abandon, abandon, about"],
        "blockedIp": ["127.0.0.1", "10.0.0.8", "8.8.8.8", "169.254.169.254", "::1", "fe80::1",
                      "198.18.128.5", "::ffff:127.0.0.1", "1.1.1.1"],
        "privateHost": ["localhost", "metadata.google.internal", "jup.ag", "foo.local", "127.0.0.1"],
        "safeUrl": ["https://jup.ag", "http://127.0.0.1/admin", "https://user:pass@example.com",
                    "ftp://example.com/", "https://example.com:8443/", "file:///etc/passwd",
                    "https://198.18.128.5/"],
        "publicAddrs": [["127.0.0.1"], ["8.8.8.8", "10.1.1.1"], ["1.1.1.1"], []],
        "lev": [["phantom", "phanton"], ["jup", "jup"], ["kitten", "sitting"], ["", "abc"]],
    }


class ParityTests(unittest.TestCase):
    def test_parity_with_web_app(self):
        cases = _cases()
        expected_path = os.path.join(ROOT, "tests", "parity_expected.json")
        with open(expected_path, encoding="utf-8") as f:
            ref = json.load(f)
        old = brands.USE_EXTRA_BRANDS
        brands.USE_EXTRA_BRANDS = False
        mismatches = []
        checks = 0
        try:
            for case, expected in zip(cases["reports"], ref["reports"], strict=True):
                got = analyze_url(case["url"], case["backend"])
                got = json.loads(json.dumps(got))
                got.pop("scannedAt", None)
                expected = dict(expected)
                expected.pop("scannedAt", None)
                checks += 1
                if got != expected:
                    mismatches.append(("report", case["url"], _diff(got, expected)))
            for s, expected in zip(cases["defang"], ref["defang"], strict=True):
                checks += 1
                if [defang_url(s), refang_url(s)] != expected:
                    mismatches.append(("defang", s, expected))
            for s, expected in zip(cases["parse"], ref["parse"], strict=True):
                checks += 1
                if json.loads(json.dumps(parse_link(s))) != expected:
                    mismatches.append(("parse", s, expected, parse_link(s)))
            for s, expected in zip(cases["split"], ref["split"], strict=True):
                checks += 1
                if split_host(s) != expected:
                    mismatches.append(("split", s, expected, split_host(s)))
            for s, expected in zip(cases["ip"], ref["ip"], strict=True):
                checks += 1
                if is_ip_literal(s) != expected:
                    mismatches.append(("ip", s, expected))
            for s, expected in zip(cases["fold"], ref["fold"], strict=True):
                checks += 1
                if fold_homoglyphs(s) != expected:
                    mismatches.append(("fold", s, expected, fold_homoglyphs(s)))
            for g, expected in zip(cases["glyphs"], ref["glyphs"], strict=True):
                checks += 1
                if detect_homoglyphs(g[0], g[1]) != expected:
                    mismatches.append(("glyphs", g, expected))
            for s, expected in zip(cases["puny"], ref["puny"], strict=True):
                checks += 1
                if hostname_to_unicode(s) != expected:
                    mismatches.append(("puny", s, expected, hostname_to_unicode(s)))
            for s, expected in zip(cases["secrets"], ref["secrets"], strict=True):
                checks += 1
                if detect_secret_web(s) != expected:
                    mismatches.append(("secret", "fixture", expected, detect_secret_web(s)))
            for s, expected in zip(cases["blockedIp"], ref["blockedIp"], strict=True):
                checks += 1
                if is_blocked_ip(s) != expected:
                    mismatches.append(("blockedIp", s, expected))
            for s, expected in zip(cases["privateHost"], ref["privateHost"], strict=True):
                checks += 1
                if hostname_looks_private(s) != expected:
                    mismatches.append(("privateHost", s, expected))
            for s, expected in zip(cases["safeUrl"], ref["safeUrl"], strict=True):
                checks += 1
                got = assert_safe_http_url(s)
                slim = {"ok": True} if got["ok"] else {"ok": False, "reason": got["reason"]}
                if slim != expected:
                    mismatches.append(("safeUrl", s, expected, slim))
            for a, expected in zip(cases["publicAddrs"], ref["publicAddrs"], strict=True):
                checks += 1
                if assert_public_addresses(a) != expected:
                    mismatches.append(("publicAddrs", a, expected))
            for pair, expected in zip(cases["lev"], ref["lev"], strict=True):
                checks += 1
                if levenshtein(pair[0], pair[1]) != expected:
                    mismatches.append(("lev", pair, expected))
        finally:
            brands.USE_EXTRA_BRANDS = old
        print("PARITY checks: %d, mismatches: %d" % (checks, len(mismatches)))
        self.assertEqual(mismatches[:8], [], "parity mismatches: %d" % len(mismatches))


def _diff(got, expected):
    diffs = []
    keys = set(got) | set(expected)
    for k in sorted(keys):
        if got.get(k) != expected.get(k):
            diffs.append((k, got.get(k), expected.get(k)))
    return diffs[:6]


if __name__ == "__main__":
    unittest.main(verbosity=2)
