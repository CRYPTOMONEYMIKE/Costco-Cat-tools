#!/usr/bin/env python3
"""Offline tests for the Receipt Vault web server + holder gate API. Local only, temp DB, test-only code."""
import json
import os
import sys
import tempfile
import threading
import unittest
import http.client
import urllib.parse
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import vault  # noqa: E402
import server  # noqa: E402

BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
PUMP = "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr"
TEST_CODE = "TEST-CODE-ONLY"


def req(url, method="GET", body=None, cookie=None):
    u = urllib.parse.urlparse(url)
    conn = http.client.HTTPConnection(u.hostname, u.port, timeout=10)
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    path = u.path + ("?" + u.query if u.query else "")
    conn.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=headers)
    resp = conn.getresponse()
    out = (resp.status, resp.read().decode(), resp.headers)
    conn.close()
    return out


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="vault_srv_")
        server.DB = os.path.join(cls.tmp, "v.sqlite")
        conn = vault.connect(server.DB)
        vault.ingest_tweet({"id": "11", "text": BONK, "author_id": "3", "username": "old_promo"}, conn=conn)
        vault.ingest_tweet({"id": "12", "text": PUMP, "author_id": "3", "username": "new_promo"}, conn=conn)
        vault.apply_id_lookup({"11": False}, conn=conn)
        conn.close()
        os.environ["CCAT_HOLDER_ACCESS_CODE"] = TEST_CODE
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.base = "http://127.0.0.1:%d" % cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_static_page(self):
        s, body, _ = req(self.base + "/")
        self.assertEqual(s, 200)
        self.assertIn("Receipt Vault", body)
        s, js, _ = req(self.base + "/app.js")
        self.assertEqual(s, 200)
        self.assertNotIn(TEST_CODE, js + body)
        self.assertNotIn("CCAT-DEC26", js + body)
        s, _, _ = req(self.base + "/../vault.py")
        self.assertEqual(s, 404)

    def test_free_view_hides_deleted_and_usernames(self):
        s, body, _ = req(self.base + "/api/vault/free?handle=@new_promo")
        self.assertEqual(s, 200)
        d = json.loads(body)
        self.assertEqual(len(d["receipts"]), 2)
        self.assertNotIn("deleted", body)
        self.assertNotIn("username_history", body)

    def test_holder_locked_then_code_unlock(self):
        s, _, _ = req(self.base + "/api/vault/holder?handle=new_promo")
        self.assertEqual(s, 401)
        s, body, _ = req(self.base + "/api/holder/access-code", "POST", {"code": "WRONG"})
        self.assertEqual(s, 403)
        s, body, hdrs = req(self.base + "/api/holder/access-code", "POST", {"code": TEST_CODE})
        self.assertEqual(s, 200)
        cookie = hdrs.get("Set-Cookie").split(";")[0]
        self.assertIn("HttpOnly", hdrs.get("Set-Cookie"))
        s, body, _ = req(self.base + "/api/vault/session", cookie=cookie)
        self.assertTrue(json.loads(body)["unlocked"])
        s, body, _ = req(self.base + "/api/vault/holder?handle=new_promo", cookie=cookie)
        self.assertEqual(s, 200)
        h = json.loads(body)["holder"]
        self.assertEqual(h["deleted_count"], 1)
        self.assertEqual(h["username_changes"], 1)
        self.assertIn(h["serial_promoter"]["level"], ("low", "medium", "high", "unknown"))
        s, _, _ = req(self.base + "/api/vault/holder?handle=new_promo", cookie=cookie + "x")
        self.assertEqual(s, 401)
        s, _, hdrs = req(self.base + "/api/vault/lock", "POST", {}, cookie=cookie)
        self.assertIn("Max-Age=0", hdrs.get("Set-Cookie"))

    def test_code_disabled_when_env_missing(self):
        old = os.environ.pop("CCAT_HOLDER_ACCESS_CODE")
        try:
            s, _, _ = req(self.base + "/api/holder/access-code", "POST", {"code": ""})
            self.assertEqual(s, 403)
        finally:
            os.environ["CCAT_HOLDER_ACCESS_CODE"] = old

    def test_wallet_signature_flow(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        sk = Ed25519PrivateKey.generate()
        pk_bytes = sk.public_key().public_bytes_raw()

        def b58(b):
            n = int.from_bytes(b, "big")
            out = ""
            while n:
                n, r = divmod(n, 58)
                out = server.B58[r] + out
            return "1" * (len(b) - len(b.lstrip(b"\\x00"))) + out
        pk = b58(pk_bytes)
        s, body, _ = req(self.base + "/api/holder/nonce", "POST", {})
        n = json.loads(body)
        self.assertIn(n["nonce"], n["message"])
        sig = b58(sk.sign(n["message"].encode()))
        os.environ["CCAT_HOLDER_TEST_WALLETS"] = pk
        s, body, hdrs = req(self.base + "/api/holder/verify-wallet", "POST",
                            {"publicKey": pk, "nonce": n["nonce"], "signature": sig})
        self.assertEqual(s, 200, body)
        self.assertIn(server.COOKIE, hdrs.get("Set-Cookie"))
        # replay of the same nonce is refused
        s, _, _ = req(self.base + "/api/holder/verify-wallet", "POST",
                      {"publicKey": pk, "nonce": n["nonce"], "signature": sig})
        self.assertEqual(s, 400)
        # bad signature refused
        s, body, _ = req(self.base + "/api/holder/nonce", "POST", {})
        n2 = json.loads(body)
        bad = b58(sk.sign(b"something else"))
        s, _, _ = req(self.base + "/api/holder/verify-wallet", "POST",
                      {"publicKey": pk, "nonce": n2["nonce"], "signature": bad})
        self.assertEqual(s, 403)
        # valid signature but wallet not in local allowlist -> refused (no holdings check locally)
        os.environ["CCAT_HOLDER_TEST_WALLETS"] = ""
        s, body, _ = req(self.base + "/api/holder/nonce", "POST", {})
        n3 = json.loads(body)
        s, _, _ = req(self.base + "/api/holder/verify-wallet", "POST",
                      {"publicKey": pk, "nonce": n3["nonce"], "signature": b58(sk.sign(n3["message"].encode()))})
        self.assertEqual(s, 403)


if __name__ == "__main__":
    unittest.main(verbosity=2)
