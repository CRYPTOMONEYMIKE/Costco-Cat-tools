#!/usr/bin/env python3
"""Unit tests for Name & Logo Change Check (offline; network replaced by fakes)."""
import base64
import hashlib
import json
import os
import struct
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from metacheck import check, demos, inputs, render, scan  # noqa: E402
from metacheck.ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM  # noqa: E402
from metacheck.base58 import decode_base58, encode_base58  # noqa: E402

ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def addr(tag):
    return encode_base58(hashlib.sha256(("metacheck-" + tag).encode()).digest())


MINT = addr("mint")
CREATOR = addr("creator")
OTHER = addr("other")
SYS = scan.SYSTEM


def borsh_str(s, pad):
    b = s.encode()
    b = b + b"\x00" * max(0, pad - len(b))
    return struct.pack("<I", len(b)) + b


def mpl_bytes(ua, mint, name="Test Coin", symbol="TEST", uri="https://ipfs.io/ipfs/bafkreitestcidxxxxxxxxxxxxxxxxxxxx", mutable=True,
              creators=()):
    out = bytes([4]) + (bytes(32) if ua == SYS else decode_base58(ua)) + decode_base58(mint)
    out += borsh_str(name, 32) + borsh_str(symbol, 10) + borsh_str(uri, 200)
    out += struct.pack("<H", 0)
    if creators:
        out += bytes([1]) + struct.pack("<I", len(creators))
        for c in creators:
            out += decode_base58(c) + bytes([1, 100])
    else:
        out += bytes([0])
    out += bytes([0, 1 if mutable else 0])
    return out


class FakeRpc:
    """rpc_transport(method, params) backed by dicts."""

    def __init__(self):
        self.accounts = {}
        self.sigs = {}
        self.txs = {}
        self.calls = []

    def add_mint(self, mint, program="spl", extensions=None, mint_auth=None, freeze=None):
        info = {"decimals": 6, "freezeAuthority": freeze, "isInitialized": True, "mintAuthority": mint_auth,
                "supply": "1000"}
        if extensions is not None:
            info["extensions"] = extensions
        self.accounts[mint] = {"owner": SPL_TOKEN_PROGRAM if program == "spl" else TOKEN_2022_PROGRAM,
                               "executable": False,
                               "data": {"parsed": {"type": "mint", "info": info}, "program": "spl-token"}}

    def add_mpl(self, mint, raw):
        self.accounts[scan.metadata_pda(mint)] = {"owner": scan.METAPLEX, "executable": False,
                                                  "data": [base64.b64encode(raw).decode(), "base64"]}

    def __call__(self, method, params):
        self.calls.append(method)
        if method == "getAccountInfo":
            return {"value": self.accounts.get(params[0])}
        if method == "getSignaturesForAddress":
            return list(self.sigs.get(params[0], []))
        if method == "getTransaction":
            return self.txs.get(params[0])
        raise AssertionError("unexpected rpc " + method)


def fake_get(creator=CREATOR, dev=None):
    def get(url):
        if "rugcheck" in url:
            return {"creator": creator, "tokenMeta": {}}
        if "jup.ag" in url:
            return [{"id": MINT, "dev": dev or creator, "symbol": "TEST"}]
        if "geckoterminal" in url:
            return {"data": {"attributes": {}}}
        if "dexscreener" in url:
            return {"pairs": []}
        return None
    return get


def tx_with(ixs):
    return {"transaction": {"message": {"instructions": ixs}}, "meta": {"innerInstructions": [], "err": None},
            "blockTime": 1797900000}


def mpl_ix(disc, accounts):
    return {"programId": scan.METAPLEX, "accounts": accounts, "data": encode_base58(bytes([disc]) + b"\x00" * 4)}


class TestParsing(unittest.TestCase):
    def test_metaplex_decode(self):
        p = scan.parse_metaplex(mpl_bytes(CREATOR, MINT, mutable=False, creators=[CREATOR]))
        self.assertEqual(p["update_authority"], CREATOR)
        self.assertEqual(p["mint"], MINT)
        self.assertEqual(p["name"], "Test Coin")
        self.assertEqual(p["symbol"], "TEST")
        self.assertFalse(p["is_mutable"])
        self.assertEqual(p["creators"][0]["address"], CREATOR)

    def test_metaplex_rejects_bad(self):
        self.assertIsNone(scan.parse_metaplex(b""))
        self.assertIsNone(scan.parse_metaplex(bytes([1]) + b"\x00" * 100))
        self.assertIsNone(scan.parse_metaplex(mpl_bytes(CREATOR, MINT)[:40]))

    def test_pda_matches_known(self):
        self.assertEqual(scan.metadata_pda("Dz9mQ9NzkBcCsuGPFJ3r1bS4wgqKMHBPiVuniW8Mbonk"),
                         "BHMfPXBpZZnG62EsgUxQHrcEoraFyBmGeJpY8Qxbfqic")
        self.assertEqual(scan.metadata_pda("FThrNpdic79XRV6i9aCWQ2UTp7oRQuCXAgUWtZR2cs42"),
                         "AANwNy5JmKw9p89wZXh4Y8Ztd87DmpiftjicBqxCpjNq")

    def test_token2022_extensions(self):
        tm, mp = scan.token2022_metadata({"extensions": [
            {"extension": "metadataPointer", "state": {"authority": None, "metadataAddress": MINT}},
            {"extension": "tokenMetadata", "state": {"updateAuthority": None, "name": "A", "symbol": "B", "uri": ""}}]})
        self.assertEqual(tm["name"], "A")
        self.assertIsNone(mp["authority"])


class TestUri(unittest.TestCase):
    def test_storage(self):
        self.assertEqual(scan.uri_storage("ipfs://bafkreigh2akiscaildcqabsyg3dfr6chu3fgpregiymsck7e7aqa4s52zyi"), "ipfs")
        self.assertEqual(scan.uri_storage("https://ipfs.io/ipfs/QmYFTvJUVN85XNdyoCxv3rbW17tjWZJ3RuZRissfSvFSZ8"), "ipfs")
        self.assertEqual(scan.uri_storage("https://dbd.mypinata.cloud/ipfs/QmVQRGUa9942TKBpWXC6VEFfBHqMNeuDa4TjxjuDNC8Pj9"), "ipfs")
        self.assertEqual(scan.uri_storage("https://arweave.net/QPC6FYdUn-3V8ytFNuoCS85S2tHAuiDblh6u3CIZLsw"), "arweave")
        self.assertEqual(scan.uri_storage("ar://QPC6FYdUn-3V8ytFNuoCS85S2tHAuiDblh6u3CIZLsw"), "arweave")
        self.assertEqual(scan.uri_storage("https://jellyterminal.fun/m/2is7HzXNGndk"), "web")
        self.assertEqual(scan.uri_storage(""), "none")

    def test_ssrf_blocks(self):
        for u in ("http://example.com/a", "https://127.0.0.1/a", "https://localhost/a", "https://10.1.2.3/a",
                  "https://169.254.169.254/latest", "https://[::1]/a", "https://user:pw@example.com/",
                  "file:///etc/passwd", "https://example.com:8443/"):
            self.assertFalse(scan.url_allowed(u), u)

    def test_links_extracted(self):
        meta = {"website": "https://a.example", "twitter": "https://x.com/abc", "image": "https://img.example/x.png",
                "extensions": {"telegram": "https://t.me/abc", "website": "https://a.example"},
                "links": [{"type": "discord", "url": "https://discord.gg/xyz"}]}
        links = scan.extract_links(meta)
        urls = [u for _l, u in links]
        self.assertIn("https://a.example", urls)
        self.assertIn("https://x.com/abc", urls)
        self.assertIn("https://t.me/abc", urls)
        self.assertIn("https://discord.gg/xyz", urls)
        self.assertNotIn("https://img.example/x.png", urls)
        self.assertEqual(urls.count("https://a.example"), 1)

    def test_defang_and_clean(self):
        self.assertEqual(scan.defang("https://www.Example.com/a"), "hxxps://www[.]Example[.]com/a")
        self.assertNotIn("@", scan.defang("https://x.com/@bob"))
        c = scan.clean_text("Evil\u202e @admin https://bad.example " + "x" * 100, 30)
        self.assertNotIn("@", c)
        self.assertNotIn("\u202e", c)
        self.assertNotIn("https://", c)
        self.assertLessEqual(len(c), 30)

    def test_blocklist(self):
        ps = {"evil.example", "bad.org"}
        self.assertTrue(scan.blocklisted("evil.example", ps))
        self.assertTrue(scan.blocklisted("login.evil.example", ps))
        self.assertTrue(scan.blocklisted("a.b.bad.org", ps))
        self.assertFalse(scan.blocklisted("good.example", ps))
        self.assertFalse(scan.blocklisted("notevil.example", ps))
        self.assertEqual(scan.link_host("https://www.Evil.Example/path"), "evil.example")
        self.assertEqual(scan.link_host("evil.example/x"), "evil.example")


class TestHistoryClassify(unittest.TestCase):
    def test_metaplex_updates(self):
        pda = "PDA"
        for disc, label in ((1, "UpdateMetadataAccount"), (15, "UpdateMetadataAccountV2"), (50, "Update")):
            tx = tx_with([mpl_ix(disc, [pda, CREATOR])])
            self.assertEqual(scan.classify_history_tx(tx, pda, MINT, "metaplex"), [label])

    def test_metaplex_non_updates_ignored(self):
        pda = "PDA"
        for disc in (33, 41, 54, 56, 7):  # create, burn, collect, resize, sign
            tx = tx_with([mpl_ix(disc, [pda])])
            self.assertEqual(scan.classify_history_tx(tx, pda, MINT, "metaplex"), [])

    def test_metaplex_other_account_ignored(self):
        tx = tx_with([mpl_ix(15, ["OTHERPDA"])])
        self.assertEqual(scan.classify_history_tx(tx, "PDA", MINT, "metaplex"), [])

    def test_inner_instruction_counted(self):
        tx = tx_with([])
        tx["meta"]["innerInstructions"] = [{"instructions": [mpl_ix(50, ["PDA"])]}]
        self.assertEqual(scan.classify_history_tx(tx, "PDA", MINT, "metaplex"), ["Update"])

    def test_token2022_update_field(self):
        ix = {"programId": TOKEN_2022_PROGRAM, "accounts": [MINT, CREATOR],
              "data": encode_base58(bytes.fromhex("dde9312db5cadcc8") + b"\x00\x01\x00\x00\x00a")}
        self.assertEqual(scan.classify_history_tx(tx_with([ix]), MINT, MINT, "token2022"), ["Token-2022 UpdateField"])
        ix2 = {"programId": TOKEN_2022_PROGRAM, "accounts": [MINT, CREATOR],
               "data": encode_base58(bytes.fromhex("d7e4a6e45464567b") + b"\x00" * 32)}
        self.assertEqual(scan.classify_history_tx(tx_with([ix2]), MINT, MINT, "token2022"),
                         ["Token-2022 UpdateAuthority"])
        ix3 = {"programId": TOKEN_2022_PROGRAM, "accounts": [MINT], "data": encode_base58(bytes([39, 1]) + b"\x00")}
        self.assertEqual(scan.classify_history_tx(tx_with([ix3]), MINT, MINT, "token2022"), ["MetadataPointer Set"])
        transfer = {"programId": TOKEN_2022_PROGRAM, "accounts": [MINT], "data": encode_base58(bytes([12, 1, 0]))}
        self.assertEqual(scan.classify_history_tx(tx_with([transfer]), MINT, MINT, "token2022"), [])


class ScanCase(unittest.TestCase):
    def setUp(self):
        self.rpc = FakeRpc()
        self._fetch = scan.URI_FETCHER
        scan.URI_FETCHER = lambda url: json.dumps({"name": "Test Coin", "image": "https://img.example/l.png",
                                                   "website": "https://test.example",
                                                   "twitter": "https://x.com/testcoin"}).encode()
        self._phish = dict(scan._phish)
        scan._phish = {"loaded": True, "set": {"scam-drainer.example"}}

    def tearDown(self):
        scan.URI_FETCHER = self._fetch
        scan._phish = self._phish

    def run_scan(self, creator=CREATOR):
        return scan.scan_token(MINT, None, self.rpc, fake_get(creator), use_cache=False)


class TestVerdicts(ScanCase):
    def test_metaplex_immutable_locked(self):
        self.rpc.add_mint(MINT)
        self.rpc.add_mpl(MINT, mpl_bytes(CREATOR, MINT, mutable=False))
        rep = self.run_scan()
        self.assertEqual(rep["verdict"], "locked")
        text = render.render_report(rep)
        self.assertIn("NAME & LOGO LOCKED", text)
        self.assertIn("hxxps://test[.]example", text)
        self.assertNotIn("https://", text)

    def test_metaplex_mutable_creator(self):
        self.rpc.add_mint(MINT)
        self.rpc.add_mpl(MINT, mpl_bytes(CREATOR, MINT, mutable=True))
        rep = self.run_scan()
        self.assertEqual(rep["verdict"], "mutable")
        self.assertEqual(rep["controller_relation"], "creator")
        self.assertIn("The creator wallet", render.render_report(rep))

    def test_metaplex_mutable_other(self):
        self.rpc.add_mint(MINT)
        self.rpc.add_mpl(MINT, mpl_bytes(OTHER, MINT, mutable=True))
        rep = self.run_scan()
        self.assertEqual(rep["verdict"], "mutable")
        self.assertEqual(rep["controller_relation"], "other")
        self.assertIn("different wallet", render.render_report(rep))

    def test_mutable_flag_but_default_authority_locked(self):
        self.rpc.add_mint(MINT)
        self.rpc.add_mpl(MINT, mpl_bytes(SYS, MINT, mutable=True))
        rep = self.run_scan()
        self.assertTrue(rep["locked"])
        self.assertEqual(rep["verdict"], "locked")

    def test_token2022_null_locked(self):
        self.rpc.add_mint(MINT, "token2022", extensions=[
            {"extension": "metadataPointer", "state": {"authority": None, "metadataAddress": MINT}},
            {"extension": "tokenMetadata", "state": {"updateAuthority": None, "name": "J", "symbol": "J",
                                                     "uri": "ipfs://bafkreitest"}}])
        rep = self.run_scan()
        self.assertEqual(rep["verdict"], "locked")
        self.assertEqual(rep["metadata_standard"], "Token-2022 metadata")

    def test_token2022_pointer_authority_still_changeable(self):
        self.rpc.add_mint(MINT, "token2022", extensions=[
            {"extension": "metadataPointer", "state": {"authority": CREATOR, "metadataAddress": MINT}},
            {"extension": "tokenMetadata", "state": {"updateAuthority": None, "name": "J", "symbol": "J",
                                                     "uri": "ipfs://bafkreitest"}}])
        rep = self.run_scan()
        self.assertFalse(rep["locked"])
        self.assertEqual(rep["verdict"], "mutable")

    def test_token2022_update_authority_mutable(self):
        self.rpc.add_mint(MINT, "token2022", extensions=[
            {"extension": "metadataPointer", "state": {"authority": OTHER, "metadataAddress": MINT}},
            {"extension": "tokenMetadata", "state": {"updateAuthority": OTHER, "name": "J", "symbol": "J",
                                                     "uri": "ipfs://bafkreitest"}}])
        rep = self.run_scan()
        self.assertEqual(rep["verdict"], "mutable")
        self.assertEqual(rep["controller_relation"], "other")

    def test_token2022_with_metaplex_metadata(self):
        self.rpc.add_mint(MINT, "token2022")
        self.rpc.add_mpl(MINT, mpl_bytes(CREATOR, MINT, mutable=True))
        rep = self.run_scan()
        self.assertEqual(rep["metadata_standard"], "Metaplex")
        self.assertEqual(rep["program"], "token2022")
        self.assertEqual(rep["verdict"], "mutable")

    def test_no_metadata(self):
        self.rpc.add_mint(MINT)
        rep = self.run_scan()
        self.assertEqual(rep["verdict"], "no_metadata")
        self.assertIn("NO METADATA FOUND", render.render_report(rep))

    def test_locked_but_web_file(self):
        self.rpc.add_mint(MINT)
        self.rpc.add_mpl(MINT, mpl_bytes(CREATOR, MINT, uri="https://example.org/meta.json", mutable=False))
        rep = self.run_scan()
        self.assertEqual(rep["verdict"], "locked")
        self.assertIn("ON-CHAIN NAME LOCKED, BUT THE FILE CAN CHANGE", render.render_report(rep))

    def test_changed_recently(self):
        self.rpc.add_mint(MINT)
        self.rpc.add_mpl(MINT, mpl_bytes(CREATOR, MINT, mutable=True))
        pda = scan.metadata_pda(MINT)
        now = int(time.time())
        self.rpc.sigs[pda] = [{"signature": "s1", "err": None, "blockTime": now - 3600},
                              {"signature": "s2", "err": None, "blockTime": now - 7200}]
        self.rpc.txs["s1"] = tx_with([mpl_ix(15, [pda, CREATOR])])
        self.rpc.txs["s1"]["blockTime"] = now - 3600
        self.rpc.txs["s2"] = tx_with([mpl_ix(33, [pda])])
        rep = self.run_scan()
        self.assertEqual(rep["verdict"], "changed")
        self.assertEqual(len(rep["history"]["changes"]), 1)
        self.assertIn("CHANGED RECENTLY", render.render_report(rep))

    def test_changed_long_ago(self):
        self.rpc.add_mint(MINT)
        self.rpc.add_mpl(MINT, mpl_bytes(CREATOR, MINT, mutable=False))
        pda = scan.metadata_pda(MINT)
        old = int(time.time()) - 200 * 86400
        self.rpc.sigs[pda] = [{"signature": "s1", "err": None, "blockTime": old}]
        self.rpc.txs["s1"] = tx_with([mpl_ix(50, [pda])])
        rep = self.run_scan()
        self.assertEqual(rep["verdict"], "changed")
        self.assertIn("CHANGED AFTER LAUNCH", render.render_report(rep))

    def test_failed_update_not_counted(self):
        self.rpc.add_mint(MINT)
        self.rpc.add_mpl(MINT, mpl_bytes(CREATOR, MINT, mutable=True))
        pda = scan.metadata_pda(MINT)
        self.rpc.sigs[pda] = [{"signature": "s1", "err": {"x": 1}, "blockTime": 1}]
        self.rpc.txs["s1"] = tx_with([mpl_ix(15, [pda])])
        rep = self.run_scan()
        self.assertEqual(rep["verdict"], "mutable")

    def test_risky_link(self):
        scan.URI_FETCHER = lambda url: json.dumps({"website": "https://scam-drainer.example/claim"}).encode()
        self.rpc.add_mint(MINT)
        self.rpc.add_mpl(MINT, mpl_bytes(CREATOR, MINT, mutable=False))
        rep = self.run_scan()
        self.assertEqual(rep["verdict"], "risky_links")
        t = render.render_report(rep)
        self.assertIn("LINKS LOOK RISKY", t)
        self.assertIn("ON THE SCAM SITE LIST", t)
        self.assertNotIn("https://", t)

    def test_json_fetch_failure_still_reports_authority(self):
        def boom(url):
            raise OSError("timeout")
        scan.URI_FETCHER = boom
        self.rpc.add_mint(MINT)
        self.rpc.add_mpl(MINT, mpl_bytes(CREATOR, MINT, mutable=True))
        rep = self.run_scan()
        self.assertEqual(rep["json_status"], "failed")
        self.assertEqual(rep["verdict"], "mutable")
        self.assertIn("links were not checked", render.render_report(rep))

    def test_hostile_metadata_text_sanitized(self):
        scan.URI_FETCHER = lambda url: json.dumps({"name": "@evil", "website": "https://ok.example/@x"}).encode()
        self.rpc.add_mint(MINT)
        self.rpc.add_mpl(MINT, mpl_bytes(CREATOR, MINT, name="@everyone <b>hi</b>", mutable=False))
        t = render.render_report(self.run_scan())
        self.assertNotRegex(t, r"@[A-Za-z0-9_]")
        self.assertNotIn("https://", t)

    def test_wallet_input_rejected(self):
        self.rpc.accounts[OTHER] = {"owner": SYS, "executable": False, "data": ["", "base64"]}
        with self.assertRaises(scan.NotToken):
            scan.scan_token(OTHER, None, self.rpc, fake_get(), use_cache=False)
        t, sec = check.run(OTHER, self.rpc, fake_get())
        self.assertIn("looks like a wallet", t)
        self.assertFalse(sec)

    def test_history_bounded(self):
        self.rpc.add_mint(MINT)
        self.rpc.add_mpl(MINT, mpl_bytes(CREATOR, MINT, mutable=True))
        pda = scan.metadata_pda(MINT)
        self.rpc.sigs[pda] = [{"signature": "s%d" % i, "err": None, "blockTime": 100 - i} for i in range(200)]
        for i in range(200):
            self.rpc.txs["s%d" % i] = tx_with([])
        rep = self.run_scan()
        self.assertLessEqual(rep["history"]["checked"], scan.HIST_TX_CAP)
        self.assertIn("older history not checked", render.render_report(rep))


class TestInputsAndDemos(unittest.TestCase):
    def test_demos(self):
        want = {"immutable": "NAME & LOGO LOCKED", "mutable-dev": "CAN STILL BE CHANGED",
                "mutable-other": "different wallet", "token2022-null": "NAME & LOGO LOCKED",
                "changed": "CHANGED RECENTLY"}
        for d, w in want.items():
            t, sec = check.run("demo " + d)
            self.assertIn(w, t, d)
            self.assertIn("DEMO", t)
            self.assertFalse(sec)
            self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)
        self.assertIn("demo immutable", check.run("demo")[0])
        self.assertIn("demo immutable", check.run("demo nope")[0])

    def test_usage(self):
        t, _ = check.run("")
        self.assertIn("/metacheck", t)
        self.assertIn("Alias: /namechange", t)

    def test_secrets_refused(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        for s in (seed, ",".join(seed.split()), base64.b64encode(bytes(range(64))).decode(), "a3" * 32):
            t, sec = check.run(s)
            self.assertTrue(sec, s[:12])
            self.assertIn("STOP", t)
            self.assertNotIn(s[:20], t)

    def test_public_inputs_ok(self):
        self.assertEqual(inputs.parse_input(MINT)["kind"], "address")
        self.assertEqual(inputs.parse_input("https://dexscreener.com/solana/" + MINT)["kind"], "address")
        self.assertEqual(inputs.parse_input("https://solscan.io/token/" + MINT)["kind"], "address")
        self.assertEqual(inputs.parse_input("$BONK")["kind"], "ticker")
        self.assertEqual(inputs.parse_input("https://example.com/claim")["kind"], "invalid")

    def test_render_label_safe_all_demos(self):
        for d in demos.DEMO_ORDER:
            t = render.render_report(demos.demo_report(d), demo=True)
            self.assertNotIn("http://", t)
            self.assertNotIn("https://", t)
            self.assertIn("NFA", t)


if __name__ == "__main__":
    unittest.main()
