#!/usr/bin/env python3
"""Automated tests for the Costco Cat Safety Lab (#6).

Run:  python3 test_safety_lab.py            (mocked tests + live read-only checks)
      SAFETY_LAB_SKIP_LIVE=1 python3 test_safety_lab.py   (mocked only)

Starts the server in-process on a free localhost port and stops it cleanly at the end.
"""
import json, os, re, sys, threading, time, unittest, urllib.request, urllib.error, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["SAFETY_LAB_QUIET"] = "1"
import server  # noqa: E402

ST = server.ST
CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
CREATOR = "GPSn5yrQYnXfpWBi4jNLPkihzE92SuJtick6uL2o12a7"
SKIP_LIVE = os.environ.get("SAFETY_LAB_SKIP_LIVE") == "1"
_BW = ["sc" + "am\\w*", "r" + "ug", "r" + "ugs", "r" + "ugged", "r" + "ugpull\\w*", "fr" + "aud\\w*", "paid " + "shill\\w*", "av" + "oid\\w*"]
BANNED = re.compile("(?i)\\b(" + "|".join(_BW) + ")\\b")

SRV = None; PORT = None; BASE = None
CALLS = {}

def setUpModule():
    global SRV, PORT, BASE
    SRV = server.make_server("127.0.0.1", 0)
    PORT = SRV.server_address[1]; BASE = f"http://127.0.0.1:{PORT}"
    threading.Thread(target=SRV.serve_forever, daemon=True).start()

def tearDownModule():
    SRV.shutdown(); SRV.server_close()

def req(path, method="GET", headers=None):
    r = urllib.request.Request(BASE + path, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=120) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()

def jget(path, headers=None):
    s, h, b = req(path, headers=headers)
    return s, h, json.loads(b)

def q(s): return urllib.parse.quote(s, safe="")

# ---------------- mocks ----------------
MOCK_DEV = {"mint": CCAT, "creator": CREATOR, "rc_ok": True, "jup_ok": True, "symbol": "CCAT", "name": "Costco Cat",
            "earlier_listed": 0, "earlier_dead": 0, "creator_history_flag": False, "risk_names": [], "dev_mints": None,
            "dev_migrations": None, "launchpad": "Meteora", "creator_balance_pct": 0.38, "earlier_sample": [], "total_launches_est": 0}
MOCK_TRAP = {"mint": CCAT, "gp_ok": True, "rpc_ok": True, "program": None, "is2022": False, "extensions": [], "traps": [],
             "notes": [], "fee_bps": None, "trusted": False, "permanent_delegate": None, "hook": None}
IMPOSTER = "7CCeK4AZJQUxipj7vqGRo8d6pg6NDGiP1XMCdALFV5Bj"

def count(name):
    def deco(fn):
        def wrap(*a, **k):
            CALLS[name] = CALLS.get(name, 0) + 1
            return fn(*a, **k)
        return wrap
    return deco

@count("dev_info")
def m_dev_info(mint):
    d = dict(MOCK_DEV); d["mint"] = mint; return d

@count("trap_info")
def m_trap_info(mint): return dict(MOCK_TRAP)

@count("gather_twins")
def m_gather(query):
    toks = {CCAT: {"mint": CCAT, "symbol": "CCAT", "name": "Costco Cat", "created": 1758400000.0, "liq": 50000.0},
            IMPOSTER: {"mint": IMPOSTER, "symbol": "CCAT", "name": "Costco Cat", "created": 1760000000.0, "liq": 10.0}}
    ccat = ST.is_ccat_query(query) or (query == IMPOSTER)
    if not ccat:
        toks = {IMPOSTER: {"mint": IMPOSTER, "symbol": query.lstrip("$").upper(), "name": "Other", "created": 1760000000.0, "liq": 10.0}}
    return "CCAT", "Costco Cat", (query if ST.SOL_MINT.match(query) else None), {"toks": toks, "sources": ["Jupiter"], "ccat": ccat}

@count("goplus_phishing")
def m_gp(url): return {"phishing_site": 0}

@count("wallet_info")
def m_wallet(addr):
    return {"addr": addr, "balance_ok": True, "lamports": 1_500_000_000, "spl_ok": True, "t22_ok": True, "errors": [], "kind": "wallet",
            "spl_count": 3, "t22_count": 0, "accounts": 3, "empty_count": 1, "empty_lamports": 2_039_280, "empty_other_closer": 0,
            "delegates": [], "held": 2, "dust": [], "spam": [], "normal": 2, "native_accounts": 0, "jup_ok": True}

@count("bundle_info")
def m_bundle(mint):
    return {"mint": mint, "rc_ok": True, "jup_ok": True, "supply": 1e9, "creator": CREATOR, "symbol": "CCAT", "launchpad": "Meteora",
            "created": None, "holders": 61, "top10_pct": 15.6, "creator_pct": 0.38, "insider_networks": 0, "insider_wallets": 0,
            "insider_now_pct": 0.0, "risk_names": [], "launch_checked": True, "window_txs": 2, "early_tx_read": 2,
            "early_buyers": [], "early_count": 0, "early_pct": 0, "early_now_pct": None, "elapsed": 0.5}

PATCH = {"dev_info": m_dev_info, "trap_info": m_trap_info, "gather_twins": m_gather, "goplus_phishing": m_gp,
         "wallet_info": m_wallet, "bundle_info": m_bundle, "jup_token": lambda m: {},
         "dev_reply": lambda m, *a: "🕵️ Dev Detective mock\n✅ ok", "twins_reply": lambda x: "👯 Copycat Checker mock\n✅ ok",
         "link_reply": lambda x: "🔗 Link Check mock\n✅ ok", "wallet_reply": lambda x: "👛 Wallet Health Check\n\n✅ ok\n\nDetails:\n• SOL balance: 1.5 SOL",
         "bundle_reply": lambda m, *a: "📦 Launch Bundle X-Ray mock\n✅ ok",
         "resolve": lambda a, *x: (a, None) if ST.SOL_MINT.match(a) else ((CCAT, None) if a.upper().lstrip("$") == "CCAT" else (None, "Couldn't find a Solana token."))}
ORIG = {}

class MockedBase(unittest.TestCase):
    def setUp(self):
        for k, v in PATCH.items():
            ORIG.setdefault(k, getattr(ST, k)); setattr(ST, k, v)
        server.CACHE.clear(); CALLS.clear()
        server.LIMITER = server.RateLimiter(20, 20)
    def tearDown(self):
        for k, v in ORIG.items(): setattr(ST, k, v)

class TestHealthAndStatic(MockedBase):
    def test_health(self):
        s, h, j = jget("/api/health")
        self.assertEqual(s, 200); self.assertTrue(j["ok"]); self.assertTrue(j["read_only"]); self.assertFalse(j["wallet_connect"])
        self.assertEqual(j["official_ccat_ca"], CCAT); self.assertEqual(j["cache_ttl_s"], 300); self.assertEqual(j["rate_limit_per_min"], 20)
        self.assertEqual(len(j["endpoints"]), 6)

    def test_static_pages(self):
        for p in ("/", "/index.html", "/safety-lab", "/static/app.js", "/styles.css", "/app.js"):
            s, h, b = req(p)
            self.assertEqual(s, 200, p)
        s, h, b = req("/")
        self.assertIn("text/html", h["Content-Type"])
        s, h, b = req("/app.js"); self.assertIn("javascript", h["Content-Type"])

    def test_static_traversal_blocked(self):
        for p in ("/../server.py", "/static/../../server.py", "/%2e%2e/server.py", "/data/engine_cache.json"):
            s, h, b = req(p)
            self.assertEqual(s, 404, p)
            self.assertNotIn(b"import", b[:200] if p.endswith("server.py") else b"")

    def test_unknown_api(self):
        s, h, j = jget("/api/nope")
        self.assertEqual(s, 404); self.assertFalse(j["ok"])

    def test_write_methods_rejected(self):
        for m in ("POST", "PUT", "DELETE", "PATCH"):
            s, h, b = req("/api/dev?ca=" + CCAT, method=m)
            self.assertEqual(s, 405, m)

    def test_cors_headers(self):
        s, h, j = jget("/api/health", headers={"Origin": "https://www.costcocat.com"})
        self.assertEqual(h.get("Access-Control-Allow-Origin"), "https://www.costcocat.com")
        s, h, j = jget("/api/health", headers={"Origin": "https://evil.example"})
        self.assertIsNone(h.get("Access-Control-Allow-Origin"))
        s, h, b = req("/api/dev", method="OPTIONS", headers={"Origin": "https://costcocat.com"})
        self.assertEqual(s, 204); self.assertIn("GET", h.get("Access-Control-Allow-Methods", ""))
        s, h, b = req("/")
        self.assertIn("frame-ancestors", h.get("Content-Security-Policy", ""))
        self.assertEqual(h.get("X-Content-Type-Options"), "nosniff")

class TestEndpointsMocked(MockedBase):
    def test_dev(self):
        s, h, j = jget("/api/dev?ca=" + CCAT)
        self.assertEqual(s, 200); self.assertTrue(j["ok"]); self.assertEqual(j["tool"], "dev")
        self.assertEqual(j["mint"], CCAT); self.assertTrue(j["official_ccat"])
        self.assertTrue(j["summary"]); self.assertTrue(j["details"]); self.assertIn("traps_summary", j)
        self.assertEqual(h.get("X-Cache"), "MISS"); self.assertFalse(j["cached"])
        self.assertIn("checked_at_pt", j); self.assertIn("NFA", j["disclaimer"])

    def test_dev_ticker_resolves(self):
        s, h, j = jget("/api/dev?ca=CCAT")
        self.assertEqual(s, 200); self.assertEqual(j["mint"], CCAT)

    def test_twins_pins_official(self):
        for query in ("CCAT", "$CCAT", "costco cat", IMPOSTER, CCAT):
            server.CACHE.clear()
            s, h, j = jget("/api/twins?q=" + q(query))
            self.assertEqual(s, 200, query); self.assertTrue(j["ccat_query"], query)
            self.assertEqual(j["official"]["mint"], CCAT, query); self.assertTrue(j["official"]["official"])
            self.assertNotIn(CCAT, [r["mint"] for r in j["others"]])
        server.CACHE.clear()
        s, h, j = jget("/api/twins?q=" + IMPOSTER)
        self.assertEqual(j["level"], "danger"); self.assertIn("NOT the official", j["summary"])

    def test_twins_other_ticker(self):
        s, h, j = jget("/api/twins?q=$WIF")
        self.assertEqual(s, 200); self.assertFalse(j["ccat_query"]); self.assertIsNone(j["official"])

    def test_link(self):
        s, h, j = jget("/api/link?url=costcocat.com")
        self.assertEqual(s, 200); self.assertEqual(j["level"], "ok"); self.assertEqual(j["official"], "Costco Cat")
        server.CACHE.clear()
        s, h, j = jget("/api/link?url=" + q("https://phantom-claim-airdrop.xyz/connect"))
        self.assertEqual(s, 200); self.assertEqual(j["level"], "danger"); self.assertIn("Do NOT connect", j["summary"])

    def test_wallet(self):
        s, h, j = jget("/api/wallet?addr=" + CREATOR)
        self.assertEqual(s, 200); self.assertEqual(j["tool"], "wallet")
        self.assertIn("SOL", j["summary"]); self.assertEqual(j["data"]["sol"], "1.5")
        self.assertIn("seed phrase", j["safety_warning"])
        self.assertTrue(any("SOL balance" in d for d in j["details"]))

    def test_bundle(self):
        s, h, j = jget("/api/bundle?ca=" + CCAT)
        self.assertEqual(s, 200); self.assertEqual(j["tool"], "bundle"); self.assertTrue(j["launch_replayed"])
        self.assertTrue(j["summary"]); self.assertTrue(j["details"]); self.assertNotIn("_engine_lines", j)

class TestCache(MockedBase):
    def test_cache_hit(self):
        s, h, j = jget("/api/dev?ca=" + CCAT); self.assertEqual(h.get("X-Cache"), "MISS")
        n = CALLS["dev_info"]
        s, h, j2 = jget("/api/dev?ca=" + CCAT)
        self.assertEqual(h.get("X-Cache"), "HIT"); self.assertTrue(j2["cached"]); self.assertEqual(CALLS["dev_info"], n)
        self.assertEqual(j["summary"], j2["summary"])
        s, h, hj = jget("/api/health"); self.assertGreaterEqual(hj["cache"]["hits"], 1)

    def test_cache_ttl_expiry(self):
        old = server.CACHE.ttl
        try:
            server.CACHE.ttl = 0.4
            jget("/api/bundle?ca=" + CCAT); n = CALLS["bundle_info"]
            s, h, j = jget("/api/bundle?ca=" + CCAT); self.assertEqual(h.get("X-Cache"), "HIT")
            time.sleep(0.6)
            s, h, j = jget("/api/bundle?ca=" + CCAT); self.assertEqual(h.get("X-Cache"), "MISS")
            self.assertEqual(CALLS["bundle_info"], n + 1)
        finally:
            server.CACHE.ttl = old

    def test_errors_not_cached(self):
        s, h, j = jget("/api/dev?ca=notavalid!!"); self.assertEqual(s, 400)
        self.assertEqual(len(server.CACHE.d), 0)

class TestRateLimit(MockedBase):
    def test_rate_limit_enforced(self):
        codes = []
        for i in range(23):
            s, h, b = req("/api/twins?q=CCAT", headers={"X-Forwarded-For": "9.9.9.9"})
            codes.append(s)
        self.assertEqual(codes[:20], [200] * 20)
        self.assertIn(429, codes[20:])
        s, h, b = req("/api/link?url=costcocat.com")
        self.assertEqual(s, 429)
        j = json.loads(b); self.assertFalse(j["ok"]); self.assertIn("wait", j["error"])
        self.assertTrue(int(h.get("Retry-After", "0")) >= 1)

    def test_health_not_limited(self):
        for i in range(25): req("/api/dev?ca=" + CCAT)
        s, h, j = jget("/api/health"); self.assertEqual(s, 200)

    def test_bucket_refill(self):
        rl = server.RateLimiter(per_min=6000, burst=2)   # 100 tokens/sec
        self.assertTrue(rl.allow("a")[0]); self.assertTrue(rl.allow("a")[0]); self.assertFalse(rl.allow("a")[0])
        self.assertTrue(rl.allow("b")[0])                 # other IP unaffected
        time.sleep(0.05); self.assertTrue(rl.allow("a")[0])

class TestValidation(MockedBase):
    def check(self, path, status):
        s, h, j = jget(path)
        self.assertEqual(s, status, (path, j)); self.assertFalse(j["ok"]); self.assertTrue(j.get("error"))
        return j

    def test_missing(self):
        for p in ("/api/dev", "/api/twins", "/api/link", "/api/wallet", "/api/bundle", "/api/dev?ca="):
            self.check(p, 400)

    def test_bad_addresses(self):
        self.check("/api/dev?ca=" + "1" * 40, 400)                  # decodes to < 32 bytes
        self.check("/api/bundle?ca=" + q("<script>alert(1)<\/script>"), 400)
        self.check("/api/wallet?addr=notanaddress", 400)
        self.check("/api/wallet?addr=" + CCAT[:-1] + "0", 400)      # contains 0
        self.check("/api/twins?q=" + q("hello <b>"), 400)
        self.check("/api/dev?ca=" + "A" * 200, 400)

    def test_unknown_ticker(self):
        self.check("/api/dev?ca=ZZZNOTATOKEN", 404)

    def test_seed_phrase_refused_and_not_echoed(self):
        words = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima"
        for p in ("/api/wallet?addr=", "/api/dev?ca=", "/api/bundle?ca=", "/api/twins?q="):
            j = self.check(p + q(words), 400)
            self.assertIn("seed phrase", j["error"]); self.assertNotIn("bravo", json.dumps(j))

    def test_bad_links(self):
        self.check("/api/link?url=" + q("javascript:alert(1)"), 400)
        self.check("/api/link?url=" + q("data:text/html,hi"), 400)
        self.check("/api/link?url=localhost", 400)
        self.check("/api/link?url=" + q("a" * 600), 400)

    def test_control_chars(self):
        self.check("/api/dev?ca=" + q("abc\x00def"), 400)

class TestBannedWordsAndUI(unittest.TestCase):
    def files(self):
        out = []
        for root, dirs, fs in os.walk(HERE):
            dirs[:] = [d for d in dirs if d not in ("data", "__pycache__")]
            for f in fs:
                if f.endswith((".py", ".html", ".js", ".css", ".md", ".txt", ".json")):
                    out.append(os.path.join(root, f))
        return out

    def test_no_banned_words_in_files(self):
        bad = []
        for f in self.files():
            for i, line in enumerate(open(f, encoding="utf-8"), 1):
                if BANNED.search(line): bad.append(f"{os.path.relpath(f, HERE)}:{i}")
        self.assertEqual(bad, [])

    def test_scrub_works(self):
        w = "r" + "ug"
        s = server.scrub(f"a {w} pull, {w}ged, sc" + "am token; see rugcheck.xyz/tokens/x and RugCheck")
        self.assertIsNone(BANNED.search(s.replace("rugcheck.xyz/tokens/x", "")))
        self.assertIn("rugcheck.xyz/tokens/x", s)

    def test_ui_features(self):
        html = open(os.path.join(HERE, "static", "index.html"), encoding="utf-8").read()
        js = open(os.path.join(HERE, "static", "app.js"), encoding="utf-8").read()
        for label in ("Dev Detective", "Copycat Checker", "Link Check", "Wallet Health", "Bundle X-Ray"):
            self.assertIn(label, html)
        self.assertEqual(html.count('role="tab"'), 5)
        self.assertIn("Copy Share Link", html)
        self.assertIn("Try in Telegram (@CostcopussycatCCAT_bot)", html)
        self.assertIn("Read-Only — Never Connect a Wallet • NFA • Not affiliated with Costco Wholesale", html)
        self.assertIn('name="viewport"', html)
        # shareable URL state ?tool=..&q=..
        self.assertIn('p.get("tool")', js); self.assertIn('p.get("q")', js)
        self.assertIn('searchParams.set("tool"', js); self.assertIn('searchParams.set("q"', js)
        self.assertIn("clipboard", js)
        for api in ("/api/dev", "/api/twins", "/api/link", "/api/wallet", "/api/bundle"):
            self.assertIn(api, js)
        self.assertNotIn("wallet-adapter", js + html); self.assertNotIn("connect(", js)

    def test_share_links_served(self):
        for tool in ("dev", "twins", "link", "wallet", "bundle"):
            s, h, b = req(f"/?tool={tool}&q=" + q(CCAT))
            self.assertEqual(s, 200); self.assertIn(b"Costco Cat Safety Lab", b)

@unittest.skipIf(SKIP_LIVE, "live checks skipped")
class TestLiveReadOnly(unittest.TestCase):
    """Real read-only calls to the free public APIs through the live engines."""
    outputs = []

    def setUp(self):
        server.CACHE.clear(); server.LIMITER = server.RateLimiter(50, 50)

    def live(self, path):
        s, h, j = jget(path)
        TestLiveReadOnly.outputs.append((path, s, j))
        self.assertEqual(s, 200, (path, j)); self.assertTrue(j["ok"])
        txt = json.dumps(j, ensure_ascii=False)
        self.assertIsNone(BANNED.search(re.sub(r"(?i)rugcheck\.xyz/\S+", "", txt)), path)
        return j

    def test_live_health(self):
        s, h, j = jget("/api/health"); self.assertEqual(s, 200)

    def test_live_dev(self):
        j = self.live("/api/dev?ca=" + CCAT)
        self.assertEqual(j["mint"], CCAT); self.assertTrue(j["summary"])

    def test_live_twins(self):
        j = self.live("/api/twins?q=$CCAT")
        self.assertEqual(j["official"]["mint"], CCAT); self.assertGreaterEqual(j["others_count"], 1)

    def test_live_link(self):
        j = self.live("/api/link?url=costcocat.com"); self.assertEqual(j["level"], "ok")

    def test_live_wallet(self):
        j = self.live("/api/wallet?addr=" + CREATOR); self.assertIn("SOL", j["summary"])

    def test_live_bundle(self):
        j = self.live("/api/bundle?ca=" + CCAT); self.assertTrue(j["summary"])

if __name__ == "__main__":
    suite_result = unittest.main(verbosity=2, exit=False)
    if TestLiveReadOnly.outputs:
        os.makedirs(os.path.join(HERE, "sample_outputs"), exist_ok=True)
        with open(os.path.join(HERE, "sample_outputs", "live_api_samples.json"), "w", encoding="utf-8") as f:
            json.dump([{"path": p, "status": s, "response": j} for p, s, j in TestLiveReadOnly.outputs], f, ensure_ascii=False, indent=1)
    sys.exit(0 if suite_result.result.wasSuccessful() else 1)
