"""Mocked-network + adversarial tests for Hijacked Front-End Watch."""
import io
import json
import os
import stat
import sys
import tempfile
import unittest
import urllib.parse
from contextlib import redirect_stdout, redirect_stderr

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FW = os.path.join(ROOT, "frontend_watch")
sys.path.insert(0, FW)

from frontend_watch import __main__ as M, collect, diff, net, queue  # noqa: E402

BOOT = {"services": [[["com", "org", "xyz"], ["https://rdap.verisign.com/com/v1/"]],
                     [["app"], ["https://pubapi.registry.google/rdap/"]]]}


def rdap_doc(registrar="Example Registrar", rid="111", ns=("a.ns.example.com", "b.ns.example.com"),
             status=("client transfer prohibited",)):
    return {"entities": [{"roles": ["registrar"], "vcardArray": ["vcard", [["fn", {}, "text", registrar]]],
                          "publicIds": [{"type": "IANA Registrar ID", "identifier": rid}]}],
            "nameservers": [{"ldhName": n} for n in ns], "status": list(status),
            "events": [{"eventAction": "last changed", "eventDate": "2026-01-01T00:00:00Z"}]}


class FakeNet:
    """Mock of fetch_json / tls_probe."""

    def __init__(self):
        self.dns = {}      # (name, type) -> (rcode, [(type, data)])
        self.rdap = {}     # domain -> doc | 404 | Exception
        self.tls = {}      # host -> summary | Exception
        self.calls = []
        self.boot_fail = False

    def set_dns(self, name, rtype, values, rcode=0, cnames=()):
        ans = [(collect.TYPE_NUM[rtype], v) for v in values] + [(5, c) for c in cnames]
        self.dns[(name, rtype)] = (rcode, ans)

    def default_domain(self, d, reg=None):
        reg = reg or collect.registrable(d)
        self.set_dns(d, "A", ["1.2.3.4"])
        self.set_dns(d, "AAAA", [])
        self.set_dns(d, "CNAME", [])
        self.set_dns(reg, "NS", ["a.ns.example.com.", "b.ns.example.com."])
        self.rdap[reg] = rdap_doc()
        self.tls[d] = {"status": "ok", "issuer_org": "CA One", "issuer_cn": "CA1", "subject_cn": d,
                       "san": [d], "not_after": "x", "fingerprint_sha256": "f"}

    def fetch(self, url, allowed):
        self.calls.append(url)
        u = urllib.parse.urlsplit(url)
        if url == collect.IANA_BOOTSTRAP:
            if self.boot_fail:
                raise net.FetchError("network", "down")
            return 200, BOOT
        if u.hostname in net.DOH_HOSTS:
            q = urllib.parse.parse_qs(u.query)
            name, rtype = q["name"][0], q["type"][0]
            if u.hostname == "dns.google" and getattr(self, "google_down", False):
                raise net.FetchError("timeout", "t")
            rcode, ans = self.dns.get((name, rtype), (0, []))
            return 200, {"Status": rcode, "Answer": [{"name": name, "type": t, "data": d} for t, d in ans]}
        dom = u.path.rsplit("/", 1)[-1]
        r = self.rdap.get(dom)
        if isinstance(r, Exception):
            raise r
        if r == 404 or r is None:
            return 404, None
        return 200, r

    def tls_probe(self, host):
        r = self.tls.get(host)
        if isinstance(r, Exception):
            raise r
        return r or {"status": "error", "reason": "none"}

    def collector(self):
        return collect.Collector(fetch=self.fetch, tls=self.tls_probe)


class TestNetGuard(unittest.TestCase):
    allowed = net.DOH_HOSTS | net.BOOTSTRAP_HOSTS | {"rdap.verisign.com"}

    def res(self, mapping):
        return lambda h: mapping.get(h, ["8.8.8.8"])

    def test_ok(self):
        host, ips = net.check_url("https://dns.google/resolve?name=x", self.allowed, resolver=self.res({}))
        self.assertEqual(host, "dns.google")

    def test_proxy_range_allowed_only_post_dns_for_allowlisted(self):
        net.check_url("https://rdap.verisign.com/com/v1/", self.allowed, resolver=self.res({"rdap.verisign.com": ["198.18.0.8"]}))
        with self.assertRaises(net.BlockedURL):
            net.check_url("https://evil.example/x", self.allowed, resolver=self.res({"evil.example": ["198.18.0.8"]}))

    def test_noncanonical_and_literal_rejected(self):
        for u in ["https://0x7f000001/", "https://2130706433/", "https://127.1/", "https://0177.0.0.1/",
                  "https://127.0.0.1/", "https://198.18.0.8/", "https://[::1]/", "https://[::ffff:127.0.0.1]/",
                  "https://8.8.8.8/", "https://0x7f.1/"]:
            with self.assertRaises(net.BlockedURL, msg=u):
                net.check_url(u, self.allowed | {u}, resolver=self.res({}))

    def test_private_resolution_rejected(self):
        for ip in ["127.0.0.1", "10.0.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "::1", "fc00::1"]:
            with self.assertRaises(net.BlockedURL, msg=ip):
                net.check_url("https://dns.google/", self.allowed, resolver=self.res({"dns.google": [ip]}))
        with self.assertRaises(net.BlockedURL):
            net.check_url("https://dns.google/", self.allowed, resolver=self.res({"dns.google": ["8.8.8.8", "10.0.0.5"]}))

    def test_scheme_port_userinfo_allowlist(self):
        for u in ["http://dns.google/", "https://dns.google:8443/", "https://a@dns.google/", "https://example.com/",
                  "https://localhost/", "file:///etc/passwd"]:
            with self.assertRaises(net.BlockedURL, msg=u):
                net.check_url(u, self.allowed, resolver=self.res({}))

    def test_redirect_to_blocked_host_rejected(self):
        def transport(url, host, timeout, accept):
            return 302, {"location": "https://169.254.169.254/latest"}, b""
        with self.assertRaises(net.BlockedURL):
            net.fetch_json("https://dns.google/x", self.allowed, resolver=self.res({}), transport=transport)

        def transport2(url, host, timeout, accept):
            return 302, {"location": "https://evil.example/"}, b""
        with self.assertRaises(net.BlockedURL):
            net.fetch_json("https://dns.google/x", self.allowed, resolver=self.res({}), transport=transport2)

    def test_redirect_ok_and_404(self):
        def transport(url, host, timeout, accept):
            if "start" in url:
                return 301, {"location": "https://cloudflare-dns.com/end"}, b""
            return 200, {}, b'{"Status": 0}'
        st, d = net.fetch_json("https://dns.google/start", self.allowed, resolver=self.res({}), transport=transport)
        self.assertEqual((st, d), (200, {"Status": 0}))
        st, d = net.fetch_json("https://dns.google/x", self.allowed, resolver=self.res({}),
                               transport=lambda *a: (404, {}, b""))
        self.assertEqual((st, d), (404, None))

    def test_tls_probe_guard(self):
        with self.assertRaises(net.BlockedURL):
            net.tls_probe("127.0.0.1")
        with self.assertRaises(net.BlockedURL):
            net.tls_probe("jup.ag", resolver=lambda h: ["10.0.0.1"])
        with self.assertRaises(net.BlockedURL):
            net.tls_probe("bad host!")
        out = net.tls_probe("jup.ag", resolver=lambda h: ["198.18.0.5"], connector=lambda h: {"status": "ok"})
        self.assertEqual(out["status"], "ok")


class TestCollectAndDiff(unittest.TestCase):
    def snap(self, fake, d="uniswap.org"):
        return fake.collector().snapshot({"domain": d})

    def test_registrable(self):
        self.assertEqual(collect.registrable("app.uniswap.org"), "uniswap.org")
        self.assertEqual(collect.registrable("app.hyperliquid.xyz"), "hyperliquid.xyz")
        self.assertEqual(collect.registrable("jup.ag"), "jup.ag")

    def test_snapshot_fields(self):
        f = FakeNet(); f.default_domain("uniswap.org")
        s = self.snap(f)
        self.assertFalse(s["partial"])
        self.assertEqual(s["rdap"]["registrar"], "Example Registrar")
        self.assertEqual(s["dns"]["NS"], ["a.ns.example.com", "b.ns.example.com"])
        self.assertEqual(s["tls"]["issuer_org"], "CA One")

    def test_no_change(self):
        f = FakeNet(); f.default_domain("uniswap.org")
        a = self.snap(f); b = self.snap(f)
        self.assertEqual(diff.compare(a, b), [])

    def test_registrar_takeover(self):
        f = FakeNet(); f.default_domain("uniswap.org")
        a = self.snap(f)
        f.rdap["uniswap.org"] = rdap_doc(registrar="Other Registrar", rid="999")
        b = self.snap(f)
        kinds = {x["kind"]: x for x in diff.compare(a, b)}
        self.assertIn("registrar_change", kinds)
        self.assertEqual(kinds["registrar_change"]["severity"], "critical")

    def test_nameserver_takeover(self):
        f = FakeNet(); f.default_domain("uniswap.org")
        a = self.snap(f)
        f.set_dns("uniswap.org", "NS", ["ns1.evil-dns.net", "ns2.evil-dns.net"])
        f.rdap["uniswap.org"] = rdap_doc(ns=("ns1.evil-dns.net", "ns2.evil-dns.net"))
        b = self.snap(f)
        kinds = {x["kind"]: x for x in diff.compare(a, b)}
        self.assertEqual(kinds["dns_nameserver_change"]["severity"], "critical")
        self.assertEqual(kinds["rdap_nameserver_change"]["severity"], "critical")

    def test_cname_drift(self):
        f = FakeNet(); f.default_domain("app.uniswap.org")
        f.set_dns("app.uniswap.org", "CNAME", ["good.cdn.net"])
        a = self.snap(f, "app.uniswap.org")
        f.set_dns("app.uniswap.org", "CNAME", ["evil.host.net"])
        b = self.snap(f, "app.uniswap.org")
        self.assertIn("cname_change", {x["kind"] for x in diff.compare(a, b)})

    def test_tls_changes(self):
        f = FakeNet(); f.default_domain("uniswap.org")
        a = self.snap(f)
        f.tls["uniswap.org"] = dict(f.tls["uniswap.org"], issuer_org="Other CA", san=["other.example"])
        b = self.snap(f)
        kinds = {x["kind"]: x for x in diff.compare(a, b)}
        self.assertIn("tls_issuer_change", kinds)
        self.assertEqual(kinds["tls_san_change"]["severity"], "high")
        f.tls["uniswap.org"] = {"status": "cert_invalid", "error": "hostname mismatch"}
        c = self.snap(f)
        self.assertIn("tls_cert_invalid", {x["kind"] for x in diff.compare(a, c)})

    def test_lock_removed_and_nxdomain(self):
        f = FakeNet(); f.default_domain("uniswap.org")
        a = self.snap(f)
        f.rdap["uniswap.org"] = rdap_doc(status=())
        f.set_dns("uniswap.org", "A", [], rcode=3)
        b = self.snap(f)
        kinds = {x["kind"] for x in diff.compare(a, b)}
        self.assertIn("registry_lock_removed", kinds)
        self.assertIn("dns_nxdomain", kinds)

    def test_failed_source_is_partial_not_false_alarm(self):
        f = FakeNet(); f.default_domain("uniswap.org")
        a = self.snap(f)
        f.rdap["uniswap.org"] = net.FetchError("timeout", "t")
        f.tls["uniswap.org"] = net.FetchError("timeout", "t")
        b = self.snap(f)
        self.assertTrue(b["partial"])
        self.assertEqual(b["rdap"]["status"], "error")
        self.assertEqual(diff.compare(a, b), [])

    def test_unsupported_tld_partial(self):
        f = FakeNet(); f.default_domain("jup.ag")
        s = self.snap(f, "jup.ag")
        self.assertEqual(s["rdap"]["status"], "unsupported")
        self.assertTrue(s["partial"])

    def test_doh_fallback_to_cloudflare(self):
        f = FakeNet(); f.default_domain("uniswap.org"); f.google_down = True
        s = self.snap(f)
        self.assertEqual(s["coverage"]["dns"]["A"], "ok")
        self.assertTrue(any("cloudflare-dns.com" in c for c in f.calls))

    def test_bootstrap_failure(self):
        f = FakeNet(); f.default_domain("uniswap.org"); f.boot_fail = True
        s = self.snap(f)
        self.assertEqual(s["rdap"]["status"], "unavailable")
        self.assertTrue(s["partial"])


class TestQueue(unittest.TestCase):
    def test_dedupe(self):
        with tempfile.TemporaryDirectory() as d:
            q = os.path.join(d, "q.jsonl")
            recs = [{"dedupe_key": "a", "x": 1}, {"dedupe_key": "b", "x": 2}, {"dedupe_key": "a", "x": 3}]
            w, dup = queue.append_dedup(q, recs)
            self.assertEqual((len(w), dup), (2, 1))
            w, dup = queue.append_dedup(q, recs)
            self.assertEqual((len(w), dup), (0, 3))
            with open(q) as f:
                self.assertEqual(len(f.read().splitlines()), 2)
            self.assertEqual(stat.S_IMODE(os.stat(q).st_mode), 0o600)

    def test_corrupt_line_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            q = os.path.join(d, "q.jsonl")
            with open(q, "w") as f:
                f.write("not json\n" + json.dumps({"dedupe_key": "a"}) + "\n")
            w, dup = queue.append_dedup(q, [{"dedupe_key": "a"}])
            self.assertEqual((len(w), dup), (0, 1))


class TestCLI(unittest.TestCase):
    def run_cli(self, argv, fake):
        args = M.build_parser().parse_args(argv)
        return M.run(args, collector=fake.collector())

    def setup_env(self, d):
        wl = os.path.join(d, "watchlist.json")
        with open(wl, "w") as f:
            json.dump({"domains": ["uniswap.org", "jup.ag"]}, f)
        return wl, os.path.join(d, "state")

    def test_full_flow(self):
        f = FakeNet(); f.default_domain("uniswap.org"); f.default_domain("jup.ag")
        with tempfile.TemporaryDirectory() as d:
            wl, st = self.setup_env(d)
            code, res = self.run_cli(["--check", "--watchlist", wl, "--state-dir", st], f)
            self.assertEqual(code, 3)  # no baseline yet
            code, res = self.run_cli(["--init-baseline", "--watchlist", wl, "--state-dir", st], f)
            self.assertEqual(res["domains"], 2)
            self.assertTrue(os.path.exists(os.path.join(st, "baselines.json")))
            code, res = self.run_cli(["--check", "--watchlist", wl, "--state-dir", st], f)
            self.assertEqual((code, res["alert_count"]), (0, 0))
            f.rdap["uniswap.org"] = rdap_doc(registrar="Evil Registrar", rid="666")
            code, res = self.run_cli(["--dry-run", "--watchlist", wl, "--state-dir", st, "--json"], f)
            self.assertEqual(code, 1)
            self.assertEqual(res["alert_count"], 1)
            qp = os.path.join(st, "private_review_queue.jsonl")
            before = ""
            if os.path.exists(qp):
                with open(qp) as fh:
                    before = fh.read()
            code2, _ = self.run_cli(["--dry-run", "--watchlist", wl, "--state-dir", st], f)
            after = ""
            if os.path.exists(qp):
                with open(qp) as fh:
                    after = fh.read()
            self.assertEqual(before, after)
            self.assertNotIn("registrar_change", before)
            for _ in range(3):
                code, res = self.run_cli(["--check", "--watchlist", wl, "--state-dir", st], f)
                self.assertEqual(code, 1)
            with open(os.path.join(st, "private_review_queue.jsonl")) as fh:
                lines = [json.loads(x) for x in fh]
            rc = [x for x in lines if x["kind"] == "registrar_change"]
            self.assertEqual(len(rc), 1)
            self.assertEqual(rc[0]["review_status"], "pending")
            self.assertEqual(len([x for x in lines if x["kind"] == "partial_coverage"]), 1)
            # accepting changes updates baseline so next check is quiet
            code, res = self.run_cli(["--check", "--accept-changes", "--watchlist", wl, "--state-dir", st], f)
            code, res = self.run_cli(["--check", "--watchlist", wl, "--state-dir", st], f)
            self.assertEqual(res["alert_count"], 0)

    def test_json_main_and_usage(self):
        buf = io.StringIO()
        with redirect_stderr(buf), redirect_stdout(buf):
            self.assertEqual(M.main([]), 3)
        f = FakeNet(); f.default_domain("uniswap.org")
        with tempfile.TemporaryDirectory() as d:
            wl, st = self.setup_env(d)
            args = M.build_parser().parse_args(["--init-baseline", "--watchlist", wl, "--state-dir", st, "--only", "uniswap.org"])
            code, res = M.run(args, collector=f.collector())
            json.dumps(res)
            self.assertEqual(res["domains"], 1)
            args = M.build_parser().parse_args(["--check", "--watchlist", wl, "--state-dir", st, "--only", "nope.com"])
            code, res = M.run(args, collector=f.collector())
            self.assertEqual(code, 3)

    def test_watchlist_has_20(self):
        items = collect and M.load_watchlist(os.path.join(FW, "watchlist.json"))
        doms = [i["domain"] for i in items]
        self.assertEqual(len(doms), 20)
        for d in ["jup.ag", "raydium.io", "phantom.app", "across.to", "costcocat.com", "zoom.us", "app.uniswap.org"]:
            self.assertIn(d, doms)

    def test_no_posting_code(self):
        for root, _, files in os.walk(os.path.join(FW, "frontend_watch")):
            for n in files:
                if n.endswith(".py"):
                    with open(os.path.join(root, n)) as fh:
                        src = fh.read().lower()
                    for bad in ["api.telegram.org", "sendmessage", "api.x.com", "twitter.com/2"]:
                        self.assertNotIn(bad, src, n)


if __name__ == "__main__":
    unittest.main()
