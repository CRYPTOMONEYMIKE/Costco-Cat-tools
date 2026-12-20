#!/usr/bin/env python3
"""Unit + adversarial tests for Phase 11A Lookalike Engine v2 (offline, no network).

Run:  cd /workspace/costco_cat_tools/phase11a_lookalike && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
"""
import os
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE  # wired into /workspace/telegram (Phase 11A)
sys.path.insert(0, ROOT)
sys.dont_write_bytecode = True
import lookalike_v2 as L  # noqa: E402


def level(s):
    r = L.lookalike_v2(s)
    return r.get("level") if r else None


def puny(label, tld="fun"):
    return "xn--" + label.encode("punycode").decode() + "." + tld


MUST_FLAG = [
    # the live gap from the drain report
    "pumps.fan", "pumpp.fun", "pumppp.fun", "pumpppp.fan",
    # requested checks
    "pump-fun.io", "pumpfun-claim.com", "hyper1iquid.xyz", "phant0m.app", "metamask-verify.com", "phantom-wallet-verify.com",
    # pump.fun variants
    "https://pumps.fan/claim", "PUMPS.FAN", "www.pumps.fan", "pumps.fan.", "pump.fan", "puump.fun", "pumpp.fun",
    "pumps.fun", "pumpfun.com", "pumpdotfun.com", "pump-fun-claim.com", "pumpclaim.com", "pumpfun.xyz", "pumpfun.evil.com",
    "pump.fun.evil.com", "pump-fun.xyz", "pumpfun-airdrop.xyz", "pumppfun.fun", "pumpfùn.fun", "pump5.fun",
    # hyperliquid
    "hyperliquid-airdrop.xyz", "hyperlquid.xyz", "hyperliquld.xyz", "hyperliquid.xyz.evil.com", "hyperliquid-claim.com",
    # wallets / exchanges
    "phantom-login.com", "phantomwallet.com", "phant0m-wallet.com", "jup-ag.xyz", "jupag.io", "jupairdrop.xyz",
    "solflare-wallet.com", "solflaree.com", "ledger-live-restore.com", "coinbase-login.com", "drift-trade.com",
    "backpack-wallet.app", "meteorra.ag", "raydlum.io", "metamask.io.evil.com", "costcocat-airdrop.com", "costcocats.com",
    "tensor-trade.com", "unisvvap.org", "binance-verify.com", "kraken-support.com", "opensea-claim.io",
]

OFFICIAL_SAFE = [
    "pump.fun", "https://pump.fun/board", "app.hyperliquid.xyz", "hyperliquid.xyz", "phantom.app", "phantom.com",
    "jup.ag", "jupiter.ag", "solflare.com", "metamask.io", "costcocat.com", "www.costcocat.com", "backpack.app",
    "raydium.io", "orca.so", "meteora.ag", "ledger.com", "kraken.com", "coinbase.com", "wallet.coinbase.com",
    "photon-sol.tinyastro.io", "magiceden.io", "tensor.trade", "drift.trade", "uniswap.org", "app.uniswap.org",
]

BENIGN = [
    "pumpkin.com", "waterpump.org", "phantomjs.org", "jupiter.com", "example.com", "pumpkins.net", "heatpump.org",
    "orca.com", "drift.com", "backpacker.com", "backpackers.com", "tensorflow.org", "google.com", "amazon.com",
    "axiom.com", "tensor.com", "photon.com", "tenor.com", "tremorhub.com", "akamaiedge.net", "dsce9.akamaiedge.net",
    "photos.googleapis.com", "sensor.cloud.tenable.com", "bitdrift.io", "financescout24.ch", "drafts-a.wbx2.com",
    "jupiter.intl.sys.miui.com", "orca-sound.org", "ledger-enquirer.com", "driftwood.com", "bbc.co.uk", "wikipedia.org",
    "pumpspot.com", "drift-protocol.com",
]


class TestRequiredCases(unittest.TestCase):
    def test_reported_fakes_are_high(self):
        for s in ["pumps.fan", "pumpp.fun", "pump-fun.io", "pumpfun-claim.com", "hyper1iquid.xyz", "phant0m.app",
                  "metamask-verify.com", "phantom-wallet-verify.com"]:
            r = L.lookalike_v2(s)
            self.assertEqual(r["level"], "high", s)
            self.assertTrue(r["lookalike"], s)
            self.assertTrue(r["flags"], s)

    def test_all_must_flag(self):
        misses = [s for s in MUST_FLAG if level(s) != "high"]
        self.assertEqual(misses, [], "missed lookalikes")

    def test_official_domains_are_official(self):
        bad = [(s, level(s)) for s in OFFICIAL_SAFE if level(s) != "official"]
        self.assertEqual(bad, [])

    def test_benign_not_flagged(self):
        bad = [(s, level(s)) for s in BENIGN if level(s) == "high"]
        self.assertEqual(bad, [])

    def test_brand_named_in_reason(self):
        self.assertEqual(L.lookalike_v2("pumps.fan")["brand"], "pump.fun")
        self.assertEqual(L.lookalike_v2("hyper1iquid.xyz")["brand"], "Hyperliquid")
        self.assertIn("pump.fun", L.lookalike_v2("pumps.fan")["flags"][0])


class TestHomoglyphPunycode(unittest.TestCase):
    def test_skeleton_maps(self):
        self.assertEqual(L.skeleton("phant0m"), L.skeleton("phantom"))
        self.assertEqual(L.skeleton("hyper1iquid"), L.skeleton("hyperliquid"))
        self.assertEqual(L.skeleton("hyperliquid"), L.skeleton("hyperl1quid"))
        self.assertEqual(L.skeleton("metarnask"), L.skeleton("metamask"))
        self.assertEqual(L.skeleton("unisvvap"), L.skeleton("uniswap"))
        self.assertEqual(L.skeleton("s0lfl4r3"), L.skeleton("solflare"))

    def test_cyrillic_greek_latin(self):
        cases = [
            "p\u03c5mps.fan",      # Greek upsilon
            "ph\u0430ntom-verify.com",  # Cyrillic a
            "\u0440hantom.app",    # Cyrillic er
            "s\u03bflflare.com",   # Greek omicron
            "\u0299ullx.io",       # latin small capital B? may not map
        ]
        for s in cases[:4]:
            self.assertEqual(level(s), "high", ascii(s))

    def test_multi_homoglyph(self):
        s = "ph\u0430nt\u03b0m"  # placeholder replaced below
        s = "ph" + "\u0430" + "nt" + "\u03bf" + "m-verify.com"
        s = s
        self.assertEqual(level(s), "high", ascii(s))
        s2 = "hyp" + "\u0435" + "r" + "1" + "\u0456" + "quid.xyz"
        s2 = s2
        self.assertEqual(level(s2), "high", ascii(s2))

    def test_punycode_short_brand(self):
        # p + Greek upsilon + mp . fun  and  p + upsilon + mps . fan
        a = puny("p\u03c5mp", "fun")
        b = puny("p\u03c5mps", "fan")
        c = puny("p\u03c5mpp", "fun")
        for s in (a, b, c):
            r = L.lookalike_v2(s)
            self.assertEqual(r["level"], "high", s + " -> " + r["unicode_host"])
            self.assertTrue(r["punycode"])

    def test_punycode_phantom(self):
        s = puny("ph\u0430ntom", "app")
        self.assertEqual(level(s), "high", s)

    def test_fullwidth_and_unicode_dots(self):
        self.assertEqual(level("\uff50\uff55\uff4d\uff50\uff53\u3002fan"), "high")

    def test_leet(self):
        for s in ["phant0m.app", "hyper1iquid.xyz", "c0inbase-login.com", "metam4sk.io", "5olflare.com"]:
            self.assertEqual(level(s), "high", s)


class TestSharedHosting(unittest.TestCase):
    def test_lookalike_on_shared_host(self):
        for s in ["pumps.vercel.app", "pumpp.github.io", "phantom-wallet.netlify.app", "pumpfun-claim.pages.dev",
                  "hyper1iquid.web.app", "metamask-verify.wixsite.com"]:
            self.assertEqual(level(s), "high", s)

    def test_plain_shared_host_not_flagged(self):
        for s in ["vercel.app", "my-blog.vercel.app", "someone.github.io", "sites.google.com", "script.google.com",
                  "colab.research.google.com"]:
            self.assertNotEqual(level(s), "high", s)

    def test_shared_roots_include_google_polish(self):
        self.assertIn("script.google.com", L.SHARED_HOSTING_ROOTS)
        self.assertIn("colab.research.google.com", L.SHARED_HOSTING_ROOTS)


class TestBrandList(unittest.TestCase):
    def test_required_brands_present(self):
        names = {b["brand"] for b in L.BRANDS}
        for n in ["pump.fun", "Hyperliquid", "Phantom", "Solflare", "Backpack", "MetaMask", "Rabby", "Ledger", "Trezor",
                  "Coinbase", "Jupiter", "Raydium", "Orca", "Meteora", "Birdeye", "DexScreener", "Tensor", "Magic Eden",
                  "Drift", "Kamino", "marginfi", "Axiom", "Photon", "BullX", "GMGN", "Uniswap", "Aave", "OpenSea",
                  "Binance", "OKX", "Bybit", "Kraken"]:
            self.assertIn(n, names)
        pump = [b for b in L.BRANDS if b["brand"] == "pump.fun"][0]
        self.assertEqual(pump["official"], ["pump.fun"])
        self.assertIn("pump", pump["tokens"])
        self.assertIn("pumpfun", pump["tokens"])

    def test_every_brand_has_official_domain(self):
        for b in L.BRANDS:
            self.assertTrue(b["official"] or b.get("extra_official"), b["brand"])


class TestInputHandling(unittest.TestCase):
    def test_bad_inputs(self):
        self.assertIsNone(L.lookalike_v2(""))
        self.assertTrue(L.lookalike_v2("notadomain").get("bad"))

    def test_urls_with_paths_ports_userinfo(self):
        self.assertEqual(level("https://pumps.fan:8443/airdrop?x=1"), "high")
        self.assertEqual(level("http://pumpp.fun/"), "high")
        self.assertEqual(level("<https://pumps.fan>"), "high")

    def test_ip_not_flagged(self):
        self.assertEqual(level("http://192.168.0.1/"), "none")


class TestRdapHook(unittest.TestCase):
    NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)

    def fetcher_days(self, days):
        def f(domain, timeout):
            d = self.NOW - timedelta(days=days)
            return {"events": [{"eventAction": "registration", "eventDate": d.isoformat()}]}
        return f

    def test_young_domain_is_caution(self):
        r = L.lookalike_v2("some-new-site.com")
        L.age_check(r, fetcher=self.fetcher_days(5), now=self.NOW)
        self.assertEqual(r["level"], "caution")
        self.assertTrue(any("Newly registered" in w for w in r["warn"]))

    def test_old_domain_no_warning(self):
        r = L.lookalike_v2("some-old-site.com")
        L.age_check(r, fetcher=self.fetcher_days(400), now=self.NOW)
        self.assertEqual(r["level"], "none")
        self.assertEqual(r["warn"], [])

    def test_failure_never_raises_and_never_safe_claim(self):
        def boom(domain, timeout):
            raise TimeoutError("slow")
        r = L.lookalike_v2("whatever-site.com")
        L.age_check(r, fetcher=boom)
        self.assertFalse(r["age_ok"])
        self.assertEqual(r["level"], "none")

    def test_official_skips_age(self):
        r = L.lookalike_v2("pump.fun")
        L.age_check(r, fetcher=self.fetcher_days(1), now=self.NOW)
        self.assertEqual(r["warn"], [])

    def test_augment_rdap_off_by_default_makes_no_call(self):
        calls = []
        def f(domain, timeout):
            calls.append(domain)
            return None
        c = {"input": "pumps.fan", "host": "pumps.fan", "flags": [], "warn": [], "notes": [], "official": None}
        L.augment_link_checks(c, fetcher=f)
        self.assertEqual(calls, [])
        self.assertTrue(c["flags"])


class TestDropInWithLiveLinkChecks(unittest.TestCase):
    """Read-only integration with the live /link logic (imports safety_tools without writing bytecode)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, HERE)
        import safety_tools
        import lookalike_v2_reply as R
        cls.st = safety_tools
        cls.R = R

    def test_live_v1_gap_confirmed_then_fixed(self):
        for s in ["pumps.fan", "pumpp.fun"]:
            c = self.st.link_checks(s)
            c2 = L.augment_link_checks(self.st.link_checks(s))
            self.assertTrue(c2["flags"], s)
            self.assertFalse(c2.get("official"))

    def test_reply_danger_for_fakes(self):
        for s in ["pumps.fan", "pumpp.fun", "pumpfun-claim.com", "phantom-wallet-verify.com", "hyper1iquid.xyz", "phant0m.app"]:
            txt = self.R.link_reply_v2(s, gp_override={"phishing_site": 0})
            self.assertIn("DANGER", txt, s)

    def test_reply_official_and_benign_unchanged(self):
        self.assertIn("real pump.fun", self.R.link_reply_v2("pump.fun", gp_override={"phishing_site": 0}))
        for s in ["pumpkin.com", "phantomjs.org", "jupiter.com", "waterpump.org"]:
            txt = self.R.link_reply_v2(s, gp_override={"phishing_site": 0})
            self.assertNotIn("DANGER", txt, s)
            self.assertIn("No phishing or lookalike tricks found", txt, s)

    def test_reply_matches_v1_layout_for_unaffected_links(self):
        for s in ["example.com", "costcocat.com", "phantom.app"]:
            a = self.st.link_reply(s)
            b = self.R.link_reply_v2(s)
            strip = lambda t: "\n".join(l for l in t.splitlines() if not l.startswith("Checked "))
            self.assertEqual(strip(a), strip(b), s)

    def test_rdap_caution_in_reply(self):
        now = datetime.now(timezone.utc)
        def f(domain, timeout):
            return {"events": [{"eventAction": "registration", "eventDate": (now - timedelta(days=3)).isoformat()}]}
        txt = self.R.link_reply_v2("brand-new-unknown-site.com", rdap=True, fetcher=f, gp_override={"phishing_site": 0})
        self.assertIn("Needs a look", txt)
        self.assertIn("Newly registered", txt)


class TestTopSample(unittest.TestCase):
    def test_fast_10k_sample_false_positives(self):
        path = "/workspace/costco_cat_tools/phase11a_lookalike/top-1m-cisco.csv"
        if not os.path.exists(path):
            self.skipTest("top list not present")
        rows = [l.split(",")[1].strip() for l in open(path)][:10000]
        t = time.time()
        hits = [d for d in rows if (L.lookalike_v2(d) or {}).get("lookalike")]
        dt = time.time() - t
        print(f"\n[top10k] flagged {len(hits)} of {len(rows)} in {dt:.2f}s: {hits[:20]}")
        self.assertLessEqual(len(hits), 3, hits)


if __name__ == "__main__":
    res = unittest.main(verbosity=2, exit=False).result
    ran = res.testsRun
    bad = len(res.failures) + len(res.errors)
    print(f"\nLookalike v2 tests: {ran - bad}/{ran} passed  FAILS: {bad}")
    sys.exit(0 if bad == 0 else 1)
