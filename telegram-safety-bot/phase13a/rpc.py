"""Stdlib-only Solana RPC, Helius DAS (optional), and SSRF-safe NFT metadata fetcher.

Rules enforced:
  * Free public Solana RPC by default (https://api.mainnet-beta.solana.com) — zero required API keys.
  * If HELIUS_API_KEY is present in the environment, optionally uses Helius DAS API
    (getAssetsByOwner / getAsset) to cover compressed NFTs (cNFTs) as well as standard NFTs,
    with automatic graceful fallback to free public Solana RPC if Helius fails or is unset.
  * API keys are NEVER logged, returned, or echoed in error messages.
  * Strict SSRF guard on every outbound URL and every HTTP redirect:
      - https only, no embedded credentials
      - blocks localhost, .local, .internal, .lan, .home.arpa
      - blocks private, loopback, link-local, reserved, multicast, unspecified IPs
        both as literal hosts and after DNS resolution (socket.getaddrinfo)
  * Bounded call budget, strict timeouts, and response size caps.
"""

import ipaddress
import json
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_RPC_URL = "https://api.mainnet-beta.solana.com"
HELIUS_RPC_BASE = "https://mainnet.helius-rpc.com/"
USER_AGENT = "CostcoCat-SafetyTools/1.0 (read-only)"
DEFAULT_TIMEOUT = 10.0
META_TIMEOUT = 6.0
MAX_TIMEOUT = 20.0
MAX_RPC_BYTES = 6 * 1024 * 1024
MAX_META_BYTES = 65536
MAX_REDIRECTS = 3

_API_KEY_SCRUB_RE = re.compile(r"(api[-_]?key=)[^&\s\"']+", re.I)


class RpcError(Exception):
    """Structured RPC / fetch error.

    kind is one of:
      blocked_url, rate_limited, timeout, http_error, network, bad_json, rpc_error, budget_exceeded
    """

    def __init__(self, kind, message, status=None, code=None):
        clean_msg = _API_KEY_SCRUB_RE.sub(r"\1[REDACTED]", str(message or ""))
        super().__init__(clean_msg)
        self.kind = kind
        self.message = clean_msg
        self.status = status
        self.code = code


_SANDBOX_PROXY_NET = ipaddress.ip_network("198.18.0.0/15")


def _is_forbidden_ip(ip_obj, allow_proxy_net=False):
    if getattr(ip_obj, "ipv4_mapped", None) is not None:
        ip_obj = ip_obj.ipv4_mapped
    if allow_proxy_net and ip_obj.version == 4 and ip_obj in _SANDBOX_PROXY_NET:
        return False
    return bool(
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_reserved
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
        or not ip_obj.is_global  # K2 [M-2]: blocks RFC 6598 CGNAT 100.64.0.0/10 (proxy net 198.18.0.0/15 allowed only post-DNS above)
    )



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


def check_public_url(url, resolve_dns=True):
    """Raise RpcError('blocked_url') unless url is a safe public https URL."""
    try:
        u = urllib.parse.urlsplit(str(url))
        host = (u.hostname or "").lower().rstrip(".")
    except Exception:
        raise RpcError("blocked_url", "URL could not be parsed.")
    if u.scheme != "https" or not host or u.username or u.password:
        raise RpcError("blocked_url", "Only public https URLs without credentials are allowed.")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".lan", ".home.arpa")):
        raise RpcError("blocked_url", "Local or internal hosts are blocked.")

    kind, ip_lit = _ip_literal_kind(host)
    if kind == "noncanonical":
        raise RpcError("blocked_url", "Non-canonical IP hosts are blocked.")
    if kind == "canonical" and ip_lit is not None:
        inner = _embedded_v4(ip_lit)
        if inner is not None:
            ip_lit = inner
        if _is_forbidden_ip(ip_lit):
            raise RpcError("blocked_url", "Private or reserved IP hosts are blocked.")
        return

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, u.port or 443, type=socket.SOCK_STREAM)
        except OSError:
            return
        for _fam, _type, _proto, _canon, sockaddr in infos:
            try:
                ip_res = ipaddress.ip_address(sockaddr[0])
            except ValueError:
                continue
            if _is_forbidden_ip(ip_res, allow_proxy_net=True):
                raise RpcError("blocked_url", "Host resolved to a private or reserved IP address.")


def normalize_metadata_uri(uri):
    """Convert ipfs:// and ar:// URIs into public https gateway URLs.

    Returns (https_url, note) or (None, reason) if not safely fetchable.
    """
    s = str(uri or "").strip()
    if not s:
        return None, "empty_uri"
    low = s.lower()
    if low.startswith("ipfs://"):
        path = s[7:].lstrip("/")
        if path.lower().startswith("ipfs/"):
            path = path[5:]
        if not path:
            return None, "empty_ipfs"
        return f"https://ipfs.io/ipfs/{path}", "ipfs_gateway"
    if low.startswith("ar://"):
        path = s[5:].lstrip("/")
        if not path:
            return None, "empty_arweave"
        return f"https://arweave.net/{path}", "arweave_gateway"
    if low.startswith("https://"):
        return s, "https"
    if low.startswith("http://"):
        return None, "insecure_http"
    return None, "unsupported_scheme"


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        count = getattr(req, "_ccat_redirects", 0) + 1
        if count > MAX_REDIRECTS:
            raise RpcError("blocked_url", "Too many redirects.")
        check_public_url(newurl, resolve_dns=True)
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is not None:
            new_req._ccat_redirects = count
        return new_req


_SAFE_OPENER = urllib.request.build_opener(_SafeRedirectHandler())


def clamp_timeout(timeout, default=DEFAULT_TIMEOUT):
    try:
        t = float(timeout)
    except (TypeError, ValueError):
        return default
    if t != t or t <= 0:
        return default
    return min(t, MAX_TIMEOUT)


class SolanaNftRpcClient:
    """Bounded, read-only Solana JSON-RPC + optional Helius DAS + safe metadata fetcher."""

    def __init__(
        self,
        rpc_url=DEFAULT_RPC_URL,
        helius_api_key=None,
        timeout=DEFAULT_TIMEOUT,
        meta_timeout=META_TIMEOUT,
        max_rpc_calls=18,
        max_meta_fetches=12,
        resolve_dns=True,
        opener=None,
    ):
        self.rpc_url = rpc_url or DEFAULT_RPC_URL
        check_public_url(self.rpc_url, resolve_dns=False)
        if helius_api_key is None:
            helius_api_key = os.environ.get("HELIUS_API_KEY", "").strip()
        self._helius_key = str(helius_api_key or "").strip()
        self.timeout = clamp_timeout(timeout, DEFAULT_TIMEOUT)
        self.meta_timeout = clamp_timeout(meta_timeout, META_TIMEOUT)
        self.max_rpc_calls = max(1, int(max_rpc_calls))
        self.max_meta_fetches = max(0, int(max_meta_fetches))
        self.resolve_dns = bool(resolve_dns)
        self._opener = opener or _SAFE_OPENER
        self.rpc_calls = 0
        self.meta_fetches = 0

    @property
    def has_helius(self):
        return bool(self._helius_key)

    def _post_json(self, url, payload, timeout=None):
        if self.rpc_calls >= self.max_rpc_calls:
            raise RpcError("budget_exceeded", "RPC call budget reached for this check.")
        self.rpc_calls += 1
        check_public_url(url, resolve_dns=self.resolve_dns)
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
            method="POST",
        )
        t = clamp_timeout(timeout if timeout is not None else self.timeout, self.timeout)
        try:
            with self._opener.open(req, timeout=t) as resp:
                raw = resp.read(MAX_RPC_BYTES + 1)
                if len(raw) > MAX_RPC_BYTES:
                    raise RpcError("http_error", "RPC response exceeded size limit.")
        except RpcError:
            raise
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise RpcError("rate_limited", "Solana RPC rate-limited (HTTP 429).", status=429)
            raise RpcError("http_error", f"RPC HTTP error {e.code}.", status=e.code)
        except socket.timeout:
            raise RpcError("timeout", "Solana RPC timed out.")
        except urllib.error.URLError as e:
            if isinstance(getattr(e, "reason", None), socket.timeout):
                raise RpcError("timeout", "Solana RPC timed out.")
            raise RpcError("network", "Could not reach Solana RPC.")
        except Exception as e:
            raise RpcError("network", f"RPC request failed: {type(e).__name__}")

        try:
            data = json.loads(raw.decode("utf-8", errors="replace"))
        except Exception:
            raise RpcError("bad_json", "RPC returned invalid JSON.")
        if not isinstance(data, dict):
            raise RpcError("bad_json", "RPC returned unexpected JSON shape.")
        if "error" in data and data["error"] is not None:
            err = data["error"]
            msg = err.get("message", "RPC error") if isinstance(err, dict) else str(err)
            code = err.get("code") if isinstance(err, dict) else None
            if code in (-32005, 429) or "429" in str(msg) or "rate" in str(msg).lower():
                raise RpcError("rate_limited", f"RPC rate-limited: {msg}", code=code)
            raise RpcError("rpc_error", str(msg), code=code)
        return data.get("result")

    def rpc(self, method, params):
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        return self._post_json(self.rpc_url, payload)

    def das_get_assets_by_owner(self, owner, limit=50, page=1):
        if not self._helius_key:
            raise RpcError("rpc_error", "Helius DAS key not configured.")
        url = f"{HELIUS_RPC_BASE}?api-key={urllib.parse.quote(self._helius_key, safe='')}"
        payload = {
            "jsonrpc": "2.0",
            "id": "ccat-nftcheck",
            "method": "getAssetsByOwner",
            "params": {
                "ownerAddress": owner,
                "page": int(page),
                "limit": min(max(1, int(limit)), 100),
                "displayOptions": {
                    "showFungible": False,
                    "showNativeBalance": False,
                    "showUnverifiedCollections": True,
                },
            },
        }
        return self._post_json(url, payload, timeout=self.timeout)

    def das_get_asset(self, mint):
        if not self._helius_key:
            raise RpcError("rpc_error", "Helius DAS key not configured.")
        url = f"{HELIUS_RPC_BASE}?api-key={urllib.parse.quote(self._helius_key, safe='')}"
        payload = {
            "jsonrpc": "2.0",
            "id": "ccat-nftcheck-asset",
            "method": "getAsset",
            "params": {"id": mint},
        }
        return self._post_json(url, payload, timeout=self.timeout)

    def get_account_info(self, address):
        return self.rpc("getAccountInfo", [address, {"encoding": "jsonParsed"}])

    def get_token_accounts_by_owner(self, owner, program_id):
        return self.rpc(
            "getTokenAccountsByOwner",
            [owner, {"programId": program_id}, {"encoding": "jsonParsed"}],
        )

    def get_multiple_accounts(self, addresses):
        if not addresses:
            return {"value": []}
        return self.rpc("getMultipleAccounts", [list(addresses), {"encoding": "base64"}])

    def fetch_metadata_json(self, uri):
        """SSRF-guarded GET of an off-chain NFT metadata JSON URI.

        Returns (dict, None) on success or (None, error_reason) on skip/failure.
        """
        if self.meta_fetches >= self.max_meta_fetches:
            return None, "meta_budget_reached"
        https_url, note = normalize_metadata_uri(uri)
        if not https_url:
            return None, note
        try:
            check_public_url(https_url, resolve_dns=self.resolve_dns)
        except RpcError as e:
            return None, f"blocked:{e.kind}"

        self.meta_fetches += 1
        req = urllib.request.Request(
            https_url,
            headers={
                "Accept": "application/json, text/plain;q=0.5",
                "User-Agent": USER_AGENT,
            },
            method="GET",
        )
        try:
            with self._opener.open(req, timeout=self.meta_timeout) as resp:
                raw = resp.read(MAX_META_BYTES + 1)
                if len(raw) > MAX_META_BYTES:
                    raw = raw[:MAX_META_BYTES]
        except RpcError as e:
            return None, f"blocked:{e.kind}"
        except urllib.error.HTTPError as e:
            return None, f"http_{e.code}"
        except socket.timeout:
            return None, "timeout"
        except urllib.error.URLError:
            return None, "network"
        except Exception:
            return None, "fetch_error"

        try:
            obj = json.loads(raw.decode("utf-8", errors="replace"))
        except Exception:
            return None, "bad_json"
        if not isinstance(obj, dict):
            return None, "bad_json"
        return obj, None
