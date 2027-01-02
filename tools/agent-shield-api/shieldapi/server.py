"""Agent Shield HTTP JSON API (stdlib only, read-only).

    python3 -m shieldapi.server [--host 127.0.0.1] [--port 8795]

Hardening:
  * binds 127.0.0.1 by default (AGENT_SHIELD_HOST / --host to change)
  * request body capped (AGENT_SHIELD_MAX_BODY, default 8 KiB) -> 413
  * per-IP fixed-window rate limit (AGENT_SHIELD_RATE_LIMIT per AGENT_SHIELD_RATE_WINDOW seconds) -> 429
  * GET/POST/OPTIONS only; only POST /v1/botcheck accepts a body; nothing writes user data
  * secret-input guard in the engine refuses seed phrases / private keys before any lookup
  * CORS only for https://costcocat.com and https://www.costcocat.com (plus AGENT_SHIELD_CORS_ORIGINS)
  * JSON errors only, never stack traces; access log records method, route and status, never the input
"""
import argparse
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shieldapi import engine as E  # noqa: E402
from shieldapi.openapi import openapi_schema  # noqa: E402

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8795
DEFAULT_ORIGINS = ("https://costcocat.com", "https://www.costcocat.com")


def _int_env(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class RateLimiter:
    def __init__(self, limit, window):
        self.limit = max(1, int(limit))
        self.window = max(1, int(window))
        self._hits = {}
        self._lock = threading.Lock()

    def check(self, ip):
        """Return (allowed, retry_after_seconds)."""
        now = time.time()
        with self._lock:
            start, count = self._hits.get(ip, (now, 0))
            if now - start >= self.window:
                start, count = now, 0
            count += 1
            self._hits[ip] = (start, count)
            if len(self._hits) > 10000:
                for k in [k for k, (s, _) in self._hits.items() if now - s >= self.window]:
                    self._hits.pop(k, None)
            if count > self.limit:
                return False, max(1, int(self.window - (now - start)) + 1)
            return True, 0


class ShieldServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, handler, max_body, limiter, origins, fetch=True):
        super().__init__(addr, handler)
        self.max_body = max_body
        self.limiter = limiter
        self.origins = set(origins)
        self.fetch = fetch
        self.slots = threading.BoundedSemaphore(32)


def _err(status, code, message, **extra):
    body = {"ok": False, "error": {"code": code, "message": message}}
    body["error"].update(extra)
    return status, body


def _flag(qs, name, default=True):
    v = (qs.get(name) or [None])[0]
    if v is None:
        return default
    return str(v).lower() not in ("0", "false", "no", "off")


class Handler(BaseHTTPRequestHandler):
    server_version = "CostcoCatAgentShield/" + E.VERSION
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # replaced by our own input-free log line
        pass

    def _log(self, status, route):
        sys.stderr.write("%s %s %s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S%z"), self.command, route, status))

    # ------------------------------------------------------------------ helpers
    def _cors(self):
        origin = self.headers.get("Origin")
        h = {"Vary": "Origin"}
        if origin and origin in self.server.origins:
            h["Access-Control-Allow-Origin"] = origin
            h["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            h["Access-Control-Allow-Headers"] = "Content-Type"
            h["Access-Control-Max-Age"] = "600"
        return h

    def _send(self, status, body, route, extra=None):
        data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in self._cors().items():
            self.send_header(k, v)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)
        self._log(status, route)

    def _read_body(self):
        te = (self.headers.get("Transfer-Encoding") or "").lower()
        if "chunked" in te:
            raise _BodyError(411, "length_required", "Send a Content-Length header.")
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            return b""
        try:
            n = int(raw_len)
        except ValueError:
            raise _BodyError(400, "bad_content_length", "Content-Length must be a number.") from None
        if n < 0:
            raise _BodyError(400, "bad_content_length", "Content-Length must be a number.") from None
        if n > self.server.max_body:
            self.close_connection = True
            raise _BodyError(413, "body_too_large", "Request body is larger than %d bytes." % self.server.max_body)
        return self.rfile.read(n) if n else b""

    # ------------------------------------------------------------------ dispatch
    def do_OPTIONS(self):  # noqa: N802
        self.close_connection = True
        self.send_response(204)
        self.send_header("Content-Length", "0")
        for k, v in self._cors().items():
            self.send_header(k, v)
        self.send_header("Connection", "close")
        self.end_headers()
        self._log(204, "options")

    def do_GET(self):  # noqa: N802
        self._handle("GET")

    def do_POST(self):  # noqa: N802
        self._handle("POST")

    def do_HEAD(self):  # noqa: N802
        self._method_not_allowed()

    def do_PUT(self):  # noqa: N802
        self._method_not_allowed()

    def do_DELETE(self):  # noqa: N802
        self._method_not_allowed()

    def do_PATCH(self):  # noqa: N802
        self._method_not_allowed()

    def _method_not_allowed(self):
        self.close_connection = True
        status, body = _err(405, "method_not_allowed", "Only GET, POST and OPTIONS are supported.")
        self._send(status, body, "method", {"Allow": "GET, POST, OPTIONS"})

    def _handle(self, method):
        route = "unknown"
        try:
            if len(self.path) > 4096:
                self.close_connection = True
                status, body = _err(414, "uri_too_long", "Request path is too long.")
                return self._send(status, body, route)
            ip = self.client_address[0]
            allowed, retry = self.server.limiter.check(ip)
            if not allowed:
                self.close_connection = True
                status, body = _err(429, "rate_limited", "Too many requests. Try again shortly.")
                return self._send(status, body, "rate_limit", {"Retry-After": str(retry)})
            parts = urlsplit(self.path)
            path = parts.path
            qs = parse_qs(parts.query, keep_blank_values=True, max_num_fields=20)
            body_bytes = self._read_body() if method == "POST" else b""
            if method == "GET" and self.headers.get("Content-Length") not in (None, "0"):
                self.close_connection = True
            if not self.server.slots.acquire(timeout=20):
                status, body = _err(503, "busy", "The API is busy. Try again shortly.")
                return self._send(status, body, route)
            try:
                route, (status, body) = self._route(method, path, qs, body_bytes)
            finally:
                self.server.slots.release()
            return self._send(status, body, route)
        except _BodyError as e:
            self.close_connection = True
            status, body = _err(e.status, e.code, e.message)
            return self._send(status, body, route)
        except E.ShieldError as e:
            status, body = _err(e.status, e.code, e.message)
            return self._send(status, body, route)
        except Exception as e:  # never leak a stack trace
            sys.stderr.write("agent_shield internal error: %s\n" % type(e).__name__)
            self.close_connection = True
            status, body = _err(500, "internal_error", "Something went wrong. Please try again shortly.")
            return self._send(status, body, route)

    def _route(self, method, path, qs, body_bytes):
        p = path.rstrip("/") or "/"
        if p in ("/", "/health"):
            if method != "GET":
                return "health", _err(405, "method_not_allowed", "Use GET.")
            return "health", (200, E.health())
        if p == "/openapi.json":
            if method != "GET":
                return "openapi", _err(405, "method_not_allowed", "Use GET.")
            return "openapi", (200, openapi_schema(self.server.server_address[1]))
        if p == "/v1/botcheck":
            if method != "POST":
                return "botcheck", _err(405, "method_not_allowed", 'Use POST with JSON {"input": "..."}.')
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype != "application/json":
                return "botcheck", _err(415, "unsupported_media_type", "Send Content-Type: application/json.")
            try:
                payload = json.loads(body_bytes.decode("utf-8")) if body_bytes else None
            except (ValueError, UnicodeDecodeError):
                return "botcheck", _err(400, "bad_json", "The request body is not valid JSON.")
            if not isinstance(payload, dict) or "input" not in payload:
                return "botcheck", _err(400, "bad_input", 'Send JSON like {"input": "..."}.')
            fetch = payload.get("fetch", self.server.fetch)
            return "botcheck", (200, E.botcheck(payload["input"], fetch=bool(fetch) and self.server.fetch))
        if method != "GET":
            return "unknown", _err(405, "method_not_allowed", "Use GET.")
        segs = p.split("/")
        # segs: ['', 'v1', name, value...]
        if len(segs) >= 3 and segs[1] == "v1":
            name = segs[2]
            rest = "/".join(segs[3:])
            try:
                value = unquote(rest, errors="strict")
            except UnicodeDecodeError:
                return name, _err(400, "bad_input", "The path is not valid UTF-8.")
            if name == "caller" and rest:
                return "caller", (200, E.caller(value))
            if name == "token" and rest:
                return "token", (200, E.token(value))
            if name == "ask" and not rest:
                q = (qs.get("q") or [""])[0]
                return "ask", (200, E.ask(q))
            if name == "solname" and rest:
                return "solname", (200, E.solname(value, lookalikes=_flag(qs, "lookalikes")))
            if name == "peg":
                return "peg", (200, E.peg(value, copies=_flag(qs, "copies")))
            if name == "lendhealth" and rest:
                return "lendhealth", (200, E.lendhealth(value))
        return "not_found", _err(404, "not_found", "No such endpoint. See /openapi.json.")


class _BodyError(Exception):
    def __init__(self, status, code, message):
        super().__init__(code)
        self.status, self.code, self.message = status, code, message


def make_server(host=None, port=None, max_body=None, rate_limit=None, rate_window=None, origins=None, fetch=True):
    host = host or os.environ.get("AGENT_SHIELD_HOST") or DEFAULT_HOST
    port = DEFAULT_PORT if port is None else port
    if port == DEFAULT_PORT and os.environ.get("AGENT_SHIELD_PORT"):
        port = _int_env("AGENT_SHIELD_PORT", DEFAULT_PORT)
    max_body = max_body or _int_env("AGENT_SHIELD_MAX_BODY", 8192)
    limiter = RateLimiter(rate_limit or _int_env("AGENT_SHIELD_RATE_LIMIT", 60),
                          rate_window or _int_env("AGENT_SHIELD_RATE_WINDOW", 60))
    if origins is None:
        extra = [o.strip() for o in os.environ.get("AGENT_SHIELD_CORS_ORIGINS", "").split(",") if o.strip()]
        origins = list(DEFAULT_ORIGINS) + extra
    return ShieldServer((host, int(port)), Handler, max_body, limiter, origins, fetch=fetch)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Costco Cat Agent Shield API (read-only JSON)")
    ap.add_argument("--host", default=None, help="bind address (default 127.0.0.1 or AGENT_SHIELD_HOST)")
    ap.add_argument("--port", type=int, default=None, help="port (default 8795 or AGENT_SHIELD_PORT)")
    ap.add_argument("--no-fetch", action="store_true", help="never open links in /v1/botcheck")
    a = ap.parse_args(argv)
    srv = make_server(a.host, a.port, fetch=not a.no_fetch)
    host, port = srv.server_address[:2]
    sys.stderr.write("Agent Shield API %s listening on http://%s:%s (read-only)\n" % (E.VERSION, host, port))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
