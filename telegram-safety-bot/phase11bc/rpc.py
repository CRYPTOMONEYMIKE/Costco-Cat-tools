"""Stdlib-only Solana JSON-RPC client with SSRF guard, response cap, and bounded call budget.

Rules enforced:
  * Free public Solana RPC by default (https://api.mainnet-beta.solana.com) — zero API keys.
  * SSRF guard: https only, no credentials in URL, blocks localhost, .local/.internal/.lan/.home.arpa,
    and private / loopback / link-local / reserved / multicast / unspecified IPs (including IPv4-mapped IPv6),
    and re-checks every HTTP redirect target.
  * Response size cap (8 MB) and clamped timeouts.
  * Bounded RPC call budget so a single user request can never hammer RPC or hang.
  * Honest error classification; NEVER caches failures or partial responses.
"""

import ipaddress
import json
import socket
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_RPC_URL = "https://api.mainnet-beta.solana.com"
USER_AGENT = "CostcoCat-SafetyTools/1.0 (read-only)"
DEFAULT_TIMEOUT = 10.0
MAX_TIMEOUT = 25.0
MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class RpcError(Exception):
    """Structured RPC error. kind is one of:
    blocked_url, rate_limited, timeout, http_error, network, bad_json, rpc_error, budget_exceeded.
    """

    def __init__(self, kind, message, status=None, code=None):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status = status
        self.code = code



def _ip_literal_kind(host):
    """Classify host as ('none', None), ('canonical', ip), or ('noncanonical', ip|None).
    Catches 0x7f000001, 2130706433, 127.1, 0177.0.0.1, 0x7f.1, zoned IPv6, etc."""
    h = (host or "").strip().lower()
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    if not h:
        return ("none", None)
    try:
        ip = ipaddress.ip_address(h)
        if ip.version == 4 and str(ip) != h:
            return ("noncanonical", ip)
        return ("canonical", ip)
    except ValueError:
        pass
    cand = h.split("%", 1)[0]
    if ":" in cand:
        return ("noncanonical", None)
    try:
        packed = socket.inet_aton(cand)
        return ("noncanonical", ipaddress.IPv4Address(packed))
    except (OSError, UnicodeEncodeError):
        pass
    if all(c in "0123456789abcdefx." for c in cand) and any(c.isdigit() for c in cand):
        try:
            infos = socket.getaddrinfo(cand, None, socket.AF_INET, socket.SOCK_STREAM, 0, socket.AI_NUMERICHOST)
            if infos:
                return ("noncanonical", ipaddress.IPv4Address(infos[0][4][0]))
        except (socket.gaierror, OSError, UnicodeError):
            pass
        if cand.replace(".", "").isdigit() or cand.startswith("0x"):
            return ("noncanonical", None)
    return ("none", None)


def _embedded_v4(ip):
    if ip.version != 6:
        return None
    if getattr(ip, "ipv4_mapped", None) is not None:
        return ip.ipv4_mapped
    if getattr(ip, "sixtofour", None) is not None:
        return ip.sixtofour
    if getattr(ip, "teredo", None) is not None:
        return ip.teredo[1]
    b = ip.packed
    if b[:12] == b"\x00\x64\xff\x9b" + b"\x00" * 8:
        return ipaddress.IPv4Address(b[12:])
    if b[:12] == b"\x00" * 12 and b[12:] != b"\x00" * 4:
        return ipaddress.IPv4Address(b[12:])
    return None


def check_url(url):
    """Raise RpcError('blocked_url') unless url is a public https URL."""
    try:
        u = urllib.parse.urlsplit(str(url))
        host = (u.hostname or "").lower().rstrip(".")
    except Exception:
        raise RpcError("blocked_url", "The RPC URL couldn't be read.")
    if u.scheme != "https" or not host or u.username or u.password:
        raise RpcError("blocked_url", "Only public https RPC URLs without embedded credentials are allowed.")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".lan", ".home.arpa")):
        raise RpcError("blocked_url", "Local or internal RPC hosts are blocked.")
    kind, ip = _ip_literal_kind(host)
    if kind == "noncanonical":
        raise RpcError("blocked_url", "Non-canonical IP RPC hosts are blocked.")
    if kind == "canonical" and ip is not None:
        inner = _embedded_v4(ip)
        if inner is not None:
            ip = inner
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
            or not ip.is_global  # K2 [M-2]: blocks RFC 6598 CGNAT 100.64.0.0/10 and other non-global ranges
        ):
            raise RpcError("blocked_url", "Private or reserved IP RPC hosts are blocked.")


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SafeRedirectHandler())
_DEFAULT_URLOPEN = urllib.request.urlopen


def clamp_timeout(timeout):
    try:
        t = float(timeout)
    except (TypeError, ValueError):
        return DEFAULT_TIMEOUT
    if t != t or t <= 0:
        return DEFAULT_TIMEOUT
    return min(t, MAX_TIMEOUT)


class SolanaRpcClient:
    """Bounded, read-only Solana JSON-RPC client."""

    def __init__(self, rpc_url=DEFAULT_RPC_URL, timeout=DEFAULT_TIMEOUT, max_calls=20):
        check_url(rpc_url)
        self.rpc_url = rpc_url
        self.timeout = clamp_timeout(timeout)
        self.max_calls = max(1, int(max_calls))
        self.calls_made = 0
        self._req_id = 0

    @property
    def remaining_calls(self):
        return max(0, self.max_calls - self.calls_made)

    def call(self, method, params=None):
        """Perform a single JSON-RPC POST call within the configured call budget."""
        check_url(self.rpc_url)
        if self.calls_made >= self.max_calls:
            raise RpcError("budget_exceeded", "Reached the safe RPC lookup limit for this request.")
        self.calls_made += 1
        self._req_id += 1

        payload = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": self._req_id,
                "method": str(method),
                "params": params if params is not None else [],
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            self.rpc_url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
            method="POST",
        )

        try:
            opener_fn = (
                urllib.request.urlopen
                if urllib.request.urlopen is not _DEFAULT_URLOPEN
                else _OPENER.open
            )
            with opener_fn(req, timeout=self.timeout) as resp:
                raw = resp.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise RpcError("bad_json", "The public RPC sent back more data than we can safely read.")
        except RpcError:
            raise
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise RpcError("rate_limited", "Public Solana RPC is rate-limiting right now (HTTP 429).", status=429)
            raise RpcError("http_error", f"Public Solana RPC returned HTTP {e.code}.", status=e.code)
        except socket.timeout:
            raise RpcError("timeout", "Public Solana RPC timed out.")
        except urllib.error.URLError as e:
            reason = getattr(e, "reason", e)
            if isinstance(reason, RpcError):
                raise reason
            if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
                raise RpcError("timeout", "Public Solana RPC timed out.")
            raise RpcError("network", "Couldn't reach public Solana RPC.")
        except (TimeoutError, ConnectionError, OSError) as e:
            if isinstance(e, (socket.timeout, TimeoutError)):
                raise RpcError("timeout", "Public Solana RPC timed out.")
            raise RpcError("network", "Couldn't reach public Solana RPC.")
        except Exception:
            raise RpcError("network", "Couldn't reach public Solana RPC.")

        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            raise RpcError("bad_json", "Public Solana RPC returned unreadable JSON.")

        if not isinstance(data, dict):
            raise RpcError("bad_json", "Public Solana RPC returned an unexpected response shape.")

        if data.get("error"):
            err = data["error"]
            code = err.get("code") if isinstance(err, dict) else None
            msg = err.get("message") if isinstance(err, dict) else str(err)
            if code == 429 or "429" in str(msg) or "rate limit" in str(msg).lower():
                raise RpcError("rate_limited", "Public Solana RPC is rate-limiting right now.", status=429, code=code)
            raise RpcError("rpc_error", f"Solana RPC error: {msg}", code=code)

        return data.get("result")
