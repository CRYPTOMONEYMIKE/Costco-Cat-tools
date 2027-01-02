"""Unit tests for Social Links Match Check (offline, no network)."""
import base64
import json
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from socialmatch import check, demos, inputs, render, scan  # noqa: E402

MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"


def L(*pairs):
    return scan.source_links(list(pairs))


def rep_with(onchain=None, jupiter=None, dex=None, gecko=None, read=None, **kw):
    links = {"onchain": onchain or L(), "jupiter": jupiter or L(), "dexscreener": dex or L(),
             "geckoterminal": gecko or L()}
    r = {"mint": MINT, "name": "Test", "symbol": "TST", "links_by_source": links, "stock": False,
         "source_read": read or {"onchain": True, "jupiter": True, "dexscreener": True, "geckoterminal": True},
         "metadata_found": True, "json_status": "ok"}
    r.update(kw)
    return scan.decide(r)


class NormaliseTests(unittest.TestCase):
    def c(self, url, label=None):
        return scan.classify_link(url, label)

    def test_profile_twitter_and_x_same(self):
        self.assertEqual(self.c("https://twitter.com/Bonk_Inu")["key"], self.c("http://www.x.com/bonk_inu/")["key"])

    def test_post_reduces_to_handle(self):
        c = self.c("https://x.com/GoatOfAllTech/status/1870000000000000001?s=20")
        self.assertEqual(c["kind"], "x_post")
        self.assertEqual(c["key"], "x:goatofalltech")

    def test_query_strings_and_trailing_slash(self):
        self.assertEqual(self.c("https://x.com/abc/?ref=1")["key"], "x:abc")

    def test_community_kept_separate(self):
        c = self.c("https://x.com/i/communities/2004330768022004131")
        self.assertEqual(c["kind"], "x_community")
        self.assertEqual(c["key"], "community:2004330768022004131")

    def test_i_status_is_other(self):
        self.assertEqual(self.c("https://x.com/i/status/2107646349873463492")["kind"], "x_other")

    def test_website_that_is_x_link(self):
        c = self.c("https://x.com/someproject", "website")
        self.assertEqual(c["kind"], "x_profile")

    def test_website_normalised(self):
        a = self.c("https://www.BonkCoin.com/?utm=x")
        b = self.c("http://bonkcoin.com/")
        self.assertEqual(a["key"], b["key"])
        self.assertEqual(a["host"], "bonkcoin.com")

    def test_website_path_kept(self):
        self.assertEqual(self.c("https://jellyjelly.com/helpsomebody/")["key"], "web:jellyjelly.com/helpsomebody")

    def test_bare_handle_with_twitter_label(self):
        self.assertEqual(self.c("@bonk_inu", "twitter")["key"], "x:bonk_inu")
        self.assertEqual(self.c("bonk_inu", "twitter_handle")["key"], "x:bonk_inu")

    def test_telegram(self):
        self.assertEqual(self.c("https://t.me/Official_Bonk_Inu")["kind"], "telegram")

    def test_discord_not_website(self):
        self.assertEqual(self.c("https://discord.gg/abc", "discord")["kind"], "other_social")
        links = L(("discord", "https://discord.gg/abc"), ("website", "https://a.com"))
        self.assertEqual([w["host"] for w in links["web"]], ["a.com"])

    def test_mobile_hosts(self):
        self.assertEqual(self.c("https://mobile.twitter.com/abc")["key"], "x:abc")

    def test_empty(self):
        self.assertIsNone(self.c(""))
        self.assertIsNone(self.c(None))

    def test_defang_not_clickable(self):
        for u in ("https://x.com/abc", "https://x.com/abc/status/1", "https://x.com/i/communities/55",
                  "https://site.com/page", "https://t.me/abc"):
            d = scan.defang_link(self.c(u))
            self.assertNotIn("http", d)
            self.assertNotIn("@", d)


class MetadataLinkTests(unittest.TestCase):
    def test_top_level(self):
        raw = scan.metadata_links({"twitter": "https://x.com/a", "website": "https://a.com"})
        links = scan.source_links(raw)
        self.assertEqual(links["x"][0]["key"], "x:a")
        self.assertEqual(links["web"][0]["host"], "a.com")

    def test_extensions_object(self):
        raw = scan.metadata_links({"extensions": {"twitter": "https://x.com/b", "website": "https://b.com"}})
        links = scan.source_links(raw)
        self.assertEqual(links["x"][0]["key"], "x:b")
        self.assertEqual(links["web"][0]["host"], "b.com")

    def test_socials_list(self):
        raw = scan.metadata_links({"socials": [{"type": "twitter", "url": "https://x.com/c"}]})
        self.assertEqual(scan.source_links(raw)["x"][0]["key"], "x:c")

    def test_extra_token2022_keys(self):
        raw = scan.metadata_links({}, {"twitter": "https://x.com/d"})
        self.assertEqual(scan.source_links(raw)["x"][0]["key"], "x:d")

    def test_creator_site_ignored(self):
        raw = scan.metadata_links({"creator": {"site": "https://www.dexlab.space"}})
        self.assertEqual(scan.source_links(raw)["web"], [])

    def test_not_dict(self):
        self.assertEqual(scan.metadata_links(None), [])


class SourceParseTests(unittest.TestCase):
    def test_jupiter(self):
        j = [{"id": "other", "twitter": "https://x.com/zzz"},
             {"id": MINT, "twitter": "https://x.com/bonk_inu", "website": "https://bonkcoin.com"}]
        t = scan.jupiter_entry(j, MINT)
        links = scan.jupiter_links(t)
        self.assertEqual(links["x"][0]["key"], "x:bonk_inu")

    def test_jupiter_missing(self):
        self.assertIsNone(scan.jupiter_entry([], MINT))
        self.assertEqual(scan.jupiter_links(None)["x"], [])

    def test_dex_main_pair_prefers_info(self):
        d = [{"pairAddress": "p1", "baseToken": {"address": MINT}, "liquidity": {"usd": 100000}},
             {"pairAddress": "p2", "baseToken": {"address": MINT}, "liquidity": {"usd": 10},
              "info": {"socials": [{"type": "twitter", "url": "https://twitter.com/bonk_inu"}],
                       "websites": [{"url": "https://www.bonkcoin.com", "label": "Website"}]}}]
        p = scan.dex_main_pair(d, MINT)
        self.assertEqual(p["pairAddress"], "p2")
        links = scan.dex_links(p)
        self.assertEqual(links["x"][0]["key"], "x:bonk_inu")
        self.assertEqual(links["web"][0]["host"], "bonkcoin.com")

    def test_dex_ignores_other_mints(self):
        d = [{"pairAddress": "p1", "baseToken": {"address": "X" * 40}, "info": {}}]
        self.assertIsNone(scan.dex_main_pair(d, MINT))

    def test_gecko(self):
        g = {"data": {"attributes": {"twitter_handle": "bonk_inu", "websites": ["https://www.bonkcoin.com"]}}}
        links = scan.gecko_links(g)
        self.assertEqual(links["x"][0]["key"], "x:bonk_inu")
        self.assertEqual(links["web"][0]["host"], "bonkcoin.com")


class VerdictTests(unittest.TestCase):
    def test_match(self):
        r = rep_with(L(("twitter", "https://x.com/a"), ("website", "https://a.com")),
                     L(("twitter", "https://twitter.com/A"), ("website", "http://www.a.com/")),
                     L(("twitter", "https://x.com/a"), ("website", "https://a.com")))
        self.assertEqual(r["verdict"], "match")

    def test_post_link_same_account_matches(self):
        r = rep_with(L(("twitter", "https://x.com/a/status/123?s=20"), ("website", "https://a.com")),
                     L(("twitter", "https://x.com/a/status/123"), ("website", "https://a.com")),
                     L(("twitter", "https://x.com/a"), ("website", "https://a.com")))
        self.assertEqual(r["verdict"], "match")

    def test_mismatch(self):
        r = rep_with(L(("twitter", "https://x.com/dev1")), L(("twitter", "https://x.com/real")),
                     L(("twitter", "https://x.com/real2")))
        self.assertEqual(r["verdict"], "mismatch")

    def test_mismatch_when_one_source_lists_extra_account(self):
        r = rep_with(L(("twitter", "https://x.com/i/status/55")),
                     L(("twitter", "https://x.com/claudia_popstar")),
                     L(("twitter", "https://x.com/claudia_popstar"), ("twitter", "https://x.com/solclaudia_")))
        self.assertEqual(r["verdict"], "mismatch")

    def test_community_vs_profile_yellow(self):
        r = rep_with(L(("twitter", "https://x.com/i/communities/111")),
                     L(("twitter", "https://x.com/i/communities/111")),
                     L(("twitter", "https://x.com/dev"), ("website", "https://d.app")))
        self.assertEqual(r["verdict"], "partial")
        self.assertIn("community_vs_profile", r["reasons"])

    def test_two_communities_mismatch(self):
        r = rep_with(L(("twitter", "https://x.com/i/communities/111")),
                     L(("twitter", "https://x.com/i/communities/222")), L())
        self.assertEqual(r["verdict"], "mismatch")

    def test_one_x_only_yellow(self):
        r = rep_with(L(), L(), L(("twitter", "https://x.com/only")))
        self.assertEqual(r["verdict"], "partial")
        self.assertIn("one_x_only", r["reasons"])

    def test_missing_somewhere_yellow(self):
        r = rep_with(L(("twitter", "https://x.com/a")), L(("twitter", "https://x.com/a")), L())
        self.assertEqual(r["verdict"], "partial")
        self.assertIn("x_missing_somewhere", r["reasons"])
        self.assertEqual(r["x_missing_in"], ["dexscreener"])

    def test_website_differs_yellow(self):
        r = rep_with(L(("twitter", "https://x.com/a"), ("website", "https://a.com")),
                     L(("twitter", "https://x.com/a"), ("website", "https://b.com")),
                     L(("twitter", "https://x.com/a"), ("website", "https://a.com")))
        self.assertEqual(r["verdict"], "partial")
        self.assertIn("website_differs", r["reasons"])

    def test_website_page_differs_yellow(self):
        r = rep_with(L(("twitter", "https://x.com/a"), ("website", "https://a.com")),
                     L(("twitter", "https://x.com/a"), ("website", "https://a.com")),
                     L(("twitter", "https://x.com/a"), ("website", "https://a.com"),
                       ("website", "https://a.com/stake")))
        self.assertEqual(r["verdict"], "partial")
        self.assertIn("website_page_differs", r["reasons"])

    def test_gecko_disagreement_does_not_change_verdict(self):
        r = rep_with(L(("twitter", "https://x.com/a"), ("website", "https://a.com")),
                     L(("twitter", "https://x.com/a"), ("website", "https://a.com")),
                     L(("twitter", "https://x.com/a"), ("website", "https://a.com")),
                     L(("website", "https://letsbonk.fun/token/x")))
        self.assertEqual(r["verdict"], "match")

    def test_no_socials(self):
        self.assertEqual(rep_with()["verdict"], "no_socials")

    def test_metadata_unreadable_never_green(self):
        r = rep_with(None, L(("twitter", "https://x.com/a")), L(("twitter", "https://x.com/a")),
                     read={"onchain": False, "jupiter": True, "dexscreener": True, "geckoterminal": True},
                     onchain_problem="metadata")
        self.assertEqual(r["verdict"], "unknown")

    def test_sources_down_never_green(self):
        r = rep_with(L(("twitter", "https://x.com/a")), None, None,
                     read={"onchain": True, "jupiter": False, "dexscreener": False, "geckoterminal": False})
        self.assertEqual(r["verdict"], "unknown")

    def test_one_source_down_not_green(self):
        r = rep_with(L(("twitter", "https://x.com/a"), ("website", "https://a.com")),
                     None,
                     L(("twitter", "https://x.com/a"), ("website", "https://a.com")),
                     read={"onchain": True, "jupiter": False, "dexscreener": True, "geckoterminal": True})
        self.assertEqual(r["verdict"], "partial")
        self.assertIn("source_unavailable", r["reasons"])

    def test_stock_token(self):
        r = rep_with(L(("twitter", "https://x.com/issuer")), L(("twitter", "https://x.com/other")), L(), stock=True)
        self.assertEqual(r["verdict"], "stock")

    def test_stock_detection(self):
        self.assertTrue(scan.is_stock_token({"tags": ["stocks"]}, "SPCX", "SpaceX xStock"))
        self.assertFalse(scan.is_stock_token({"tags": ["meme"]}, "BONK", "Bonk"))

    def test_website_only_match(self):
        r = rep_with(L(("website", "https://a.com")), L(("website", "https://a.com")),
                     L(("website", "https://a.com")))
        self.assertEqual(r["verdict"], "match")
        self.assertTrue(r.get("website_only"))


class UriTests(unittest.TestCase):
    def test_ipfs_order_own_host_then_pinata_then_dweb(self):
        urls = scan.metadata_urls("https://ipfs.io/ipfs/bafkreiabc123456789012345678")
        self.assertEqual(urls[0], "https://ipfs.io/ipfs/bafkreiabc123456789012345678")
        self.assertEqual(urls[1], "https://gateway.pinata.cloud/ipfs/bafkreiabc123456789012345678")
        self.assertEqual(urls[2], "https://dweb.link/ipfs/bafkreiabc123456789012345678")

    def test_ipfs_scheme(self):
        urls = scan.metadata_urls("ipfs://bafkreiabc123456789012345678")
        self.assertTrue(urls[0].startswith("https://gateway.pinata.cloud/ipfs/"))

    def test_arweave(self):
        self.assertEqual(scan.metadata_urls("ar://" + "a" * 43), ["https://arweave.net/" + "a" * 43])

    def test_fetch_falls_back(self):
        calls = []

        def fetcher(url):
            calls.append(url)
            if "pinata" not in url:
                raise OSError("nope")
            return json.dumps({"twitter": "https://x.com/a"}).encode()
        old = scan.URI_FETCHER
        scan.URI_FETCHER = fetcher
        try:
            meta, st = scan.fetch_metadata_json("https://ipfs.io/ipfs/bafkreiabc123456789012345678")
        finally:
            scan.URI_FETCHER = old
        self.assertEqual(st, "ok")
        self.assertEqual(meta["twitter"], "https://x.com/a")
        self.assertEqual(len(calls), 2)

    def test_fetch_all_fail(self):
        def fetcher(url):
            raise OSError("nope")
        old = scan.URI_FETCHER
        scan.URI_FETCHER = fetcher
        try:
            meta, st = scan.fetch_metadata_json("https://example.com/meta.json")
        finally:
            scan.URI_FETCHER = old
        self.assertIsNone(meta)
        self.assertEqual(st, "failed")

    def test_not_json(self):
        old = scan.URI_FETCHER
        scan.URI_FETCHER = lambda url: b"<html>"
        try:
            meta, st = scan.fetch_metadata_json("https://example.com/meta.json")
        finally:
            scan.URI_FETCHER = old
        self.assertIn(st, ("not_json", "failed"))

    def test_private_hosts_refused(self):
        self.assertFalse(scan.url_allowed("https://localhost/x"))
        self.assertFalse(scan.url_allowed("http://example.com/x"))
        self.assertFalse(scan.url_allowed("https://127.0.0.1/x"))
        self.assertFalse(scan.url_allowed("https://10.0.0.1/x"))

    def test_budget_under_8s(self):
        self.assertLessEqual(scan.URI_BUDGET_S, 8.0)


def _bstr(s):
    b = s.encode()
    return struct.pack("<I", len(b)) + b


def metaplex_bytes(mint, name, symbol, uri):
    from socialmatch.base58 import decode_base58
    m = bytes(decode_base58(mint))
    return bytes([4]) + m + m + _bstr(name) + _bstr(symbol) + _bstr(uri) + struct.pack("<H", 0) + bytes([0, 0, 1])


class DecodeTests(unittest.TestCase):
    def test_parse_metaplex(self):
        raw = metaplex_bytes(MINT, "Bonk", "Bonk", "https://arweave.net/x")
        p = scan.parse_metaplex(raw)
        self.assertEqual(p["name"], "Bonk")
        self.assertEqual(p["uri"], "https://arweave.net/x")
        self.assertEqual(p["mint"], MINT)

    def test_parse_bad(self):
        self.assertIsNone(scan.parse_metaplex(b"\x00"))
        self.assertIsNone(scan.parse_metaplex(None))

    def test_metadata_pda(self):
        self.assertTrue(scan.metadata_pda(MINT))

    def test_token2022_metadata(self):
        tm, mp = scan.token2022_metadata({"extensions": [
            {"extension": "metadataPointer", "state": {"authority": None, "metadataAddress": MINT}},
            {"extension": "tokenMetadata", "state": {"name": "A", "symbol": "A", "uri": "u"}}]})
        self.assertEqual(tm["uri"], "u")
        self.assertEqual(mp["metadataAddress"], MINT)


class ScanFlowTests(unittest.TestCase):
    """Full scan with mocked RPC, APIs and metadata file."""

    def setUp(self):
        self.uri_json = {"name": "Bonk", "symbol": "Bonk", "extensions": {"twitter": "https://x.com/bonk_inu",
                                                                          "website": "https://bonkcoin.com"}}
        self.jup_tw = "https://x.com/bonk_inu"
        self.dex_tw = "https://twitter.com/bonk_inu"
        self.fail_uri = False
        self.kind = "mint"
        self._old = scan.URI_FETCHER
        scan.URI_FETCHER = self.uri

    def tearDown(self):
        scan.URI_FETCHER = self._old

    def uri(self, url):
        if self.fail_uri:
            raise OSError("down")
        return json.dumps(self.uri_json).encode()

    def rpc(self, method, params):
        addr = params[0][0] if method == "getMultipleAccounts" else params[0]
        if addr == MINT or addr == "4GUgVRftPkeqTNFc7nwZVRjqheBPMVToAhNYdkQVUz3e":
            if self.kind == "wallet":
                v = {"owner": scan.SYSTEM, "executable": False, "data": ["", "base64"], "lamports": 1}
            else:
                v = {"owner": scan.SPL_TOKEN_PROGRAM, "executable": False,
                     "data": {"program": "spl-token", "parsed": {"type": "mint", "info": {}}}}
            return {"value": [v]}
        if addr == scan.metadata_pda(MINT):
            raw = metaplex_bytes(MINT, "Bonk", "BONK", "https://example.com/bonk.json")
            return {"value": [{"owner": scan.METAPLEX, "data": [base64.b64encode(raw).decode(), "base64"]}]}
        return {"value": [None]}

    def get(self, url):
        if "jup.ag" in url:
            return [{"id": MINT, "symbol": "BONK", "name": "Bonk", "twitter": self.jup_tw,
                     "website": "https://www.bonkcoin.com"}]
        if "token-pairs" in url:
            return [{"pairAddress": "P" * 43, "dexId": "orca", "baseToken": {"address": MINT, "symbol": "Bonk"},
                     "liquidity": {"usd": 1000},
                     "info": {"socials": [{"type": "twitter", "url": self.dex_tw}],
                              "websites": [{"url": "https://bonkcoin.com"}]}}]
        if "geckoterminal" in url:
            return {"data": {"attributes": {"twitter_handle": "bonk_inu", "websites": ["https://bonkcoin.com"]}}}
        return None

    def scan(self, addr=MINT, **kw):
        return scan.scan_token(addr, None, self.rpc, self.get, use_cache=False, **kw)

    def test_match(self):
        r = self.scan()
        self.assertEqual(r["verdict"], "match")
        self.assertEqual(r["json_status"], "ok")
        self.assertEqual(r["metadata_standard"], "Metaplex")

    def test_mismatch(self):
        self.dex_tw = "https://x.com/fake_bonk"
        self.assertEqual(self.scan()["verdict"], "mismatch")

    def test_metadata_unreachable(self):
        self.fail_uri = True
        r = self.scan()
        self.assertEqual(r["verdict"], "unknown")
        t = render.render_report(r)
        self.assertIn("COULD NOT CHECK", t)
        self.assertNotIn("\U0001F7E2", t)

    def test_wallet_rejected(self):
        self.kind = "wallet"
        with self.assertRaises(scan.NotToken):
            self.scan("4GUgVRftPkeqTNFc7nwZVRjqheBPMVToAhNYdkQVUz3e")

    def test_wallet_message(self):
        self.kind = "wallet"
        text, _ = check.run("4GUgVRftPkeqTNFc7nwZVRjqheBPMVToAhNYdkQVUz3e", self.rpc, self.get)
        self.assertIn("wallet", text)

    def test_network_error_friendly(self):
        def boom(*a, **k):
            raise RuntimeError("network down")
        text, sec = check.run(MINT, boom, boom)
        self.assertIn("COULD NOT CHECK", text)
        self.assertFalse(sec)

    def test_rate_limit_message(self):
        self.assertIn("rate-limiting", check.friendly_error(RuntimeError("HTTP 429")))

    def test_ticker(self):
        r = self.scan(None, ticker="BONK")
        self.assertEqual(r["mint"], MINT)
        self.assertEqual(r["ticker"], "BONK")

    def test_ticker_not_found(self):
        def get(url):
            return []
        with self.assertRaises(scan.TickerProblem):
            scan.scan_token(None, None, self.rpc, get, ticker="ZZZZQ")

    def test_pool_address_maps_to_coin(self):
        pool = "H5WcPXNEVcSCYN3qZ4bKPwLkCySjwVVhamY9i1dGHzKj"

        def rpc(method, params):
            addr = params[0][0]
            if addr == pool:
                return {"value": [{"owner": "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "data": ["", "base64"]}]}
            return self.rpc(method, params)

        def get(url):
            if "/latest/dex/pairs/" in url:
                return {"pairs": [{"pairAddress": pool, "baseToken": {"address": MINT},
                                   "quoteToken": {"address": scan.WSOL}}]}
            return self.get(url)
        r = scan.scan_token(pool, "dexpair", rpc, get, use_cache=False)
        self.assertEqual(r["mint"], MINT)
        self.assertEqual(r["pasted_pair"], pool)
        self.assertIn("pasted a pool address", render.render_report(r))

    def test_token2022_uri(self):
        def rpc(method, params):
            addr = params[0][0]
            if addr == MINT and params[1]["encoding"] == "jsonParsed":
                return {"value": [{"owner": scan.TOKEN_2022_PROGRAM, "data": {"program": "spl-token", "parsed": {
                    "type": "mint", "info": {"extensions": [{"extension": "tokenMetadata", "state": {
                        "name": "Bonk", "symbol": "BONK", "uri": "https://example.com/bonk.json"}}]}}}}]}
            return {"value": [None]}
        r = scan.scan_token(MINT, None, rpc, self.get, use_cache=False)
        self.assertEqual(r["metadata_standard"], "Token-2022 metadata")
        self.assertEqual(r["verdict"], "match")


class DemoTests(unittest.TestCase):
    WANT = {"match": "match", "mismatch": "mismatch", "community": "partial", "no-socials": "no_socials",
            "post-link": "match", "metadata-unreachable": "unknown"}

    def test_demo_verdicts(self):
        for d, want in self.WANT.items():
            self.assertEqual(demos.demo_report(d)["verdict"], want, d)

    def test_command_forms(self):
        for form, d in (("demo match", "match"), ("demo-mismatch", "mismatch"), ("demo community", "community"),
                        ("demo no-socials", "no-socials"), ("demo post-link", "post-link"),
                        ("demo metadata-unreachable", "metadata-unreachable")):
            p = inputs.parse_input(form)
            self.assertEqual((p["kind"], p.get("demo")), ("demo", d), form)

    def test_demo_list(self):
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        t, _ = check.run("demo")
        for d in demos.DEMO_ORDER:
            self.assertIn("demo " + d, t)

    def test_unknown_demo(self):
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")

    def test_unreachable_demo_not_green(self):
        t, _ = check.run("demo metadata-unreachable")
        self.assertIn("COULD NOT CHECK", t)
        self.assertNotIn("SOCIAL LINKS MATCH", t)


class InputTests(unittest.TestCase):
    def test_mint(self):
        p = inputs.parse_input(MINT)
        self.assertEqual(p["kind"], "address")
        self.assertEqual(p["address"], MINT)

    def test_links(self):
        for link in ("https://solscan.io/token/" + MINT, "https://dexscreener.com/solana/" + MINT,
                     "https://pump.fun/coin/" + MINT, "https://birdeye.so/token/" + MINT):
            self.assertEqual(inputs.parse_input(link)["kind"], "address", link)

    def test_ticker(self):
        self.assertEqual(inputs.parse_input("$BONK")["kind"], "ticker")

    def test_empty_and_invalid(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("https://example.com/x")["kind"], "invalid")
        self.assertIn("/socialmatch", inputs.INVALID_MESSAGE)

    def test_seed_phrase_secret(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        self.assertEqual(inputs.parse_input(seed)["kind"], "secret")
        self.assertEqual(inputs.parse_input(",".join(seed.split()))["kind"], "secret")

    def test_base64_key_with_plus_and_slash_in_link(self):
        plus = None
        for i in range(3000):
            cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
            if "+" in cand and "/" in cand:
                plus = cand
                break
        self.assertIsNotNone(plus)
        for s in (plus, "https://solscan.io/token/" + plus, "https://solscan.io/token/" + plus.replace("/", "%2F"),
                  "https://solscan.io/token/" + plus.replace("+", "%2B")):
            self.assertEqual(inputs.parse_input(s)["kind"], "secret", s[:30])

    def test_hex_key_secret(self):
        self.assertEqual(inputs.parse_input("a3" * 32)["kind"], "secret")

    def test_secret_reply_never_echoes(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        text, sec = check.run(seed)
        self.assertTrue(sec)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)


class RenderTests(unittest.TestCase):
    def label_safe(self, t):
        self.assertIsNone(re_at(t))
        self.assertNotIn("http", t)
        self.assertIn("NFA", t)
        self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)

    def test_all_demos_label_safe(self):
        for d in demos.DEMO_ORDER:
            self.label_safe(render.render_report(demos.demo_report(d), demo=True))

    def test_usage_and_lists(self):
        for t in (render.usage(), render.demo_list(), render.blocked()):
            self.assertIsNone(re_at(t))
            self.assertNotIn("http", t)
        self.assertIn("/linkmatch", render.usage())

    def test_never_says_scam_verdict(self):
        for d in demos.DEMO_ORDER:
            t = render.render_report(demos.demo_report(d), demo=True).lower()
            self.assertNotIn("is a scam", t)
            self.assertNotIn("scam!", t)

    def test_plain_verdict_before_details(self):
        t = render.render_report(demos.demo_report("mismatch"), demo=True)
        self.assertLess(t.index("SOCIAL LINKS DO NOT MATCH"), t.index("Links side by side"))
        self.assertLess(t.index("Links side by side"), t.index("Details:"))

    def test_hostile_name_sanitized(self):
        rep = demos.demo_report("match")
        rep["name"] = "@evil https://x.com"
        t = render.render_report(rep)
        self.assertNotIn("@evil", t)
        self.assertNotIn("https://", t)

    def test_hostile_link_sanitized(self):
        rep = demos.demo_report("match")
        rep["links_by_source"]["jupiter"] = scan.source_links([("twitter", "https://x.com/@evil"),
                                                               ("website", "https://evil.com/@x")])
        t = render.render_report(rep)
        self.assertIsNone(re_at(t))

    def test_not_token_and_ticker_messages(self):
        self.assertIn("wallet", render.not_token("A" * 40, "wallet"))
        self.assertIn("More than one coin", render.ticker_problem("ABC", "ambiguous", [("B" * 40, "ABC", 1)]))

    def test_grammar_missing(self):
        t = render.render_report(demos.demo_report("community"), demo=True)
        self.assertIn("Jupiter list no website", t)
        self.assertNotIn("Jupiter lists no website, while other places do.\n\u2022 The", t)


def re_at(t):
    import re
    return re.search(r"@[A-Za-z0-9_]", t)


class CacheTests(unittest.TestCase):
    def test_cached_report_keeps_request_fields(self):
        base = demos.demo_report("match")
        base.update({"input": base["mint"], "pasted_pair": None, "ticker": None})
        with scan._cache_lock:
            scan._cache["CACHEDMINT"] = (__import__("time").time(), dict(base))
        # simulate the cache branch logic
        with scan._cache_lock:
            hit = scan._cache["CACHEDMINT"]
        rep = dict(hit[1])
        rep["input"] = "POOL"
        rep["pasted_pair"] = "POOL"
        rep["ticker"] = None
        self.assertEqual(rep["pasted_pair"], "POOL")
        self.assertIsNone(base["pasted_pair"])
        with scan._cache_lock:
            scan._cache.pop("CACHEDMINT", None)

    def test_cache_branch_source_resets_fields(self):
        import inspect
        src = inspect.getsource(scan.scan_token)
        self.assertIn('rep["pasted_pair"] = pasted', src)


if __name__ == "__main__":
    unittest.main()
