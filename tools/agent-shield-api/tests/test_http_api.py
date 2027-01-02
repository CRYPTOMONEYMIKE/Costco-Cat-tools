#!/usr/bin/env python3
"""Live local HTTP integration tests for the Agent Shield API.

Starts the real server on 127.0.0.1 on a free port and calls every endpoint over HTTP.
Network-backed tools (peg, solname, lendhealth) use live public read-only sources.
"""
import http.client
import json
import os
import socket
import sys
import threading
import unittest
from urllib.parse import quote

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from shieldapi import server as S  # noqa: E402

SEED = " ".join(["abandon"] * 11 + ["about"])
WALLET = "HQYw7QyYPgx89KpQCPQpMqxacJbMfyyekx6hcTLsR91T"


class ApiCase(unittest.TestCase):
    rate_limit = 1000
    max_body = 8192
    fetch = False

    @classmethod
    def setUpClass(cls):
        cls.srv = S.make_server("127.0.0.1", 0, max_body=cls.max_body, rate_limit=cls.rate_limit, rate_window=60,
                                fetch=cls.fetch)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        raw = r.read()
        hdrs = {k.lower(): v for k, v in r.getheaders()}
        c.close()
        try:
            data = json.loads(raw.decode("utf-8")) if raw else None
        except ValueError:
            data = raw
        return r.status, data, hdrs

    def get(self, path, headers=None):
        return self.req("GET", path, headers=headers)

    def post_json(self, path, obj, ctype="application/json"):
        return self.req("POST", path, body=json.dumps(obj).encode(), headers={"Content-Type": ctype})


class EndpointTests(ApiCase):
    def test_bind_localhost(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")

    def test_health(self):
        st, d, h = self.get("/health")
        self.assertEqual(st, 200)
        self.assertEqual(d["service"], "costco-cat-agent-shield")
        self.assertEqual(d["status"], "ok")
        self.assertIn("calls", d["ledger"])
        self.assertEqual(h["content-type"], "application/json; charset=utf-8")
        self.assertEqual(h["x-content-type-options"], "nosniff")
        self.assertNotIn("python", h.get("server", "").lower())

    def test_root(self):
        self.assertEqual(self.get("/")[0], 200)

    def test_openapi(self):
        st, d, _ = self.get("/openapi.json")
        self.assertEqual(st, 200)
        self.assertEqual(d["openapi"], "3.0.3")
        for p in ("/health", "/v1/caller/{handle}", "/v1/token/{query}", "/v1/ask", "/v1/botcheck",
                  "/v1/solname/{name_or_wallet}", "/v1/peg", "/v1/peg/{ticker_or_mint}",
                  "/v1/lendhealth/{public_wallet}", "/openapi.json"):
            self.assertIn(p, d["paths"])

    def test_caller(self):
        st, d, _ = self.get("/v1/caller/belemradio")
        self.assertEqual(st, 200)
        self.assertTrue(d["found"])
        st, d, _ = self.get("/v1/caller/%40belemradio")
        self.assertTrue(d["found"])
        st, d, _ = self.get("/v1/caller/nobody_here_zz")
        self.assertEqual(st, 200)
        self.assertFalse(d["found"])

    def test_caller_bad(self):
        st, d, _ = self.get("/v1/caller/" + quote("bad handle!"))
        self.assertEqual(st, 400)
        self.assertEqual(d["error"]["code"], "bad_handle")
        self.assertEqual(self.get("/v1/caller/")[0], 404)

    def test_token(self):
        st, d, _ = self.get("/v1/token/%24PQC")
        self.assertEqual(st, 200)
        self.assertTrue(d["found"])
        st, d, _ = self.get("/v1/token/DoHoFUfQsY5tKdeiPQhbeLit64WXoxNsvmhcB4Ctpump")
        self.assertTrue(d["found"])

    def test_ask(self):
        st, d, _ = self.get("/v1/ask?q=" + quote("is belemradio reliable?"))
        self.assertEqual(st, 200)
        self.assertIn("CALLER LEDGER: belemradio", d["answer"])
        self.assertEqual(d["data"]["intent"], "caller")
        st, d, _ = self.get("/v1/ask")
        self.assertEqual(st, 400)

    def test_botcheck(self):
        st, d, _ = self.post_json("/v1/botcheck", {"input": "guaranteed 10% daily AI trading bot"})
        self.assertEqual(st, 200)
        self.assertEqual(d["result"]["band"], "High")

    def test_botcheck_bad_requests(self):
        self.assertEqual(self.get("/v1/botcheck")[0], 405)
        self.assertEqual(self.req("POST", "/v1/botcheck", body="input=x",
                                  headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.req("POST", "/v1/botcheck", body=b"{not json",
                                  headers={"Content-Type": "application/json"})[0], 400)
        self.assertEqual(self.post_json("/v1/botcheck", {"nope": 1})[0], 400)
        self.assertEqual(self.post_json("/v1/botcheck", {"input": 5})[0], 400)
        self.assertEqual(self.post_json("/v1/botcheck", {"input": ""})[0], 400)

    def test_solname(self):
        st, d, _ = self.get("/v1/solname/bonfida.sol")
        self.assertEqual(st, 200)
        self.assertTrue(d["ok"])
        self.assertEqual(d["result"]["status"], "resolved")
        st, d, _ = self.get("/v1/solname/" + quote("bad name/"))
        self.assertIn(st, (400, 404))

    def test_peg(self):
        st, d, _ = self.get("/v1/peg")
        self.assertEqual(st, 200)
        self.assertEqual(d["kind"], "overview")
        self.assertEqual(len(d["result"]["coins"]), 11)
        st, d, _ = self.get("/v1/peg/USDC")
        self.assertEqual(st, 200)
        self.assertTrue(d["ok"])
        self.assertEqual(self.get("/v1/peg/" + quote("!!!"))[0], 400)

    def test_lendhealth(self):
        st, d, _ = self.get("/v1/lendhealth/" + WALLET)
        self.assertEqual(st, 200)
        self.assertIn(d["result"]["status"], ("ok", "no_borrows"))
        st, d, _ = self.get("/v1/lendhealth/notawallet")
        self.assertEqual(st, 400)
        self.assertEqual(d["error"]["code"], "bad_wallet")

    def test_not_found_and_methods(self):
        st, d, _ = self.get("/v1/unknown")
        self.assertEqual(st, 404)
        self.assertEqual(d["error"]["code"], "not_found")
        for m in ("PUT", "DELETE", "PATCH"):
            st, d, h = self.req(m, "/health")
            self.assertEqual(st, 405)
            self.assertEqual(d["error"]["code"], "method_not_allowed")
        self.assertEqual(self.req("POST", "/v1/caller/belemradio", body=b"{}",
                                  headers={"Content-Type": "application/json"})[0], 405)

    def test_body_cap(self):
        big = json.dumps({"input": "a" * 20000}).encode()
        st, d, _ = self.req("POST", "/v1/botcheck", body=big, headers={"Content-Type": "application/json"})
        self.assertEqual(st, 413)
        self.assertEqual(d["error"]["code"], "body_too_large")
        # server still healthy afterwards
        self.assertEqual(self.get("/health")[0], 200)

    def test_uri_too_long(self):
        self.assertEqual(self.get("/v1/caller/" + "a" * 5000)[0], 414)

    def test_cors(self):
        _, _, h = self.get("/health", headers={"Origin": "https://costcocat.com"})
        self.assertEqual(h.get("access-control-allow-origin"), "https://costcocat.com")
        _, _, h = self.get("/health", headers={"Origin": "https://www.costcocat.com"})
        self.assertEqual(h.get("access-control-allow-origin"), "https://www.costcocat.com")
        _, _, h = self.get("/health", headers={"Origin": "https://evil.example"})
        self.assertNotIn("access-control-allow-origin", h)
        st, _, h = self.req("OPTIONS", "/v1/botcheck", headers={"Origin": "https://costcocat.com"})
        self.assertEqual(st, 204)
        self.assertIn("POST", h.get("access-control-allow-methods", ""))

    def test_secret_rejected_everywhere(self):
        q = quote(SEED)
        paths = ["/v1/caller/" + q, "/v1/token/" + q, "/v1/ask?q=" + q, "/v1/solname/" + q, "/v1/peg/" + q,
                 "/v1/lendhealth/" + q]
        for p in paths:
            st, d, _ = self.get(p)
            self.assertEqual(st, 400, p)
            self.assertEqual(d["error"]["code"], "secret_input_refused", p)
            self.assertNotIn("abandon", json.dumps(d))
        for s in (SEED, "a" * 64, "5" * 88):
            st, d, _ = self.post_json("/v1/botcheck", {"input": s})
            self.assertEqual(st, 400)
            self.assertEqual(d["error"]["code"], "secret_input_refused")

    def test_errors_have_no_trace(self):
        st, d, _ = self.get("/v1/caller/" + quote("bad handle!"))
        txt = json.dumps(d)
        self.assertNotIn("Traceback", txt)
        self.assertNotIn(".py", txt)


class RateLimitTests(ApiCase):
    rate_limit = 5

    def test_rate_limit(self):
        codes = [self.get("/openapi.json")[0] for _ in range(5)]
        self.assertEqual(codes, [200] * 5)
        st, d, h = self.get("/openapi.json")
        self.assertEqual(st, 429)
        self.assertEqual(d["error"]["code"], "rate_limited")
        self.assertIn("retry-after", h)


class RawSocketTests(ApiCase):
    def test_chunked_rejected(self):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        s.sendall(b"POST /v1/botcheck HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                  b"Transfer-Encoding: chunked\r\n\r\n2\r\n{}\r\n0\r\n\r\n")
        data = s.recv(4000).decode()
        s.close()
        self.assertIn("411", data.split("\r\n")[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
