#!/usr/bin/env python3
"""Local server for the X CA History web tool (Phase 1). Standard library only.

Serves web/ and the Receipt Vault API:
  GET  /api/vault/free?handle=H        free archived CA history (never reveals deletions or username history)
  GET  /api/vault/session              {"unlocked": bool}
  GET  /api/vault/holder?handle=H      holder-only deleted receipts, username history, serial-promoter summary (401 if locked)
  POST /api/vault/lock                 clears the unlock cookie
  POST /api/holder/access-code         {"code": "..."}  -> sets unlock cookie when it matches
  POST /api/holder/nonce               -> {"nonce", "message"} for the free off-chain wallet signature
  POST /api/holder/verify-wallet       {"publicKey", "nonce", "signature"(base58)} -> checks the ed25519 signature

These /api/holder/* routes use the same names and payloads as the holder gate on the live gated tools
(wallet-radar, insider-watch, copycat-radar), so when this page is deployed next to that gate it can use it directly.

Holder access code: read from env CCAT_HOLDER_ACCESS_CODE. If it is not set, the code path stays disabled.
Wallet path: the signature proves control of the wallet, but this local server does NOT check $CCAT / NFT holdings
(the live gate does that server-side). It therefore only unlocks wallets listed in env CCAT_HOLDER_TEST_WALLETS
(comma-separated public keys) and refuses everyone else. Never put the access code in web/ files.
Binds to 127.0.0.1 by default.
"""
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
import urllib.parse
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE  # server.py lives in the vault folder
sys.path.insert(0, ROOT)
import vault  # noqa: E402

WEB = os.path.join(ROOT, "web")
DB = os.environ.get("X_CA_VAULT_DB") or vault.DEFAULT_DB
COOKIE = "ccat_vault_holder"
SESSION_SECONDS = 12 * 3600
NONCE_SECONDS = 300
SECRET = secrets.token_bytes(32)
NONCES = {}
FAILS = {}
STATIC = {"/": "index.html", "/index.html": "index.html", "/app.js": "app.js", "/vault_free.json": "vault_free.json"}
TYPES = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8", ".json": "application/json"}
SIGN_MESSAGE = "Costco Cat Holder Verification \u2014 Read-only, 0 SOL, no transaction\nNonce: "

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58decode(s):
    n = 0
    for ch in s:
        i = B58.find(ch)
        if i < 0:
            raise ValueError("bad base58")
        n = n * 58 + i
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    return b"\x00" * (len(s) - len(s.lstrip("1"))) + raw


def _sign(payload):
    return hmac.new(SECRET, payload.encode(), hashlib.sha256).hexdigest()


def make_session():
    exp = str(int(time.time()) + SESSION_SECONDS)
    body = exp + "." + secrets.token_hex(8)
    return body + "." + _sign(body)


def valid_session(value):
    try:
        exp, rnd, sig = (value or "").split(".")
    except ValueError:
        return False
    if not hmac.compare_digest(sig, _sign(exp + "." + rnd)):
        return False
    return int(exp) > time.time()


def verify_ed25519(pubkey_b58, message, sig_b58):
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        pk, sig = b58decode(pubkey_b58), b58decode(sig_b58)
        if len(pk) != 32 or len(sig) != 64:
            return False
        Ed25519PublicKey.from_public_bytes(pk).verify(sig, message.encode("utf-8"))
        return True
    except InvalidSignature:
        return False
    except Exception:
        return False


def free_view(handle):
    conn = vault.connect(DB)
    try:
        h = vault.account_history(handle, conn=conn, live_grade=False)
    finally:
        conn.close()
    recs = []
    for r in h["receipts"]:
        rr = {k: r[k] for k in ("tweet_id", "username_at_time", "tweet_created_at", "text", "cas", "url")}
        rr["status"] = "archived"
        recs.append(rr)
    counts = {"alive": 0, "dead": 0, "rugged": 0, "unknown": 0}
    for g in h["tokens"]:
        counts[g.get("verdict") or "unknown"] += 1
    return {"handle": h["handle"], "known": bool(h["receipts"]), "receipts": recs, "tokens": h["tokens"], "token_counts": counts}


def holder_view(handle):
    conn = vault.connect(DB)
    try:
        h = vault.account_history(handle, conn=conn, live_grade=False)
    finally:
        conn.close()
    return {"handle": h["handle"], "holder": {"deleted_count": h["deleted_count"], "deleted_receipts": h["deleted_receipts"],
                                              "username_history": h["username_history"],
                                              "username_changes": h["username_changes"],
                                              "serial_promoter": vault.serial_promoter_summary(h)}}


class Handler(BaseHTTPRequestHandler):
    server_version = "CCATReceiptVault/1.0"

    def log_message(self, fmt, *args):  # keep logs free of query strings / codes
        sys.stderr.write("%s %s\n" % (self.command, urllib.parse.urlparse(self.path).path))

    def _json(self, code, obj, extra_headers=()):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in extra_headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return {}
        if n <= 0 or n > 8192:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return {}

    def _unlocked(self):
        c = cookies.SimpleCookie()
        try:
            c.load(self.headers.get("Cookie") or "")
        except Exception:
            return False
        return COOKIE in c and valid_session(c[COOKIE].value)

    def _unlock_cookie(self):
        return ("Set-Cookie", "%s=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d" % (COOKIE, make_session(), SESSION_SECONDS))

    def _rate_limited(self):
        ip = self.client_address[0]
        now = time.time()
        tries = [t for t in FAILS.get(ip, []) if now - t < 600]
        FAILS[ip] = tries
        return len(tries) >= 10

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path in STATIC:
            name = STATIC[u.path]
            path = os.path.join(WEB, name)
            if name == "vault_free.json" and not os.path.exists(path):
                return self._json(200, {"accounts": {}})
            if not os.path.exists(path):
                return self._json(404, {"error": "not found"})
            with open(path, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", TYPES.get(os.path.splitext(name)[1], "application/octet-stream"))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == "/api/vault/session":
            return self._json(200, {"unlocked": self._unlocked()})
        if u.path == "/api/vault/free":
            h = vault.normalize_handle((q.get("handle") or [""])[0])
            if not h:
                return self._json(400, {"error": "bad handle"})
            return self._json(200, free_view(h))
        if u.path == "/api/vault/holder":
            if not self._unlocked():
                return self._json(401, {"error": "holder unlock required"})
            h = vault.normalize_handle((q.get("handle") or [""])[0])
            if not h:
                return self._json(400, {"error": "bad handle"})
            return self._json(200, holder_view(h))
        return self._json(404, {"error": "not found"})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/api/vault/lock":
            return self._json(200, {"ok": True}, [("Set-Cookie", COOKIE + "=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")])
        if u.path == "/api/holder/access-code":
            if self._rate_limited():
                return self._json(429, {"ok": False, "message": "Too many tries. Wait a few minutes."})
            expected = os.environ.get("CCAT_HOLDER_ACCESS_CODE") or ""
            code = str(self._body().get("code") or "").strip()
            if expected and code and hmac.compare_digest(code.encode(), expected.encode()):
                return self._json(200, {"ok": True}, [self._unlock_cookie()])
            FAILS.setdefault(self.client_address[0], []).append(time.time())
            return self._json(403, {"ok": False, "message": "That holder access code is not valid."})
        if u.path == "/api/holder/nonce":
            nonce = secrets.token_hex(16) + "." + str(int(time.time() * 1000)) + "." + secrets.token_urlsafe(24)
            NONCES[nonce] = time.time()
            for k in [k for k, t in NONCES.items() if time.time() - t > NONCE_SECONDS]:
                NONCES.pop(k, None)
            return self._json(200, {"nonce": nonce, "message": SIGN_MESSAGE + nonce})
        if u.path == "/api/holder/verify-wallet":
            b = self._body()
            pk, nonce, sig = str(b.get("publicKey") or ""), str(b.get("nonce") or ""), str(b.get("signature") or "")
            t = NONCES.pop(nonce, None)   # one-time nonce
            if t is None or time.time() - t > NONCE_SECONDS:
                return self._json(400, {"ok": False, "message": "Sign-in expired. Try again."})
            if not verify_ed25519(pk, SIGN_MESSAGE + nonce, sig):
                return self._json(403, {"ok": False, "message": "Wallet signature could not be verified."})
            allowed = {w.strip() for w in (os.environ.get("CCAT_HOLDER_TEST_WALLETS") or "").split(",") if w.strip()}
            if pk not in allowed:
                return self._json(403, {"ok": False, "message": "Signature OK, but this local server cannot check $CCAT holdings. "
                                                                "Use the holder access code, or the live holder gate once deployed."})
            return self._json(200, {"ok": True}, [self._unlock_cookie()])
        return self._json(404, {"error": "not found"})


def main():
    port = int(os.environ.get("PORT") or (sys.argv[1] if len(sys.argv) > 1 else 8787))
    host = os.environ.get("HOST") or "127.0.0.1"
    srv = ThreadingHTTPServer((host, port), Handler)
    print("Receipt Vault web tool on http://%s:%d (holder code path %s)" % (
        host, port, "enabled" if os.environ.get("CCAT_HOLDER_ACCESS_CODE") else "disabled: CCAT_HOLDER_ACCESS_CODE not set"))
    srv.serve_forever()


if __name__ == "__main__":
    main()

